using System.Net;
using System.Net.Http.Headers;

namespace DownloadCraft.Core;

public class ProbeInfo
{
    public long Size = -1;
    public bool Resumable;
    public string FileName = "";
    public string FinalUrl = "";
    public string ContentType = "";
    public string LastModified = "";
    public string ETag = "";
}

/// <summary>
/// The download engine. Each file is split into byte ranges fetched over several connections at
/// once; when a connection finishes it takes over half of the biggest range still being fetched,
/// so every connection stays busy to the end. With automatic connections it starts with 8 and adds
/// 2 while that makes the download faster (up to 16), and backs off when the server says it's busy.
/// HttpClient keeps connections open and reuses them, and Windows checks certificates.
/// </summary>
public static class Engine
{
    public const string UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
    public const int Chunk = 256 * 1024;
    public const long MinPiece = 512 * 1024;
    public const int MaxRetries = 30;
    public const int AutoCap = 16;
    public static readonly TimeSpan ReadTimeout = TimeSpan.FromSeconds(30);

    static HttpClient client = Build(new Settings());
    public static RateLimiter Global = new();

    public static HttpClient Build(Settings s)
    {
        var h = new SocketsHttpHandler
        {
            MaxConnectionsPerServer = 64,
            AutomaticDecompression = DecompressionMethods.None,
            AllowAutoRedirect = true,
            MaxAutomaticRedirections = 10,
            ConnectTimeout = TimeSpan.FromSeconds(30),
            PooledConnectionIdleTimeout = TimeSpan.FromSeconds(60),
            UseCookies = false,
        };
        switch (s.ProxyMode)
        {
            case "none":
                h.UseProxy = false;
                break;
            case "http" when !string.IsNullOrWhiteSpace(s.ProxyHost):
                h.Proxy = new WebProxy($"http://{s.ProxyHost}:{s.ProxyPort}", BypassOnLocal: true);
                h.UseProxy = true;
                break;
            case "socks5" when !string.IsNullOrWhiteSpace(s.ProxyHost):
                h.Proxy = new WebProxy($"socks5://{s.ProxyHost}:{s.ProxyPort}", BypassOnLocal: true);
                h.UseProxy = true;
                break;
        }
        return new HttpClient(h) { Timeout = Timeout.InfiniteTimeSpan };
    }

    public static void Apply(Settings s)
    {
        client = Build(s);
        Global.Rate = s.GlobalLimitOn ? s.GlobalLimitKb * 1024L : 0;
    }

    public static HttpClient Client => client;

    internal static HttpRequestMessage Request(DownloadItem it, long? from, long? toExclusive)
    {
        if (it.Mega != null)
        {
            // MEGA's CDN uses byte offsets in the URL, with ordinary HTTP 200 responses.
            return new HttpRequestMessage(HttpMethod.Get, it.Mega.Url + "/" + (from ?? 0) + "-" + ((toExclusive ?? it.Size) - 1));
        }
        var r = new HttpRequestMessage(HttpMethod.Get, it.Url);
        r.Headers.TryAddWithoutValidation("User-Agent", it.Headers.TryGetValue("User-Agent", out var ua) && ua.Length > 0 ? ua : UserAgent);
        r.Headers.TryAddWithoutValidation("Accept", "*/*");
        r.Headers.TryAddWithoutValidation("Accept-Encoding", "identity");
        if (!string.IsNullOrEmpty(it.Referer)) r.Headers.TryAddWithoutValidation("Referer", it.Referer);
        if (it.Headers.TryGetValue("Cookie", out var c) && c.Length > 0) r.Headers.TryAddWithoutValidation("Cookie", c);
        if (it.Headers.TryGetValue("Authorization", out var au) && au.Length > 0) r.Headers.TryAddWithoutValidation("Authorization", au);
        if (from.HasValue) r.Headers.Range = new RangeHeaderValue(from, toExclusive.HasValue ? toExclusive - 1 : null);
        return r;
    }

    // ------------------------------------------------------------------ FTP
    static bool IsFtp(string url) => url.StartsWith("ftp://", StringComparison.OrdinalIgnoreCase);

    static FtpWebRequest Ftp(string url, string method)
    {
#pragma warning disable SYSLIB0014
        var r = (FtpWebRequest)WebRequest.Create(url);
#pragma warning restore SYSLIB0014
        r.Method = method;
        r.UseBinary = true;
        r.UsePassive = true;
        r.KeepAlive = false;
        r.Proxy = null;
        r.Timeout = 30000;
        r.ReadWriteTimeout = 30000;
        var u = new Uri(url);
        if (!string.IsNullOrEmpty(u.UserInfo))
        {
            var parts = u.UserInfo.Split(':', 2);
            r.Credentials = new NetworkCredential(Uri.UnescapeDataString(parts[0]), parts.Length > 1 ? Uri.UnescapeDataString(parts[1]) : "");
        }
        else r.Credentials = new NetworkCredential("anonymous", "anonymous@");
        return r;
    }

    static async Task<ProbeInfo> FtpProbeAsync(DownloadItem it)
    {
        var info = new ProbeInfo { FileName = Util.FileNameFromUrl(it.Url), FinalUrl = it.Url };
        using (var r = (FtpWebResponse)await Ftp(it.Url, WebRequestMethods.Ftp.GetFileSize).GetResponseAsync())
            info.Size = r.ContentLength;
        try
        {
            using var r = (FtpWebResponse)await Ftp(it.Url, WebRequestMethods.Ftp.GetDateTimestamp).GetResponseAsync();
            info.LastModified = r.LastModified.ToUniversalTime().ToString("yyyyMMddHHmmss");
        }
        catch (WebException) { }
        if (info.Size > 1)
        {
            try                                         // does the server continue from an offset (REST)?
            {
                var q = Ftp(it.Url, WebRequestMethods.Ftp.DownloadFile);
                q.ContentOffset = info.Size - 1;
                using var r = (FtpWebResponse)await q.GetResponseAsync();
                using var s = r.GetResponseStream();
                info.Resumable = s.ReadByte() >= 0;
                q.Abort();
            }
            catch (WebException) { info.Resumable = false; }
        }
        return info;
    }

    public static async Task<ProbeInfo> ProbeAsync(DownloadItem it, CancellationToken ct = default)
    {
        if (MegaFile.IsLink(it.Url))
        {
            it.Mega = await MegaFile.ResolveAsync(it.Url, ct);
            return new ProbeInfo { FileName = it.Mega.Name, Size = it.Mega.Size, Resumable = true, FinalUrl = it.Url };
        }
        it.Mega = null;
        if (IsFtp(it.Url)) return await FtpProbeAsync(it);
        var info = new ProbeInfo { FileName = Util.FileNameFromUrl(it.Url), FinalUrl = it.Url };
        // Ask for one byte, rather than the whole file. Consuming this small response
        // returns the socket to the pool before the first download piece starts.
        // Servers ignoring Range still use the ordinary non-resumable fallback.
        using var req = Request(it, 0, 1);
        using var resp = await client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        if (!resp.IsSuccessStatusCode)
            throw new HttpRequestException($"HTTP {(int)resp.StatusCode} {resp.ReasonPhrase}", null, resp.StatusCode);
        info.FinalUrl = resp.RequestMessage?.RequestUri?.ToString() ?? it.Url;
        info.ContentType = resp.Content.Headers.ContentType?.MediaType ?? "";
        info.LastModified = resp.Content.Headers.LastModified?.ToString("R") ?? "";
        info.ETag = resp.Headers.ETag?.Tag ?? "";
        var name = Util.FileNameFromDisposition(resp.Content.Headers.ContentDisposition?.ToString());
        if (string.IsNullOrEmpty(name))
        {
            name = Util.FileNameFromUrl(info.FinalUrl);
            if (!name.Contains('.'))
            {
                var ext = info.ContentType switch
                {
                    "image/jpeg" => ".jpg", "image/png" => ".png", "image/gif" => ".gif", "image/webp" => ".webp",
                    "video/mp4" => ".mp4", "audio/mpeg" => ".mp3", "application/pdf" => ".pdf",
                    "application/zip" => ".zip", "text/html" => ".html", _ => ""
                };
                name += ext;
            }
        }
        info.FileName = name;
        var cr = resp.Content.Headers.ContentRange;
        if (resp.StatusCode == HttpStatusCode.PartialContent && cr?.Length != null)
        {
            info.Size = cr.Length.Value;
            info.Resumable = true;
        }
        else if (resp.Content.Headers.ContentLength is long cl)
        {
            info.Size = cl;
        }
        if (info.Resumable && cr.From == 0 && cr.To == 0)
        {
            using var read = CancellationTokenSource.CreateLinkedTokenSource(ct);
            read.CancelAfter(ReadTimeout);
            await using var body = await resp.Content.ReadAsStreamAsync(read.Token);
            var one = new byte[1];
            await body.ReadExactlyAsync(one, read.Token);
            // Read the end as well: chunked responses must consume their final chunk
            // before the connection can carry the next request.
            if (await body.ReadAsync(one, read.Token) != 0)
                throw new IOException("The server returned more than the requested probe byte");
        }
        return info;
    }

    // ------------------------------------------------------------------ one download
    public static async Task RunAsync(DownloadItem it, Manager m)
    {
        if (it.Kind == "youtube") { await Youtube.RunAsync(it, m); return; }
        if (it.Kind == "media") { await MediaRunner.RunAsync(it, m); return; }
        var ct = it.Cts.Token;
        it.Status = "Connecting";
        it.Error = "";
        it.MegaQuotaLimited = false;
        it.LastTry = Util.Now();
        it.Limiter.Rate = it.SpeedLimit;
        it.ServerBusy = false;
        var auto = m.Settings.AutoConns && it.MaxConns >= 4 ? new Tuner(it) : null;
        if (auto == null) { it.ConnTarget = (int)it.MaxConns; it.ConnNote = it.MaxConns.ToString(); }
        try
        {
            await PrepareAsync(it, ct);
            if (!it.Resumable.GetValueOrDefault()) { it.ConnTarget = 1; it.ConnNote = "1 (this server allows only one)"; auto = null; }
            auto?.Reset();
            it.Status = "Downloading";
            await LoopAsync(it, m, auto, ct);
            if (it.MegaQuotaLimited) throw new MegaQuotaException();
            if (ct.IsCancellationRequested) { it.Status = "Paused"; return; }
            lock (it.Lock)
                if (it.Segments.Any(s => s.Remaining > 0))
                    throw new IOException(string.IsNullOrEmpty(it.Error) ? "Connections failed too many times" : it.Error);
            if (it.Mega != null)
            {
                it.ConnNote = "Decrypting and verifying MEGA file...";
                var cipher = it.PartPath;
                var plain = cipher + ".mega-" + Guid.NewGuid().ToString("N");
                try
                {
                    await it.Mega.DecryptAsync(cipher, plain, ct);
                    Finish(it, m, plain);
                    // A cleanup failure must not turn a verified, published file into an error.
                    try { File.Delete(cipher); } catch (IOException) { } catch (UnauthorizedAccessException) { }
                }
                finally { if (File.Exists(plain)) File.Delete(plain); }
            }
            else Finish(it, m);
        }
        catch (MegaQuotaException e)
        {
            it.MegaQuotaLimited = true;
            it.Status = "Paused";
            it.Error = e.Message;
            it.ConnNote = "MEGA quota reached";
            m.Post("quota", it);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            it.Status = "Paused";
        }
        catch (Exception e)
        {
            it.Status = "Error";
            it.Error = e is HttpRequestException h && h.StatusCode != null ? $"HTTP {(int)h.StatusCode.Value} {h.StatusCode}" : e.Message;
            m.Post("error", it);
        }
        finally
        {
            lock (it.Lock) foreach (var s in it.Segments) s.Active = false;
            it.Speed = 0;
            it.Running = false;
            m.Finished(it);
        }
    }

    static async Task PrepareAsync(DownloadItem it, CancellationToken ct)
    {
        Directory.CreateDirectory(it.SaveDir);
        bool fresh = it.Segments.Count == 0 || !File.Exists(it.PartPath);
        if (!fresh && it.Resumable == true)
        {
            var again = await ProbeAsync(it, ct);
            if (again.Size != it.Size || !again.Resumable) fresh = true;
        }
        if (fresh)
        {
            var info = await ProbeAsync(it, ct);
            it.Size = info.Size;
            it.Resumable = info.Resumable && info.Size > 0;
            it.Remote = new() { ["size"] = info.Size.ToString(), ["last_modified"] = info.LastModified, ["etag"] = info.ETag };
            using (var f = new FileStream(it.PartPath, FileMode.Create, FileAccess.Write, FileShare.ReadWrite))
                if (it.Size > 0) f.SetLength(it.Size);
            lock (it.Lock)
            {
                it.Segments.Clear();
                if (it.Resumable == true)
                {
                    long n = Math.Max(1, Math.Min(it.ConnTarget, it.Size / MinPiece));
                    long step = it.Size / n;
                    for (long i = 0; i < n; i++)
                        it.Segments.Add(new Segment(i * step, i < n - 1 ? (i + 1) * step : it.Size));
                }
                else it.Segments.Add(new Segment(0, it.Size > 0 || it.Mega != null ? it.Size : -1));
            }
        }
        else if (it.Resumable != true)
        {
            lock (it.Lock) { it.Segments.Clear(); it.Segments.Add(new Segment(0, it.Size > 0 ? it.Size : -1)); }
            using var f = new FileStream(it.PartPath, FileMode.Create, FileAccess.Write, FileShare.ReadWrite);
        }
    }

    static async Task LoopAsync(DownloadItem it, Manager m, Tuner auto, CancellationToken ct)
    {
        // One quota response stops every connection, including requests still waiting for data.
        using var transfers = CancellationTokenSource.CreateLinkedTokenSource(ct);
        ct = transfers.Token;
        var workers = new List<Task>();
        void Spawn(Segment s)
        {
            s.Active = true;
            s.Info = "Connecting...";
            workers.Add(Task.Run(() => WorkerAsync(it, s, transfers)));
        }
        List<Segment> pending;
        lock (it.Lock) pending = it.Segments.Where(s => s.Remaining > 0).ToList();
        foreach (var s in pending.Take(it.ConnTarget)) Spawn(s);
        while (!ct.IsCancellationRequested)
        {
            try { await Task.Delay(150, ct); } catch (OperationCanceledException) { break; }
            List<Segment> active, idle;
            bool unfinished;
            lock (it.Lock)
            {
                active = it.Segments.Where(s => s.Active).ToList();
                idle = it.Segments.Where(s => !s.Active && s.Remaining > 0 && s.Retries < MaxRetries).ToList();
                unfinished = it.Segments.Any(s => s.Remaining > 0);
            }
            if (!unfinished || (active.Count == 0 && idle.Count == 0)) break;
            auto?.Tune(active.Count);
            int free = it.ConnTarget - active.Count;
            foreach (var s in idle.Take(Math.Max(0, free))) { Spawn(s); free--; }
            while (it.Resumable == true && free > 0)
            {
                var n = SplitBiggest(it);
                if (n == null) break;
                Spawn(n);
                free--;
            }
            m.SaveMaybe();
        }
        try { await Task.WhenAll(workers); } catch { /* each worker reports through its segment */ }
    }

    static Segment SplitBiggest(DownloadItem it)
    {
        lock (it.Lock)
        {
            var big = it.Segments.Where(s => s.Active && s.End >= 0 && s.Remaining >= 2 * MinPiece)
                                 .OrderByDescending(s => s.Remaining).FirstOrDefault();
            if (big == null) return null;
            long mid = big.Pos + big.Remaining / 2;
            var n = new Segment(mid, big.End);
            big.End = mid;
            it.Segments.Insert(it.Segments.IndexOf(big) + 1, n);
            return n;
        }
    }

    static async Task WorkerAsync(DownloadItem it, Segment seg, CancellationTokenSource transfers)
    {
        var ct = transfers.Token;
        var buf = new byte[Chunk];
        try
        {
            while (!ct.IsCancellationRequested && seg.Remaining > 0)
            {
                if (IsFtp(it.Url))
                {
                    if (!await FtpPieceAsync(it, seg, buf, ct)) return;
                    continue;
                }
                try
                {
                    bool ranged = it.Resumable == true;
                    long requestStart = seg.Pos, requestEnd = seg.End;
                    using var req = ranged ? Request(it, requestStart, requestEnd) : Request(it, null, null);
                    using var resp = await client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
                    int code = (int)resp.StatusCode;
                    if (!resp.IsSuccessStatusCode)
                    {
                        if (it.Mega != null && code == 509)
                        {
                            it.MegaQuotaLimited = true;
                            seg.Info = "MEGA quota reached";
                            transfers.Cancel();
                            return;
                        }
                        if (code == 429 || code == 503) it.ServerBusy = true;
                        seg.Retries++;
                        seg.Info = $"Server error {code}";
                        it.Error = $"HTTP {code} {resp.ReasonPhrase}";
                        if ((code is 401 or 403 or 404 or 410) && seg.Pos == seg.Start) seg.Retries = MaxRetries;
                        if (seg.Retries >= MaxRetries || !ranged) return;
                        await Task.Delay(TimeSpan.FromSeconds(Math.Min(2 * seg.Retries, 10)), ct);
                        continue;
                    }
                    if (ranged && it.Mega == null && resp.StatusCode != HttpStatusCode.PartialContent)
                        throw new IOException("The server stopped accepting ranges");
                    if (it.Mega != null && resp.Content.Headers.ContentLength != requestEnd - requestStart)
                        throw new IOException("MEGA returned an unexpected byte range.");
                    seg.Info = "Receiving data...";
                    await using var net = await resp.Content.ReadAsStreamAsync(ct);
                    await using var fs = new FileStream(it.PartPath, FileMode.Open, FileAccess.Write, FileShare.ReadWrite, 1);
                    fs.Seek(seg.Pos, SeekOrigin.Begin);
                    while (!ct.IsCancellationRequested)
                    {
                        long room;
                        lock (it.Lock) room = seg.Remaining;
                        if (room <= 0) break;
                        int want = (int)Math.Min(buf.Length, room);
                        if (it.Limiter.Rate > 0 || Global.Rate > 0) want = Math.Min(want, 16 * 1024);
                        using var rt = CancellationTokenSource.CreateLinkedTokenSource(ct);
                        rt.CancelAfter(ReadTimeout);
                        int n = await net.ReadAsync(buf.AsMemory(0, want), rt.Token);
                        if (n == 0) break;
                        int allowed;
                        lock (it.Lock) allowed = (int)Math.Min(n, seg.Remaining);
                        if (allowed <= 0) break;
                        fs.Write(buf, 0, allowed);
                        lock (it.Lock) seg.Pos += allowed;
                        await it.Limiter.ConsumeAsync(allowed, ct);
                        await Global.ConsumeAsync(allowed, ct);
                    }
                    if (seg.End < 0)
                    {
                        lock (it.Lock) seg.End = seg.Pos;
                        it.Size = seg.Pos;
                        break;
                    }
                    if (seg.Remaining > 0 && !ct.IsCancellationRequested) throw new IOException("Connection closed early");
                }
                catch (OperationCanceledException) when (ct.IsCancellationRequested) { return; }
                catch (Exception e)
                {
                    seg.Retries++;
                    var msg = e is OperationCanceledException ? "No data for 30 seconds" : e.Message;
                    seg.Info = $"Retrying ({seg.Retries}): {msg}";
                    if (seg.Info.Length > 90) seg.Info = seg.Info[..90];
                    it.Error = msg;
                    if (seg.Retries >= MaxRetries) return;
                    if (it.Resumable != true) lock (it.Lock) seg.Pos = seg.Start;
                    try { await Task.Delay(TimeSpan.FromSeconds(Math.Min(2 * seg.Retries, 10)), ct); }
                    catch (OperationCanceledException) { return; }
                }
            }
            if (seg.Remaining <= 0) seg.Info = "Finished";
        }
        finally { seg.Active = false; }
    }

    /// <summary>One FTP piece: continue at seg.Pos (REST) and stop at the end of the piece. Returns false to give up.</summary>
    static async Task<bool> FtpPieceAsync(DownloadItem it, Segment seg, byte[] buf, CancellationToken ct)
    {
        FtpWebRequest req = null;
        try
        {
            req = Ftp(it.Url, WebRequestMethods.Ftp.DownloadFile);
            if (it.Resumable == true && seg.Pos > 0) req.ContentOffset = seg.Pos;
            else if (it.Resumable != true) lock (it.Lock) seg.Pos = seg.Start;
            using var reg = ct.Register(() => { try { req.Abort(); } catch (Exception) { } });
            using var resp = (FtpWebResponse)await req.GetResponseAsync();
            using var net = resp.GetResponseStream();
            seg.Info = "Receiving data...";
            await using var fs = new FileStream(it.PartPath, FileMode.Open, FileAccess.Write, FileShare.ReadWrite, 1);
            fs.Seek(seg.Pos, SeekOrigin.Begin);
            while (!ct.IsCancellationRequested)
            {
                long room;
                lock (it.Lock) room = seg.Remaining;
                if (room <= 0) break;
                int n = await net.ReadAsync(buf.AsMemory(0, (int)Math.Min(buf.Length, room)), ct);
                if (n == 0) break;
                int allowed;
                lock (it.Lock) allowed = (int)Math.Min(n, seg.Remaining);
                fs.Write(buf, 0, allowed);
                lock (it.Lock) seg.Pos += allowed;
                await it.Limiter.ConsumeAsync(allowed, ct);
                await Global.ConsumeAsync(allowed, ct);
            }
            try { req.Abort(); } catch (Exception) { }      // close early when the piece is done
            if (seg.End < 0) { lock (it.Lock) seg.End = seg.Pos; it.Size = seg.Pos; return true; }
            if (seg.Remaining > 0 && !ct.IsCancellationRequested) throw new IOException("Connection closed early");
            return true;
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { return false; }
        catch (WebException e) when (e.Response is FtpWebResponse fr && (int)fr.StatusCode == 550)
        {
            it.Error = "FTP server: 550 file not found or not allowed";
            seg.Retries = MaxRetries;
            return false;
        }
        catch (Exception e)
        {
            if (ct.IsCancellationRequested) return false;
            seg.Retries++;
            seg.Info = $"Retrying ({seg.Retries}): {e.Message}";
            it.Error = e.Message;
            if (seg.Retries >= MaxRetries) return false;
            try { await Task.Delay(TimeSpan.FromSeconds(Math.Min(2 * seg.Retries, 10)), ct); } catch (OperationCanceledException) { return false; }
            return true;
        }
    }

    static void Finish(DownloadItem it, Manager m, string source = null)
    {
        source ??= it.PartPath;
        var target = it.Path;
        if (File.Exists(target))
        {
            if (it.ReplaceExisting)                     // a newer version from the synchronization queue
            {
                try { File.Delete(target); }
                catch (IOException) { target = Util.UniquePath(target); it.FileName = System.IO.Path.GetFileName(target); }
                catch (UnauthorizedAccessException) { target = Util.UniquePath(target); it.FileName = System.IO.Path.GetFileName(target); }
            }
            else
            {
                target = Util.UniquePath(target);
                it.FileName = System.IO.Path.GetFileName(target);
            }
        }
        File.Move(source, target);
        it.ReplaceExisting = false;
        it.Size = new FileInfo(target).Length;
        lock (it.Lock) it.Segments.Clear();
        m.AfterDownload(it);
        it.Status = "Complete";
        it.CompletedAt = Util.Now();
        it.Error = "";
        m.Post("complete", it);
    }

    /// <summary>Automatic connections: more while it helps, fewer when the server is busy.</summary>
    class Tuner
    {
        readonly DownloadItem it;
        double t, best = -1;
        long bytes;
        int bestN;
        bool settled, warm = true;
        double busyT;

        public Tuner(DownloadItem item)
        {
            it = item;
            it.MaxConns = Math.Max(it.MaxConns, AutoCap);
            it.ConnTarget = (int)Math.Min(8, it.MaxConns);
            bestN = it.ConnTarget;
            it.ConnNote = $"{it.ConnTarget} (automatic - finding the best number)";
        }

        static double Now => Environment.TickCount64 / 1000.0;

        public void Reset() { t = Now; bytes = it.Downloaded; warm = true; }

        public void Tune(int active)
        {
            double now = Now;
            if (it.ServerBusy)
            {
                it.ServerBusy = false;
                if (now - busyT > 1.0)
                {
                    busyT = now;
                    it.ConnTarget = Math.Max(1, Math.Min(it.ConnTarget, active) - 2);
                    settled = true;
                    it.ConnNote = $"{it.ConnTarget} (automatic - the server asked for fewer)";
                }
                return;
            }
            if (settled || now - t < 1.5 || active < it.ConnTarget) return;
            long d = it.Downloaded;
            double speed = (d - bytes) / (now - t);
            t = now; bytes = d;
            if (warm) { warm = false; return; }
            if (best < 0 || speed > best * 1.10)
            {
                best = speed; bestN = it.ConnTarget;
                if (it.ConnTarget < it.MaxConns)
                {
                    it.ConnTarget = (int)Math.Min(it.MaxConns, it.ConnTarget + 2);
                    it.ConnNote = $"{it.ConnTarget} (automatic - trying more)";
                    warm = true;
                    return;
                }
            }
            else it.ConnTarget = bestN;
            settled = true;
            it.ConnNote = $"{it.ConnTarget} (automatic - best for this server)";
        }
    }
}
