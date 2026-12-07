using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using DownloadCraft.Core;

// Tests for the .NET engine and browser connection. Run by dotnet/tools/test_net.py, which starts
// local test servers and passes their addresses:  EngineTest <rangeUrl> <plainUrl> <chunkedUrl> <sha256> <outDir>
// Await inside the exception boundary: failed asynchronous probes must report a test failure,
// not terminate CoreCLR and leave a Windows Application Error dialog on the desktop.
try
{
    return await RunAsync(args);
}
catch (Exception error)
{
    Console.Error.WriteLine("FAIL EngineTest: " + error);
    return 1;
}

static async Task<int> RunAsync(string[] args)
{
int required = args.FirstOrDefault() switch { "ui" or "connections" or "mega" or "youtube" => 3, "media" => 5, _ => 5 };
if (args.Length != required && !(args.Length == required + 1 && args[^1] == "--net" && args[0] != "ui"))
{
    Console.Error.WriteLine("Usage: EngineTest <rangeUrl> <plainUrl> <chunkedUrl> <sha256> <outDir> [--net]\n" +
                            "       EngineTest media <baseUrl> <ftpUrl> <expected-json> <outDir> [--net]\n" +
                            "       EngineTest ui <baseUrl> <outDir>\n" +
                            "       EngineTest connections <baseUrl> <outDir>");
    return 2;
}
if (args.Length > 0 && args[0] == "media") return await MediaTests.Run(args);
if (args.Length > 0 && args[0] == "ui") return UiTests.Run(args);
if (args[0] == "connections") return await ConnectionTests.Run(args);
if (args[0] == "mega") return await MegaTests.Run(args);
if (args[0] == "youtube") return await YoutubeTests.Run(args);
int fails = 0;
void Check(string name, bool ok, string extra = "")
{
    Console.WriteLine((ok ? "PASS " : "FAIL ") + name + (!ok && extra.Length > 0 ? $"  [{extra}]" : ""));
    if (!ok) fails++;
}

string rangeUrl = args[0], plainUrl = args[1], chunkedUrl = args[2], sha = args[3], outDir = args[4];
Directory.CreateDirectory(outDir);
var m = new Manager(null, persist: false);
m.Settings.AvEnabled = false; // Scanning is exercised separately by MediaTests.

async Task<(DownloadItem, double)> Download(string url, string name, int conns, bool auto, Func<DownloadItem, Task> during = null)
{
    m.Settings.MaxConns = conns;
    m.Settings.AutoConns = auto;
    var sw = Stopwatch.StartNew();
    var it = m.Add(url, name, outDir);
    if (during != null) await during(it);
    while (it.Running || it.Status == "Connecting") await Task.Delay(50);
    return (it, sw.Elapsed.TotalSeconds);
}

string Hash(string p) => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(p))).ToLowerInvariant();

var (one, t1) = await Download(rangeUrl, "one.zip", 1, false);
Check($"1 connection: {t1:0.0}s, intact", one.Status == "Complete" && Hash(one.Path) == sha, one.Error);
var (eight, t8) = await Download(rangeUrl, "eight.zip", 8, false);
Check($"8 connections: {t8:0.0}s, intact, x{t1 / t8:0.0} faster", eight.Status == "Complete" && Hash(eight.Path) == sha && t1 / t8 > 4, eight.Error);
var (au, ta) = await Download(rangeUrl, "auto.zip", 8, true);
Check($"automatic connections: {ta:0.0}s, intact ({au.ConnNote})", au.Status == "Complete" && Hash(au.Path) == sha && ta <= t8 * 1.3, au.Error);
var (pr, _) = await Download(rangeUrl, "pause.zip", 8, false, async it =>
{
    while (it.Progress < 0.4) await Task.Delay(20);
    m.Stop(it);
    while (it.Running) await Task.Delay(20);
    Console.WriteLine($"   paused at {it.Progress * 100:0.0}% with {it.Segments.Count} parts");
    m.Start(it);
});
Check("pause and resume, intact", pr.Status == "Complete" && Hash(pr.Path) == sha, pr.Error);
var (pl, _) = await Download(plainUrl, "plain.zip", 8, true);
Check($"server without resume support: one connection, intact ({pl.ConnNote})", pl.Status == "Complete" && Hash(pl.Path) == sha && pl.Resumable == false, pl.Error);
var (ch, _) = await Download(chunkedUrl, "chunked.zip", 8, true);
Check("unknown length (chunked), intact", ch.Status == "Complete" && Hash(ch.Path) == sha, ch.Error);
var (nf, _) = await Download(rangeUrl.Replace("big.zip", "missing.zip"), "missing.zip", 8, true);
Check("missing file reported as an error", nf.Status == "Error", nf.Status);

// ---- browser connection on a private test port
var got = new List<(string, JsonObject)>();
var bridge = new Bridge((k, d) => { lock (got) got.Add((k, d)); }, () => true, 47698);
Check("browser connection starts", bridge.Start());
async Task<int> Req(string method, string path, string body = null, string origin = null, string host = null, string ctype = "application/json")
{
    using var c = new TcpClient();
    await c.ConnectAsync(IPAddress.Loopback, 47698);
    var s = c.GetStream();
    var b = body == null ? Array.Empty<byte>() : Encoding.UTF8.GetBytes(body);
    var head = $"{method} {path} HTTP/1.1\r\nHost: {host ?? "127.0.0.1:47698"}\r\nContent-Type: {ctype}\r\nContent-Length: {b.Length}\r\n" +
               (origin != null ? $"Origin: {origin}\r\n" : "") + "\r\n";
    await s.WriteAsync(Encoding.ASCII.GetBytes(head));
    await s.WriteAsync(b);
    var buf = new byte[4096];
    int n = await s.ReadAsync(buf);
    return int.Parse(Encoding.ASCII.GetString(buf, 0, n).Split(' ')[1]);
}
Check("ping answers", await Req("GET", "/ping") == 200);
Check("extension origin allowed", await Req("GET", "/ping", origin: "chrome-extension://abc") == 200);
Check("web page origin refused", await Req("POST", "/download", "{\"url\":\"https://x.example/a.zip\"}", "https://evil.example") == 403);
Check("wrong Host refused", await Req("POST", "/download", "{\"url\":\"https://x.example/a.zip\"}", host: "evil.example:47698") == 403);
Check("non-JSON refused", await Req("POST", "/download", "{}", ctype: "text/plain") == 415);
Check("bad address refused", await Req("POST", "/download", "{\"url\":\"javascript:alert(1)\"}") == 400);
Check("download handed over with cookies", await Req("POST", "/download",
    "{\"url\":\"https://x.example/a.zip\",\"cookies\":\"s=1\",\"userAgent\":\"Mozilla/5.0 Chrome/131\"}", "chrome-extension://abc") == 200
    && got.Count == 1 && (string)got[0].Item2["cookies"] == "s=1" && (string)got[0].Item2["browser"] == "Chrome");
bridge.Stop();

// ---- carrying over the classic version's list
var tmp = Path.Combine(outDir, "classic");
Directory.CreateDirectory(tmp);
File.WriteAllText(Path.Combine(tmp, "downloads.json"), """
{"settings":{"max_conns":12,"save_root":"D:\\Files","monitor_clipboard":false},
 "tasks":[{"id":"aaa111","url":"https://example.com/a.zip","save_dir":"D:\\Files\\Compressed","filename":"a.zip",
           "category":"Compressed","size":1000,"resumable":true,"status":"Stopped","segments":[[0,500,250],[500,1000,700]],
           "headers":{"Cookie":"x=1"}},
          {"id":"bbb222","url":"https://example.com/v.m3u8","save_dir":"D:\\Files\\Video","filename":"v.mp4","kind":"media"},
          {"id":"ccc333","url":"https://example.com/b.pdf","save_dir":"D:\\Files","filename":"b.pdf","status":"Complete","size":5}]}
""");
var mc = new Manager(tmp, persist: true);
var a = mc.Items.FirstOrDefault(i => i.Id == "aaa111");
Check("classic list carried over (2 files; the video stream stays in the classic app)",
      mc.Items.Count == 2 && a != null && a.Downloaded == 450 && a.Headers["Cookie"] == "x=1" && mc.Settings.MaxConns == 12 &&
      !mc.Settings.MonitorClipboard && mc.Items.Any(i => i.Status == "Complete"), $"{mc.Items.Count}");
mc.Save();
var again = new Manager(tmp, persist: true);
Check("saved and loaded again without importing twice", again.Items.Count == 2 && File.Exists(Path.Combine(tmp, "downloads3.json")));

// Queues must respect their parallel limit and stay paused until restarted.
var qm = new Manager(null, persist: false);
qm.Settings.AvEnabled = false;
var queue = qm.Queues[0]; queue.MaxParallel = 1;
var qa = qm.Add(rangeUrl, "queue-a.zip", outDir, start: false, queue: queue.Name);
var qb = qm.Add(rangeUrl, "queue-b.zip", outDir, start: false, queue: queue.Name);
qm.StartQueue(queue.Name);
await Task.Delay(150);
Check("queue starts one file and leaves the next waiting", qa.Running && !qb.Running && qb.Status == "Queued");
qm.StopQueue(queue.Name);
while (qa.Running) await Task.Delay(20);
qm.PumpQueues();
Check("stopped queue stays stopped", !queue.Running && !qa.Running && !qb.Running && qb.Status == "Stopped");
qm.StartQueue(queue.Name);
var deadline = DateTime.UtcNow.AddSeconds(30);
while (queue.Running && DateTime.UtcNow < deadline) { qm.PumpQueues(); await Task.Delay(20); }
Check("restarted queue completes both files intact", !queue.Running && qa.Status == "Complete" && qb.Status == "Complete" && Hash(qa.Path) == sha && Hash(qb.Path) == sha);

var scheduled = new Manager(null, persist: false);
var sq = scheduled.Queues[0];
var monday = new DateTime(2026, 11, 23, 8, 0, 0);
sq.Daily = true; sq.Days = new bool[7]; sq.ScheduleStop = true; sq.StopTime = "08:00"; sq.Running = true;
scheduled.ScheduleTick(monday);
Check("daily stop ignores disabled weekdays", sq.Running);
sq.Days[0] = true; scheduled.ScheduleTick(monday);
Check("daily stop runs on enabled weekday", !sq.Running);
sq.Daily = false; sq.ScheduleStart = true; sq.StartTime = "08:00";
scheduled.ScheduleTick(monday);
Check("one-time schedule disables itself after starting", !sq.ScheduleStart && sq.LastStartedDay == "2026-11-23");

if (args.Contains("--net"))
{
    var (bbb, tb) = await Download("https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4",
                                   "bbb.mp4", 8, true);
    Check($"real HTTPS download, 30 MB in {tb:0.0}s ({30.7 / tb:0.00} MB/s, {bbb.ConnNote}), checksum matches",
          bbb.Status == "Complete" && Hash(bbb.Path) == "5b603ec1db36cc15d5e48ab9ea6e72ffd6a65e325f2bb218e9ed298974b453bc", bbb.Error);
    var (ex, _) = await Download("https://www.example.com/", "example.html", 8, true);
    Check("example.com opens (Windows checks the certificate)", ex.Status == "Complete", ex.Error);
}

Console.WriteLine(fails == 0 ? "ALL OK" : $"{fails} FAILED");
return fails == 0 ? 0 : 1;
}
