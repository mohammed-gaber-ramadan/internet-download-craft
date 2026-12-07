using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using DownloadCraft.Core;

public static class YoutubeTests
{
    static async Task ToolSetup(string dir, Action<string, bool> check)
    {
        // Exercise real HTTP body reads, integrity verification and cleanup on loopback.
        // Nothing downloaded here is executable or placed in the real tool cache.
        var bytes = Encoding.UTF8.GetBytes("controlled YouTube setup payload");
        var hash = Convert.ToHexString(SHA256.HashData(bytes));
        var method = typeof(YoutubeTools).GetMethod("VerifiedAsync", BindingFlags.Static | BindingFlags.NonPublic);
        foreach (var mode in new[] { "success", "checksum", "stall" })
        {
            using var listener = new TcpListener(IPAddress.Loopback, 0); listener.Start();
            var root = $"http://127.0.0.1:{((IPEndPoint)listener.LocalEndpoint).Port}/";
            using var serverStop = new CancellationTokenSource(TimeSpan.FromSeconds(40));
            var serving = Task.Run(async () =>
            {
                for (var n = 0; n < 2; n++)
                {
                    using var connection = await listener.AcceptTcpClientAsync(serverStop.Token);
                    using var stream = connection.GetStream();
                    using var reader = new StreamReader(stream, Encoding.ASCII, leaveOpen:true);
                    var request = await reader.ReadLineAsync();
                    while (await reader.ReadLineAsync() is string header && header.Length > 0) { }
                    var manifest = request.Contains("/checksums");
                    var body = manifest ? Encoding.UTF8.GetBytes(hash + "  tool.bin\n")
                        : mode == "checksum" ? Encoding.UTF8.GetBytes("tampered payload") : bytes;
                    await stream.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 200 OK\r\nContent-Length: {body.Length}\r\nConnection: close\r\n\r\n"));
                    try
                    {
                        if (!manifest && mode == "stall")
                        {
                            await stream.WriteAsync(body.AsMemory(0, 1));
                            await stream.FlushAsync();
                            await Task.Delay(Timeout.Infinite, serverStop.Token);
                        }
                        else await stream.WriteAsync(body);
                    }
                    catch (OperationCanceledException) when (serverStop.IsCancellationRequested) { }
                }
            });
            var target = Path.Combine(dir, mode + ".bin"); var messages = new List<string>();
            Exception failure = null; var watch = Stopwatch.StartNew();
            try
            {
                await (Task)method.Invoke(null, new object[] { root + "tool.bin", root + "checksums", "tool.bin", target,
                    CancellationToken.None, (Action<string>)(s => messages.Add(s)), "video tools" });
            }
            catch (Exception e) { failure = e; }
            finally { serverStop.Cancel(); listener.Stop(); await serving; }
            if (mode == "success")
                check("setup reports download and verification progress and publishes verified bytes", failure == null
                    && File.ReadAllBytes(target).SequenceEqual(bytes) && messages.Any(s => s.Contains("downloading")) && messages.Any(s => s.Contains("verifying")));
            else
                check("setup " + mode + " fails without publishing or retaining partial files", failure != null && !File.Exists(target) && !File.Exists(target + ".tmp"));
            if (mode == "stall") check("stalled body read stops after 30 seconds", failure is OperationCanceledException && watch.Elapsed.TotalSeconds is >= 29 and < 38);
        }
    }

    public static async Task<int> Run(string[] args)
    {
        var dir = args[2]; Directory.CreateDirectory(dir);
        const string clean = "https://www.youtube.com/watch?v=tj0oa1_WvNM";
        void Check(string name, bool ok) { if (!ok) throw new Exception(name); Console.WriteLine("PASS " + name); }
        await ToolSetup(dir, Check);
        Check("Mix strips all playlist/radio/tracking parameters", Youtube.CleanUrl(clean + "&list=RDtj0oa1_WvNM&start_radio=1") == clean);
        Check("shorts/share/embed normalization", Youtube.CleanUrl("https://youtu.be/tj0oa1_WvNM?list=PL123") == clean && Youtube.CleanUrl("https://www.youtube.com/shorts/tj0oa1_WvNM") == clean);
        foreach (var u in new[] { "https://youtube.com.evil/watch?v=tj0oa1_WvNM", "https://youtube.com/playlist?list=PL1", "https://youtube.com/watch?v=bad", clean + "&v=BaW_jenozKc", "http://youtube.com/watch?v=tj0oa1_WvNM" })
            Check("reject unsupported/ambiguous address " + u, Youtube.CleanUrl(u) == null);
        Check("specific access and unavailable errors", Youtube.Error("ERROR sign in").Contains("cannot bypass") && Youtube.Error("ERROR DRM").Contains("DRM") && Youtube.Error("video unavailable").Contains("unavailable"));
        var parsed = Youtube.Parse(JsonNode.Parse("""{"id":"tj0oa1_WvNM","formats":[{"format_id":"137","height":1080,"vcodec":"avc","acodec":"none","url":"https://example/video"},{"format_id":"140","vcodec":"none","acodec":"aac","url":"https://example/audio"},{"format_id":"drm","height":2160,"vcodec":"avc","acodec":"aac","has_drm":true,"url":"https://example/drm"}]}""").AsObject(), clean);
        Check("available video+audio and MP3 exclude DRM", parsed.Choices.Count == 2 && parsed.Choices[0].Format == "137+140" && parsed.Choices[1].Extension == "mp3");
        var uncertain = Youtube.Parse(JsonNode.Parse("""{"id":"tj0oa1_WvNM","formats":[{"format_id":"140","vcodec":"none","acodec":"aac","has_drm":false,"url":"https://example/audio"},{"format_id":"maybe","height":2160,"vcodec":"avc","acodec":"aac","has_drm":"maybe","url":"https://example/drm"}]}""").AsObject(), clean);
        Check("uncertain DRM metadata is excluded without breaking other formats", uncertain.Choices.Count == 1 && uncertain.Choices[0].Extension == "mp3");
        foreach (var id in new[] { "unavail0001", "protect0001" })
        {
            try { await Youtube.LookupAsync("https://www.youtube.com/watch?v=" + id, CancellationToken.None); throw new Exception("restricted lookup succeeded"); }
            catch (MediaException e) { Check("extractor returns specific restricted-video error", e.Message.Contains(id == "protect0001" ? "DRM" : "unavailable")); }
        }
        var queued = new List<JsonObject>();
        var bridge = new YoutubeBridge((_, d) => queued.Add(d));
        var slow = await bridge.RequestAsync("/youtube/formats", new JsonObject { ["url"] = "https://www.youtube.com/watch?v=lookupslow1" });
        var slowId = (string)slow["job"];
        var progressUntil = DateTime.UtcNow.AddSeconds(5);
        do
        {
            await Task.Delay(30);
            slow = await bridge.RequestAsync("/youtube/result", new JsonObject { ["url"] = "https://www.youtube.com/watch?v=lookupslow1", ["job"] = slowId });
        } while (!(slow["status"]?.ToString().Contains("Checking available formats") ?? false) && DateTime.UtcNow < progressUntil);
        Check("pending bridge poll carries lookup progress", (bool?)slow["pending"] == true && (slow["status"]?.ToString().Contains("Checking available formats") ?? false));
        var cancelled = await bridge.RequestAsync("/youtube/cancel", new JsonObject { ["url"] = "https://www.youtube.com/watch?v=lookupslow1", ["job"] = slowId });
        Check("cancelled lookup can immediately be retried", (bool?)cancelled["ok"] == true);
        var formats = await bridge.RequestAsync("/youtube/formats", new JsonObject { ["url"] = clean + "&list=RDmix" });
        var job = (string)formats["job"];
        var endLookup = DateTime.UtcNow.AddSeconds(10);
        while ((bool?)formats["pending"] == true && DateTime.UtcNow < endLookup)
        {
            await Task.Delay(50);
            formats = await bridge.RequestAsync("/youtube/result", new JsonObject { ["url"] = clean, ["job"] = job });
        }
        Check("short polling returns extracted formats", (bool?)formats["ok"] == true && formats["items"] is JsonArray);
        var token = (string)formats["token"];
        var stale = await bridge.RequestAsync("/youtube/download", new JsonObject { ["url"] = "https://www.youtube.com/watch?v=BaW_jenozKc", ["token"] = token, ["choice"] = 0 });
        Check("selection cannot queue another video", (bool?)stale["ok"] == false && queued.Count == 0);
        var selection = new JsonObject { ["url"] = clean + "&start_radio=1", ["token"] = token, ["choice"] = 0 };
        var accepted = await bridge.RequestAsync("/youtube/download", selection);
        var duplicate = await bridge.RequestAsync("/youtube/download", selection);
        Check("one-use selection queues exactly one canonical video", (bool?)accepted["ok"] == true && (bool?)duplicate["ok"] == false && queued.Count == 1 && (string)queued[0]["url"] == clean);
        var m = new Manager(null, false); m.Settings.SaveRoot = dir; m.Settings.CategoryFolders = false; m.Settings.AvEnabled = false;
        try
        {
        var stopped = m.Add("https://example/untouched.zip", "untouched.zip", dir, start:false, queue:m.Queues[0].Name);
        stopped.Status = "Stopped";
        async Task Wait(DownloadItem it)
        {
            var until = DateTime.UtcNow.AddSeconds(15);
            while (it.Running && DateTime.UtcNow < until) await Task.Delay(30);
            Check("job exited", !it.Running);
        }
        foreach (var c in parsed.Choices)
        {
            var it = m.AddYoutube(clean + "&list=RDmix", "fixture", c);
            await Wait(it);
            Check(c.Label + " completes and publishes", it.Status == "Complete" && File.ReadAllText(it.Path).Contains(clean));
            Check("temporary files removed after complete", !Directory.Exists(Youtube.TempDir(it)));
        }
        Check("unrelated stopped queue job remains stopped", !stopped.Running && stopped.Status == "Stopped");
        var completed = m.Snapshot().Where(i => i.Status == "Complete").Select(i => (i.Path, Text: File.ReadAllText(i.Path))).ToArray();
        foreach (var format in new[] { "slow", "convert" })
        {
            m.Events.Clear();
            var it = m.AddYoutube(clean, "cancel " + format, new YoutubeChoice { Format = format, Extension = "mp3" });
            var until = DateTime.UtcNow.AddSeconds(10);
            string marker = Path.Combine(Youtube.TempDir(it), format == "convert" ? "child.pid" : "media.part");
            while (!File.Exists(marker) && DateTime.UtcNow < until) await Task.Delay(40);
            Check("active " + format, File.Exists(marker));
            int child = format == "convert" ? int.Parse(File.ReadAllText(marker)) : 0;
            m.Cancel(it); await Wait(it);
            Check("cancel " + format + " cleans only job temp", it.Status == "Cancelled" && !Directory.Exists(Youtube.TempDir(it)) && !File.Exists(it.Path));
            if (child > 0) { bool exited; try { using var p = Process.GetProcessById(child); exited = p.HasExited; } catch (ArgumentException) { exited = true; } Check("FFmpeg child process terminated", exited); }
            Check("completed files preserved", completed.All(f => File.ReadAllText(f.Path) == f.Text));
            Check("cancelled queue does not trigger successful completion actions", !m.Events.Any(e => e.Kind == "queue_done"));
        }
        Console.WriteLine("ALL YOUTUBE FIXTURE CHECKS PASSED"); return 0;
        }
        finally
        {
            m.StopAll();
            var until = DateTime.UtcNow.AddSeconds(10);
            while (m.Snapshot().Any(i => i.Running) && DateTime.UtcNow < until) await Task.Delay(30);
        }
    }
}
