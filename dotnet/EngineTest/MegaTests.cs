using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using DownloadCraft.Core;
using DownloadCraft.UI;

static class MegaTests
{
    public static async Task<int> Run(string[] args)
    {
        string fixtureDir = args[1], output = args[2];
        Directory.CreateDirectory(output);
        var manager = new Manager(Path.Combine(output, "profile"));
        manager.Settings.AvEnabled = false;
        manager.Settings.AutoConns = false;
        manager.Settings.MaxConns = 4;
        using var handler = new FakeMega();
        typeof(Engine).GetField("client", BindingFlags.Static | BindingFlags.NonPublic).SetValue(null, new HttpClient(handler));
        void Check(bool ok, string name) { if (!ok) throw new Exception(name); Console.WriteLine("PASS " + name); }
        foreach (int size in new[] { 0, 1, 16, 131071, 131072, 131073, 6000001 })
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(fixtureDir, size + ".json")));
            var fixture = doc.RootElement;
            handler.Data = File.ReadAllBytes(Path.Combine(fixtureDir, size + ".bin"));
            handler.At = fixture.GetProperty("at").GetString();
            string key = fixture.GetProperty("key").GetString();
            string url = "https://mega.nz/file/abcdefgh#" + key;
            var item = new DownloadItem { Url = url };
            var info = await Engine.ProbeAsync(item);
            Check(info.Size == size && info.FileName == $"اختبار-{size}.zip" && info.Resumable && info.FinalUrl == url, "MEGA metadata, Unicode name and original link " + size);
            var legacy = await Engine.ProbeAsync(new DownloadItem { Url = "https://mega.co.nz/#!abcdefgh!" + key });
            Check(legacy.Size == size, "legacy public link " + size);
            var it = manager.Add(url, size + ".zip", output);
            await Done(it);
            Check(it.Status == "Complete" && Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(it.Path))).Equals(fixture.GetProperty("sha").GetString(), StringComparison.OrdinalIgnoreCase), "byte-exact decrypted download " + size + " " + it.Error);
            if (size != 6000001) continue;
            // Seed a persisted ciphertext partial with an unaligned position; renew CDN URL on resume.
            var resume = manager.Add(url, "resume.zip", output, start: false);
            resume.Size = size; resume.Resumable = true;
            resume.Segments.Add(new Segment(0, size) { Pos = 345679 });
            using (var fs = File.Create(resume.PartPath)) { fs.SetLength(size); fs.Write(handler.Data, 0, 345679); }
            manager.Save();
            var loaded = new Manager(manager.DataDir);
            typeof(Engine).GetField("client", BindingFlags.Static | BindingFlags.NonPublic).SetValue(null, new HttpClient(handler, false));
            var saved = loaded.Items.Single(x => x.Id == resume.Id);
            handler.Starts.Clear();
            loaded.Start(saved); await Done(saved);
            Check(saved.Status == "Complete" && handler.Starts.All(x => x >= 345679) && File.ReadAllBytes(saved.Path).SequenceEqual(File.ReadAllBytes(it.Path)), "persisted partial resumes without fetching completed bytes or losing key " + saved.Error);
            handler.Corrupt = true;
            var broken = manager.Add(url, "corrupt.zip", output);
            await Done(broken);
            Check(broken.Status == "Error" && broken.Error.Contains("integrity") && !File.Exists(broken.Path) && File.Exists(broken.PartPath), "corrupt file cannot be published as complete");
            handler.Corrupt = false;
            // A quota during metadata refresh must not truncate an existing partial.
            handler.ApiError = -17;
            var apiQuota = manager.Add(url, "api-quota.zip", output, start: false);
            apiQuota.Size = size; apiQuota.Resumable = true;
            apiQuota.Segments.Add(new Segment(0, size) { Pos = 345679 });
            using (var fs = File.Create(apiQuota.PartPath)) { fs.SetLength(size); fs.Write(handler.Data, 0, 345679); }
            manager.Start(apiQuota); await Done(apiQuota);
            Check(apiQuota.Status == "Paused" && apiQuota.MegaQuotaLimited && apiQuota.Downloaded == 345679
                && File.ReadAllBytes(apiQuota.PartPath).Take(345679).SequenceEqual(handler.Data.Take(345679))
                && apiQuota.Error.Contains("cannot bypass"), "API quota pauses and preserves partial with clear explanation");
            manager.Save();
            var quotaLoaded = new Manager(manager.DataDir);
            typeof(Engine).GetField("client", BindingFlags.Static | BindingFlags.NonPublic).SetValue(null, new HttpClient(handler, false));
            var persistedQuota = quotaLoaded.Items.Single(x => x.Id == apiQuota.Id);
            Check(persistedQuota.Status == "Paused" && persistedQuota.MegaQuotaLimited && persistedQuota.Downloaded == 345679,
                "quota state and saved progress survive restart");
            // A blocked queue must not report success (which can request exit/shutdown).
            var q = manager.Queues[0];
            apiQuota.Queue = q.Name; q.Running = true;
            while (manager.Events.TryDequeue(out _)) { }
            manager.PumpQueues();
            Check(!q.Running && !manager.Events.Any(x => x.Kind == "queue_done"), "quota does not trigger queue completion actions");
            handler.ApiError = 0;
            handler.Quota = true;
            handler.QuotaRequests = 0;
            var quota = manager.Add(url, "quota.zip", output);
            await Done(quota);
            Check(quota.Status == "Paused" && quota.MegaQuotaLimited && quota.Error.Contains("quota")
                && handler.QuotaRequests == 4 && handler.CancelledPeers == 3 && File.Exists(quota.PartPath)
                && !File.Exists(quota.Path), "CDN quota cancels all workers without retrying or publishing a file");
            handler.Quota = false;
            // Clearing MEGA's limit and pressing Resume reuses saved ciphertext.
            handler.Starts.Clear();
            quotaLoaded.Start(persistedQuota); await Done(persistedQuota);
            Check(persistedQuota.Status == "Complete" && !persistedQuota.MegaQuotaLimited
                && handler.Starts.All(x => x >= 345679) && File.ReadAllBytes(persistedQuota.Path).SequenceEqual(File.ReadAllBytes(it.Path)),
                "Resume after quota clears completes without fetching saved bytes");
            handler.ApiError = -9;
            try { await Engine.ProbeAsync(new DownloadItem { Url = url }); throw new Exception("missing error"); }
            catch (IOException e) { Check(e.Message.Contains("removed"), "removed link error"); }
            handler.ApiError = 0;
            try { await Engine.ProbeAsync(new DownloadItem { Url = url[..^43] + new string('A',43) }); throw new Exception("missing key error"); }
            catch (IOException e) { Check(e.Message.Contains("key"), "wrong key is rejected before download"); }
            using var cancel = new CancellationTokenSource(); cancel.Cancel();
            try { await item.Mega.DecryptAsync(Path.Combine(fixtureDir,size+".bin"), Path.Combine(output,"cancelled"), cancel.Token); throw new Exception("missing cancellation"); }
            catch (OperationCanceledException) { Console.WriteLine("PASS verification cancellation"); }
        }
        Check(!MegaFile.IsLink("https://mega.nz.evil.example/file/abcdefgh#" + new string('A',43)), "lookalike domain is not MEGA");
        foreach (string bad in new[] { "https://mega.nz/file/abcdefgh", "https://mega.nz/folder/abcdefgh#" + new string('A',43) })
        {
            try { await Engine.ProbeAsync(new DownloadItem { Url = bad }); throw new Exception("missing validation"); }
            catch (IOException) { Console.WriteLine("PASS missing key/folder refused"); }
        }
        Check(handler.SecretsSafe, "API sends handle only; CDN receives no cookies, key, referrer, authorization or Range header");
        VerifyQuotaUi(output);
        Console.WriteLine("ALL MEGA CHECKS PASSED");
        return 0;
    }
    static void VerifyQuotaUi(string output)
    {
        Exception failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                ApplicationConfiguration.Initialize();
                var m = new Manager(null, persist: false);
                Theme.Configure(m.Settings);
                using var main = new MainForm(m, demo: true);
                main.Show(); m.Items.Clear();
                var item = m.Add("https://mega.nz/file/abcdefgh#" + new string('A', 43), "quota-paused.zip", output, start: false);
                item.Status = "Paused"; item.MegaQuotaLimited = true; item.Error = MegaQuotaException.Explanation;
                item.Size = 6000001; item.Resumable = true;
                item.Segments.Add(new Segment(0, item.Size) { Pos = 345679 });
                main.RefreshList(true);
                using var form = new ProgressForm(main, item);
                form.Show(main);
                IEnumerable<Control> Walk(Control root) => root.Controls.Cast<Control>().SelectMany(c => new[] { c }.Concat(Walk(c)));
                foreach (var lang in new[] { "en", "ar" })
                {
                    m.Settings.Language = lang; Theme.Configure(m.Settings); Theme.Apply(form);
                    form.UpdateView(); Application.DoEvents();
                    var help = Walk(form).OfType<Label>().Single(l => l.Text == Theme.T(MegaQuotaException.Explanation));
                    if (lang == "ar" && (!help.Text.Any(c => c >= '\u0600' && c <= '\u06ff') || help.Text.Contains("???")))
                        throw new Exception("Arabic quota explanation must contain readable Arabic");
                    if (!help.Visible || help.Width > form.ClientSize.Width || help.Height < form.Font.Height * 2
                        || !Walk(form).OfType<Button>().Any(b => b.Text == Theme.T("Resume")))
                        throw new Exception("Quota explanation must wrap and Resume must remain available: " + lang);
                    Native.Capture(form.Handle, Path.Combine(output, "mega-quota-" + lang + ".png"));
                    Console.WriteLine("PASS quota explanation wraps and Resume is available in " + lang);
                }
                form.Close(); main.Close();
            }
            catch (Exception e) { failure = e; }
        });
        thread.SetApartmentState(ApartmentState.STA); thread.Start(); thread.Join();
        if (failure != null) throw failure;
    }
    static async Task Done(DownloadItem it)
    {
        var until = DateTime.UtcNow.AddSeconds(30);
        while (it.Running || it.Status == "Connecting") { if (DateTime.UtcNow > until) throw new Exception("MEGA timeout: " + it.Error); await Task.Delay(30); }
    }
    sealed class FakeMega : HttpMessageHandler
    {
        public byte[] Data; public string At; public int ApiError; public bool Corrupt, Quota, SecretsSafe = true;
        public int QuotaRequests, CancelledPeers;
        public List<long> Starts = new();
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage r, CancellationToken ct)
        {
            ct.ThrowIfCancellationRequested();
            SecretsSafe &= !r.Headers.Contains("Cookie") && !r.Headers.Contains("Authorization") && !r.Headers.Contains("Referer") && !r.Headers.Contains("Range");
            if (r.Method == HttpMethod.Post)
            {
                string body = await r.Content.ReadAsStringAsync(ct);
                using var json = JsonDocument.Parse(body);
                SecretsSafe &= json.RootElement[0].GetProperty("p").GetString() == "abcdefgh" && !body.Contains("#");
                return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(ApiError == 0
                    ? JsonSerializer.Serialize(new[] { new { g = "https://cdn.example/file", s = Data.Length, at = At } }) : "[" + ApiError + "]") };
            }
            if (Quota)
            {
                int call = Interlocked.Increment(ref QuotaRequests);
                if (call == 1) await Task.Delay(100, ct);
                else
                {
                    try { await Task.Delay(Timeout.Infinite, ct); }
                    catch (OperationCanceledException) { Interlocked.Increment(ref CancelledPeers); throw; }
                }
                return new HttpResponseMessage((HttpStatusCode)509) { Content = new ByteArrayContent(Array.Empty<byte>()) };
            }
            var range = r.RequestUri.Segments[^1].Split('-');
            long start = long.Parse(range[0]), end = long.Parse(range[1]);
            lock (Starts) Starts.Add(start);
            var bytes = Data[(int)start..((int)end + 1)];
            if (Corrupt && start == 0) bytes[0] ^= 1;
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(bytes) };
        }
    }
}
