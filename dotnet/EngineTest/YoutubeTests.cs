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

    /// <summary>Instagram, X, Reddit and the other supported sites through the same extractor path.</summary>
    static async Task SiteChecks(Manager m, Action<string, bool> Check, Func<DownloadItem, Task> Wait)
    {
        string Clean(string u) => Sites.Clean(u)?.Url;
        // Weekly extractor refresh: a recent check never touches the network or the working copy.
        var toolDir = Path.Combine(Path.GetTempPath(), "dc-refresh-" + Guid.NewGuid().ToString("N")); Directory.CreateDirectory(toolDir);
        try
        {
            File.WriteAllText(Path.Combine(toolDir, "yt-dlp.exe"), "working copy");
            File.WriteAllText(Path.Combine(toolDir, "yt-dlp.checked"), "recent");
            var messages = new List<string>();
            var refresh = typeof(YoutubeTools).GetMethod("RefreshAsync", BindingFlags.Static | BindingFlags.NonPublic);
            await (Task)refresh.Invoke(null, new object[] { toolDir, CancellationToken.None, (Action<string>)messages.Add });
            Check("extractor refresh waits a week between checks", messages.Count == 0 && File.ReadAllText(Path.Combine(toolDir, "yt-dlp.exe")) == "working copy");
        }
        finally { Directory.Delete(toolDir, true); }
        Check("X/Twitter links become one x.com address without share parameters",
            Clean("https://twitter.com/someone/status/179?s=20&t=abc") == "https://x.com/someone/status/179"
            && Clean("https://mobile.twitter.com/someone/status/179") == "https://x.com/someone/status/179");
        Check("tracking parameters removed, needed ones kept",
            Clean("https://www.instagram.com/reel/Cabc123/?igsh=xyz&utm_source=ig") == "https://www.instagram.com/reel/Cabc123/"
            && Clean("https://www.facebook.com/watch/?v=123&fbclid=zz") == "https://www.facebook.com/watch/?v=123"
            && Clean("https://vimeo.com/76979871#t=10") == "https://vimeo.com/76979871");
        Check("site names", Sites.Clean("https://fb.watch/abcDEF/")?.Site.Name == "Facebook" && Sites.Clean("https://v.redd.it/xyz")?.Site.Name == "Reddit"
            && Sites.Clean("https://www.tiktok.com/@a/video/1")?.Site.Name == "TikTok"
            && Sites.Clean("https://www.redgifs.com/watch/subduedusablesilkworm")?.Site.Name == "RedGifs" && Sites.Clean("https://api.redgifs.com.evil.example/x") == null && Sites.Clean("https://youtu.be/tj0oa1_WvNM")?.Site.Name == "YouTube");
        foreach (var u in new[] { "https://x.com.evil.example/a/status/1", "http://x.com/a/status/1", "https://www.instagram.com/",
                                  "https://user:pw@vimeo.com/1", "https://vimeo.com:8443/1", "https://example.org/video.mp4", "https://notinstagram.com/p/1" })
            Check("refuse " + u, Sites.Clean(u) == null);
        var jar = Sites.CookieFile("https://www.instagram.com/reel/C1/", "csrftoken=a1; bad=x\ty; sessionid=secret");
        Check("sign-in cookies written for the site's domain, unsafe values skipped",
            jar.StartsWith("# Netscape HTTP Cookie File\n") && jar.Contains(".instagram.com\tTRUE\t/\tTRUE\t") && jar.Contains("\tsessionid\tsecret\n") && !jar.Contains("bad"));
        Check("no cookies, no file", Sites.CookieFile("https://x.com/a/status/1", "") == null);
        Check("site sign-in error names the site", Youtube.Error("ERROR: login required. Use --cookies", "Instagram").Contains("Sign in to Instagram")
            && Youtube.Error("ERROR: Unsupported URL: https://x.com/home", "X (Twitter)").Contains("Open the post")
            && Youtube.Error("HTTP Error 429: Too Many Requests", "TikTok").Contains("limiting"));

        JsonObject J(string s) => JsonNode.Parse(s).AsObject();
        // X/TikTok/Facebook style: ordinary MP4 files without codec details already carry sound.
        var x = Youtube.Parse(J("""{"id":"1","title":"Post","formats":[{"format_id":"http-832","ext":"mp4","height":720,"url":"https://v/720.mp4"},{"format_id":"http-2176","ext":"mp4","height":1080,"url":"https://v/1080.mp4"},{"format_id":"hls-audio","ext":"mp4","vcodec":"none","url":"https://v/a.m3u8"},{"format_id":"bad id","height":2160,"url":"https://v/4k.mp4"}]}"""), "https://x.com/a/status/1", "X (Twitter)");
        Check("muxed MP4 qualities best first, then MP3", string.Join("|", x.Choices.Select(c => c.Label + "=" + c.Format)) ==
            "1080p video + audio (MP4)=http-2176|720p video + audio (MP4)=http-832|MP3 audio=hls-audio");
        // Reddit/Instagram style: separate picture and sound are joined.
        var reddit = Youtube.Parse(J("""{"id":"r","formats":[{"format_id":"dash-720","ext":"mp4","height":720,"vcodec":"avc1","acodec":"none","url":"https://v/v.mp4"},{"format_id":"dash-audio","ext":"m4a","vcodec":"none","acodec":"mp4a","abr":128,"url":"https://v/a.m4a"}]}"""), "https://www.reddit.com/r/v/comments/r/", "Reddit");
        Check("separate picture and sound merged into MP4", reddit.Choices[0].Format == "dash-720+dash-audio" && reddit.Choices[0].Extension == "mp4" && reddit.Choices[1].Extension == "mp3");
        var webm = Youtube.Parse(J("""{"id":"w","formats":[{"format_id":"v9","ext":"webm","height":480,"vcodec":"vp9","acodec":"none","url":"https://v/v.webm"},{"format_id":"op","ext":"webm","vcodec":"none","acodec":"opus","url":"https://v/a.webm"}]}"""), "https://vimeo.com/1", "Vimeo");
        Check("WebM picture/sound kept as MKV", webm.Choices[0].Extension == "mkv" && webm.Choices[0].Label.EndsWith("(MKV)"));
        var silent = Youtube.Parse(J("""{"id":"g","formats":[{"format_id":"gif","ext":"mp4","height":360,"vcodec":"avc1","acodec":"none","url":"https://v/g.mp4"}]}"""), "https://imgur.com/a1", "Imgur");
        Check("video without any sound offered as such", silent.Choices.Count == 1 && silent.Choices[0].Label == "360p video, no sound (MP4)");
        var audioOnly = Youtube.Parse(J("""{"id":"s","title":"Track","formats":[{"format_id":"mp3-128","ext":"mp3","vcodec":"none","acodec":"mp3","url":"https://s/t.mp3"}]}"""), "https://soundcloud.com/a/t", "SoundCloud");
        Check("audio sites offer MP3", audioOnly.Choices.Count == 1 && audioOnly.Choices[0].Extension == "mp3" && audioOnly.Title == "Track");
        var post = Youtube.Parse(J("""{"_type":"playlist","title":"Carousel","entries":[{"id":"p","formats":[]},{"id":"v","playlist_index":2,"title":"Clip","formats":[{"format_id":"1","ext":"mp4","height":640,"url":"https://i/v.mp4"}]}]}"""), "https://www.instagram.com/p/C1/", "Instagram");
        Check("multi-video post offers its first video entry", post.Choices.All(c => c.Item == 2) && post.Title == "Clip");
        try { Youtube.Parse(J("""{"id":"l","is_live":true,"formats":[{"format_id":"1","height":720,"url":"https://t/l.m3u8"}]}"""), "https://www.twitch.tv/someone", "Twitch"); Check("live refused", false); }
        catch (MediaException e) { Check("live streams refused with the site's name", e.Message.Contains("Live and upcoming Twitch")); }

        // Bridge: a signed-in Instagram reel, as the browser extension sends it.
        var queued = new List<JsonObject>();
        var bridge = new YoutubeBridge((_, d) => queued.Add(d));
        async Task<JsonObject> Lookup(JsonObject request)
        {
            var r = await bridge.RequestAsync("/youtube/formats", request);
            var until = DateTime.UtcNow.AddSeconds(10);
            while ((bool?)r["pending"] == true && DateTime.UtcNow < until)
            {
                await Task.Delay(50);
                r = await bridge.RequestAsync("/youtube/result", new JsonObject { ["url"] = (string)request["url"], ["job"] = (string)r["job"] });
            }
            return r;
        }
        const string reel = "https://www.instagram.com/reel/signin123/?igsh=share";
        var refused = await Lookup(new JsonObject { ["url"] = reel });
        Check("signed-out lookup explains how to sign in", (bool?)refused["ok"] == false && ((string)refused["error"]).Contains("Sign in to Instagram"));
        var found = await Lookup(new JsonObject { ["url"] = reel, ["cookies"] = "sessionid=secret; ds_user_id=7", ["userAgent"] = "Fixture Browser/1" });
        Check("signed-in lookup returns qualities for the clean address", (bool?)found["ok"] == true && (string)found["url"] == "https://www.instagram.com/reel/signin123/"
            && ((JsonArray)found["items"]).Select(i => (string)i["label"]).SequenceEqual(new[] { "1080p video + audio (MP4)", "720p video + audio (MP4)", "MP3 audio" }));
        var sent = await bridge.RequestAsync("/youtube/download", new JsonObject { ["url"] = reel, ["token"] = (string)found["token"], ["choice"] = 0 });
        Check("choice queued with site, cookies and browser identity", (bool?)sent["ok"] == true && queued.Count == 1 && (string)queued[0]["site"] == "Instagram"
            && (string)queued[0]["cookies"] == "sessionid=secret; ds_user_id=7" && (string)queued[0]["userAgent"] == "Fixture Browser/1" && (string)queued[0]["extension"] == "mp4");

        var log = Path.Combine(AppContext.BaseDirectory, "tools", "youtube", "calls.log");
        var it = m.AddYoutube((string)queued[0]["url"], (string)queued[0]["pageTitle"], new YoutubeChoice { Format = "http-2176", Extension = "mp4", Label = "1080p" },
            true, (string)queued[0]["cookies"], (string)queued[0]["userAgent"]);
        await Wait(it);
        Check("Instagram download completes as MP4 with sign-in kept for resume", it.Status == "Complete" && it.Path.EndsWith(".mp4") && File.Exists(it.Path)
            && it.Headers["Cookie"].Contains("sessionid") && !Directory.Exists(Youtube.TempDir(it)));
        Check("extractor received cookies file and browser identity", File.ReadLines(log).Any(l => l.StartsWith("SITE https://www.instagram.com/reel/signin123/") && l.Contains("cookies=yes") && l.Contains("ua=Fixture Browser/1")));
        var multi = m.AddYoutube("https://x.com/someone/status/multi1", "Two videos", new YoutubeChoice { Format = "http-832", Extension = "mp4", Item = 2 });
        await Wait(multi);
        Check("second video of a multi-video post downloaded", multi.Status == "Complete" && File.ReadLines(log).Any(l => l.Contains("/status/multi1") && l.Contains("item=2")));
        var yt = m.AddYoutube("https://www.youtube.com/watch?v=tj0oa1_WvNM", "no cookies", new YoutubeChoice { Format = "137+140", Extension = "mkv" }, true, "SID=x", "Agent");
        await Wait(yt);
        Check("YouTube keeps its earlier behaviour (no cookies passed)", yt.Status == "Complete" && !yt.Headers.ContainsKey("Cookie"));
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
        await SiteChecks(m, Check, Wait);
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
