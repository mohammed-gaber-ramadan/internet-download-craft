using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

/// <summary>Formatting, categories and file-name helpers (same rules as the classic version).</summary>
public static class Util
{
    public static readonly string[] Categories = { "Compressed", "Documents", "Images", "Music", "Programs", "Video", "General" };

    static readonly Dictionary<string, string> Ext = new(StringComparer.OrdinalIgnoreCase);

    static Util()
    {
        var map = new Dictionary<string, string>
        {
            ["Compressed"] = "zip rar r00 r01 arj gz tgz sit sitx sea ace bz2 7z xz tar lz lzma zst cab iso img dmg",
            ["Documents"] = "doc docx pdf ppt pptx pps ppsx xls xlsx txt rtf odt ods odp epub csv md chm djvu",
            ["Images"] = "jpg jpeg jpe jfif png gif bmp webp tif tiff svg ico heic heif avif psd raw cr2 nef arw dng",
            ["Music"] = "mp3 wav wma mpa ram ra aac aif aiff m4a flac ogg opus mid midi",
            ["Programs"] = "exe msi msix appx apk jar bat cmd deb rpm pkg run bin",
            ["Video"] = "avi mpg mpe mpeg asf wmv mov qt rm rmvb mp4 flv m4v webm ogv mkv ts 3gp vob m2ts m3u8 mpd",
        };
        foreach (var (cat, exts) in map)
            foreach (var e in exts.Split(' ', StringSplitOptions.RemoveEmptyEntries))
                Ext[e] = cat;
    }

    public static IEnumerable<string> DownloadableExtensions => Ext.Keys;

    public static string ExtOf(string name)
    {
        var b = name.Split('/').Last();
        int q = b.IndexOf('?');
        if (q >= 0) b = b[..q];
        int i = b.LastIndexOf('.');
        return i > 0 ? b[(i + 1)..].ToLowerInvariant() : "";
    }

    public static string CategoryFor(string name) => Ext.TryGetValue(ExtOf(name), out var c) ? c : "General";

    public static string Size(long n, string unknown = "Unknown")
    {
        if (n < 0) return unknown;
        if (n < 1024) return $"{n} Bytes";
        double v = n;
        foreach (var u in new[] { "KB", "MB", "GB", "TB" })
        {
            v /= 1024.0;
            if (v < 1024 || u == "TB")
                return u == "KB" ? $"{v:0.00} KB" : (v < 100 ? $"{v:0.000} {u}" : $"{v:0.00} {u}");
        }
        return $"{v:0.00} TB";
    }

    public static string Rate(double bps)
    {
        if (bps <= 0) return "";
        return bps < 1024 * 1024 ? $"{bps / 1024:0.00} KB/sec" : $"{bps / (1024 * 1024):0.000} MB/sec";
    }

    public static string Eta(double? seconds)
    {
        if (seconds == null || seconds < 0 || double.IsInfinity(seconds.Value)) return "";
        long s = (long)(seconds.Value + 0.5);
        if (s < 60) return $"{s} sec";
        long m = s / 60; s %= 60;
        if (m < 60) return $"{m} min {s} sec";
        long h = m / 60; m %= 60;
        if (h < 24) return $"{h} hr {m} min";
        return $"{h / 24} day(s) {h % 24} hr";
    }

    public static string Date(double unix)
    {
        if (unix <= 0) return "";
        return DateTimeOffset.FromUnixTimeMilliseconds((long)(unix * 1000)).LocalDateTime.ToString("MMM dd hh:mm:ss tt");
    }

    public static double Now() => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;

    static readonly Regex Bad = new(@"[<>:""/\\|?*\x00-\x1f]");

    public static string SafeFileName(string name)
    {
        name = Bad.Replace(name ?? "", "_").Trim().Trim('.');
        if (name.Length > 200) name = name[..200];
        return name.Length == 0 ? "download" : name;
    }

    public static string FileNameFromUrl(string url)
    {
        try
        {
            var u = new Uri(url);
            var b = Uri.UnescapeDataString(u.AbsolutePath.Split('/').Last());
            return b.Length > 0 ? SafeFileName(b) : "index.html";
        }
        catch (UriFormatException) { return "download"; }
    }

    public static string FileNameFromDisposition(string value)
    {
        if (string.IsNullOrEmpty(value)) return null;
        var m = Regex.Match(value, @"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", RegexOptions.IgnoreCase);
        if (m.Success) return SafeFileName(Uri.UnescapeDataString(m.Groups[2].Value.Trim().Trim('"')));
        m = Regex.Match(value, "filename\\s*=\\s*\"([^\"]+)\"", RegexOptions.IgnoreCase);
        if (!m.Success) m = Regex.Match(value, @"filename\s*=\s*([^;]+)", RegexOptions.IgnoreCase);
        return m.Success ? SafeFileName(m.Groups[1].Value.Trim()) : null;
    }

    public static string UniquePath(string path, ISet<string> taken = null)
    {
        bool Free(string p) => !File.Exists(p) && !File.Exists(p + ".dcpart") && (taken == null || !taken.Contains(p));
        if (Free(path)) return path;
        var dir = Path.GetDirectoryName(path) ?? "";
        var stem = Path.GetFileNameWithoutExtension(path);
        var ext = Path.GetExtension(path);
        for (int i = 1; ; i++)
        {
            var c = Path.Combine(dir, $"{stem}_{i}{ext}");
            if (Free(c)) return c;
        }
    }

    public static bool LooksLikeUrl(string text)
    {
        if (string.IsNullOrWhiteSpace(text)) return false;
        text = text.Trim();
        if (text.Contains('\n') || text.Contains(' ') || text.Length > 4000) return false;
        return Regex.IsMatch(text, @"^(https?|ftp)://[^\s/$.?#].[^\s]*$", RegexOptions.IgnoreCase);
    }

    public static string HostOf(string url)
    {
        try { var h = new Uri(url).Host; return h.StartsWith("www.") ? h[4..] : h; }
        catch (UriFormatException) { return ""; }
    }

    public static string DefaultDownloadRoot() =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads");

    public static bool Portable => File.Exists(Path.Combine(AppContext.BaseDirectory, "portable.flag"));

    public static string DataDir() =>
        Environment.GetEnvironmentVariable("DOWNLOADCRAFT_DATA_DIR") is string dir && !string.IsNullOrWhiteSpace(dir)
            ? Path.GetFullPath(dir)
            : Portable ? Path.Combine(AppContext.BaseDirectory, "Data")
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "DownloadCraft");
}
