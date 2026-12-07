using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

public class YoutubeChoice
{
    public string Format { get; set; }
    public string Label { get; set; }
    public string Extension { get; set; }
}

/// <summary>Page extraction is independent of browser stream detection. Every invocation is single-video.</summary>
public static class Youtube
{
    public static string CleanUrl(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var u) || u.Scheme != "https" || !u.IsDefaultPort || u.UserInfo.Length > 0) return null;
        string id = null;
        if (u.Host == "youtu.be") id = u.AbsolutePath.Trim('/');
        else if (u.Host is "youtube.com" or "www.youtube.com" or "m.youtube.com" or "music.youtube.com")
        {
            if (u.AbsolutePath == "/watch")
            {
                var ids = u.Query.TrimStart('?').Split('&').Where(p => p.Split('=')[0] == "v").ToList();
                if (ids.Count == 1) id = Uri.UnescapeDataString(ids[0][2..]);
            }
            else
            {
                var p = u.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
                if (p.Length == 2 && p[0] is "shorts" or "embed" or "live") id = p[1];
            }
        }
        return id != null && Regex.IsMatch(id, "^[A-Za-z0-9_-]{11}$") ? "https://www.youtube.com/watch?v=" + id : null;
    }

    static List<string> Common(string url, string tools) => new()
    {
        "--ignore-config", "--no-plugin-dirs", "--no-playlist", "--no-warnings", "--no-colors",
        "--socket-timeout", "20", "--retries", "2", "--no-check-formats",
        "--js-runtimes", "node:" + Path.Combine(tools, "node.exe"),
        "--ffmpeg-location", tools,
    };

    public static async Task<string> ProcessAsync(string exe, IEnumerable<string> args, CancellationToken ct, Action<string> line = null)
    {
        var psi = new ProcessStartInfo(exe) { UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var a in args) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi) ?? throw new IOException("Could not start the YouTube extractor.");
        using var cancel = ct.Register(() => { try { if (!p.HasExited) p.Kill(entireProcessTree: true); }
            catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { } });
        var output = new StringBuilder();
        var errors = new StringBuilder();
        async Task Read(StreamReader reader, StringBuilder buffer)
        {
            while (await reader.ReadLineAsync() is string s)
            {
                // Bound diagnostics, including long extraction JSON, without blocking pipe drainage.
                if (buffer.Length < 16 * 1024 * 1024) buffer.AppendLine(s);
                line?.Invoke(s);
            }
        }
        await Task.WhenAll(Read(p.StandardOutput, output), Read(p.StandardError, errors), p.WaitForExitAsync());
        ct.ThrowIfCancellationRequested(); // The child tree has exited before cleanup starts.
        if (p.ExitCode != 0) throw new MediaException(Error(errors.ToString()));
        return output.ToString();
    }

    public static string Error(string diagnostic)
    {
        var s = diagnostic.ToLowerInvariant();
        if (s.Contains("drm")) return "This video is DRM-protected and cannot be downloaded.";
        if (s.Contains("requested format") || s.Contains("format is not available")) return "The selected quality is no longer available. Click Download this video again to refresh formats.";
        if (s.Contains("private") || s.Contains("unavailable") || s.Contains("removed") || s.Contains("not available"))
            return "This video is unavailable, private, removed, or restricted in your region.";
        if (s.Contains("sign in") || s.Contains("login") || s.Contains("members") || s.Contains("age-restricted") || s.Contains("age restricted") || s.Contains("403") || s.Contains("bot"))
            return "YouTube requires access or verification for this video. Download Craft cannot bypass this restriction.";
        var last = diagnostic.Trim().Split('\n').LastOrDefault() ?? "";
        return "YouTube format lookup/download failed. " + (last.Length > 250 ? last[..250] : last);
    }

    public static (string Title, List<YoutubeChoice> Choices) Parse(JsonObject data, string url)
    {
        if ((string)data["id"] != new Uri(url).Query[3..] || (string)data["_type"] is "playlist" or "multi_video")
            throw new MediaException("YouTube returned a different video. Click the button again on the current video.");
        if ((bool?)data["is_live"] == true || (string)data["live_status"] == "is_upcoming")
            throw new MediaException("Live and upcoming YouTube videos are not supported.");
        bool Unprotected(JsonObject f) => f["has_drm"] == null ||
            (f["has_drm"] is JsonValue value && value.TryGetValue<bool>(out var drm) && !drm);
        var formats = (data["formats"] as JsonArray ?? new()).OfType<JsonObject>()
            .Where(f => Unprotected(f) && Regex.IsMatch((string)f["format_id"] ?? "", "^[A-Za-z0-9_-]+$")
                        && ((string)f["url"] ?? "").StartsWith("https://")).ToList();
        bool Audio(JsonObject f) => (string)f["acodec"] is string a && a != "none";
        bool Video(JsonObject f) => (string)f["vcodec"] is string v && v is not ("none" or "images") && (string)f["protocol"] != "mhtml";
        double Number(JsonObject f, string key) => double.TryParse(f[key]?.ToString(), NumberStyles.Float, CultureInfo.InvariantCulture, out var n) ? n : 0;
        var audio = formats.Where(f => Audio(f) && !Video(f)).OrderByDescending(f => Number(f, "abr")).FirstOrDefault();
        var choices = new List<YoutubeChoice>();
        foreach (var f in formats.Where(Video).OrderByDescending(f => Number(f, "height")).ThenByDescending(f => Number(f, "tbr"))
                     .GroupBy(f => Number(f, "height")).Select(g => g.First()))
        {
            if (!Audio(f) && audio == null) continue;
            choices.Add(new YoutubeChoice { Format = (string)f["format_id"] + (Audio(f) ? "" : "+" + (string)audio["format_id"]),
                Label = $"{Number(f, "height"):0}p video + audio (MKV)", Extension = "mkv" });
        }
        if (audio != null || formats.Any(Audio)) choices.Add(new YoutubeChoice { Format = (string)(audio ?? formats.First(Audio))["format_id"], Label = "MP3 audio", Extension = "mp3" });
        if (choices.Count == 0) throw new MediaException("No unprotected downloadable formats are available for this video.");
        return ((string)data["title"] ?? "YouTube video", choices);
    }

    public static async Task<(string Title, List<YoutubeChoice> Choices)> LookupAsync(string url, CancellationToken ct, Action<string> progress = null)
    {
        url = CleanUrl(url) ?? throw new MediaException("Open a supported YouTube video page first.");
        var tools = await YoutubeTools.EnsureAsync(ct, progress);
        progress?.Invoke("Checking available formats on YouTube…");
        var args = Common(url, tools);
        args.AddRange(new[] { "--dump-single-json", "--skip-download", "--", url });
        using var extraction = CancellationTokenSource.CreateLinkedTokenSource(ct);
        extraction.CancelAfter(TimeSpan.FromSeconds(90));
        string json;
        try { json = await ProcessAsync(Path.Combine(tools, "yt-dlp.exe"), args, extraction.Token); }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        { throw new MediaException("YouTube did not return formats within 90 seconds. Check your connection and try again."); }
        return Parse(JsonNode.Parse(json) as JsonObject ?? throw new MediaException("YouTube returned invalid format information."), url);
    }

    public static string TempDir(DownloadItem it) => Path.Combine(it.SaveDir, ".dcyoutube-" + it.Id);

    public static async Task RunAsync(DownloadItem it, Manager m)
    {
        var ct = it.Cts.Token;
        var temp = TempDir(it);
        try
        {
            var url = CleanUrl(it.Url) ?? throw new MediaException("Invalid YouTube video address.");
            if (it.Youtube == null || !Regex.IsMatch(it.Youtube.Format ?? "", "^[A-Za-z0-9_-]+(\\+[A-Za-z0-9_-]+)?$") || it.Youtube.Extension is not ("mp3" or "mkv"))
                throw new MediaException("Choose an available YouTube format again.");
            it.Error = "";
            var tools = await YoutubeTools.EnsureAsync(ct);
            Directory.CreateDirectory(temp);
            var args = Common(url, tools);
            args.AddRange(new[] { "--newline", "--no-simulate", "--no-overwrites", "-f", it.Youtube.Format,
                "-o", Path.Combine(temp, "media.%(ext)s"), "--print", "after_move:filepath", "--progress",
                "--progress-template", "download:DC:%(progress.downloaded_bytes)s:%(progress.total_bytes_estimate)s:%(progress._percent_str)s" });
            if (it.Youtube.Extension == "mp3") args.AddRange(new[] { "--extract-audio", "--audio-format", "mp3", "--audio-quality", "192K" });
            else args.AddRange(new[] { "--merge-output-format", "mkv", "--remux-video", "mkv" });
            args.AddRange(new[] { "--", url });
            it.Status = "Downloading";
            await ProcessAsync(Path.Combine(tools, "yt-dlp.exe"), args, ct, line =>
            {
                if (line.StartsWith("DC:"))
                {
                    var progress = line.Split(':');
                    if (progress.Length >= 4)
                    {
                        if (long.TryParse(progress[1], out var bytes)) Interlocked.Exchange(ref it.MediaBytes, bytes);
                        if (double.TryParse(progress[3].Trim().TrimEnd('%'), CultureInfo.InvariantCulture, out var percent))
                        { it.MediaTotal = 1000; it.MediaDone = (int)(percent * 10); }
                    }
                }
                if (line.StartsWith("[Merger]") || line.StartsWith("[ExtractAudio]") || line.StartsWith("[VideoRemuxer]")) it.Status = "Converting";
                if (line.StartsWith("[download]") && Regex.Match(line, @"(\d+(?:\.\d+)?)%").Groups[1] is var g && g.Success
                    && double.TryParse(g.Value, CultureInfo.InvariantCulture, out var pct))
                { it.MediaTotal = 1000; it.MediaDone = (int)(pct * 10); }
            });
            ct.ThrowIfCancellationRequested();
            var source = Path.Combine(temp, "media." + it.Youtube.Extension);
            if (!File.Exists(source) || new FileInfo(source).Length == 0) throw new MediaException("The extractor did not produce a complete media file.");
            lock (it.Lock)
            {
                ct.ThrowIfCancellationRequested();
                var final = Util.UniquePath(it.Path);
                File.Move(source, final); // Never overwrite a completed file.
                it.FileName = Path.GetFileName(final);
                it.Size = new FileInfo(final).Length;
                it.Status = "Complete";
                it.CompletedAt = Util.Now();
            }
            m.AfterDownload(it);
            it.Status = "Complete";
            m.Post("complete", it);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { it.Status = it.CancelRequested ? "Cancelled" : "Paused"; }
        catch (Exception e) { it.Status = "Error"; it.Error = e.Message; m.Post("error", it); }
        finally
        {
            try { if (Directory.Exists(temp)) Directory.Delete(temp, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            it.Speed = 0; it.Running = false; m.Finished(it);
        }
    }
}

/// <summary>Short-lived selections bind a queue request to one lookup and one canonical video.</summary>
public class YoutubeBridge
{
    class LookupProgress { public volatile string Message = "Finding available formats…"; }
    readonly Action<string, JsonObject> enqueue;
    readonly SemaphoreSlim slots = new(2);
    readonly ConcurrentDictionary<string, (DateTime Expires, string Url, string Title, List<YoutubeChoice> Choices)> found = new();
    readonly ConcurrentDictionary<string, (string Url, DateTime Expires, CancellationTokenSource Cts, Task<JsonObject> Task, LookupProgress Progress)> jobs = new();
    public YoutubeBridge(Action<string, JsonObject> enqueue) { this.enqueue = enqueue; }
    public void Stop() { foreach (var job in jobs.Values) job.Cts.Cancel(); }
    public async Task<JsonObject> RequestAsync(string path, JsonObject data)
    {
        try
        {
            var url = Youtube.CleanUrl((string)data?["url"]) ?? throw new MediaException("Open a supported YouTube video page first.");
            foreach (var x in found.Where(x => x.Value.Expires < DateTime.UtcNow)) found.TryRemove(x.Key, out _);
            foreach (var x in jobs.Where(x => x.Value.Expires < DateTime.UtcNow))
                if (jobs.TryRemove(x.Key, out var expired)) { expired.Cts.Cancel(); }
            if (path is "/youtube/result" or "/youtube/cancel")
            {
                var id = (string)data["job"] ?? "";
                if (!jobs.TryGetValue(id, out var job) || job.Url != url) throw new MediaException("Format lookup expired. Click the video button again.");
                if (path == "/youtube/cancel") { if (jobs.TryRemove(id, out _)) job.Cts.Cancel(); return new JsonObject { ["ok"] = true }; }
                if (!job.Task.IsCompleted) return new JsonObject { ["ok"] = true, ["pending"] = true, ["job"] = id, ["status"] = job.Progress.Message };
                jobs.TryRemove(id, out _);
                return await job.Task;
            }
            if (path == "/youtube/formats")
            {
                if (!await slots.WaitAsync(0)) throw new MediaException("Another format lookup is running. Please try again shortly.");
                var timeout = new CancellationTokenSource(TimeSpan.FromMinutes(8));
                var id = Guid.NewGuid().ToString("N");
                var progress = new LookupProgress();
                var task = Task.Run(async () =>
                {
                    try
                    {
                        var (title, choices) = await Youtube.LookupAsync(url, timeout.Token, message => progress.Message = message);
                        var token = Guid.NewGuid().ToString("N");
                        found[token] = (DateTime.UtcNow.AddMinutes(10), url, title, choices);
                        return new JsonObject { ["ok"] = true, ["url"] = url, ["token"] = token, ["title"] = title,
                            ["items"] = new JsonArray(choices.Select((c, i) => (JsonNode)new JsonObject { ["id"] = i, ["label"] = c.Label }).ToArray()) };
                    }
                    catch (Exception e) { return new JsonObject { ["ok"] = false, ["error"] = e is OperationCanceledException ? "YouTube format lookup stopped or timed out. Please try again." : e.Message }; }
                    finally { slots.Release(); }
                });
                jobs[id] = (url, DateTime.UtcNow.AddMinutes(9), timeout, task, progress);
                return new JsonObject { ["ok"] = true, ["pending"] = true, ["job"] = id, ["status"] = progress.Message };
            }
            var key = (string)data["token"] ?? "";
            if (!int.TryParse(data["choice"]?.ToString(), out var choice) || !found.TryGetValue(key, out var entry)
                || entry.Url != url || entry.Expires < DateTime.UtcNow || choice < 0 || choice >= entry.Choices.Count)
                throw new MediaException("This format selection expired. Click Download this video again.");
            if (!found.TryRemove(key, out _)) throw new MediaException("This selection was already sent to the queue.");
            var selected = entry.Choices[choice];
            enqueue("youtube", new JsonObject { ["url"] = url, ["pageTitle"] = entry.Title,
                ["format"] = selected.Format, ["extension"] = selected.Extension, ["label"] = selected.Label });
            return new JsonObject { ["ok"] = true };
        }
        catch (Exception e) { return new JsonObject { ["ok"] = false, ["error"] = e is OperationCanceledException ? "YouTube format lookup timed out. Please try again." : e.Message }; }
    }
}
