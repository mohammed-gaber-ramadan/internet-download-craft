using System.Text.Json;
using DownloadCraft.Core;

public static class SubtitleTests
{
    static void Check(string name, bool ok)
    {
        if (!ok) throw new Exception(name);
        Console.WriteLine("PASS subtitles: " + name);
    }
    static async Task Wait(DownloadItem item)
    {
        var end = DateTime.UtcNow.AddSeconds(60);
        while (item.Running && DateTime.UtcNow < end) await Task.Delay(20);
        Check("download finishes in time", !item.Running);
    }
    public static async Task Run(string url, string output, Manager manager)
    {
        var info = await Media.DescribeAsync(url + "/hls/master.m3u8", null, "");
        Check("languages and variant group discovered", info.Subtitles.Count == 2 &&
            info.Subtitles[1].Label == "Arabic (ar)" && info.Qualities[0].SubtitleGroup == "subs");
        var choice = new MediaChoice { Video = info.Qualities[0].Video, Subtitle = info.Subtitles[0].Track };
        var restored = JsonSerializer.Deserialize<MediaChoice>(JsonSerializer.Serialize(choice));
        Check("selection survives saved-job JSON", restored.Subtitle.Url == choice.Subtitle.Url);
        var headers = new Dictionary<string, string> { ["Cookie"] = "subtitle_test=allowed" };
        var item = manager.AddMedia(url + "/hls/master.m3u8", "subtitled.ts", output, restored, headers: headers, start: false);
        // A pre-existing caption file must never be overwritten.
        File.WriteAllText(Path.ChangeExtension(item.Path, ".vtt"), "existing captions");
        manager.Start(item);
        await Wait(item);
        Check("video and authenticated subtitle pieces complete", item.Status == "Complete" && File.Exists(item.SubtitlePath));
        string text = File.ReadAllText(item.SubtitlePath);
        Check("one header, mapped timing, cue settings", text.StartsWith("WEBVTT\n\n") &&
            text.Contains("00:00:05.000 --> 00:00:07.000\nSecond piece") &&
            text.Contains("00:00:00.000 --> 00:00:03.000 align:start\nHello") &&
            !text.Contains("X-TIMESTAMP-MAP") && text.Split("WEBVTT").Length == 2);
        Check("existing sidecar preserved", File.ReadAllText(Path.ChangeExtension(item.Path, ".vtt")) == "existing captions" &&
            item.SubtitlePath != Path.ChangeExtension(item.Path, ".vtt"));
        var saved = JsonSerializer.Deserialize<DownloadItem>(JsonSerializer.Serialize(item));
        Check("completed caption location survives saved-job JSON", saved.SubtitlePath == item.SubtitlePath);

        var arabic = manager.AddMedia(url + "/hls/master.m3u8", "arabic-captions.ts", output,
            new MediaChoice { Video = info.Qualities[0].Video, Subtitle = info.Subtitles[1].Track }, headers: headers);
        await Wait(arabic);
        Check("selected Arabic text preserved in UTF-8 sidecar", arabic.Status == "Complete" &&
            File.ReadAllText(arabic.SubtitlePath).Contains("مرحبا بالعالم"));

        var fmp4Info = await Media.DescribeAsync(url + "/hls/fmp4.m3u8", null, "");
        var fmp4 = manager.AddMedia(url + "/hls/fmp4.m3u8", "mp4-captions.mp4", output,
            new MediaChoice { Video = fmp4Info.Qualities[0].Video, Subtitle = fmp4Info.Subtitles[0].Track }, headers: headers);
        await Wait(fmp4);
        Check("fragmented MP4 captions align with its nonzero clock", fmp4.Status == "Complete" &&
            File.ReadAllText(fmp4.SubtitlePath).Contains("00:00:00.000 --> 00:00:03.000"));
        try {
            await Media.ResolveAsync(new MediaTrack { Type = "hls-vtt", Url = url + "/hls/subs/discontinuous.m3u8" }, item, default);
            Check("discontinuities rejected", false);
        } catch (MediaException e) { Check("unsupported discontinuity explained", e.Message.Contains("continuous")); }
        Check("nonzero LOCAL mapping aligns with presentation clock", WebVtt.Merge(new[] {
            "WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:10.000,MPEGTS:900000\n\n00:11.000 --> 00:12.000\nMapped\n\n" }, videoStart: 10)
            .Contains("00:00:01.000 --> 00:00:02.000"));
        const string cue = "00:04.000 --> 00:06.000\nAcross boundary\n\n";
        string merged = WebVtt.Merge(new[] { "WEBVTT\n\n" + cue, "WEBVTT\n\n" + cue });
        Check("boundary duplicate removed", merged.Split("Across boundary").Length == 2);
        Check("initialization header supported", WebVtt.Merge(new[] { cue }, "WEBVTT\n").Contains("Across boundary"));
        Check("empty valid segment supported", WebVtt.Merge(new[] { "WEBVTT\n\n" }) == "WEBVTT\n\n");
        string wrapped = WebVtt.Merge(new[] {
            "WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:8589484592\n\n00:00.000 --> 00:01.000\nBefore\n\n",
            "WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:0,LOCAL:00:00:00.000\n\n00:00.000 --> 00:01.000\nAfter\n\n" }, videoStart: 8589484592 / 90000.0);
        Check("33-bit clock wrap handled", wrapped.Contains("00:00:05.000 --> 00:00:06.000\nAfter"));

        var bad = manager.AddMedia(url + "/hls/master.m3u8", "invalid-captions.ts", output,
            new MediaChoice { Video = info.Qualities[0].Video, Subtitle = new MediaTrack { Type = "hls-vtt", Url = url + "/hls/subs/bad.m3u8" } }, headers: headers);
        await Wait(bad);
        Check("invalid captions report error without publishing a video or sidecar",
            bad.Status == "Error" && bad.Error.Contains("WebVTT") && !File.Exists(bad.Path) && bad.SubtitlePath == "");
        using var cancel = new CancellationTokenSource();
        cancel.Cancel();
        try { await Media.ResolveAsync(choice.Subtitle, item, cancel.Token); Check("cancel respected", false); }
        catch (OperationCanceledException) { Check("cancel respected", true); }
    }
}
