using System.Text.Json;
using System.Text.Json.Serialization;

namespace DownloadCraft.Core;

/// <summary>One finished download (same file format as the classic version's history.json).</summary>
public class HistoryItem
{
    [JsonPropertyName("id")] public string Id { get; set; }
    [JsonPropertyName("name")] public string Name { get; set; }
    [JsonPropertyName("url")] public string Url { get; set; }
    [JsonPropertyName("path")] public string Path { get; set; }
    [JsonPropertyName("size")] public long Size { get; set; }
    [JsonPropertyName("category")] public string Category { get; set; }
    [JsonPropertyName("kind")] public string Kind { get; set; } = "file";
    [JsonPropertyName("finished")] public double Finished { get; set; }
    [JsonPropertyName("seconds")] public double Seconds { get; set; }
    [JsonPropertyName("speed")] public long Speed { get; set; }
    [JsonPropertyName("description")] public string Description { get; set; } = "";
    [JsonPropertyName("scan")] public string Scan { get; set; } = "";
    [JsonPropertyName("checksum")] public string Checksum { get; set; } = "";
    [JsonPropertyName("host")] public string Host { get; set; } = "";
}

public class History
{
    const int Max = 20000;
    readonly string path;
    public List<HistoryItem> Items { get; private set; } = new();

    class Doc { [JsonPropertyName("items")] public List<HistoryItem> Items { get; set; } }

    public History(string dataDir)
    {
        path = dataDir == null ? null : System.IO.Path.Combine(dataDir, "history.json");
        try
        {
            if (path != null && File.Exists(path))
                Items = JsonSerializer.Deserialize<Doc>(File.ReadAllText(path))?.Items ?? new();
        }
        catch (Exception) { Items = new(); }
    }

    public void Save()
    {
        if (path == null) return;
        try
        {
            string json;
            lock (Items) json = JsonSerializer.Serialize(new Doc { Items = Items.TakeLast(Max).ToList() });
            File.WriteAllText(path + ".tmp", json);
            File.Move(path + ".tmp", path, true);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    public void Record(DownloadItem t)
    {
        double end = t.CompletedAt > 0 ? t.CompletedAt : Util.Now();
        double secs = Math.Max(0.001, t.ActiveSeconds > 0 ? t.ActiveSeconds : end - (t.LastTry > 0 ? t.LastTry : end));
        long size = Math.Max(0, t.Size);
        var item = new HistoryItem
        {
            Id = $"{t.Id}-{(long)end}", Name = t.FileName, Url = t.Url, Path = t.Path, Size = size, Category = t.Category,
            Kind = t.Kind, Finished = end, Seconds = Math.Round(secs, 2), Speed = size > 0 ? (long)(size / secs) : 0,
            Description = t.Description, Scan = t.ScanResult, Checksum = t.ChecksumResult, Host = Util.HostOf(t.Url),
        };
        lock (Items) Items.Add(item);
        Save();
    }

    public void Remove(IEnumerable<string> ids)
    {
        var set = ids.ToHashSet();
        lock (Items) Items.RemoveAll(i => set.Contains(i.Id));
        Save();
    }

    public void Clear() { lock (Items) Items.Clear(); Save(); }

    public List<HistoryItem> Search(string text = "", int? days = null, string category = null)
    {
        var q = (text ?? "").Trim().ToLowerInvariant();
        double since = days.HasValue ? Util.Now() - days.Value * 86400 : 0;
        List<HistoryItem> all;
        lock (Items) all = Items.ToList();
        all.Reverse();
        return all.Where(i => i.Finished >= since && (category == null || i.Category == category) &&
                              (q.Length == 0 || $"{i.Name} {i.Url} {i.Description}".ToLowerInvariant().Contains(q))).ToList();
    }

    public class Stats
    {
        public (int, long) Today, Week, Month, All;
        public double AvgSpeed;
        public HistoryItem Fastest, Largest;
        public List<(string Label, long Size, int Count)> PerDay = new();
        public List<(string Name, long Size)> Categories = new(), Hosts = new();
    }

    public Stats GetStats()
    {
        var items = Search();
        var st = new Stats();
        var today = DateTime.Today;
        double Unix(DateTime d) => new DateTimeOffset(d).ToUnixTimeSeconds();
        (int, long) Total(double since) { var s = items.Where(i => i.Finished >= since).ToList(); return (s.Count, s.Sum(i => i.Size)); }
        st.Today = Total(Unix(today));
        st.Week = Total(Unix(today.AddDays(-6)));
        st.Month = Total(Unix(today.AddDays(-29)));
        st.All = (items.Count, items.Sum(i => i.Size));
        for (int d = 13; d >= 0; d--)
        {
            double a = Unix(today.AddDays(-d)), b = a + 86400;
            var sel = items.Where(i => i.Finished >= a && i.Finished < b).ToList();
            st.PerDay.Add((today.AddDays(-d).ToString("ddd dd"), sel.Sum(i => i.Size), sel.Count));
        }
        st.Categories = items.GroupBy(i => i.Category).Select(g => (g.Key, g.Sum(i => i.Size))).OrderByDescending(x => x.Item2).ToList();
        st.Hosts = items.Where(i => i.Host.Length > 0).GroupBy(i => i.Host).Select(g => (g.Key, g.Sum(i => i.Size)))
                        .OrderByDescending(x => x.Item2).Take(5).ToList();
        var timed = items.Where(i => i.Size > 1 << 20 && i.Seconds > 0.5).ToList();
        st.AvgSpeed = timed.Count > 0 ? timed.Sum(i => i.Size) / timed.Sum(i => i.Seconds) : 0;
        st.Fastest = timed.OrderByDescending(i => i.Speed).FirstOrDefault();
        st.Largest = items.OrderByDescending(i => i.Size).FirstOrDefault();
        return st;
    }
}
