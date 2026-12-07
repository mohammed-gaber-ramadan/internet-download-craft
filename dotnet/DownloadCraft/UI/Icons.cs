using System.Reflection;

namespace DownloadCraft.UI;

/// <summary>The app's code-drawn icons (exported by dotnet/tools/export_assets.py), sized for the screen.</summary>
public static class Icons
{
    static readonly Dictionary<string, Image> cache = new();
    public static float Scale = 1f;

    static Image Load(string name)
    {
        if (cache.TryGetValue(name, out var img)) return img;
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("DownloadCraft.Assets." + name);
        img = s == null ? new Bitmap(1, 1) : new Bitmap(Image.FromStream(s));
        cache[name] = img;
        return img;
    }

    static Image Sized(Image src, int px)
    {
        if (src.Width == px) return src;
        var b = new Bitmap(px, px);
        using var g = Graphics.FromImage(b);
        g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
        g.DrawImage(src, 0, 0, px, px);
        return b;
    }

    public static int ToolbarPx => (int)Math.Round(32 * Scale);
    public static int SmallPx => (int)Math.Round(16 * Scale);

    public static Image Toolbar(string key)
    {
        var k = $"tb:{key}:{ToolbarPx}";
        if (cache.TryGetValue(k, out var img)) return img;
        img = Sized(Load($"tb_{key}_{(ToolbarPx > 36 ? 48 : 32)}.png"), ToolbarPx);
        cache[k] = img;
        return img;
    }

    public static Image Small(string key)
    {
        var k = $"sm:{key}:{SmallPx}";
        if (cache.TryGetValue(k, out var img)) return img;
        int src = SmallPx <= 18 ? 16 : SmallPx <= 26 ? 24 : 32;
        img = Sized(Load($"sm_{key}_{src}.png"), SmallPx);
        cache[k] = img;
        return img;
    }

    public static Icon App()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("DownloadCraft.Assets.app.ico");
        return s == null ? SystemIcons.Application : new Icon(s);
    }
}
