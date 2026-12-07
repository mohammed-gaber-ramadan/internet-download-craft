using System.Text.Json.Serialization;

namespace DownloadCraft.Core;

/// <summary>One byte range of a file, fetched over its own connection.</summary>
public class Segment
{
    public long Start { get; set; }
    public long End { get; set; } = -1;          // exclusive; -1 when the size is unknown
    public long Pos { get; set; }

    [JsonIgnore] public bool Active;
    [JsonIgnore] public string Info = "";
    [JsonIgnore] public int Retries;

    public Segment() { }
    public Segment(long start, long end) { Start = start; End = end; Pos = start; }

    [JsonIgnore] public long Remaining => End < 0 ? long.MaxValue : Math.Max(0, End - Pos);
}

public class DownloadItem
{
    public string Id { get; set; } = Guid.NewGuid().ToString("N")[..12];
    public string Url { get; set; } = "";
    public string SaveDir { get; set; } = "";
    public string FileName { get; set; } = "";
    public string Category { get; set; } = "General";
    public string Description { get; set; } = "";
    public string Referer { get; set; } = "";
    public Dictionary<string, string> Headers { get; set; } = new();
    public long Size { get; set; } = -1;
    public bool? Resumable { get; set; }
    public string Status { get; set; } = "Stopped";   // Stopped, Queued, Connecting, Downloading, Complete, Error, Paused
    public string Error { get; set; } = "";
    public bool MegaQuotaLimited { get; set; }
    public double Added { get; set; } = Util.Now();
    public double LastTry { get; set; }
    public double CompletedAt { get; set; }
    public string Queue { get; set; }
    public List<Segment> Segments { get; set; } = new();
    public long SpeedLimit { get; set; }
    public double ActiveSeconds { get; set; }
    public bool OpenWhenDone { get; set; }
    public bool ShowComplete { get; set; } = true;
    public string Kind { get; set; } = "file";        // "file" or "media" (a streaming video)
    public MediaChoice Media { get; set; }
    public YoutubeChoice Youtube { get; set; }
    public string SubtitlePath { get; set; } = "";
    public string ChecksumExpected { get; set; } = "";
    public string ChecksumResult { get; set; } = "";  // "", OK, Mismatch
    public string ScanResult { get; set; } = "";      // "", clean, threat, failed, none
    public string ScanText { get; set; } = "";
    public Dictionary<string, string> Remote { get; set; } = new();   // size / last_modified / etag from the server
    public string SyncStatus { get; set; } = "";
    public bool ReplaceExisting { get; set; }

    // media downloads (while running)
    [JsonIgnore] public int MediaTotal, MediaDone;
    [JsonIgnore] public long MediaBytes;
    [JsonIgnore] public byte[] MediaState = Array.Empty<byte>();
    [JsonIgnore] public string[] MediaWorkers = Array.Empty<string>();

    // ---- while running (not saved)
    [JsonIgnore] public readonly object Lock = new();
    [JsonIgnore] public volatile bool Running;
    [JsonIgnore] public CancellationTokenSource Cts;
    [JsonIgnore] public bool CancelRequested;
    [JsonIgnore] public double Speed;
    [JsonIgnore] public int ConnTarget = 8;
    [JsonIgnore] public string ConnNote = "";
    [JsonIgnore] public volatile bool ServerBusy;
    [JsonIgnore] public RateLimiter Limiter = new();
    [JsonIgnore] public MegaFile Mega;
    [JsonIgnore] public long MaxConns = 8;
    [JsonIgnore] internal double LastSampleT;
    [JsonIgnore] internal long LastSampleBytes;
    [JsonIgnore] internal double SessionStart;

    [JsonIgnore] public string Path => System.IO.Path.Combine(SaveDir, FileName);
    [JsonIgnore] public string PartPath => Path + ".dcpart";

    [JsonIgnore]
    public long Downloaded
    {
        get
        {
            if (Status == "Complete") return Math.Max(Size, 0);
            if (Kind is "media" or "youtube") return Interlocked.Read(ref MediaBytes);
            lock (Lock) return Segments.Sum(s => s.Pos - s.Start);
        }
    }

    [JsonIgnore]
    public double Progress => Status == "Complete" ? 1.0 :
        Kind is "media" or "youtube" ? (MediaTotal > 0 ? MediaDone / (double)MediaTotal : 0.0) :
        (Size > 0 ? Math.Min(1.0, Downloaded / (double)Size) : 0.0);

    public double? Eta()
    {
        if (Speed <= 1) return null;
        if (Kind == "media")
        {
            var p = Progress;
            return p <= 0.005 ? null : Downloaded * (1 - p) / p / Speed;
        }
        return Size <= 0 ? null : (Size - Downloaded) / Speed;
    }

    public int ActiveConnections() { lock (Lock) return Segments.Count(s => s.Active); }
}

public class DownloadQueue
{
    public string Name { get; set; } = "Main download queue";
    public int MaxParallel { get; set; } = 2;
    public bool ScheduleStart { get; set; }
    public string StartTime { get; set; } = "23:00";
    public bool Daily { get; set; }
    public bool[] Days { get; set; } = { true, true, true, true, true, true, true };   // Monday..Sunday
    public bool ScheduleStop { get; set; }
    public string StopTime { get; set; } = "07:30";
    public string WhenDone { get; set; } = "nothing";   // nothing, exit, shutdown
    public bool Sync { get; set; }
    public int SyncEveryHours { get; set; }
    public double LastSync { get; set; }
    [JsonIgnore] public bool Running, Checking;
    [JsonIgnore] public string LastStartedDay, LastStoppedDay;
}

/// <summary>What to download for a streaming video: its tracks and the chosen quality.</summary>
public class MediaChoice
{
    public MediaTrack Video { get; set; }
    public MediaTrack Audio { get; set; }
    public MediaTrack Subtitle { get; set; }
    public string Quality { get; set; } = "";
    public int LimitPieces { get; set; }        // tests only
}

public class MediaPiece
{
    public string Url { get; set; }
    public long[] Range { get; set; }           // [length, offset] or null
    public string KeyUri { get; set; }
    public string KeyIv { get; set; }
}

public class MediaTrack
{
    public string Type { get; set; }            // hls, dash, single
    public string Url { get; set; }
    public MediaPiece Init { get; set; }
    public List<MediaPiece> Segments { get; set; }
}

public class Settings
{
    public int MaxConns { get; set; } = 8;
    public bool AutoConns { get; set; } = true;
    public string SaveRoot { get; set; } = Util.DefaultDownloadRoot();
    public bool CategoryFolders { get; set; } = true;
    public Dictionary<string, string> CategoryPaths { get; set; } = new();
    public bool GlobalLimitOn { get; set; }
    public int GlobalLimitKb { get; set; } = 500;
    public bool MonitorClipboard { get; set; } = true;
    public bool ShowProgressDialog { get; set; } = true;
    public bool ShowCompleteDialog { get; set; } = true;
    public bool MinimizeToTray { get; set; } = true;
    public bool NotifyOnComplete { get; set; } = true;
    public bool SoundOnComplete { get; set; } = true;
    public bool ShowCategories { get; set; } = true;
    public bool ShowToolbar { get; set; } = true;
    public bool VideoButton { get; set; } = true;
    public string ProxyMode { get; set; } = "system";   // system, none, http, socks5
    public string ProxyHost { get; set; } = "";
    public int ProxyPort { get; set; } = 8080;
    public bool ImportedClassic { get; set; }
    public bool TrayHintShown { get; set; }
    // video
    public bool VideoToMp4 { get; set; } = true;
    public bool UseFfmpeg { get; set; } = true;
    public string FfmpegPath { get; set; } = "";
    // safety
    public bool AvEnabled { get; set; } = true;
    public string AvProgram { get; set; } = "";
    public string AvArgs { get; set; } = "";
    public string AvTypes { get; set; } = "";
    public bool VerifyChecksums { get; set; } = true;
    // look and the rest
    public bool KeepHistory { get; set; } = true;
    public string Theme { get; set; } = "light";        // light, dark, system
    public string Language { get; set; } = "en";        // en, ar
    public bool ShowFloating { get; set; }
    public bool GuideShown { get; set; }
    public string GrabberTypes { get; set; } = "zip rar 7z exe msi pdf mp3 mp4 mkv avi iso jpg png gif";
    public List<DownloadQueue> Queues { get; set; }
}

/// <summary>Token bucket shared by the connections it is given; rate in bytes/s (0 = unlimited).</summary>
public class RateLimiter
{
    long rate;
    double tokens, last = Environment.TickCount64 / 1000.0;
    readonly object l = new();

    public long Rate { get => rate; set { lock (l) { rate = Math.Max(0, value); tokens = 0; last = Environment.TickCount64 / 1000.0; } } }

    public async Task ConsumeAsync(int n, CancellationToken ct)
    {
        double wait;
        lock (l)
        {
            if (rate <= 0) return;
            double now = Environment.TickCount64 / 1000.0;
            tokens = Math.Min(rate * 0.5, tokens + (now - last) * rate);
            last = now;
            tokens -= n;
            wait = tokens < 0 ? -tokens / rate : 0;
        }
        if (wait > 0) await Task.Delay(TimeSpan.FromSeconds(Math.Min(wait, 5)), ct);
    }
}
