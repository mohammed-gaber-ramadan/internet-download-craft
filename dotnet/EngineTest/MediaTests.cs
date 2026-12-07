using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using DownloadCraft.Core;

// Second set of .NET tests: streaming video, FTP, safety checks, synchronization.
//   EngineTest media <base> <ftpUrl> <expected-json> <outDir> [--net]
public static class MediaTests
{
    static int fails;
    static void Check(string name, bool ok, string extra = "")
    {
        Console.WriteLine((ok ? "PASS " : "FAIL ") + name + (!ok && extra.Length > 0 ? $"  [{extra}]" : ""));
        if (!ok) fails++;
    }

    static string Hash(string p) => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(p))).ToLowerInvariant();

    static async Task Wait(DownloadItem t, int secs = 300)
    {
        var end = DateTime.Now.AddSeconds(secs);
        while (DateTime.Now < end && (t.Running || t.Status == "Connecting")) await Task.Delay(100);
    }

    public static async Task<int> Run(string[] args)
    {
        string baseUrl = args[1], ftpUrl = args[2], outDir = args[4];
        var exp = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(args[3]));
        Directory.CreateDirectory(outDir);
        var m = new Manager(null, persist: false);
        m.Settings.UseFfmpeg = false;
        m.Settings.AvEnabled = false;

        // ---- HLS: master, encrypted variant, byte-range variant, pause/resume, DRM, live
        var info = await Media.DescribeAsync(baseUrl + "/hls/master.m3u8", null, "");
        Check("HLS: two qualities listed, best first", info.Qualities.Select(q => q.Height).SequenceEqual(new[] { 1080, 360 }));
        Check("HLS: length 100 s, size estimated", Math.Abs(info.Duration - 100) < 0.1 && info.Qualities[0].EstSize > 0);
        for (int qi = 0; qi < 2; qi++)
        {
            var t = m.AddMedia(baseUrl + "/hls/master.m3u8", $"clip-{qi}.ts", outDir, new MediaChoice { Video = info.Qualities[qi].Video });
            await Wait(t);
            Check($"HLS {(qi == 0 ? "encrypted 1080p" : "byte-range 360p")}: pieces decrypted and joined byte-exact",
                  t.Status == "Complete" && Hash(t.Path) == exp["hls"], $"{t.Status} {t.Error}");
        }
        m.Settings.MaxConns = 2;
        var r = m.AddMedia(baseUrl + "/hls/master.m3u8", "clip-resume.ts", outDir, new MediaChoice { Video = info.Qualities[0].Video, Subtitle = info.Subtitles[0].Track },
            headers: new() { ["Cookie"] = "subtitle_test=allowed" }, start: false);
        r.SpeedLimit = 512 * 1024;
        m.Start(r);
        while (r.MediaDone < 5 && r.Running) await Task.Delay(10);
        m.Stop(r);
        while (r.Running) await Task.Delay(20);
        int at = r.MediaDone;
        Check("HLS subtitles pause leaves real unfinished cached pieces", at > 0 && at < r.MediaTotal && r.Status == "Paused");
        r.SpeedLimit = 0;
        m.Settings.MaxConns = 8;
        m.Start(r);
        await Wait(r);
        Check($"HLS pause at piece {at} and resume", r.Status == "Complete" && Hash(r.Path) == exp["hls"] && File.Exists(r.SubtitlePath) &&
              File.ReadAllText(r.SubtitlePath).Contains("Second piece"), r.Error);
        try { await Media.DescribeAsync(baseUrl + "/hls/drm.m3u8", null, ""); Check("DRM refused", false); }
        catch (MediaException e) { Check("DRM-protected stream refused", e.Message.Contains("protected")); }
        try { await Media.DescribeAsync(baseUrl + "/hls/live.m3u8", null, ""); Check("live refused", false); }
        catch (MediaException e) { Check("live stream explained", e.Message.Contains("live")); }

        await SubtitleTests.Run(baseUrl, outDir, m);

        // ---- DASH with separate audio, built-in joiner
        var dash = await Media.DescribeAsync(baseUrl + "/dash/manifest.mpd", null, "");
        Check("DASH: 720p + English audio, 10 pieces each", dash.Qualities[0].Height == 720 && dash.Audios.Count == 1 &&
              dash.Audios[0].Label.StartsWith("en") && dash.Qualities[0].Video.Segments.Count == 10 && dash.Audios[0].Track.Segments.Count == 10);
        var d = m.AddMedia(baseUrl + "/dash/manifest.mpd", "dash-clip.mp4", outDir,
                           new MediaChoice { Video = dash.Qualities[0].Video, Audio = dash.Audios[0].Track });
        await Wait(d);
        bool okD = d.Status == "Complete";
        if (okD)
        {
            var bytes = File.ReadAllBytes(d.Path);
            int traks = CountAll(bytes, "trak"u8), tfhd = CountAll(bytes, "tfhd"u8);
            okD = traks == 2 && tfhd == 20;
        }
        Check("DASH: video and audio joined into one MP4 without ffmpeg (2 tracks, 20 fragments)", okD, $"{d.Status} {d.Error}");

        // ---- FTP
        var fi = await Engine.ProbeAsync(new DownloadItem { Url = ftpUrl });
        Check("FTP: size, resume support and date read", fi.Size == 5 * 1024 * 1024 && fi.Resumable && fi.LastModified.Length > 0, $"{fi.Size} {fi.Resumable}");
        m.Settings.AutoConns = false;
        var f = m.Add(ftpUrl, "archive.zip", outDir);
        await Wait(f);
        Check("FTP: downloaded over several connections, byte-exact", f.Status == "Complete" && Hash(f.Path) == exp["ftp"], f.Error);
        var miss = m.Add(ftpUrl.Replace("archive.zip", "missing.zip"), "missing.zip", outDir);
        await Wait(miss);
        Check("FTP: missing file reported", miss.Status == "Error", miss.Status);
        m.Settings.AutoConns = true;

        // ---- checksums and virus scan
        var c1 = m.Add(baseUrl + "/files/big.zip", "checked.zip", outDir, start: false);
        c1.ChecksumExpected = exp["big"];
        m.Start(c1);
        await Wait(c1);
        Check("correct SHA-256 confirmed", c1.ChecksumResult == "OK", c1.ChecksumResult);
        var c2 = m.Add(baseUrl + "/files/big.zip", "checked-bad.zip", outDir, start: false);
        c2.ChecksumExpected = "0123456789abcdef0123456789abcdef";
        m.Start(c2);
        await Wait(c2);
        Check("wrong MD5 flagged as a mismatch", c2.ChecksumResult == "Mismatch" && m.Events.Any(e => e.Kind == "checksum_bad"));
        Check("checksum text understood", Safety.CleanChecksum($"SHA256: {exp["big"].ToUpperInvariant()}  big.zip") == ("sha256", exp["big"]));
        if (Safety.Scanner(m.Settings) is var sc && sc != null)
        {
            m.Settings.AvEnabled = true;
            var s = m.Add(baseUrl + "/files/big.zip", "scanned.zip", outDir);
            await Wait(s, 400);
            Check($"scanned with {sc.Value.Name}: {s.ScanText}", s.ScanResult == "clean", s.ScanResult);
            m.Settings.AvEnabled = false;
        }

        // ---- synchronization queue
        var q = m.Queues.First(x => x.Name == "Synchronization queue");
        var y = m.Add(baseUrl + "/files/sync.zip", "synced.zip", outDir, queue: q.Name, start: false);
        m.StartQueue(q.Name);
        await Task.Delay(300);
        await Wait(y);
        Check("downloaded through the synchronization queue", y.Status == "Complete", y.Status);
        m.CheckForUpdates(q.Name);
        while (q.Checking) await Task.Delay(50);
        Check("unchanged file found up to date", y.SyncStatus.StartsWith("Up to date"), y.SyncStatus);
        using (var http = new HttpClient()) await http.GetAsync(baseUrl + "/change-sync");
        m.CheckForUpdates(q.Name);
        while (q.Checking) await Task.Delay(50);
        await Task.Delay(500);
        await Wait(y);
        var end = DateTime.Now.AddSeconds(30);
        while (y.Status != "Complete" && DateTime.Now < end) await Task.Delay(100);
        Check("new version found and downloaded over the old file",
              y.SyncStatus.StartsWith("New version") && y.Status == "Complete" && y.FileName == "synced.zip" && new FileInfo(y.Path).Length == 7 * 1024 * 1024,
              $"{y.SyncStatus} {y.Status} {y.FileName}");
        Check($"history recorded the finished downloads ({m.History.Items.Count})",
              m.History.Items.Count >= 6 && m.History.Items.Any(h => h.Name == "synced.zip" && h.Size == 7 * 1024 * 1024)
              && m.History.GetStats().All.Item1 == m.History.Items.Count);

        // ---- real public test streams (checked with ffprobe)
        if (args.Contains("--net"))
        {
            foreach (var (name, url, ff) in new[]
            {
                ("HLS transport stream (Mux)", "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8", true),
                ("HLS fMP4 + separate audio (Apple)", "https://devstreaming-cdn.apple.com/videos/streaming/examples/img_bipbop_adv_example_fmp4/master.m3u8", true),
                ("DASH video + audio (Akamai), built-in joiner", "https://dash.akamaized.net/akamai/bbb_30fps/bbb_30fps.mpd", false),
            })
            {
                m.Settings.UseFfmpeg = ff;
                try
                {
                    var mi = await Media.DescribeAsync(url, null, "");
                    var qq = mi.Qualities.OrderBy(x => x.Bandwidth == 0 ? long.MaxValue : x.Bandwidth).First();
                    var aud = qq.AudioGroup == null ? null : (mi.Audios.FirstOrDefault(a => a.Group == qq.AudioGroup && a.Default) ?? mi.Audios.FirstOrDefault(a => a.Group == qq.AudioGroup));
                    var t = m.AddMedia(url, $"net-{Math.Abs(name.GetHashCode()) % 1000}.mp4", outDir,
                                       new MediaChoice { Video = qq.Video, Audio = aud?.Track, LimitPieces = 6 });
                    await Wait(t, 300);
                    var streams = t.Status == "Complete" ? Probe(t.Path) : "";
                    bool want = streams.Contains("video") && (aud == null && !url.Contains("x36") || streams.Contains("audio"));
                    Check($"{name}: {mi.Qualities.Count} qualities, {t.FileName}, {t.Size / 1024} KB, streams={streams}", want, t.Error);
                }
                catch (Exception e) { Check(name, false, e.Message); }
            }
        }
        Console.WriteLine(fails == 0 ? "ALL OK" : $"{fails} FAILED");
        return fails == 0 ? 0 : 1;
    }

    static int CountAll(byte[] data, ReadOnlySpan<byte> pat)
    {
        int n = 0;
        for (int i = 0; i + pat.Length <= data.Length; i++) if (data.AsSpan(i, pat.Length).SequenceEqual(pat)) n++;
        return n;
    }

    static string Probe(string path)
    {
        var ff = Media.FindFfmpeg(new Settings(), true);
        if (ff == null) return "";
        var probe = Path.Combine(Path.GetDirectoryName(ff), "ffprobe.exe");
        var psi = new ProcessStartInfo(probe, $"-v error -show_entries stream=codec_type -of csv=p=0 \"{path}\"")
        { RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true };
        using var p = Process.Start(psi);
        var o = p.StandardOutput.ReadToEnd();
        p.WaitForExit();
        return string.Join(",", o.Split('\n', StringSplitOptions.RemoveEmptyEntries).Select(s => s.Trim()).OrderBy(s => s));
    }
}
