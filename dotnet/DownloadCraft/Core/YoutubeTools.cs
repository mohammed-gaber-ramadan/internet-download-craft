using System.IO.Compression;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

/// <summary>Bundled tools are preferred. Missing extractor/FFmpeg are fetched once from upstream over HTTPS,
/// checked against upstream SHA256 manifests, then atomically installed in the user's private data folder.</summary>
public static class YoutubeTools
{
    static readonly SemaphoreSlim gate = new(1);
    static readonly HttpClient client = new(new SocketsHttpHandler { ConnectTimeout = TimeSpan.FromSeconds(20) })
        { Timeout = TimeSpan.FromSeconds(45) };
    static bool Complete(string dir) => new[] { "yt-dlp.exe", "node.exe", "ffmpeg.exe", "ffprobe.exe" }.All(n => File.Exists(Path.Combine(dir, n)));
    public static async Task<string> EnsureAsync(CancellationToken ct, Action<string> progress = null)
    {
        var bundled = Path.Combine(AppContext.BaseDirectory, "tools", "youtube");
        if (Complete(bundled)) return bundled;
        var target = Path.Combine(Util.DataDir(), "tools", "youtube");
        // Only the real first-time setup says so; an installed copy goes straight to the lookup.
        if (!Complete(target)) progress?.Invoke("Preparing video download tools for first use. This may take a few minutes…");
        await gate.WaitAsync(ct);
        try
        {
            if (Complete(target)) { await RefreshAsync(target, ct, progress); return target; }
            Directory.CreateDirectory(target);
            foreach (var n in new[] { "node.exe", "NODE-LICENSE.txt", "yt-dlp.exe", "ffmpeg.exe", "ffprobe.exe" })
                if (File.Exists(Path.Combine(bundled, n)) && !File.Exists(Path.Combine(target, n))) File.Copy(Path.Combine(bundled, n), Path.Combine(target, n));
            if (!File.Exists(Path.Combine(target, "node.exe"))) throw new IOException("The bundled JavaScript runtime is missing. Reinstall Download Craft.");
            if (!File.Exists(Path.Combine(target, "yt-dlp.exe")))
            {
                const string root = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/";
                await VerifiedAsync(root + "yt-dlp.exe", root + "SHA2-256SUMS", "yt-dlp.exe", Path.Combine(target, "yt-dlp.exe"), ct, progress, "video tools");
            }
            if (!File.Exists(Path.Combine(target, "ffmpeg.exe")) || !File.Exists(Path.Combine(target, "ffprobe.exe")))
            {
                const string root = "https://github.com/yt-dlp/FFmpeg-Builds/releases/latest/download/";
                const string name = "ffmpeg-master-latest-win64-gpl.zip";
                var zipPath = Path.Combine(target, "ffmpeg.zip");
                try
                {
                    await VerifiedAsync(root + name, root + "checksums.sha256", name, zipPath, ct, progress, "audio/video converter");
                    progress?.Invoke("Installing the audio/video converter…");
                    using var zip = ZipFile.OpenRead(zipPath);
                    // Publish FFmpeg last: its existence never marks an incomplete install as ready.
                    foreach (var nameToExtract in new[] { "ffprobe.exe", "ffmpeg.exe" })
                    {
                        var entry = zip.Entries.SingleOrDefault(e => e.FullName.EndsWith("/bin/" + nameToExtract))
                            ?? throw new IOException("The FFmpeg package is incomplete.");
                        entry.ExtractToFile(Path.Combine(target, nameToExtract + ".tmp"), true);
                        ct.ThrowIfCancellationRequested();
                        File.Move(Path.Combine(target, nameToExtract + ".tmp"), Path.Combine(target, nameToExtract), true);
                    }
                    foreach (var entry in zip.Entries.Where(e => e.FullName.Contains("/LICENSE") || e.FullName.Contains("/COPYING")))
                        if (entry.Name.Length > 0) entry.ExtractToFile(Path.Combine(target, "FFmpeg-" + entry.Name), true);
                }
                finally { if (File.Exists(zipPath)) File.Delete(zipPath); }
            }
            return target;
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { throw; }
        catch (OperationCanceledException e) { throw new IOException("Video tool setup timed out. Check your connection to GitHub and try again.", e); }
        catch (Exception e) { throw new IOException("Video download tools could not be prepared. Allow HTTPS access to GitHub and try again. " + e.Message, e); }
        finally
        {
            if (Directory.Exists(target)) foreach (var f in Directory.GetFiles(target, "*.tmp")) try { File.Delete(f); } catch (IOException) { }
            gate.Release();
        }
    }

    /// <summary>Sites such as Instagram and TikTok change often, and only a current extractor keeps up. Once a week
    /// the downloaded extractor is replaced by the latest verified release. Any failure (offline, file in use by a
    /// running download) keeps the working copy and is tried again a week later.</summary>
    static async Task RefreshAsync(string dir, CancellationToken ct, Action<string> progress)
    {
        var exe = Path.Combine(dir, "yt-dlp.exe");
        var stamp = Path.Combine(dir, "yt-dlp.checked");
        var last = File.Exists(stamp) ? File.GetLastWriteTimeUtc(stamp) : File.GetLastWriteTimeUtc(exe);
        if (DateTime.UtcNow - last < TimeSpan.FromDays(7)) return;
        try
        {
            using var quick = CancellationTokenSource.CreateLinkedTokenSource(ct);
            quick.CancelAfter(TimeSpan.FromSeconds(90));
            progress?.Invoke("Updating the video tools so recent site changes keep working…");
            const string root = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/";
            await VerifiedAsync(root + "yt-dlp.exe", root + "SHA2-256SUMS", "yt-dlp.exe", exe, quick.Token, null, "video tools");
        }
        catch (Exception) when (!ct.IsCancellationRequested) { /* keep the working copy */ }
        try { File.WriteAllText(stamp, DateTime.UtcNow.ToString("o")); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    static async Task VerifiedAsync(string url, string manifestUrl, string name, string destination, CancellationToken ct,
        Action<string> progress, string label)
    {
        progress?.Invoke("First-time video setup: checking " + label + "…");
        var manifest = await client.GetStringAsync(manifestUrl, ct);
        var line = manifest.Split('\n').FirstOrDefault(l => l.TrimEnd('\r').EndsWith(name) && Regex.IsMatch(l, "^[0-9a-fA-F]{64}\\s+\\*?" + Regex.Escape(name) + "\\r?$"))
            ?? throw new IOException("The upstream checksum is missing for " + name);
        string expected = line[..64];
        var temp = destination + ".tmp";
        try
        {
            using var response = await client.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, ct);
            response.EnsureSuccessStatusCode();
            var total = response.Content.Headers.ContentLength;
            await using (var input = await response.Content.ReadAsStreamAsync(ct))
            await using (var output = File.Create(temp))
            {
                var buffer = new byte[81920]; long received = 0;
                var nextUpdate = DateTime.MinValue;
                while (true)
                {
                    // ResponseHeadersRead does not apply HttpClient.Timeout to body reads.
                    // A stalled setup must return a useful error, even if no bytes arrive.
                    using var readTimeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
                    readTimeout.CancelAfter(TimeSpan.FromSeconds(30));
                    var count = await input.ReadAsync(buffer.AsMemory(), readTimeout.Token);
                    if (count == 0) break;
                    await output.WriteAsync(buffer.AsMemory(0, count), ct); received += count;
                    if (DateTime.UtcNow >= nextUpdate)
                    {
                        var amount = $"{received / 1048576d:0.0} MB" + (total > 0 ? $" / {total / 1048576d:0.0} MB" : "");
                        progress?.Invoke("First-time video setup: downloading " + label + " (" + amount + ")…");
                        nextUpdate = DateTime.UtcNow.AddMilliseconds(500);
                    }
                }
            }
            progress?.Invoke("First-time video setup: verifying " + label + "…");
            await using (var input = File.OpenRead(temp))
                if (!Convert.ToHexString(await SHA256.HashDataAsync(input, ct)).Equals(expected, StringComparison.OrdinalIgnoreCase)) throw new IOException("Checksum verification failed for " + name);
            File.Move(temp, destination, true);
        }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
