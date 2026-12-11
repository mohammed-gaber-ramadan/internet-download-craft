using System.Text;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

/// <summary>Video sites whose pages the bundled extractor reads. Only these hosts are ever looked up:
/// a page or extension can't make the app fetch anything else. Keep in step with the browser
/// extension's SITES table (tests/sites_test checks both).</summary>
public static class Sites
{
    public record Site(string Name, string[] Domains, bool AudioOnly = false);

    public static readonly Site[] All =
    {
        new("YouTube", new[] { "youtube.com", "youtu.be" }),
        new("Instagram", new[] { "instagram.com" }),
        new("Facebook", new[] { "facebook.com", "fb.watch", "fb.com" }),
        new("X (Twitter)", new[] { "x.com", "twitter.com" }),
        new("TikTok", new[] { "tiktok.com" }),
        new("Vimeo", new[] { "vimeo.com" }),
        new("Reddit", new[] { "reddit.com", "redd.it" }),
        new("Dailymotion", new[] { "dailymotion.com", "dai.ly" }),
        new("Twitch", new[] { "twitch.tv" }),
        new("SoundCloud", new[] { "soundcloud.com" }, true),
        new("Pinterest", new[] { "pinterest.com", "pin.it" }),
        new("Tumblr", new[] { "tumblr.com" }),
        new("Bilibili", new[] { "bilibili.com", "bilibili.tv", "b23.tv" }),
        new("Streamable", new[] { "streamable.com" }),
        new("Rumble", new[] { "rumble.com" }),
        new("Bluesky", new[] { "bsky.app" }),
        new("Kick", new[] { "kick.com" }),
        new("VK", new[] { "vk.com", "vkvideo.ru" }),
        new("OK.ru", new[] { "ok.ru" }),
        new("Imgur", new[] { "imgur.com" }),
        new("9GAG", new[] { "9gag.com" }),
        new("Odysee", new[] { "odysee.com" }),
        new("Mixcloud", new[] { "mixcloud.com" }, true),
        new("Bandcamp", new[] { "bandcamp.com" }, true),
        new("TED", new[] { "ted.com" }),
        new("Loom", new[] { "loom.com" }),
        new("RedGifs", new[] { "redgifs.com" }),
    };

    /// <summary>The site and its matching domain for a host name; lookalikes (x.com.evil) never match.</summary>
    public static (Site Site, string Domain) Find(string host)
    {
        host = (host ?? "").ToLowerInvariant().TrimEnd('.');
        foreach (var s in All)
            foreach (var d in s.Domains)
                if (host == d || host.EndsWith("." + d)) return (s, d);
        return (null, null);
    }

    static readonly Regex Tracking = new("^(utm_.*|fbclid|gclid|igsh|igshid|mibextid|ref_src|ref_url|si|share_id|_r|_t|is_from_webapp|sender_device|web_id)$",
        RegexOptions.IgnoreCase);

    /// <summary>Canonical https address on a supported site, or null. YouTube keeps its strict single-video rules.</summary>
    public static (Site Site, string Url)? Clean(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var u) || u.Scheme != "https" || !u.IsDefaultPort || u.UserInfo.Length > 0) return null;
        var (site, domain) = Find(u.Host);
        if (site == null) return null;
        if (site.Name == "YouTube") return Youtube.CleanUrl(value) is string yt ? (site, yt) : null;
        var path = u.AbsolutePath;
        if (path.Length <= 1) return null; // a home page is not a video
        if (path.Length > 1000 || u.Query.Length > 2000 || path.Contains("..")) return null;
        var host = u.Host.ToLowerInvariant();
        if (domain == "twitter.com") host = host == "twitter.com" || host.StartsWith("www.") || host.StartsWith("mobile.") ? "x.com" : host;
        else if (domain == "x.com" && host.StartsWith("mobile.")) host = "x.com";
        string query = "";
        if (domain is not ("x.com" or "twitter.com") && u.Query.Length > 1)
        {
            var keep = u.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries)
                .Where(p => !Tracking.IsMatch(Uri.UnescapeDataString(p.Split('=')[0])));
            var joined = string.Join("&", keep);
            if (joined.Length > 0) query = "?" + joined;
        }
        return (site, "https://" + host + path + query);
    }

    /// <summary>Names of the non-YouTube sites, for the extension's "app supports this site" check.</summary>
    public static string[] Names => All.Select(s => s.Name).ToArray();

    /// <summary>A Netscape cookie file for the extractor, built from the browser's Cookie header for this site.
    /// Values with control characters are skipped. Returns null when there is nothing to write.</summary>
    public static string CookieFile(string url, string cookieHeader)
    {
        if (string.IsNullOrWhiteSpace(cookieHeader) || !Uri.TryCreate(url, UriKind.Absolute, out var u)) return null;
        var (_, domain) = Find(u.Host);
        if (domain == null) return null;
        if (domain == "twitter.com") domain = "x.com";
        var expires = DateTimeOffset.UtcNow.AddDays(1).ToUnixTimeSeconds();
        var sb = new StringBuilder("# Netscape HTTP Cookie File\n");
        int n = 0;
        foreach (var part in cookieHeader.Split(';'))
        {
            int i = part.IndexOf('=');
            if (i <= 0) continue;
            string name = part[..i].Trim(), value = part[(i + 1)..].Trim();
            if (name.Length == 0 || (name + value).Any(c => c < 0x20 || c == 0x7f)) continue;
            sb.Append('.').Append(domain).Append("\tTRUE\t/\tTRUE\t").Append(expires).Append('\t').Append(name).Append('\t').Append(value).Append('\n');
            n++;
        }
        return n > 0 ? sb.ToString() : null;
    }

    public static string CleanAgent(string ua)
    {
        ua = (ua ?? "").Trim();
        return ua.Length is > 0 and <= 600 && !ua.Any(c => c < 0x20 || c == 0x7f) ? ua : "";
    }
}
