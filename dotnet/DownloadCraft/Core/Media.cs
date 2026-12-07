using System.Buffers.Binary;
using System.Diagnostics;
using System.Globalization;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Xml.Linq;

namespace DownloadCraft.Core;

public class MediaException : Exception { public MediaException(string m) : base(m) { } }

public class Quality
{
    public string Label = "";
    public int Height;
    public string Resolution = "";
    public long Bandwidth;
    public long EstSize = -1;
    public MediaTrack Video;
    public string AudioGroup;
    public string SubtitleGroup;
}

public class AudioChoice
{
    public string Label = "", Group = "";
    public bool Default;
    public MediaTrack Track;
    public long Bandwidth;
}

public class SubtitleChoice
{
    public string Label = "", Group = "";
    public MediaTrack Track;
}

public class MediaInfo
{
    public string Kind = "", Url = "", Container = "mp4";
    public double Duration;
    public List<Quality> Qualities = new();
    public List<AudioChoice> Audios = new();
    public List<SubtitleChoice> Subtitles = new();
}

/// <summary>
/// Streaming video (HLS .m3u8 and DASH .mpd): lists the qualities, downloads the pieces over many
/// connections with resume, decrypts AES-128 streams (keys the stream itself publishes) and joins the
/// pieces into one file (ffmpeg when installed, or the built-in fragmented-MP4 joiner). Protected (DRM)
/// videos and live broadcasts are refused.
/// </summary>
public static class Media
{
    public const string DrmMessage = "This video is protected (DRM). Download Craft does not download protected videos.";
    const string LiveMessage = "This is a live stream. Recording live streams is not supported yet.";

    // ------------------------------------------------------------------ networking
    public static async Task<(byte[] Data, string Final, string Type)> FetchAsync(string url, Dictionary<string, string> headers,
        string referer, long[] range = null, CancellationToken ct = default)
    {
        var it = new DownloadItem { Url = url, Referer = referer ?? "", Headers = headers ?? new() };
        using var req = Engine.Request(it, range == null ? null : range[1], range == null ? null : range[1] + range[0]);
        if (!string.IsNullOrEmpty(referer) && Uri.TryCreate(referer, UriKind.Absolute, out var r))
            req.Headers.TryAddWithoutValidation("Origin", $"{r.Scheme}://{r.Authority}");
        using var resp = await Engine.Client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        if (!resp.IsSuccessStatusCode) throw new HttpRequestException($"HTTP {(int)resp.StatusCode} {resp.ReasonPhrase}");
        var data = await resp.Content.ReadAsByteArrayAsync(ct);
        return (data, resp.RequestMessage?.RequestUri?.ToString() ?? url, resp.Content.Headers.ContentType?.MediaType ?? "");
    }

    static string Join(string baseUrl, string rel) => new Uri(new Uri(baseUrl), rel.Trim()).ToString();

    // ------------------------------------------------------------------ HLS
    public class Playlist
    {
        public bool Master, Endlist, Drm, Fmp4;
        public double Duration;
        public List<(string Url, long Bandwidth, string Resolution, string Audio, string Subtitles)> Variants = new();
        public List<(string Group, string Name, string Language, bool Default, string Url)> Audio = new();
        public List<MediaPiece> Segments = new();
        public MediaPiece Map;
        public bool Discontinuity;
        public List<(string Group, string Name, string Language, string Url)> Subtitles = new();
    }

    static Dictionary<string, string> Attrs(string s)
    {
        var d = new Dictionary<string, string>();
        foreach (Match m in Regex.Matches(s, "([A-Z0-9-]+)=(\"[^\"]*\"|[^,]*)")) d[m.Groups[1].Value] = m.Groups[2].Value.Trim('"');
        return d;
    }

    public static Playlist ParseM3u8(string text, string baseUrl)
    {
        var lines = text.Replace("\r", "").Split('\n').Select(l => l.Trim()).ToList();
        if (lines.Count == 0 || !lines[0].TrimStart('\ufeff').StartsWith("#EXTM3U")) throw new MediaException("This address is not a video stream playlist.");
        var p = new Playlist();
        Dictionary<string, string> pending = null;
        (string Uri, string Iv)? key = null;
        long seq = 0, brNext = 0;
        long[] byterange = null;
        double dur = 0;
        foreach (var ln in lines.Skip(1))
        {
            if (ln.Length == 0) continue;
            string Rest() => ln[(ln.IndexOf(':') + 1)..];
            if (ln.StartsWith("#EXT-X-STREAM-INF:")) { pending = Attrs(Rest()); p.Master = true; }
            else if (ln.StartsWith("#EXT-X-MEDIA:"))
            {
                var a = Attrs(Rest());
                if (a.GetValueOrDefault("TYPE") == "SUBTITLES" && a.TryGetValue("URI", out var subtitleUri))
                    p.Subtitles.Add((a.GetValueOrDefault("GROUP-ID", ""), a.GetValueOrDefault("NAME", "Subtitles"),
                                     a.GetValueOrDefault("LANGUAGE", ""), Join(baseUrl, subtitleUri)));
                if (a.GetValueOrDefault("TYPE") == "AUDIO")
                    p.Audio.Add((a.GetValueOrDefault("GROUP-ID", ""), a.GetValueOrDefault("NAME", "Audio"), a.GetValueOrDefault("LANGUAGE", ""),
                                 a.GetValueOrDefault("DEFAULT") == "YES", a.TryGetValue("URI", out var u) ? Join(baseUrl, u) : null));
            }
            else if (ln == "#EXT-X-DISCONTINUITY") p.Discontinuity = true;
            else if (ln.StartsWith("#EXT-X-MEDIA-SEQUENCE:")) long.TryParse(Rest(), out seq);
            else if (ln.StartsWith("#EXT-X-KEY:") || ln.StartsWith("#EXT-X-SESSION-KEY:"))
            {
                var a = Attrs(Rest());
                var method = a.GetValueOrDefault("METHOD", "NONE");
                var fmt = a.GetValueOrDefault("KEYFORMAT", "identity");
                if (method.StartsWith("SAMPLE-AES") || (method != "NONE" && fmt != "identity")) p.Drm = true;
                if (ln.StartsWith("#EXT-X-KEY:"))
                    key = method == "NONE" ? null : (Join(baseUrl, a.GetValueOrDefault("URI", "")), a.GetValueOrDefault("IV"));
            }
            else if (ln.StartsWith("#EXT-X-MAP:"))
            {
                var a = Attrs(Rest());
                long[] r = null;
                if (a.TryGetValue("BYTERANGE", out var br)) { var x = br.Split('@'); r = new[] { long.Parse(x[0]), x.Length > 1 ? long.Parse(x[1]) : 0 }; }
                p.Map = new MediaPiece { Url = Join(baseUrl, a["URI"]), Range = r };
                p.Fmp4 = true;
            }
            else if (ln.StartsWith("#EXTINF:"))
                double.TryParse(Rest().Split(',')[0], NumberStyles.Float, CultureInfo.InvariantCulture, out dur);
            else if (ln.StartsWith("#EXT-X-BYTERANGE:"))
            {
                var x = Rest().Split('@');
                long n = long.Parse(x[0]), off = x.Length > 1 ? long.Parse(x[1]) : brNext;
                byterange = new[] { n, off };
                brNext = off + n;
            }
            else if (ln.StartsWith("#EXT-X-ENDLIST") || ln == "#EXT-X-PLAYLIST-TYPE:VOD") p.Endlist = true;
            else if (!ln.StartsWith("#"))
            {
                var url = Join(baseUrl, ln);
                if (pending != null)
                {
                    long bw = long.TryParse(pending.GetValueOrDefault("AVERAGE-BANDWIDTH") ?? pending.GetValueOrDefault("BANDWIDTH"), out var b) ? b : 0;
                    p.Variants.Add((url, bw, pending.GetValueOrDefault("RESOLUTION", ""), pending.GetValueOrDefault("AUDIO"), pending.GetValueOrDefault("SUBTITLES")));
                    pending = null;
                }
                else
                {
                    var piece = new MediaPiece { Url = url, Range = byterange };
                    if (key != null)
                    {
                        piece.KeyUri = key.Value.Uri;
                        var iv = key.Value.Iv;
                        piece.KeyIv = iv != null && iv.StartsWith("0x", StringComparison.OrdinalIgnoreCase) ? iv[2..] : seq.ToString("x32");
                    }
                    var path = url.Split('?')[0].ToLowerInvariant();
                    if (path.EndsWith(".m4s") || path.EndsWith(".mp4") || path.EndsWith(".cmfv") || path.EndsWith(".cmfa")) p.Fmp4 = true;
                    p.Segments.Add(piece);
                    p.Duration += dur;
                    seq++;
                    dur = 0;
                    byterange = null;
                }
            }
        }
        return p;
    }

    // ------------------------------------------------------------------ DASH
    class Rep
    {
        public string Id = "", Codecs = "", Mime = "", Lang = "", Single;
        public long Bandwidth;
        public int Width, Height;
        public MediaPiece Init;
        public List<MediaPiece> Segments = new();
    }

    static double IsoDuration(string s)
    {
        if (string.IsNullOrEmpty(s)) return 0;
        var m = Regex.Match(s, @"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?");
        if (!m.Success) return 0;
        double G(int i) => m.Groups[i].Success ? double.Parse(m.Groups[i].Value, CultureInfo.InvariantCulture) : 0;
        return G(1) * 86400 + G(2) * 3600 + G(3) * 60 + G(4);
    }

    static string Fill(string tpl, string id, long bw, long? number = null, long? time = null) =>
        Regex.Replace(tpl, @"\$(RepresentationID|Number|Bandwidth|Time|)(%0(\d+)d)?\$", m =>
        {
            var name = m.Groups[1].Value;
            if (name.Length == 0) return "$";
            string v = name switch
            {
                "RepresentationID" => id, "Bandwidth" => bw.ToString(), "Number" => number?.ToString(), "Time" => time?.ToString(), _ => null,
            };
            if (v == null) return m.Value;
            return m.Groups[3].Success && name != "RepresentationID" ? v.PadLeft(int.Parse(m.Groups[3].Value), '0') : v;
        });

    static XElement Child(XElement e, string name) => e?.Elements().FirstOrDefault(x => x.Name.LocalName == name);
    static IEnumerable<XElement> Children(XElement e, string name) => e?.Elements().Where(x => x.Name.LocalName == name) ?? Enumerable.Empty<XElement>();
    static string BaseOf(XElement e, string b) { var x = Child(e, "BaseURL"); return x != null && x.Value.Trim().Length > 0 ? Join(b, x.Value) : b; }
    static long[] RangeOf(string s) { if (string.IsNullOrEmpty(s)) return null; var x = s.Split('-'); long a = long.Parse(x[0]), z = long.Parse(x[1]); return new[] { z - a + 1, a }; }

    static (bool Live, bool Drm, double Duration, List<Rep> Video, List<Rep> Audio) ParseMpd(string text, string baseUrl)
    {
        XElement root;
        try { root = XElement.Parse(text); } catch (Exception e) { throw new MediaException($"This video description could not be read ({e.Message})."); }
        if (root.Name.LocalName != "MPD") throw new MediaException("This address is not a DASH video description.");
        bool live = (string)root.Attribute("type") == "dynamic";
        double total = IsoDuration((string)root.Attribute("mediaPresentationDuration"));
        bool drm = root.Descendants().Any(e => e.Name.LocalName == "ContentProtection");
        var b0 = BaseOf(root, baseUrl);
        var periods = Children(root, "Period").ToList();
        if (periods.Count == 0) throw new MediaException("The video description has no content.");
        var period = periods.Count > 1 ? periods.OrderByDescending(p => IsoDuration((string)p.Attribute("duration"))).First() : periods[0];
        double pdur = IsoDuration((string)period.Attribute("duration"));
        if (pdur <= 0) pdur = total;
        var pb = BaseOf(period, b0);
        var video = new List<Rep>();
        var audio = new List<Rep>();
        foreach (var aset in Children(period, "AdaptationSet"))
        {
            var ab = BaseOf(aset, pb);
            var atpl = Child(aset, "SegmentTemplate");
            foreach (var rep in Children(aset, "Representation"))
            {
                var mime = (string)rep.Attribute("mimeType") ?? (string)aset.Attribute("mimeType") ?? "";
                var ctype = (string)aset.Attribute("contentType") ?? mime.Split('/')[0];
                if (ctype != "video" && ctype != "audio") continue;
                var r = new Rep
                {
                    Id = (string)rep.Attribute("id") ?? "", Bandwidth = (long?)rep.Attribute("bandwidth") ?? 0,
                    Width = (int?)rep.Attribute("width") ?? (int?)aset.Attribute("width") ?? 0,
                    Height = (int?)rep.Attribute("height") ?? (int?)aset.Attribute("height") ?? 0,
                    Codecs = (string)rep.Attribute("codecs") ?? (string)aset.Attribute("codecs") ?? "", Mime = mime,
                    Lang = (string)aset.Attribute("lang") ?? "",
                };
                var rb = BaseOf(rep, ab);
                var tpl = Child(rep, "SegmentTemplate");
                var attrs = new Dictionary<string, string>();
                foreach (var a in atpl?.Attributes() ?? Enumerable.Empty<XAttribute>()) attrs[a.Name.LocalName] = a.Value;
                foreach (var a in tpl?.Attributes() ?? Enumerable.Empty<XAttribute>()) attrs[a.Name.LocalName] = a.Value;
                var tlHost = tpl != null && Child(tpl, "SegmentTimeline") != null ? tpl : atpl;
                if (attrs.TryGetValue("media", out var media))
                {
                    long ts = long.Parse(attrs.GetValueOrDefault("timescale", "1"));
                    long start = long.Parse(attrs.GetValueOrDefault("startNumber", "1"));
                    if (attrs.TryGetValue("initialization", out var ini)) r.Init = new MediaPiece { Url = Join(rb, Fill(ini, r.Id, r.Bandwidth)) };
                    var tl = Child(tlHost, "SegmentTimeline");
                    if (tl != null)
                    {
                        long t = 0, n = start;
                        foreach (var s in Children(tl, "S"))
                        {
                            if (s.Attribute("t") != null) t = (long)s.Attribute("t");
                            long d = (long)s.Attribute("d"), rr = (long?)s.Attribute("r") ?? 0;
                            if (rr < 0) rr = Math.Max(0, (long)Math.Ceiling((pdur * ts - t) / d) - 1);
                            for (long k = 0; k <= rr; k++)
                            {
                                r.Segments.Add(new MediaPiece { Url = Join(rb, Fill(media, r.Id, r.Bandwidth, n, t)) });
                                t += d;
                                n++;
                            }
                        }
                    }
                    else
                    {
                        long d = long.Parse(attrs.GetValueOrDefault("duration", "0"));
                        if (d == 0 || pdur <= 0) throw new MediaException("The video description does not say how long the video is.");
                        long count = (long)Math.Ceiling(pdur * ts / d - 1e-9);
                        for (long n = start; n < start + count; n++) r.Segments.Add(new MediaPiece { Url = Join(rb, Fill(media, r.Id, r.Bandwidth, n)) });
                    }
                }
                else if ((Child(rep, "SegmentList") ?? Child(aset, "SegmentList")) is XElement sl)
                {
                    var ini = Child(sl, "Initialization");
                    if (ini != null) r.Init = new MediaPiece { Url = Join(rb, (string)ini.Attribute("sourceURL") ?? ""), Range = RangeOf((string)ini.Attribute("range")) };
                    foreach (var su in Children(sl, "SegmentURL"))
                        r.Segments.Add(new MediaPiece { Url = Join(rb, (string)su.Attribute("media") ?? ""), Range = RangeOf((string)su.Attribute("mediaRange")) });
                }
                else r.Single = rb;
                (ctype == "video" ? video : audio).Add(r);
            }
        }
        return (live, drm, pdur, video, audio);
    }

    static MediaTrack DashTrack(Rep r) => r.Single != null
        ? new MediaTrack { Type = "single", Url = r.Single }
        : new MediaTrack { Type = "dash", Init = r.Init, Segments = r.Segments };

    // ------------------------------------------------------------------ describing a stream
    public static string KindOf(string url, string contentType = "", string text = "")
    {
        string path = Uri.TryCreate(url, UriKind.Absolute, out var u) ? u.AbsolutePath.ToLowerInvariant() : url.ToLowerInvariant();
        var ct = (contentType ?? "").ToLowerInvariant();
        if (path.EndsWith(".m3u8") || ct.Contains("mpegurl") || text.TrimStart('\ufeff').StartsWith("#EXTM3U")) return "hls";
        if (path.EndsWith(".mpd") || ct.Contains("dash+xml") || (text.Length > 0 && text[..Math.Min(text.Length, 2000)].Contains("<MPD"))) return "dash";
        return null;
    }

    static string Label(int h, long bw) => (h > 0 ? $"{h}p" : "Unknown") + (bw > 0 ? $"  ({bw / 1e6:0.0} Mbps)" : "");

    public static async Task<MediaInfo> DescribeAsync(string url, Dictionary<string, string> headers, string referer, CancellationToken ct = default)
    {
        var (data, final, ctype) = await FetchAsync(url, headers, referer, null, ct);
        var text = Encoding.UTF8.GetString(data);
        var info = new MediaInfo { Kind = KindOf(final, ctype, text), Url = final };
        if (info.Kind == "hls")
        {
            var pl = ParseM3u8(text, final);
            if (pl.Drm) throw new MediaException(DrmMessage);
            if (pl.Master)
            {
                var variants = pl.Variants.OrderByDescending(v => v.Bandwidth).ToList();
                if (variants.Count == 0) throw new MediaException("The stream lists no video.");
                var (bd, _, _) = await FetchAsync(variants[0].Url, headers, referer, null, ct);
                var sub = ParseM3u8(Encoding.UTF8.GetString(bd), variants[0].Url);
                if (sub.Drm) throw new MediaException(DrmMessage);
                if (!sub.Endlist) throw new MediaException(LiveMessage);
                info.Duration = sub.Duration;
                info.Container = sub.Fmp4 ? "mp4" : "ts";
                var seen = new HashSet<string>();
                foreach (var v in variants)
                {
                    int h = v.Resolution.Contains('x') ? int.Parse(v.Resolution.Split('x')[1]) : 0;
                    if (!seen.Add(v.Resolution + "|" + v.Bandwidth)) continue;
                    bool group = pl.Audio.Any(a => a.Group == v.Audio && a.Url != null);
                    info.Qualities.Add(new Quality
                    {
                        Label = Label(h, v.Bandwidth), Height = h, Resolution = v.Resolution, Bandwidth = v.Bandwidth,
                        EstSize = (long)(v.Bandwidth * info.Duration / 8), Video = new MediaTrack { Type = "hls", Url = v.Url },
                        AudioGroup = group ? v.Audio : null,
                        SubtitleGroup = v.Subtitles,
                    });
                }
                foreach (var a in pl.Audio.Where(a => a.Url != null))
                    info.Audios.Add(new AudioChoice
                    {
                        Label = a.Name + (a.Language.Length > 0 ? $" ({a.Language})" : ""), Group = a.Group, Default = a.Default,
                        Track = new MediaTrack { Type = "hls", Url = a.Url },
                    });
                foreach (var s in pl.Subtitles)
                    info.Subtitles.Add(new SubtitleChoice
                    {
                        Label = s.Name + (s.Language.Length > 0 ? $" ({s.Language})" : ""), Group = s.Group,
                        Track = new MediaTrack { Type = "hls-vtt", Url = s.Url },
                    });
            }
            else
            {
                if (!pl.Endlist) throw new MediaException(LiveMessage);
                info.Duration = pl.Duration;
                info.Container = pl.Fmp4 ? "mp4" : "ts";
                info.Qualities.Add(new Quality { Label = "Original quality", Video = new MediaTrack { Type = "hls", Url = final } });
            }
        }
        else if (info.Kind == "dash")
        {
            var mpd = ParseMpd(text, final);
            if (mpd.Drm) throw new MediaException(DrmMessage);
            if (mpd.Live) throw new MediaException(LiveMessage);
            info.Duration = mpd.Duration;
            foreach (var v in mpd.Video.OrderByDescending(r => r.Height).ThenByDescending(r => r.Bandwidth))
                info.Qualities.Add(new Quality
                {
                    Label = Label(v.Height, v.Bandwidth), Height = v.Height, Resolution = v.Width > 0 ? $"{v.Width}x{v.Height}" : "",
                    Bandwidth = v.Bandwidth, EstSize = (long)(v.Bandwidth * mpd.Duration / 8), Video = DashTrack(v),
                    AudioGroup = mpd.Audio.Count > 0 ? "dash" : null,
                });
            foreach (var a in mpd.Audio.OrderByDescending(r => r.Bandwidth))
                info.Audios.Add(new AudioChoice
                {
                    Label = $"{(a.Lang.Length > 0 ? a.Lang : "Audio")}  ({a.Bandwidth / 1000} kbps)", Group = "dash",
                    Track = DashTrack(a), Bandwidth = a.Bandwidth,
                });
            if (info.Audios.Count > 0) info.Audios[0].Default = true;
            if (info.Qualities.Count == 0 && info.Audios.Count > 0)
                info.Qualities.Add(new Quality { Label = "Audio only", Video = info.Audios[0].Track, EstSize = (long)(info.Audios[0].Bandwidth * mpd.Duration / 8) });
        }
        else throw new MediaException("This address is not a streaming video (HLS or DASH).");
        if (info.Qualities.Count == 0) throw new MediaException("No video was found in this stream.");
        return info;
    }

    // ------------------------------------------------------------------ planning
    public class Plan
    {
        public List<PlanTrack> Tracks { get; set; } = new();
    }

    public class PlanTrack
    {
        public string Name { get; set; }
        public MediaPiece Init { get; set; }
        public List<MediaPiece> Pieces { get; set; }
        public bool Fmp4 { get; set; }
    }

    public static async Task<PlanTrack> ResolveAsync(MediaTrack track, DownloadItem it, CancellationToken ct)
    {
        if (track.Type is "hls" or "hls-vtt")
        {
            var (d, final, _) = await FetchAsync(track.Url, it.Headers, it.Referer, null, ct);
            var pl = ParseM3u8(Encoding.UTF8.GetString(d), final);
            if (pl.Drm) throw new MediaException(DrmMessage);
            if (track.Type == "hls-vtt" && (pl.Master || pl.Discontinuity || pl.Segments.Count == 0))
                throw new MediaException("Subtitles require a continuous on-demand WebVTT playlist.");
            if (pl.Master) return await ResolveAsync(new MediaTrack { Type = "hls", Url = pl.Variants.OrderByDescending(v => v.Bandwidth).First().Url }, it, ct);
            if (!pl.Endlist) throw new MediaException(LiveMessage);
            return new PlanTrack { Init = pl.Map, Pieces = pl.Segments, Fmp4 = pl.Fmp4 };
        }
        if (track.Type == "dash") return new PlanTrack { Init = track.Init, Pieces = track.Segments, Fmp4 = true };
        var info = await Engine.ProbeAsync(new DownloadItem { Url = track.Url, Referer = it.Referer, Headers = it.Headers }, ct);
        if (info.Size <= 0 || !info.Resumable) return new PlanTrack { Pieces = new() { new MediaPiece { Url = track.Url } }, Fmp4 = true };
        const long step = 2 << 20;
        var pieces = new List<MediaPiece>();
        for (long o = 0; o < info.Size; o += step) pieces.Add(new MediaPiece { Url = track.Url, Range = new[] { Math.Min(step, info.Size - o), o } });
        return new PlanTrack { Pieces = pieces, Fmp4 = true };
    }

    // ------------------------------------------------------------------ ffmpeg
    public static string FindFfmpeg(Settings s, bool ignoreSwitch = false)
    {
        if (!ignoreSwitch && !s.UseFfmpeg) return null;
        if (!string.IsNullOrEmpty(s.FfmpegPath) && File.Exists(s.FfmpegPath)) return s.FfmpegPath;
        foreach (var dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
        {
            try { var p = Path.Combine(dir.Trim(), "ffmpeg.exe"); if (File.Exists(p)) return p; } catch (ArgumentException) { }
        }
        var pk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Microsoft", "WinGet", "Packages");
        try
        {
            if (Directory.Exists(pk))
                foreach (var d in Directory.GetDirectories(pk, "Gyan.FFmpeg*"))
                {
                    var f = Directory.GetFiles(d, "ffmpeg.exe", SearchOption.AllDirectories).FirstOrDefault();
                    if (f != null) return f;
                }
        }
        catch (Exception) { }
        foreach (var c in new[] { @"C:\ffmpeg\bin\ffmpeg.exe", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "ffmpeg", "bin", "ffmpeg.exe") })
            if (File.Exists(c)) return c;
        return null;
    }

    public static void RunFfmpeg(string ffmpeg, IList<string> inputs, string output)
    {
        var a = new StringBuilder("-hide_banner -loglevel error -y ");
        foreach (var i in inputs) a.Append($"-i \"{i}\" ");
        a.Append("-map 0 ");
        if (inputs.Count > 1) a.Append("-map 1 ");
        a.Append("-c copy ");
        if (output.EndsWith(".mp4", StringComparison.OrdinalIgnoreCase))
        {
            a.Append("-movflags +faststart ");
            if (inputs.Any(i => i.EndsWith(".ts") || i.EndsWith(".aac"))) a.Append("-bsf:a aac_adtstoasc ");
        }
        a.Append($"\"{output}\"");
        var psi = new ProcessStartInfo(ffmpeg, a.ToString()) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true };
        using var p = Process.Start(psi);
        var err = p.StandardError.ReadToEnd();
        p.WaitForExit();
        if (p.ExitCode != 0)
            throw new MediaException("ffmpeg could not join the video: " + (err.Trim().Split('\n').LastOrDefault() ?? "?"));
    }

    // ------------------------------------------------------------------ fragmented MP4 joiner
    record Box(string Type, long Offset, long Size, int Header);

    static IEnumerable<Box> Boxes(byte[] buf, long start, long end)
    {
        long pos = start;
        while (pos + 8 <= end)
        {
            long size = BinaryPrimitives.ReadUInt32BigEndian(buf.AsSpan((int)pos));
            var type = Encoding.Latin1.GetString(buf, (int)pos + 4, 4);
            int hs = 8;
            if (size == 1) { size = (long)BinaryPrimitives.ReadUInt64BigEndian(buf.AsSpan((int)pos + 8)); hs = 16; }
            else if (size == 0) size = end - pos;
            if (size < hs) yield break;
            yield return new Box(type, pos, size, hs);
            pos += size;
        }
    }

    static List<Box> FileBoxes(FileStream f)
    {
        var list = new List<Box>();
        long pos = 0, end = f.Length;
        var h = new byte[16];
        while (pos + 8 <= end)
        {
            f.Seek(pos, SeekOrigin.Begin);
            f.ReadExactly(h, 0, (int)Math.Min(16, end - pos));
            long size = BinaryPrimitives.ReadUInt32BigEndian(h);
            var type = Encoding.Latin1.GetString(h, 4, 4);
            int hs = 8;
            if (size == 1) { size = (long)BinaryPrimitives.ReadUInt64BigEndian(h.AsSpan(8)); hs = 16; }
            else if (size == 0) size = end - pos;
            if (size < hs) break;
            list.Add(new Box(type, pos, size, hs));
            pos += size;
        }
        return list;
    }

    static byte[] Read(FileStream f, long off, long size)
    {
        var b = new byte[size];
        f.Seek(off, SeekOrigin.Begin);
        f.ReadExactly(b);
        return b;
    }

    static (int Id, uint Timescale) TrackInfo(byte[] moov)
    {
        foreach (var t in Boxes(moov, 8, moov.Length).Where(b => b.Type == "trak"))
        {
            int id = 1; uint ts = 1;
            foreach (var b2 in Boxes(moov, t.Offset + t.Header, t.Offset + t.Size))
            {
                if (b2.Type == "tkhd")
                {
                    int v = moov[b2.Offset + b2.Header];
                    id = (int)BinaryPrimitives.ReadUInt32BigEndian(moov.AsSpan((int)(b2.Offset + b2.Header + (v == 1 ? 20 : 12))));
                }
                if (b2.Type == "mdia")
                    foreach (var b3 in Boxes(moov, b2.Offset + b2.Header, b2.Offset + b2.Size).Where(b => b.Type == "mdhd"))
                    {
                        int v = moov[b3.Offset + b3.Header];
                        ts = BinaryPrimitives.ReadUInt32BigEndian(moov.AsSpan((int)(b3.Offset + b3.Header + (v == 1 ? 20 : 12))));
                    }
            }
            return (id, ts);
        }
        return (1, 1);
    }

    static void SetTrackId(byte[] buf, string type, int id, long start, long end)
    {
        foreach (var b in Boxes(buf, start, end))
        {
            if (b.Type == type)
            {
                int v = buf[b.Offset + b.Header];
                long off = b.Offset + b.Header + (type == "tkhd" ? (v == 1 ? 20 : 12) : 4);
                BinaryPrimitives.WriteUInt32BigEndian(buf.AsSpan((int)off), (uint)id);
            }
            else if (b.Type is "moov" or "trak" or "mvex" or "moof" or "traf" or "mdia")
                SetTrackId(buf, type, id, b.Offset + b.Header, b.Offset + b.Size);
        }
    }

    static ulong Tfdt(byte[] moof)
    {
        foreach (var t in Boxes(moof, 8, moof.Length).Where(b => b.Type == "traf"))
            foreach (var d in Boxes(moof, t.Offset + t.Header, t.Offset + t.Size).Where(b => b.Type == "tfdt"))
            {
                int v = moof[d.Offset + d.Header];
                var span = moof.AsSpan((int)(d.Offset + d.Header + 4));
                return v == 1 ? BinaryPrimitives.ReadUInt64BigEndian(span) : BinaryPrimitives.ReadUInt32BigEndian(span);
            }
        return 0;
    }

    static (byte[] Ftyp, byte[] Moov, List<(long Off, long Size, ulong Time)> Frags) Index(FileStream f)
    {
        var boxes = FileBoxes(f);
        byte[] ftyp = null, moov = null;
        var frags = new List<(long, long, ulong)>();
        for (int i = 0; i < boxes.Count; i++)
        {
            var b = boxes[i];
            if (b.Type == "ftyp" && ftyp == null) ftyp = Read(f, b.Offset, b.Size);
            else if (b.Type == "moov" && moov == null) moov = Read(f, b.Offset, b.Size);
            else if (b.Type == "moof")
            {
                var head = Read(f, b.Offset, b.Size);
                int j = i + 1;
                while (j < boxes.Count && boxes[j].Type is not ("mdat" or "moof")) j++;
                if (j < boxes.Count && boxes[j].Type == "mdat")
                {
                    frags.Add((b.Offset, boxes[j].Offset + boxes[j].Size - b.Offset, Tfdt(head)));
                    i = j;
                }
            }
        }
        if (moov == null) throw new MediaException("The video pieces are not in MP4 format.");
        return (ftyp, moov, frags);
    }

    static byte[] MakeBox(string type, byte[] payload)
    {
        var b = new byte[8 + payload.Length];
        BinaryPrimitives.WriteUInt32BigEndian(b, (uint)b.Length);
        Encoding.Latin1.GetBytes(type, 0, 4, b, 4);
        payload.CopyTo(b, 8);
        return b;
    }

    /// <summary>Join a fragmented-MP4 video track and audio track into one MP4 (no re-encoding).</summary>
    public static void MergeFmp4(string videoPath, string audioPath, string outPath)
    {
        using var fv = new FileStream(videoPath, FileMode.Open, FileAccess.Read);
        using var fa = new FileStream(audioPath, FileMode.Open, FileAccess.Read);
        var (vftyp, vmoov, vfr) = Index(fv);
        var (_, amoov, afr) = Index(fa);
        var (vid, vts) = TrackInfo(vmoov[8..]);
        var (_, ats) = TrackInfo(amoov[8..]);
        int newId = vid + 1;
        SetTrackId(amoov, "tkhd", newId, 8, amoov.Length);
        SetTrackId(amoov, "trex", newId, 8, amoov.Length);
        var parts = new List<(string Type, byte[] Data)>();
        var vmvex = new List<byte[]>();
        byte[] atrak = null, atrex = null;
        foreach (var b in Boxes(vmoov, 8, vmoov.Length))
        {
            var data = vmoov[(int)b.Offset..(int)(b.Offset + b.Size)];
            if (b.Type == "mvex")
            {
                foreach (var c in Boxes(vmoov, b.Offset + b.Header, b.Offset + b.Size)) vmvex.Add(vmoov[(int)c.Offset..(int)(c.Offset + c.Size)]);
                parts.Add(("mvex", null));
            }
            else
            {
                if (b.Type == "mvhd") BinaryPrimitives.WriteUInt32BigEndian(data.AsSpan(data.Length - 4), (uint)(newId + 1));
                parts.Add((b.Type, data));
            }
        }
        foreach (var b in Boxes(amoov, 8, amoov.Length))
        {
            if (b.Type == "trak" && atrak == null) atrak = amoov[(int)b.Offset..(int)(b.Offset + b.Size)];
            if (b.Type == "mvex")
                foreach (var c in Boxes(amoov, b.Offset + b.Header, b.Offset + b.Size).Where(c => c.Type == "trex"))
                    atrex ??= amoov[(int)c.Offset..(int)(c.Offset + c.Size)];
        }
        if (atrak == null) throw new MediaException("The audio pieces have no audio track.");
        int lastTrak = parts.FindLastIndex(p => p.Type == "trak");
        if (lastTrak < 0) lastTrak = parts.Count - 1;
        var moovPayload = new MemoryStream();
        for (int i = 0; i < parts.Count; i++)
        {
            var d = parts[i].Type == "mvex" ? MakeBox("mvex", vmvex.Concat(atrex == null ? Array.Empty<byte[]>() : new[] { atrex }).SelectMany(x => x).ToArray()) : parts[i].Data;
            moovPayload.Write(d);
            if (i == lastTrak) moovPayload.Write(atrak);
        }
        var items = vfr.Select(x => (Time: x.Time / (double)Math.Max(vts, 1u), F: fv, x.Off, x.Size, Id: 0))
                       .Concat(afr.Select(x => (Time: x.Time / (double)Math.Max(ats, 1u), F: fa, x.Off, x.Size, Id: newId)))
                       .OrderBy(x => x.Time).ToList();
        var tmp = outPath + ".tmp";
        using (var o = new FileStream(tmp, FileMode.Create, FileAccess.Write))
        {
            o.Write(vftyp ?? MakeBox("ftyp", Encoding.Latin1.GetBytes("isom\0\0\u0002\0isomiso6mp41")));
            o.Write(MakeBox("moov", moovPayload.ToArray()));
            uint seq = 1;
            var buf = new byte[4 << 20];
            foreach (var (_, f, off, size, id) in items)
            {
                var h = Read(f, off, 8);
                long msize = BinaryPrimitives.ReadUInt32BigEndian(h);
                var moof = Read(f, off, msize);
                foreach (var b in Boxes(moof, 8, moof.Length).Where(b => b.Type == "mfhd"))
                    BinaryPrimitives.WriteUInt32BigEndian(moof.AsSpan((int)(b.Offset + b.Header + 4)), seq);
                if (id > 0) SetTrackId(moof, "tfhd", id, 8, moof.Length);
                o.Write(moof);
                long left = size - msize;
                f.Seek(off + msize, SeekOrigin.Begin);
                while (left > 0)
                {
                    int n = f.Read(buf, 0, (int)Math.Min(buf.Length, left));
                    if (n <= 0) break;
                    o.Write(buf, 0, n);
                    left -= n;
                }
                seq++;
            }
        }
        File.Move(tmp, outPath, true);
    }
}

/// <summary>Downloads a media task: every piece of every track over several connections, then joins them.</summary>
public static class MediaRunner
{
    public static async Task RunAsync(DownloadItem it, Manager m)
    {
        var ct = it.Cts.Token;
        it.Status = "Connecting";
        it.Error = "";
        it.LastTry = Util.Now();
        it.Resumable = true;
        it.Limiter.Rate = it.SpeedLimit;
        var parts = it.Path + ".dcparts";
        try
        {
            Directory.CreateDirectory(parts);
            var plan = await PlanAsync(it, parts, ct);
            if (ct.IsCancellationRequested) { it.Status = "Paused"; return; }
            it.Status = "Downloading";
            await DownloadAsync(it, m, plan, parts, ct);
            if (ct.IsCancellationRequested) { it.Status = "Paused"; return; }
            if (it.MediaDone < it.MediaTotal) throw new MediaException(string.IsNullOrEmpty(it.Error) ? "Some video pieces could not be downloaded." : it.Error);
            it.Status = "Joining";
            for (int i = 0; i < it.MediaWorkers.Length; i++) it.MediaWorkers[i] = "Joining the pieces...";
            Join(it, m, plan, parts);
            m.AfterDownload(it);
            it.Status = "Complete";
            it.CompletedAt = Util.Now();
            it.Error = "";
            try { Directory.Delete(parts, true); } catch (IOException) { }
            m.Post("complete", it);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { it.Status = "Paused"; }
        catch (Exception e)
        {
            it.Status = "Error";
            it.Error = e.Message;
            m.Post("error", it);
        }
        finally
        {
            it.Speed = 0;
            it.Running = false;
            it.MediaWorkers = Array.Empty<string>();
            m.Finished(it);
        }
    }

    static string PiecePath(string parts, int ti, int pi) => Path.Combine(parts, $"{ti}_{pi:000000}.bin");

    static async Task<Media.Plan> PlanAsync(DownloadItem it, string parts, CancellationToken ct)
    {
        var p = Path.Combine(parts, "plan.json");
        Media.Plan plan = null;
        if (File.Exists(p))
            try { plan = JsonSerializer.Deserialize<Media.Plan>(File.ReadAllText(p)); } catch (JsonException) { plan = null; }
        if (plan == null)
        {
            plan = new Media.Plan();
            var v = await Media.ResolveAsync(it.Media.Video, it, ct);
            v.Name = "video";
            plan.Tracks.Add(v);
            if (it.Media.Audio != null)
            {
                var a = await Media.ResolveAsync(it.Media.Audio, it, ct);
                a.Name = "audio";
                plan.Tracks.Add(a);
            }
            if (it.Media.Subtitle != null)
            {
                var s = await Media.ResolveAsync(it.Media.Subtitle, it, ct);
                s.Name = "subtitle";
                plan.Tracks.Add(s);
            }
            if (it.Media.LimitPieces > 0) foreach (var t in plan.Tracks) t.Pieces = t.Pieces.Take(it.Media.LimitPieces).ToList();
            File.WriteAllText(p, JsonSerializer.Serialize(plan));
        }
        var state = new List<byte>();
        int total = 0, done = 0;
        long bytes = 0;
        for (int ti = 0; ti < plan.Tracks.Count; ti++)
            for (int pi = 0; pi < plan.Tracks[ti].Pieces.Count; pi++)
            {
                total++;
                var fp = PiecePath(parts, ti, pi);
                if (File.Exists(fp)) { done++; bytes += new FileInfo(fp).Length; state.Add(2); } else state.Add(0);
            }
        it.MediaTotal = total;
        it.MediaDone = done;
        it.MediaBytes = bytes;
        it.MediaState = state.ToArray();
        return plan;
    }

    static readonly Dictionary<string, byte[]> keys = new();

    static async Task<byte[]> KeyAsync(DownloadItem it, string uri, CancellationToken ct)
    {
        lock (keys) if (keys.TryGetValue(uri, out var k)) return k;
        var (data, _, _) = await Media.FetchAsync(uri, it.Headers, it.Referer, null, ct);
        if (data.Length != 16) throw new MediaException("The stream's decryption key could not be read.");
        lock (keys) keys[uri] = data;
        return data;
    }

    static async Task DownloadAsync(DownloadItem it, Manager m, Media.Plan plan, string parts, CancellationToken ct)
    {
        var jobs = new Queue<(int Ti, int Pi, int Flat, MediaPiece Piece)>();
        int flat = 0;
        for (int ti = 0; ti < plan.Tracks.Count; ti++)
        {
            var tr = plan.Tracks[ti];
            if (tr.Init != null)
            {
                var ip = Path.Combine(parts, $"{ti}_init.bin");
                if (!File.Exists(ip))
                {
                    var (d, _, _) = await Media.FetchAsync(tr.Init.Url, it.Headers, it.Referer, tr.Init.Range, ct);
                    File.WriteAllBytes(ip, d);
                }
            }
            for (int pi = 0; pi < tr.Pieces.Count; pi++)
            {
                if (it.MediaState[flat] != 2) jobs.Enqueue((ti, pi, flat, tr.Pieces[pi]));
                flat++;
            }
        }
        int n = Math.Max(1, Math.Min((int)Math.Max(it.MaxConns, 8), jobs.Count));
        it.MediaWorkers = Enumerable.Repeat("Connecting...", n).ToArray();
        async Task Worker(int w)
        {
            while (!ct.IsCancellationRequested)
            {
                (int Ti, int Pi, int Flat, MediaPiece Piece) job;
                lock (jobs) { if (jobs.Count == 0) break; job = jobs.Dequeue(); }
                it.MediaState[job.Flat] = 1;
                bool ok = false;
                for (int attempt = 1; attempt <= 8 && !ct.IsCancellationRequested; attempt++)
                {
                    try
                    {
                        it.MediaWorkers[w] = $"Piece {job.Flat + 1} of {it.MediaTotal} - receiving data...";
                        await GetPieceAsync(it, job.Piece, PiecePath(parts, job.Ti, job.Pi), ct);
                        ok = true;
                        break;
                    }
                    catch (OperationCanceledException) when (ct.IsCancellationRequested) { break; }
                    catch (Exception e)
                    {
                        var s = $"Piece {job.Flat + 1}: retrying ({attempt}) - {e.Message}";
                        it.MediaWorkers[w] = s.Length > 90 ? s[..90] : s;
                        it.Error = e.Message;
                        try { await Task.Delay(TimeSpan.FromSeconds(Math.Min(2 * attempt, 10)), ct); } catch (OperationCanceledException) { break; }
                    }
                }
                it.MediaState[job.Flat] = (byte)(ok ? 2 : 0);
                if (ok) Interlocked.Increment(ref it.MediaDone);
            }
            it.MediaWorkers[w] = ct.IsCancellationRequested ? "Paused" : "Finished";
        }
        var tasks = Enumerable.Range(0, n).Select(w => Task.Run(() => Worker(w))).ToList();
        while (!Task.WhenAll(tasks).IsCompleted)
        {
            await Task.WhenAny(Task.WhenAll(tasks), Task.Delay(300));
            m.SaveMaybe();
        }
    }

    static async Task GetPieceAsync(DownloadItem it, MediaPiece piece, string path, CancellationToken ct)
    {
        var tmpItem = new DownloadItem { Url = piece.Url, Referer = it.Referer, Headers = it.Headers };
        using var req = Engine.Request(tmpItem, piece.Range?[1], piece.Range == null ? null : piece.Range[1] + piece.Range[0]);
        using var resp = await Engine.Client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        if (!resp.IsSuccessStatusCode) throw new HttpRequestException($"HTTP {(int)resp.StatusCode}");
        await using var net = await resp.Content.ReadAsStreamAsync(ct);
        var ms = new MemoryStream();
        var buf = new byte[256 * 1024];
        long got = 0;
        try
        {
            while (true)
            {
                using var rt = CancellationTokenSource.CreateLinkedTokenSource(ct);
                rt.CancelAfter(Engine.ReadTimeout);
                int n = await net.ReadAsync(buf, rt.Token);
                if (n == 0) break;
                ms.Write(buf, 0, n);
                got += n;
                Interlocked.Add(ref it.MediaBytes, n);
                await it.Limiter.ConsumeAsync(n, ct);
                await Engine.Global.ConsumeAsync(n, ct);
            }
        }
        catch
        {
            Interlocked.Add(ref it.MediaBytes, -got);
            throw;
        }
        var body = ms.ToArray();
        if (piece.KeyUri != null)
        {
            using var aes = Aes.Create();
            aes.Key = await KeyAsync(it, piece.KeyUri, ct);
            var iv = Convert.FromHexString((piece.KeyIv ?? "").PadLeft(32, '0'));
            try { body = aes.DecryptCbc(body, iv, PaddingMode.PKCS7); }
            catch (CryptographicException) { body = aes.DecryptCbc(body, iv, PaddingMode.None); }
        }
        File.WriteAllBytes(path + ".tmp", body);
        File.Move(path + ".tmp", path, true);
        Interlocked.Add(ref it.MediaBytes, body.Length - got);
    }

    static void Join(DownloadItem it, Manager m, Media.Plan plan, string parts)
    {
        // Validate and assemble captions before publishing the video. Cached pieces survive failures.
        string subtitleTemp = null;
        int sti = plan.Tracks.FindIndex(t => t.Name == "subtitle");
        if (sti >= 0)
        {
            var tr = plan.Tracks[sti];
            string initPath = Path.Combine(parts, $"{sti}_init.bin");
            string init = File.Exists(initPath) ? File.ReadAllText(initPath) : "";
            string videoInit = Path.Combine(parts, "0_init.bin");
            double videoStart = WebVtt.VideoStart(File.ReadAllBytes(PiecePath(parts, 0, 0)), File.Exists(videoInit) ? File.ReadAllBytes(videoInit) : Array.Empty<byte>());
            var captions = WebVtt.Merge(Enumerable.Range(0, tr.Pieces.Count).Select(pi => File.ReadAllText(PiecePath(parts, sti, pi))), init, videoStart);
            subtitleTemp = Path.Combine(parts, "subtitles.vtt");
            File.WriteAllText(subtitleTemp, captions, new UTF8Encoding(false));
        }
        var outs = new List<string>();
        for (int ti = 0; ti < plan.Tracks.Count; ti++)
        {
            var tr = plan.Tracks[ti];
            if (tr.Name == "subtitle") continue;
            var o = Path.Combine(parts, tr.Name + (tr.Fmp4 ? ".mp4" : ".ts"));
            using (var w = new FileStream(o, FileMode.Create, FileAccess.Write))
            {
                var ip = Path.Combine(parts, $"{ti}_init.bin");
                if (File.Exists(ip)) using (var r = File.OpenRead(ip)) r.CopyTo(w);
                for (int pi = 0; pi < tr.Pieces.Count; pi++) using (var r = File.OpenRead(PiecePath(parts, ti, pi))) r.CopyTo(w, 4 << 20);
            }
            outs.Add(o);
        }
        var ff = Media.FindFfmpeg(m.Settings);
        var root = Path.Combine(Path.GetDirectoryName(it.Path), Path.GetFileNameWithoutExtension(it.Path));
        string final;
        if (outs.Count == 1)
        {
            var src = outs[0];
            if (src.EndsWith(".ts") && ff != null && m.Settings.VideoToMp4) { final = Util.UniquePath(root + ".mp4"); Media.RunFfmpeg(ff, outs, final); }
            else { final = Util.UniquePath(root + Path.GetExtension(src)); File.Move(src, final); }
        }
        else
        {
            final = Util.UniquePath(root + ".mp4");
            if (ff != null) Media.RunFfmpeg(ff, outs, final);
            else if (outs.All(o => o.EndsWith(".mp4"))) Media.MergeFmp4(outs[0], outs[1], final);
            else
            {
                final = Util.UniquePath(root + Path.GetExtension(outs[0]));
                File.Move(outs[0], final);
                File.Move(outs[1], Util.UniquePath(root + " (audio)" + Path.GetExtension(outs[1])));
            }
        }
        it.FileName = Path.GetFileName(final);
        it.Size = new FileInfo(final).Length;
        if (subtitleTemp != null)
        {
            var subtitlePath = Util.UniquePath(Path.ChangeExtension(final, ".vtt"));
            File.Move(subtitleTemp, subtitlePath);
            it.SubtitlePath = subtitlePath;
        }
    }
}
