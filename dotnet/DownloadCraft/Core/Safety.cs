using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

/// <summary>After a download: checksums (MD5 / SHA-1 / SHA-256 / SHA-512) and a virus scan.</summary>
public static class Safety
{
    public const string DefaultScanTypes = "exe msi msix appx zip rar 7z cab iso jar bat cmd ps1 vbs js scr dll com doc docm xls xlsm pdf apk";
    public static readonly Dictionary<string, string> Names = new() { ["md5"] = "MD5", ["sha1"] = "SHA-1", ["sha256"] = "SHA-256", ["sha512"] = "SHA-512" };

    /// <summary>Accepts "abc...", "SHA256: abc...", "abc...  file.zip"; returns (algo, hex) or (null, "").</summary>
    public static (string Algo, string Hex) CleanChecksum(string text)
    {
        var m = Regex.Match(text ?? "", @"\b([0-9a-fA-F]{128}|[0-9a-fA-F]{64}|[0-9a-fA-F]{40}|[0-9a-fA-F]{32})\b");
        if (!m.Success) return (null, "");
        var h = m.Groups[1].Value.ToLowerInvariant();
        return (h.Length switch { 32 => "md5", 40 => "sha1", 64 => "sha256", _ => "sha512" }, h);
    }

    public static Dictionary<string, string> Hash(string path, IEnumerable<string> algos, Action<double> progress = null,
                                                  CancellationToken ct = default)
    {
        var hs = algos.ToDictionary(a => a, a => (IncrementalHash)IncrementalHash.CreateHash(a switch
        {
            "md5" => HashAlgorithmName.MD5, "sha1" => HashAlgorithmName.SHA1, "sha512" => HashAlgorithmName.SHA512,
            _ => HashAlgorithmName.SHA256,
        }));
        using var f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite, 1 << 20);
        long total = Math.Max(1, f.Length), done = 0;
        var buf = new byte[4 << 20];
        int n;
        while ((n = f.Read(buf, 0, buf.Length)) > 0)
        {
            ct.ThrowIfCancellationRequested();
            foreach (var h in hs.Values) h.AppendData(buf, 0, n);
            done += n;
            progress?.Invoke(done / (double)total);
        }
        return hs.ToDictionary(kv => kv.Key, kv => Convert.ToHexString(kv.Value.GetHashAndReset()).ToLowerInvariant());
    }

    public static string FindDefender()
    {
        var pd = Environment.GetEnvironmentVariable("ProgramData") ?? @"C:\ProgramData";
        try
        {
            var plat = Path.Combine(pd, "Microsoft", "Windows Defender", "Platform");
            if (Directory.Exists(plat))
            {
                var best = Directory.GetDirectories(plat).OrderBy(d => d).Select(d => Path.Combine(d, "MpCmdRun.exe"))
                                    .LastOrDefault(File.Exists);
                if (best != null) return best;
            }
        }
        catch (UnauthorizedAccessException) { }
        var p = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Windows Defender", "MpCmdRun.exe");
        return File.Exists(p) ? p : null;
    }

    public static (string Program, string Args, string Name)? Scanner(Settings s)
    {
        if (!string.IsNullOrWhiteSpace(s.AvProgram) && File.Exists(s.AvProgram))
            return (s.AvProgram, string.IsNullOrWhiteSpace(s.AvArgs) ? "\"[FILE]\"" : s.AvArgs, Path.GetFileNameWithoutExtension(s.AvProgram));
        var d = FindDefender();
        return d == null ? null : (d, "-Scan -ScanType 3 -File \"[FILE]\"", "Microsoft Defender");
    }

    public static bool ShouldScan(Settings s, string fileName)
    {
        if (!s.AvEnabled) return false;
        var types = (string.IsNullOrWhiteSpace(s.AvTypes) ? DefaultScanTypes : s.AvTypes).ToLowerInvariant()
                    .Split(new[] { ' ', ',' }, StringSplitOptions.RemoveEmptyEntries);
        return types.Contains("*") || types.Contains(Util.ExtOf(fileName));
    }

    /// <summary>Returns (verdict, text). verdict: clean, threat, failed, none.</summary>
    public static (string, string) Scan(string path, Settings s, int timeoutSeconds = 300)
    {
        var sc = Scanner(s);
        if (sc == null) return ("none", "No virus scanner was found");
        var (prog, args, name) = sc.Value;
        var psi = new ProcessStartInfo(prog, args.Replace("[FILE]", path))
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
        };
        try
        {
            using var p = Process.Start(psi);
            var output = p.StandardOutput.ReadToEndAsync();
            if (!p.WaitForExit(timeoutSeconds * 1000)) { try { p.Kill(true); } catch (Exception) { } return ("failed", $"{name} took too long"); }
            var o = output.Result.ToLowerInvariant();
            if (name.Contains("Defender"))
            {
                if (p.ExitCode == 0) return ("clean", $"{name}: no threats found");
                if (p.ExitCode == 2 || (o.Contains("threat") && o.Contains("found"))) return ("threat", $"{name} found a threat in this file and dealt with it");
                return ("failed", $"{name} could not scan the file (code {p.ExitCode})");
            }
            return p.ExitCode == 0 ? ("clean", $"{name}: no threats found") : ("threat", $"{name} reported a problem (code {p.ExitCode}) - check its report");
        }
        catch (Exception e) { return ("failed", $"{name} could not scan the file ({e.Message})"); }
    }
}
