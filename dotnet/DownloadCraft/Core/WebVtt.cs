using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

/// <summary>Combine continuous HLS WebVTT pieces into a standalone caption file.
/// HLS timestamp mapping follows RFC 8216 section 3.5; mappings are relative to
/// the video's initial presentation clock. Discontinuities are rejected during planning.</summary>
public static class WebVtt
{
    public static double VideoStart(byte[] piece, byte[] initialization) => initialization.Length > 0 || (piece.Length > 8 && System.Text.Encoding.ASCII.GetString(piece, 4, 4) is "ftyp" or "styp" or "moof")
        ? MediaClock.Mp4Start(piece, initialization) : MediaClock.TsStart(piece);

    const string Stamp = @"(?:\d{2,}:)?\d{2}:\d{2}\.\d{3}";
    static readonly Regex Timing = new(@"^(" + Stamp + @")[ \t]+-->[ \t]+(" + Stamp + @")([^\r\n]*)$");

    static double Seconds(string s)
    {
        var a = s.Split(':');
        if (a.Length is not (2 or 3) || !double.TryParse(a[^1], NumberStyles.AllowDecimalPoint,
                CultureInfo.InvariantCulture, out double sec) || sec >= 60 ||
            !int.TryParse(a[^2], out int min) || min >= 60 || min < 0)
            throw new MediaException("Invalid WebVTT cue time.");
        return sec + min * 60 + (a.Length == 3 ? long.Parse(a[0], CultureInfo.InvariantCulture) * 3600 : 0);
    }

    static string Time(double seconds)
    {
        long ms = (long)Math.Round(Math.Max(0, seconds) * 1000);
        return $"{ms / 3600000:00}:{ms / 60000 % 60:00}:{ms / 1000 % 60:00}.{ms % 1000:000}";
    }

    public static string Merge(IEnumerable<string> pieces, string initialization = "", double videoStart = 0)
    {
        var cues = new List<(double Start, double End, string Settings, string Body)>();
        var seen = new HashSet<string>();
        var metadata = new HashSet<string>();
        double previousMap = videoStart;
        const double wrap = (1L << 33) / 90000.0;
        foreach (string piece in pieces)
        {
            string text = piece.Replace("\r\n", "\n").Replace('\r', '\n').TrimStart('\ufeff');
            if (!Regex.IsMatch(text, @"^WEBVTT(?:[ \t\n]|$)"))
                text = initialization.Replace("\r\n", "\n").TrimStart('\ufeff').TrimEnd() + "\n\n" + text;
            if (!Regex.IsMatch(text, @"^WEBVTT(?:[ \t\n]|$)"))
                throw new MediaException("The subtitle track is not WebVTT. Only HLS WebVTT subtitles are supported.");
            var blocks = Regex.Split(text.Trim(), @"\n[ \t]*\n");
            double map = 0;
            var mapLine = blocks[0].Split('\n').FirstOrDefault(l => l.StartsWith("X-TIMESTAMP-MAP="));
            if (mapLine != null)
            {
                var local = Regex.Match(mapLine, @"LOCAL:(" + Stamp + ")");
                var mpeg = Regex.Match(mapLine, @"MPEGTS:(\d+)");
                if (!local.Success || !mpeg.Success || !long.TryParse(mpeg.Groups[1].Value, out long ticks) || ticks >= (1L << 33))
                    throw new MediaException("Invalid WebVTT timestamp mapping.");
                map = ticks / 90000.0 - Seconds(local.Groups[1].Value);
                while (map - previousMap < -wrap / 2) map += wrap;
                while (map - previousMap > wrap / 2) map -= wrap;
            }
            previousMap = map;
            double shift = map - videoStart;
            foreach (string block in blocks.Skip(1))
            {
                if (block == "NOTE" || block.StartsWith("NOTE ") || block.StartsWith("NOTE\n")) continue;
                if (block.StartsWith("STYLE\n") || block.StartsWith("REGION\n")) { metadata.Add(block); continue; }
                var lines = block.Split('\n');
                int ti = lines[0].Contains("-->") ? 0 : 1;
                if (ti >= lines.Length) throw new MediaException("Invalid WebVTT subtitle cue.");
                var timing = Timing.Match(lines[ti]);
                if (!timing.Success) throw new MediaException("Invalid WebVTT subtitle cue.");
                double start = Seconds(timing.Groups[1].Value) + shift, end = Seconds(timing.Groups[2].Value) + shift;
                if (end <= start) throw new MediaException("Invalid WebVTT subtitle cue duration.");
                if (end <= 0) continue;
                string settings = timing.Groups[3].Value;
                string body = string.Join("\n", lines.Skip(ti + 1));
                string key = Time(start) + "|" + Time(end) + settings + "|" + body;
                if (seen.Add(key)) cues.Add((Math.Max(0, start), end, settings, body));
            }
        }
        var result = new StringBuilder("WEBVTT\n\n");
        foreach (var block in metadata) result.Append(block).Append("\n\n");
        foreach (var cue in cues.OrderBy(c => c.Start).ThenBy(c => c.End))
            result.Append(Time(cue.Start)).Append(" --> ").Append(Time(cue.End))
                .Append(cue.Settings).Append('\n').Append(cue.Body).Append("\n\n");
        return result.ToString();
    }
}
