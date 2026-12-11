using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

public class YoutubeChoice
{
    public string Format { get; set; }
    public string Label { get; set; }
    public string Extension { get; set; }
    /// <summary>1-based entry of a multi-video post (X, Instagram carousel...); 0 for a single video.</summary>
    public int Item { get; set; }
}

/// <summary>Page extraction for YouTube and the other supported sites (see <see cref="Sites"/>), independent of
/// browser stream detection. Every invocation is single-video.</summary>
public static class Youtube
{
    public static string CleanUrl(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var u) || u.Scheme != "https" || !u.IsDefaultPort || u.UserInfo.Length > 0) return null;
        string id = null;
        if (u.Host == "youtu.be") id = u.AbsolutePath.Trim('/');
        else if (u.Host is "youtube.com" or "www.youtube.com" or "m.youtube.com" or "music.youtube.com")
        {
            if (u.AbsolutePath == "/watch")
            {
                var ids = u.Query.TrimStart('?').Split('&').Where(p => p.Split('=')[0] == "v").ToList();
                if (ids.Count == 1) id = Uri.UnescapeDataString(ids[0][2..]);
            }
            else
            {
                var p = u.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
                if (p.Length == 2 && p[0] is "shorts" or "embed" or "live") id = p[1];
            }
        }
        return id != null && Regex.IsMatch(id, "^[A-Za-z0-9_-]{11}$") ? "https://www.youtube.com/watch?v=" + id : null;
    }

    static List<string> Common(string url, string tools) => new()
    {
        "--ignore-config", "--no-plugin-dirs", "--no-playlist", "--no-warnings", "--no-colors",
        "--socket-timeout", "20", "--retries", "2", "--no-check-formats",
        "--js-runtimes", "node:" + Path.Combine(tools, "node.exe"),
        "--ffmpeg-location", tools,
    };

    public static async Task<string> ProcessAsync(string exe, IEnumerable<string> args, CancellationToken ct, Action<string> line = null, string site = "YouTube")
    {
        var psi = new ProcessStartInfo(exe) { UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var a in args) psi.ArgumentList.Add(a);
        using var p = Process.Start(psi) ?? throw new IOException("Could not start the YouTube extractor.");
        using var cancel = ct.Register(() => { try { if (!p.HasExited) p.Kill(entireProcessTree: true); }
            catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { } });
        var output = new StringBuilder();
        var errors = new StringBuilder();
        async Task Read(StreamReader reader, StringBuilder buffer)
        {
            while (await reader.ReadLineAsync() is string s)
            {
                // Bound diagnostics, including long extraction JSON, without blocking pipe drainage.
                if (buffer.Length < 16 * 1024 * 1024) buffer.AppendLine(s);
                line?.Invoke(s);
            }
        }
        await Task.WhenAll(Read(p.StandardOutput, output), Read(p.StandardError, errors), p.WaitForExitAsync());
        ct.ThrowIfCancellationRequested(); // The child tree has exited before cleanup starts.
        if (p.ExitCode != 0) throw new MediaException(Error(errors.ToString(), site));
        return output.ToString();
    }

    public static string Error(string diagnostic, string site = "YouTube")
    {
        var s = diagnostic.ToLowerInvariant();
        if (s.Contains("drm")) return "This video is DRM-protected and cannot be downloaded.";
        if (s.Contains("requested format") || s.Contains("format is not available")) return "The selected quality is no longer available. Click Download this video again to refresh formats.";
        if (s.Contains("unsupported url"))
            return $"No video was found at this {site} address. Open the post or video itself and try again.";
        if (s.Contains("no video could be found") || s.Contains("there is no video") || s.Contains("no video formats"))
            return $"This {site} post has no downloadable video.";
        if (s.Contains("429") || s.Contains("rate-limit") || s.Contains("rate limit") || s.Contains("too many requests"))
            return $"{site} is limiting requests right now. Wait a few minutes and try again.";
        if (s.Contains("private") || s.Contains("unavailable") || s.Contains("removed") || s.Contains("not available"))
            return "This video is unavailable, private, removed, or restricted in your region.";
        if (s.Contains("sign in") || s.Contains("login") || s.Contains("log in") || s.Contains("logged") || s.Contains("cookies") || s.Contains("members")
            || s.Contains("age-restricted") || s.Contains("age restricted") || s.Contains("403") || s.Contains("401") || s.Contains("bot"))
            return site == "YouTube"
                ? "YouTube requires access or verification for this video. Download Craft cannot bypass this restriction."
                : $"{site} only shows this video to signed-in people. Sign in to {site} in this browser, refresh the page and try again. Download Craft cannot bypass private or restricted content.";
        var last = diagnostic.Trim().Split('\n').LastOrDefault() ?? "";
        return site + " format lookup/download failed. " + (last.Length > 250 ? last[..250] : last);
    }

    static readonly Regex FormatId = new("^[A-Za-z0-9_.=-]+$");
    public static readonly Regex FormatSpec = new("^[A-Za-z0-9_.=-]+(\\+[A-Za-z0-9_.=-]+)?$");

    public static (string Title, List<YoutubeChoice> Choices) Parse(JsonObject data, string url, string site = "YouTube")
    {
        int item = 0;
        var postTitle = (string)data["title"];
        if (site == "YouTube")
        {
            if ((string)data["id"] != new Uri(url).Query[3..] || (string)data["_type"] is "playlist" or "multi_video")
                throw new MediaException("YouTube returned a different video. Click the button again on the current video.");
        }
        else if ((string)data["_type"] is "playlist" or "multi_video")
        {
            // A post with several videos (X, Instagram carousel, Reddit gallery): offer its first video.
            var entries = (data["entries"] as JsonArray ?? new()).ToList();
            var index = entries.FindIndex(e => e is JsonObject o && o["formats"] is JsonArray f && f.Count > 0);
            if (index < 0) throw new MediaException($"This {site} post has no downloadable video.");
            var entry = (JsonObject)entries[index];
            item = int.TryParse(entry["playlist_index"]?.ToString(), out var position) && position > 0 ? position : index + 1;
            data = entry;
        }
        if ((bool?)data["is_live"] == true || (string)data["live_status"] is "is_upcoming" or "is_live")
            throw new MediaException($"Live and upcoming {site} videos are not supported.");
        bool Unprotected(JsonObject f) => f["has_drm"] == null ||
            (f["has_drm"] is JsonValue value && value.TryGetValue<bool>(out var drm) && !drm);
        var formats = (data["formats"] as JsonArray ?? new()).OfType<JsonObject>()
            .Where(f => Unprotected(f) && FormatId.IsMatch((string)f["format_id"] ?? "")
                        && ((string)f["url"] ?? "").StartsWith("https://")).ToList();
        string Text(JsonObject f, string key) => f?[key] is JsonValue v && v.TryGetValue<string>(out var t) ? t : null;
        double Number(JsonObject f, string key) => double.TryParse(f[key]?.ToString(), NumberStyles.Float, CultureInfo.InvariantCulture, out var n) ? n : 0;
        // Many sites leave codecs unset on ordinary MP4 files: unknown means "probably has it", never "none".
        bool Video(JsonObject f)
        {
            var v = Text(f, "vcodec");
            if (v is "none" or "images" || Text(f, "protocol") == "mhtml") return false;
            return v != null || Number(f, "height") > 0 || Text(f, "video_ext") is string ve && ve != "none"
                   || Text(f, "ext") is "mp4" or "webm" or "mov" or "m4v" or "flv" or "mkv";
        }
        bool Audio(JsonObject f)
        {
            var a = Text(f, "acodec");
            if (a == "none") return false;
            return a != null || Video(f) || Text(f, "vcodec") == "none" || Text(f, "audio_ext") is string ae && ae != "none"
                   || Text(f, "ext") is "m4a" or "mp3" or "aac" or "opus" or "ogg" or "oga" or "wav" or "flac";
        }
        var audio = formats.Where(f => Audio(f) && !Video(f)).OrderByDescending(f => Number(f, "abr")).ThenByDescending(f => Number(f, "tbr")).FirstOrDefault();
        var choices = new List<YoutubeChoice>();
        var youtube = site == "YouTube";
        foreach (var f in formats.Where(Video).OrderByDescending(f => Number(f, "height"))
                     .ThenByDescending(f => !youtube && Text(f, "ext") == "mp4" ? 1 : 0).ThenByDescending(f => Number(f, "tbr"))
                     .GroupBy(f => Number(f, "height")).Select(g => g.First()).Take(8))
        {
            bool muxed = Audio(f), silent = !muxed && audio == null;
            if (silent && youtube) continue;
            var extension = youtube ? "mkv"
                : Text(f, "ext") is "mp4" or "m4v" && (muxed || silent || Text(audio, "ext") is "m4a" or "mp4" or "aac") ? "mp4" : "mkv";
            var height = Number(f, "height");
            var quality = height > 0 ? $"{height:0}p" : Text(f, "format_note") is string note && note.Length is > 0 and < 30 ? note : "Best quality";
            choices.Add(new YoutubeChoice { Format = (string)f["format_id"] + (muxed || silent ? "" : "+" + (string)audio["format_id"]),
                Label = silent ? $"{quality} video, no sound ({extension.ToUpperInvariant()})" : $"{quality} video + audio ({extension.ToUpperInvariant()})",
                Extension = extension, Item = item });
        }
        if (audio != null || formats.Any(Audio))
            choices.Add(new YoutubeChoice { Format = (string)(audio ?? formats.Where(Audio).OrderByDescending(f => Number(f, "tbr")).First())["format_id"],
                Label = "MP3 audio", Extension = "mp3", Item = item });
        if (choices.Count == 0) throw new MediaException("No unprotected downloadable formats are available for this video.");
        return ((string)data["title"] ?? postTitle ?? site + " video", choices);
    }

    /// <summary>Signed-in access for sites other than YouTube: the browser's cookies for that site and its user agent.</summary>
    static void Access(List<string> args, string site, string url, string cookies, string userAgent, string cookieFile)
    {
        if (site == "YouTube") return;
        if (Sites.CookieFile(url, cookies) is string jar) { File.WriteAllText(cookieFile, jar); args.AddRange(new[] { "--cookies", cookieFile }); }
        if (Sites.CleanAgent(userAgent) is { Length: > 0 } ua) args.AddRange(new[] { "--user-agent", ua });
    }

    public static async Task<(string Title, List<YoutubeChoice> Choices)> LookupAsync(string url, CancellationToken ct, Action<string> progress = null,
        string cookies = null, string userAgent = null)
    {
        var target = Sites.Clean(url) ?? throw new MediaException("Open a supported video page first.");
        url = target.Url;
        var site = target.Site.Name;
        var tools = await YoutubeTools.EnsureAsync(ct, progress);
        progress?.Invoke($"Checking available formats on {site}…");
        var args = Common(url, tools);
        var cookieFile = Path.Combine(Path.GetTempPath(), "dcraft-" + Guid.NewGuid().ToString("N") + ".cookies");
        try
        {
            Access(args, site, url, cookies, userAgent, cookieFile);
            args.AddRange(new[] { "--dump-single-json", "--skip-download", "--", url });
            using var extraction = CancellationTokenSource.CreateLinkedTokenSource(ct);
            extraction.CancelAfter(TimeSpan.FromSeconds(90));
            string json;
            try { json = await ProcessAsync(Path.Combine(tools, "yt-dlp.exe"), args, extraction.Token, null, site); }
            catch (OperationCanceledException) when (!ct.IsCancellationRequested)
            { throw new MediaException($"{site} did not return formats within 90 seconds. Check your connection and try again."); }
            return Parse(JsonNode.Parse(json) as JsonObject ?? throw new MediaException($"{site} returned invalid format information."), url, site);
        }
        finally { try { File.Delete(cookieFile); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    public static string TempDir(DownloadItem it) => Path.Combine(it.SaveDir, ".dcyoutube-" + it.Id);

    public static async Task RunAsync(DownloadItem it, Manager m)
    {
        var ct = it.Cts.Token;
        var temp = TempDir(it);
        try
        {
            var target = Sites.Clean(it.Url) ?? throw new MediaException("Invalid video address.");
            var url = target.Url;
            var site = target.Site.Name;
            if (it.Youtube == null || !FormatSpec.IsMatch(it.Youtube.Format ?? "") || it.Youtube.Extension is not ("mp3" or "mkv" or "mp4") || it.Youtube.Item < 0)
                throw new MediaException($"Choose an available {site} format again.");
            it.Error = "";
            var tools = await YoutubeTools.EnsureAsync(ct);
            Directory.CreateDirectory(temp);
            var args = Common(url, tools);
            Access(args, site, url, it.Headers.GetValueOrDefault("Cookie"), it.Headers.GetValueOrDefault("User-Agent"), Path.Combine(temp, "cookies.txt"));
            if (it.Youtube.Item > 0) args.AddRange(new[] { "--playlist-items", it.Youtube.Item.ToString(CultureInfo.InvariantCulture) });
            args.AddRange(new[] { "--newline", "--no-simulate", "--no-overwrites", "-f", it.Youtube.Format,
                "-o", Path.Combine(temp, "media.%(ext)s"), "--print", "after_move:filepath", "--progress",
                "--progress-template", "download:DC:%(progress.downloaded_bytes)s:%(progress.total_bytes_estimate)s:%(progress._percent_str)s" });
            if (it.Youtube.Extension == "mp3") args.AddRange(new[] { "--extract-audio", "--audio-format", "mp3", "--audio-quality", "192K" });
            else args.AddRange(new[] { "--merge-output-format", it.Youtube.Extension, "--remux-video", it.Youtube.Extension });
            args.AddRange(new[] { "--", url });
            it.Status = "Downloading";
            await ProcessAsync(Path.Combine(tools, "yt-dlp.exe"), args, ct, line =>
            {
                if (line.StartsWith("DC:"))
                {
                    var progress = line.Split(':');
                    if (progress.Length >= 4)
                    {
                        if (long.TryParse(progress[1], out var bytes)) Interlocked.Exchange(ref it.MediaBytes, bytes);
                        if (double.TryParse(progress[3].Trim().TrimEnd('%'), CultureInfo.InvariantCulture, out var percent))
                        { it.MediaTotal = 1000; it.MediaDone = (int)(percent * 10); }
                    }
                }
                if (line.StartsWith("[Merger]") || line.StartsWith("[ExtractAudio]") || line.StartsWith("[VideoRemuxer]")) it.Status = "Converting";
                if (line.StartsWith("[download]") && Regex.Match(line, @"(\d+(?:\.\d+)?)%").Groups[1] is var g && g.Success
                    && double.TryParse(g.Value, CultureInfo.InvariantCulture, out var pct))
                { it.MediaTotal = 1000; it.MediaDone = (int)(pct * 10); }
            }, site);
            ct.ThrowIfCancellationRequested();
            var source = Path.Combine(temp, "media." + it.Youtube.Extension);
            if (!File.Exists(source) || new FileInfo(source).Length == 0) throw new MediaException("The extractor did not produce a complete media file.");
            lock (it.Lock)
            {
                ct.ThrowIfCancellationRequested();
                var final = Util.UniquePath(it.Path);
                File.Move(source, final); // Never overwrite a completed file.
                it.FileName = Path.GetFileName(final);
                it.Size = new FileInfo(final).Length;
                it.Status = "Complete";
                it.CompletedAt = Util.Now();
            }
            m.AfterDownload(it);
            it.Status = "Complete";
            m.Post("complete", it);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { it.Status = it.CancelRequested ? "Cancelled" : "Paused"; }
        catch (Exception e) { it.Status = "Error"; it.Error = e.Message; m.Post("error", it); }
        finally
        {
            try { if (Directory.Exists(temp)) Directory.Delete(temp, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            it.Speed = 0; it.Running = false; m.Finished(it);
        }
    }
}

/// <summary>Short-lived selections bind a queue request to one lookup and one canonical video.</summary>
public class YoutubeBridge
{
    class LookupProgress { public volatile string Message = "Finding available formats…"; }
    readonly Action<string, JsonObject> enqueue;
    readonly SemaphoreSlim slots = new(2);
    readonly ConcurrentDictionary<string, (DateTime Expires, string Url, string Title, List<YoutubeChoice> Choices, string Site, string Cookies, string UserAgent)> found = new();
    readonly ConcurrentDictionary<string, (string Url, DateTime Expires, CancellationTokenSource Cts, Task<JsonObject> Task, LookupProgress Progress)> jobs = new();
    public YoutubeBridge(Action<string, JsonObject> enqueue) { this.enqueue = enqueue; }
    static string Text(JsonObject d, string key, int max)
    {
        var v = (d[key] as JsonValue)?.TryGetValue<string>(out var t) == true ? t : "";
        return v.Length > max ? "" : v;
    }
    public void Stop() { foreach (var job in jobs.Values) job.Cts.Cancel(); }
    public async Task<JsonObject> RequestAsync(string path, JsonObject data)
    {
        try
        {
            var target = Sites.Clean((string)data?["url"]) ?? throw new MediaException("Open a supported video page first.");
            var url = target.Url;
            var site = target.Site.Name;
            foreach (var x in found.Where(x => x.Value.Expires < DateTime.UtcNow)) found.TryRemove(x.Key, out _);
            foreach (var x in jobs.Where(x => x.Value.Expires < DateTime.UtcNow))
                if (jobs.TryRemove(x.Key, out var expired)) { expired.Cts.Cancel(); }
            if (path is "/youtube/result" or "/youtube/cancel")
            {
                var id = (string)data["job"] ?? "";
                if (!jobs.TryGetValue(id, out var job) || job.Url != url) throw new MediaException("Format lookup expired. Click the video button again.");
                if (path == "/youtube/cancel") { if (jobs.TryRemove(id, out _)) job.Cts.Cancel(); return new JsonObject { ["ok"] = true }; }
                if (!job.Task.IsCompleted) return new JsonObject { ["ok"] = true, ["pending"] = true, ["job"] = id, ["status"] = job.Progress.Message };
                jobs.TryRemove(id, out _);
                return await job.Task;
            }
            if (path == "/youtube/formats")
            {
                if (!await slots.WaitAsync(0)) throw new MediaException("Another format lookup is running. Please try again shortly.");
                // Sign-in cookies are only kept for sites other than YouTube (YouTube keeps its earlier behaviour).
                string cookies = site == "YouTube" ? "" : Text(data, "cookies", 16000), userAgent = site == "YouTube" ? "" : Sites.CleanAgent(Text(data, "userAgent", 600));
                var timeout = new CancellationTokenSource(TimeSpan.FromMinutes(8));
                var id = Guid.NewGuid().ToString("N");
                var progress = new LookupProgress();
                var task = Task.Run(async () =>
                {
                    try
                    {
                        var (title, choices) = await Youtube.LookupAsync(url, timeout.Token, message => progress.Message = message, cookies, userAgent);
                        var token = Guid.NewGuid().ToString("N");
                        found[token] = (DateTime.UtcNow.AddMinutes(10), url, title, choices, site, cookies, userAgent);
                        return new JsonObject { ["ok"] = true, ["url"] = url, ["token"] = token, ["title"] = title,
                            ["items"] = new JsonArray(choices.Select((c, i) => (JsonNode)new JsonObject { ["id"] = i, ["label"] = c.Label }).ToArray()) };
                    }
                    catch (Exception e) { return new JsonObject { ["ok"] = false, ["error"] = e is OperationCanceledException ? $"{site} format lookup stopped or timed out. Please try again." : e.Message }; }
                    finally { slots.Release(); }
                });
                jobs[id] = (url, DateTime.UtcNow.AddMinutes(9), timeout, task, progress);
                return new JsonObject { ["ok"] = true, ["pending"] = true, ["job"] = id, ["status"] = progress.Message };
            }
            var key = (string)data["token"] ?? "";
            if (!int.TryParse(data["choice"]?.ToString(), out var choice) || !found.TryGetValue(key, out var entry)
                || entry.Url != url || entry.Expires < DateTime.UtcNow || choice < 0 || choice >= entry.Choices.Count)
                throw new MediaException("This format selection expired. Click Download this video again.");
            if (!found.TryRemove(key, out _)) throw new MediaException("This selection was already sent to the queue.");
            var selected = entry.Choices[choice];
            var request = new JsonObject { ["url"] = url, ["pageTitle"] = entry.Title,
                ["format"] = selected.Format, ["extension"] = selected.Extension, ["label"] = selected.Label, ["site"] = entry.Site };
            if (selected.Item > 0) request["item"] = selected.Item;
            if (entry.Cookies.Length > 0) request["cookies"] = entry.Cookies;
            if (entry.UserAgent.Length > 0) request["userAgent"] = entry.UserAgent;
            enqueue("youtube", request);
            return new JsonObject { ["ok"] = true };
        }
        catch (Exception e) { return new JsonObject { ["ok"] = false, ["error"] = e is OperationCanceledException ? "YouTube format lookup timed out. Please try again." : e.Message }; }
    }
}
