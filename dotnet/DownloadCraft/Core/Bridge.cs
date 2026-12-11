using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace DownloadCraft.Core;

/// <summary>
/// Local connection for the browser extension (same protocol as the classic version): 127.0.0.1 only;
/// requests are accepted only from browser extensions (or local programs that send no Origin), never
/// from web pages; the Host header is checked against DNS-rebinding tricks.
/// </summary>
public class Bridge
{
    public const int Port = 47614;
    static readonly string[] ExtSchemes = { "chrome-extension://", "moz-extension://", "extension://", "ms-browser-extension://" };
    readonly Action<string, JsonObject> onRequest;
    readonly Func<bool> videoButton;
    readonly int port;
    readonly YoutubeBridge youtube;
    TcpListener listener;
    public readonly Dictionary<string, double> Contacts = new();

    public Bridge(Action<string, JsonObject> onRequest, Func<bool> videoButton, int port = Port)
    {
        this.onRequest = onRequest;
        youtube = new YoutubeBridge(onRequest);
        this.videoButton = videoButton;
        this.port = port;
    }

    public bool Start()
    {
        try
        {
            listener = new TcpListener(IPAddress.Loopback, port);
            listener.Server.ExclusiveAddressUse = true;
            listener.Start();
        }
        catch (SocketException) { listener = null; return false; }
        _ = Task.Run(AcceptLoop);
        return true;
    }

    public void Stop() { youtube.Stop(); try { listener?.Stop(); } catch (SocketException) { } listener = null; }

    async Task AcceptLoop()
    {
        while (listener != null)
        {
            TcpClient c;
            try { c = await listener.AcceptTcpClientAsync(); }
            catch (Exception) { return; }
            _ = Task.Run(() => Handle(c));
        }
    }

    static string Browser(string ua, string origin)
    {
        ua ??= "";
        if ((origin ?? "").StartsWith("moz-extension://") || ua.Contains("Firefox/")) return "Firefox";
        if (ua.Contains("Edg/")) return "Edge";
        if (ua.Contains("OPR/")) return "Opera";
        if (ua.Contains("Chrome/")) return "Chrome";
        return "Browser";
    }

    async Task Handle(TcpClient c)
    {
        using (c)
        {
            c.ReceiveTimeout = 5000;
            var s = c.GetStream();
            try
            {
                var head = new StringBuilder();
                var one = new byte[1];
                while (head.Length < 16384)
                {
                    int n = await s.ReadAsync(one);
                    if (n == 0) return;
                    head.Append((char)one[0]);
                    if (head.Length >= 4 && head.ToString(head.Length - 4, 4) == "\r\n\r\n") break;
                }
                var lines = head.ToString().Split("\r\n");
                var first = lines[0].Split(' ');
                if (first.Length < 2) return;
                string method = first[0], path = first[1].Split('?')[0];
                var h = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                foreach (var l in lines.Skip(1))
                {
                    int i = l.IndexOf(':');
                    if (i > 0) h[l[..i].Trim()] = l[(i + 1)..].Trim();
                }
                h.TryGetValue("Origin", out var origin);
                h.TryGetValue("User-Agent", out var ua);
                string host = h.TryGetValue("Host", out var hv) ? hv.ToLowerInvariant() : "";
                bool ok = (host == $"127.0.0.1:{port}" || host == $"localhost:{port}") &&
                          (origin == null || ExtSchemes.Any(e => origin.StartsWith(e)));
                if (!ok) { await Send(s, 403, new JsonObject { ["ok"] = false, ["error"] = "not allowed" }, null); return; }
                if (method == "OPTIONS") { await Send(s, 204, null, origin); return; }
                if (method == "GET" && path == "/ping")
                {
                    lock (Contacts) Contacts[Browser(ua, origin)] = Util.Now();
                    var types = new JsonArray();
                    foreach (var e in Util.DownloadableExtensions.Where(e => e != "m3u8" && e != "mpd").OrderBy(x => x)) types.Add(e);
                    await Send(s, 200, new JsonObject
                    {
                        ["ok"] = true, ["app"] = "Download Craft", ["version"] = AppInfo.Version, ["types"] = types,
                        ["videoButton"] = videoButton(),
                        ["megaFiles"] = true,
                        ["youtubeFormats"] = true,
                        ["siteFormats"] = true,
                        ["sites"] = new JsonArray(Sites.Names.Select(n => (JsonNode)n).ToArray()),
                    }, origin);
                    return;
                }
                if (method != "POST" || path is not ("/download" or "/batch" or "/media" or "/youtube/formats" or "/youtube/download" or "/youtube/result" or "/youtube/cancel"))
                { await Send(s, 404, new JsonObject { ["ok"] = false }, origin); return; }
                if (!(h.TryGetValue("Content-Type", out var ctype) && ctype.Contains("json")))
                { await Send(s, 415, new JsonObject { ["ok"] = false, ["error"] = "send JSON" }, origin); return; }
                int len = h.TryGetValue("Content-Length", out var lv) && int.TryParse(lv, out var li) ? li : 0;
                if (len <= 0 || len > 4 * 1024 * 1024) { await Send(s, 413, new JsonObject { ["ok"] = false }, origin); return; }
                var body = new byte[len];
                int got = 0;
                while (got < len) { int n = await s.ReadAsync(body.AsMemory(got, len - got)); if (n == 0) break; got += n; }
                JsonObject data;
                try { data = JsonNode.Parse(Encoding.UTF8.GetString(body, 0, got)) as JsonObject; }
                catch (JsonException) { data = null; }
                if (path.StartsWith("/youtube/"))
                {
                    if (data == null) { await Send(s, 400, new JsonObject { ["ok"] = false, ["error"] = "Invalid request." }, origin); return; }
                    await Send(s, 200, await youtube.RequestAsync(path, data), origin);
                    return;
                }
                var kind = path.Trim('/');
                var clean = Validate(kind, data);
                if (clean == null) { await Send(s, 400, new JsonObject { ["ok"] = false, ["error"] = "no usable address" }, origin); return; }
                var browser = Browser((string)clean["userAgent"], origin);
                lock (Contacts) Contacts[browser] = Util.Now();
                clean["browser"] = browser;
                onRequest(kind, clean);
                await Send(s, 200, new JsonObject { ["ok"] = true }, origin);
            }
            catch (Exception) { /* a broken request is simply dropped */ }
        }
    }

    static string GoodUrl(JsonNode n)
    {
        var u = (n as JsonValue)?.TryGetValue<string>(out var v) == true ? v.Trim() : null;
        if (u == null || u.Length > 8000) return null;
        return Uri.TryCreate(u, UriKind.Absolute, out var uri) && uri.Scheme is "http" or "https" or "ftp" ? u : null;
    }

    static string Str(JsonObject d, string k, int max)
    {
        var v = (d[k] as JsonValue)?.TryGetValue<string>(out var s) == true ? s : "";
        return v.Length > max ? v[..max] : v;
    }

    public static JsonObject Validate(string kind, JsonObject d)
    {
        if (d == null) return null;
        var o = new JsonObject
        {
            ["referrer"] = GoodUrl(d["referrer"]) ?? "", ["cookies"] = Str(d, "cookies", 16000),
            ["userAgent"] = Str(d, "userAgent", 600), ["pageTitle"] = Str(d, "pageTitle", 300),
        };
        if (kind is "download" or "media")
        {
            var url = GoodUrl(d["url"]);
            if (url == null) return null;
            o["url"] = url;
            o["filename"] = Str(d, "filename", 250).Length > 0 ? Util.SafeFileName(Str(d, "filename", 250)) : "";
            o["kind"] = Str(d, "kind", 10);
            o["mime"] = Str(d, "mime", 80);
            if (kind == "media" && (string)o["kind"] is not ("hls" or "dash" or "file")) return null;
            return o;
        }
        var urls = new JsonArray();
        var seen = new HashSet<string>();
        foreach (var x in (d["urls"] as JsonArray ?? new JsonArray()).Take(5000))
        {
            var u = GoodUrl(x);
            if (u != null && seen.Add(u)) urls.Add(u);
        }
        if (urls.Count == 0) return null;
        o["urls"] = urls;
        return o;
    }

    static async Task Send(NetworkStream s, int code, JsonObject obj, string origin)
    {
        var body = obj == null ? Array.Empty<byte>() : Encoding.UTF8.GetBytes(obj.ToJsonString());
        var sb = new StringBuilder();
        sb.Append($"HTTP/1.1 {code} {(code == 200 ? "OK" : "Status")}\r\nContent-Type: application/json\r\n");
        sb.Append($"Content-Length: {body.Length}\r\nCache-Control: no-store\r\nConnection: close\r\n");
        if (origin != null && ExtSchemes.Any(e => origin.StartsWith(e)))
            sb.Append($"Access-Control-Allow-Origin: {origin}\r\nVary: Origin\r\nAccess-Control-Allow-Methods: GET, POST\r\nAccess-Control-Allow-Headers: Content-Type\r\n");
        sb.Append("\r\n");
        await s.WriteAsync(Encoding.ASCII.GetBytes(sb.ToString()));
        if (body.Length > 0) await s.WriteAsync(body);
    }
}

/// <summary>One active native product instance on 47615, separate from the browser bridge on 47614.
/// Retiring Python/3.2 uses 47613 and must not intercept native launches.</summary>
public class SingleInstance
{
    public const int Port = 47615;
    readonly int port;
    TcpListener listener;
    readonly Action<string> onMessage;

    public SingleInstance(Action<string> onMessage, int port = Port) { this.onMessage = onMessage; this.port = port; }

    public bool Start()
    {
        try
        {
            listener = new TcpListener(IPAddress.Loopback, port);
            listener.Server.ExclusiveAddressUse = true;
            listener.Start();
        }
        catch (SocketException) { listener = null; return false; }
        _ = Task.Run(async () =>
        {
            while (listener != null)
            {
                try
                {
                    using var c = await listener.AcceptTcpClientAsync();
                    var s = c.GetStream();
                    var buf = new byte[65536];
                    int n = await s.ReadAsync(buf);
                    var msg = Encoding.UTF8.GetString(buf, 0, n).Trim();
                    if (msg.StartsWith("DCRAFT ")) { onMessage(msg[7..]); await s.WriteAsync("ok"u8.ToArray()); }
                }
                catch (Exception) { if (listener == null) return; }
            }
        });
        return true;
    }

    public void Stop() { try { listener?.Stop(); } catch (SocketException) { } listener = null; }

    public static bool HandOver(string message, int port = Port)
    {
        try
        {
            using var c = new TcpClient();
            if (!c.ConnectAsync(IPAddress.Loopback, port).Wait(1500)) return false;
            var s = c.GetStream();
            s.Write(Encoding.UTF8.GetBytes("DCRAFT " + message));
            s.ReadTimeout = 2000;
            var buf = new byte[16];
            return s.Read(buf) == 2;
        }
        catch (Exception) { return false; }
    }
}

public static class AppInfo
{
    public const string Name = "Download Craft";
    public static string Version => "3.4.0";
}
