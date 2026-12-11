using System.Collections.Concurrent;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace DownloadCraft.Core;

/// <summary>Holds the downloads, settings and queues; starts and stops downloads; saves everything.</summary>
public class Manager
{
    public List<DownloadItem> Items { get; private set; } = new();
    public Settings Settings { get; private set; } = new();
    public List<DownloadQueue> Queues { get; private set; } = new()
    {
        new DownloadQueue { Name = "Main download queue", MaxParallel = 2 },
        new DownloadQueue { Name = "Synchronization queue", MaxParallel = 1, Sync = true, SyncEveryHours = 24 },
    };
    public History History { get; private set; }
    public readonly ConcurrentQueue<(string Kind, object Obj)> Events = new();
    public readonly string DataDir;
    readonly bool persist;
    volatile bool dirty;
    double lastSave;

    static readonly JsonSerializerOptions Json = new() { WriteIndented = true };

    public Manager(string dataDir, bool persist = true)
    {
        DataDir = dataDir;
        this.persist = persist;
        Load();
        if (Settings.Queues != null && Settings.Queues.Count > 0) Queues = Settings.Queues;
        Settings.Queues = Queues;
        History = new History(persist ? dataDir : null);
        Engine.Apply(Settings);
    }

    string StatePath => System.IO.Path.Combine(DataDir ?? "", "downloads3.json");

    // ---------------------------------------------------------------- saving
    class State
    {
        public Settings Settings { get; set; }
        public List<DownloadItem> Items { get; set; }
    }

    void Load()
    {
        if (!persist) return;
        try
        {
            if (File.Exists(StatePath))
            {
                var st = JsonSerializer.Deserialize<State>(File.ReadAllText(StatePath));
                if (st?.Settings != null) Settings = st.Settings;
                if (st?.Items != null) Items = st.Items;
                foreach (var it in Items)
                    if (it.Status is not ("Complete" or "Error")) it.Status = it.MegaQuotaLimited ? "Paused" : "Stopped";
            }
        }
        catch (Exception) { /* a damaged file must not stop the app */ }
        if (!Settings.ImportedClassic) ImportClassic();
    }

    public void Save()
    {
        if (!persist) return;
        try
        {
            Directory.CreateDirectory(DataDir);
            string json;
            lock (Items) json = JsonSerializer.Serialize(new State { Settings = Settings, Items = Items }, Json);
            var tmp = StatePath + ".tmp";
            File.WriteAllText(tmp, json);
            File.Move(tmp, StatePath, true);
            dirty = false;
            lastSave = Environment.TickCount64 / 1000.0;
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    public void SaveSoon() => dirty = true;
    public void SaveMaybe() { if (Environment.TickCount64 / 1000.0 - lastSave > 5) dirty = true; }

    /// <summary>Bring over the download list and settings of the classic (Python) Download Craft once.</summary>
    public int ImportClassic()
    {
        int n = 0;
        var path = System.IO.Path.Combine(DataDir ?? "", "downloads.json");
        try
        {
            if (!File.Exists(path)) return 0;
            var root = JsonNode.Parse(File.ReadAllText(path));
            var s = root?["settings"];
            if (s != null)
            {
                Settings.MaxConns = (int?)s["max_conns"] ?? Settings.MaxConns;
                Settings.AutoConns = (bool?)s["auto_conns"] ?? Settings.AutoConns;
                Settings.SaveRoot = (string)s["save_root"] ?? Settings.SaveRoot;
                Settings.CategoryFolders = (bool?)s["category_folders"] ?? Settings.CategoryFolders;
                Settings.GlobalLimitOn = (bool?)s["global_limit_on"] ?? false;
                Settings.GlobalLimitKb = (int?)s["global_limit_kb"] ?? 500;
                Settings.MonitorClipboard = (bool?)s["monitor_clipboard"] ?? true;
                Settings.ShowProgressDialog = (bool?)s["show_progress_dialog"] ?? true;
                Settings.ShowCompleteDialog = (bool?)s["show_complete_dialog"] ?? true;
                Settings.MinimizeToTray = (bool?)s["minimize_to_tray"] ?? true;
                Settings.TrayHintShown = (bool?)s["tray_hint_shown"] ?? false;
                if (s["category_paths"] is JsonObject cp)
                    foreach (var kv in cp) Settings.CategoryPaths[kv.Key] = (string)kv.Value;
            }
            var known = Items.Select(i => i.Id).ToHashSet();
            foreach (var t in root?["tasks"]?.AsArray() ?? new JsonArray())
            {
                if (t == null || ((string)t["kind"] ?? "file") != "file") continue;     // video streams stay in the classic app
                var id = (string)t["id"] ?? Guid.NewGuid().ToString("N")[..12];
                if (known.Contains(id)) continue;
                var it = new DownloadItem
                {
                    Id = id, Url = (string)t["url"] ?? "", SaveDir = (string)t["save_dir"] ?? Settings.SaveRoot,
                    FileName = (string)t["filename"] ?? "download", Category = (string)t["category"] ?? "General",
                    Description = (string)t["description"] ?? "", Referer = (string)t["referer"] ?? "",
                    Size = (long?)t["size"] ?? -1, Resumable = (bool?)t["resumable"],
                    Status = (string)t["status"] == "Complete" ? "Complete" : ((string)t["status"] == "Error" ? "Error" : "Stopped"),
                    Error = (string)t["error"] ?? "", Added = (double?)t["added"] ?? Util.Now(),
                    LastTry = (double?)t["last_try"] ?? 0, CompletedAt = (double?)t["completed_at"] ?? 0,
                    Queue = (string)t["queue"], SpeedLimit = (long?)t["speed_limit"] ?? 0,
                };
                if (t["headers"] is JsonObject hs)
                    foreach (var kv in hs) it.Headers[kv.Key] = (string)kv.Value;
                foreach (var sg in t["segments"]?.AsArray() ?? new JsonArray())
                {
                    var a = sg.AsArray();
                    it.Segments.Add(new Segment { Start = (long)a[0], End = a[1] == null ? -1 : (long)a[1], Pos = (long)a[2] });
                }
                Items.Add(it);
                n++;
            }
        }
        catch (Exception) { /* nothing to import */ }
        Settings.ImportedClassic = true;
        SaveSoon();
        return n;
    }

    // ---------------------------------------------------------------- downloads
    public string SaveDirFor(string category)
    {
        if (Settings.CategoryPaths.TryGetValue(category, out var p) && !string.IsNullOrEmpty(p)) return p;
        return Settings.CategoryFolders && category != "General"
            ? System.IO.Path.Combine(Settings.SaveRoot, category) : Settings.SaveRoot;
    }

    public DownloadItem Add(string url, string fileName, string saveDir, string category = null, string description = "",
                            string referer = "", Dictionary<string, string> headers = null, bool start = true,
                            string queue = null, long size = -1, bool? resumable = null)
    {
        HashSet<string> taken;
        lock (Items) taken = Items.Where(i => i.Status != "Complete").Select(i => i.Path).ToHashSet();
        var path = Util.UniquePath(System.IO.Path.Combine(saveDir, Util.SafeFileName(fileName)), taken);
        var it = new DownloadItem
        {
            Url = url, SaveDir = saveDir, FileName = System.IO.Path.GetFileName(path),
            Category = category ?? Util.CategoryFor(fileName), Description = description ?? "", Referer = referer ?? "",
            Headers = headers ?? new(), Size = size, Resumable = resumable, Queue = queue,
        };
        lock (Items) Items.Add(it);
        SaveSoon();
        if (start) Start(it);
        else if (queue != null) it.Status = "Queued";
        return it;
    }

    public void Start(DownloadItem it)
    {
        if (it.Running || it.Status == "Complete") return;
        it.MaxConns = Settings.MaxConns;
        it.Cts = new CancellationTokenSource();
        it.CancelRequested = false;
        it.Running = true;
        it.Status = "Connecting";
        it.SessionStart = Environment.TickCount64 / 1000.0;
        Task.Run(() => Engine.RunAsync(it, this));
    }

    public void Stop(DownloadItem it)
    {
        if (it.Running) it.Cts?.Cancel();
        else if (it.Status is "Queued" or "Connecting") it.Status = "Stopped";
    }

    public void Cancel(DownloadItem it)
    {
        lock (it.Lock)
        {
            if (it.Status == "Complete") return;
            it.CancelRequested = true;
            Stop(it);
            if (!it.Running) it.Status = "Cancelled";
        }
        SaveSoon();
    }

    public DownloadItem AddYoutube(string url, string title, YoutubeChoice choice, bool start = true, string cookies = null, string userAgent = null)
    {
        var target = Sites.Clean(url) ?? throw new MediaException("Invalid video address.");
        url = target.Url;
        var category = choice.Extension == "mp3" ? "Music" : "Video";
        var name = Util.SafeFileName(title);
        if (name.Length > 120) name = name[..120];
        var it = Add(url, name + "." + choice.Extension, SaveDirFor(category), category, title, start: false, queue: Queues[0].Name);
        it.Kind = "youtube";   // an extractor download: YouTube or another supported site
        it.Youtube = choice;
        if (target.Site.Name != "YouTube")
        {
            // Kept with the job like other downloads' headers, so a signed-in post can be resumed after a restart.
            if (!string.IsNullOrEmpty(cookies)) it.Headers["Cookie"] = cookies;
            if (Sites.CleanAgent(userAgent) is { Length: > 0 } ua) it.Headers["User-Agent"] = ua;
        }
        it.Resumable = false;
        if (start) { Queues[0].Running = true; PumpQueues(); }
        return it;
    }

    public void StopAll()
    {
        foreach (var q in Queues) q.Running = false;
        foreach (var it in Snapshot()) Stop(it);
    }

    public List<DownloadItem> Snapshot() { lock (Items) return Items.ToList(); }

    public void Remove(DownloadItem it, bool deleteFile = false)
    {
        Stop(it);
        for (int i = 0; i < 30 && it.Running; i++) Thread.Sleep(100);
        lock (Items) Items.Remove(it);
        try
        {
            if (File.Exists(it.PartPath)) File.Delete(it.PartPath);
            if (Directory.Exists(it.Path + ".dcparts")) Directory.Delete(it.Path + ".dcparts", true);
            if (deleteFile && it.Status == "Complete" && File.Exists(it.Path)) File.Delete(it.Path);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        SaveSoon();
    }

    public void Redownload(DownloadItem it)
    {
        Stop(it);
        for (int i = 0; i < 30 && it.Running; i++) Thread.Sleep(100);
        lock (it.Lock) it.Segments.Clear();
        try { if (File.Exists(it.PartPath)) File.Delete(it.PartPath); } catch (IOException) { }
        try { if (Directory.Exists(it.Path + ".dcparts")) Directory.Delete(it.Path + ".dcparts", true); } catch (IOException) { }
        it.Status = "Stopped";
        it.Size = -1;
        Start(it);
    }

    internal void Finished(DownloadItem it)
    {
        if (it.SessionStart > 0)
        {
            it.ActiveSeconds += Environment.TickCount64 / 1000.0 - it.SessionStart;
            it.SessionStart = 0;
        }
        SaveSoon();
        PumpQueues();
    }

    public void Post(string kind, object obj)
    {
        if (kind == "complete" && obj is DownloadItem it && Settings.KeepHistory)
        {
            if (it.SessionStart > 0) { it.ActiveSeconds += Environment.TickCount64 / 1000.0 - it.SessionStart; it.SessionStart = 0; }
            try { History.Record(it); } catch (Exception) { /* history must never break a download */ }
        }
        Events.Enqueue((kind, obj));
    }

    public DownloadItem AddMedia(string url, string fileName, string saveDir, MediaChoice media, string description = "",
                                 string referer = "", Dictionary<string, string> headers = null, bool start = true,
                                 string queue = null, long estSize = -1)
    {
        var it = Add(url, fileName, saveDir, "Video", description, referer, headers, false, queue, estSize, true);
        it.Kind = "media";
        it.Media = media;
        if (start) Start(it);
        return it;
    }

    /// <summary>After a download: check the checksum (when one was given) and scan for viruses.</summary>
    public void AfterDownload(DownloadItem it)
    {
        it.ChecksumResult = "";
        if (!string.IsNullOrEmpty(it.ChecksumExpected) && Settings.VerifyChecksums)
        {
            var (algo, want) = Safety.CleanChecksum(it.ChecksumExpected);
            if (algo != null)
            {
                it.Status = "Verifying";
                var got = Safety.Hash(it.Path, new[] { algo });
                it.ChecksumResult = got[algo] == want ? "OK" : "Mismatch";
                if (it.ChecksumResult == "Mismatch") Post("checksum_bad", it);
            }
        }
        it.ScanResult = it.ScanText = "";
        if (Safety.ShouldScan(Settings, it.FileName) && File.Exists(it.Path))
        {
            it.Status = "Scanning";
            (it.ScanResult, it.ScanText) = Safety.Scan(it.Path, Settings);
            if (it.ScanResult == "threat") Post("threat", it);
        }
    }

    // ---------------------------------------------------------------- synchronization queue
    public void CheckForUpdates(string queueName, bool startAfter = true)
    {
        var q = QueueNamed(queueName);
        if (q.Checking) return;
        q.Checking = true;
        Task.Run(async () =>
        {
            int changed = 0;
            try
            {
                foreach (var t in Snapshot().Where(x => x.Queue == q.Name && x.Status == "Complete" && x.Kind == "file"))
                {
                    t.SyncStatus = "Checking...";
                    ProbeInfo info;
                    try { info = await Engine.ProbeAsync(t); }
                    catch (Exception e)
                    {
                        var s = "Check failed: " + e.Message;
                        t.SyncStatus = s.Length > 80 ? s[..80] : s;
                        continue;
                    }
                    var old = t.Remote ?? new();
                    long oldSize = old.TryGetValue("size", out var os) && long.TryParse(os, out var ol) && ol > 0 ? ol : t.Size;
                    bool differs = (info.Size > 0 && info.Size != oldSize) ||
                                   (info.LastModified.Length > 0 && old.GetValueOrDefault("last_modified", "").Length > 0 && info.LastModified != old["last_modified"]) ||
                                   (info.ETag.Length > 0 && old.GetValueOrDefault("etag", "").Length > 0 && info.ETag != old["etag"]);
                    var stamp = DateTime.Now.ToString("MMM dd HH:mm");
                    if (differs)
                    {
                        changed++;
                        t.SyncStatus = $"New version found {stamp}";
                        t.ReplaceExisting = true;
                        lock (t.Lock) t.Segments.Clear();
                        t.Size = -1;
                        t.Status = "Queued";
                    }
                    else
                    {
                        t.SyncStatus = $"Up to date ({stamp})";
                        if (old.Count == 0) t.Remote = new() { ["size"] = info.Size.ToString(), ["last_modified"] = info.LastModified, ["etag"] = info.ETag };
                    }
                }
            }
            finally
            {
                q.LastSync = Util.Now();
                q.Checking = false;
                SaveSoon();
                Post("sync_done", (q, changed));
                if (startAfter && Snapshot().Any(t => t.Queue == q.Name && t.Status is "Queued" or "Stopped" or "Error"))
                    StartQueue(q.Name);
            }
        });
    }

    public List<DownloadQueue> SyncDue()
    {
        double now = Util.Now();
        foreach (var q in Queues) if (q.Sync && q.LastSync <= 0) q.LastSync = now;
        return Queues.Where(q => q.Sync && q.SyncEveryHours > 0 && !q.Checking && now - q.LastSync >= q.SyncEveryHours * 3600.0
                                 && Snapshot().Any(t => t.Queue == q.Name)).ToList();
    }

    // ---------------------------------------------------------------- queues
    public DownloadQueue QueueNamed(string name) => Queues.FirstOrDefault(q => q.Name == name) ?? Queues[0];

    public void StartQueue(string name)
    {
        var q = QueueNamed(name);
        q.Running = true;
        foreach (var it in Snapshot())
            if (it.Queue == q.Name && it.Status is "Stopped" or "Paused" or "Error") it.Status = "Queued";
        PumpQueues();
    }

    public void StopQueue(string name)
    {
        var q = QueueNamed(name);
        q.Running = false;
        foreach (var it in Snapshot())
            if (it.Queue == q.Name)
            {
                if (it.Running) Stop(it);
                else if (it.Status == "Queued") it.Status = "Stopped";
            }
    }

    public void PumpQueues()
    {
        foreach (var q in Queues)
        {
            if (!q.Running) continue;
            var members = Snapshot().Where(i => i.Queue == q.Name).ToList();
            int running = members.Count(i => i.Running);
            var waiting = members.Where(i => !i.Running && i.Status == "Queued").ToList();
            foreach (var it in waiting.Take(Math.Max(0, q.MaxParallel - running))) Start(it);
            if (running == 0 && waiting.Count == 0)
            {
                q.Running = false;
                // A quota-paused queue has not finished successfully; don't exit or shut down.
                if (!members.Any(i => i.MegaQuotaLimited || (i.Kind == "youtube" && i.Status != "Complete"))) Post("queue_done", q);
            }
        }
    }

    // ---------------------------------------------------------------- every half second (UI thread)
    public void ScheduleTick(DateTime now)
    {
        var day = now.ToString("yyyy-MM-dd");
        var hm = now.ToString("HH:mm");
        int dow = ((int)now.DayOfWeek + 6) % 7;
        foreach (var q in Queues.ToList()) {
            bool today = !q.Daily || (q.Days.Length > dow && q.Days[dow]);
            if (q.ScheduleStart && today && q.StartTime == hm && q.LastStartedDay != day) {
                q.LastStartedDay = day;
                if (!q.Daily) { q.ScheduleStart = false; SaveSoon(); }
                StartQueue(q.Name);
            }
            if (q.ScheduleStop && today && q.StopTime == hm && q.LastStoppedDay != day) {
                q.LastStoppedDay = day;
                if (!q.Daily) { q.ScheduleStop = false; SaveSoon(); }
                StopQueue(q.Name);
            }
        }
    }

    public void Tick()
    {
        double now = Environment.TickCount64 / 1000.0;
        foreach (var it in Snapshot())
        {
            if (!it.Running) { it.Speed = 0; it.LastSampleT = 0; continue; }
            long d = it.Downloaded;
            if (it.LastSampleT <= 0) { it.LastSampleT = now; it.LastSampleBytes = d; continue; }
            double dt = now - it.LastSampleT;
            if (dt < 0.25) continue;
            double inst = Math.Max(0, d - it.LastSampleBytes) / dt;
            it.Speed = it.Speed <= 0 ? inst : it.Speed * 0.6 + inst * 0.4;
            it.LastSampleT = now;
            it.LastSampleBytes = d;
        }
        if (dirty) Save();
    }

    public double TotalSpeed => Snapshot().Where(i => i.Running).Sum(i => i.Speed);
}
