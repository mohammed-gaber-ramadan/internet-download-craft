using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace DownloadCraft.Core;

public sealed class MegaQuotaException : IOException
{
    public const string Explanation = "MEGA has temporarily stopped transfers because its quota was reached. Download Craft cannot bypass this limit. Your saved progress is kept. Wait until MEGA allows transfers again, then click Resume.";
    public MegaQuotaException() : base(Explanation) { }
}

/// <summary>Public MEGA file links. Keys remain local; partial files contain ciphertext.
/// Protocol references: meganz/sdk crypto/cryptopp.cpp and webclient download2.js.
/// No MEGA client code or third-party executable is bundled.</summary>
public sealed class MegaFile
{
    public string Url { get; private set; }
    public string Name { get; private set; }
    public long Size { get; private set; }
    byte[] key, nonce, expectedMac;

    public static bool IsLink(string url) => Uri.TryCreate(url, UriKind.Absolute, out var u)
        && u.Scheme == "https" && u.Host is "mega.nz" or "www.mega.nz" or "mega.co.nz" or "www.mega.co.nz";

    static byte[] Decode(string value) => Convert.FromBase64String(value.Replace('-', '+').Replace('_', '/')
        .PadRight((value.Length + 3) / 4 * 4, '='));

    public static async Task<MegaFile> ResolveAsync(string url, CancellationToken ct)
    {
        var u = new Uri(url);
        var match = Regex.Match(u.AbsolutePath + u.Fragment, @"^/file/([\w-]{8})#([\w-]{43})$", RegexOptions.CultureInvariant);
        if (!match.Success) match = Regex.Match(u.AbsolutePath + u.Fragment, @"^/#!([\w-]{8})!([\w-]{43})$", RegexOptions.CultureInvariant);
        if (!IsLink(url) || !match.Success)
            throw new IOException("Use a public MEGA file link including its decryption key (#...). Folder and password-protected links are not supported.");
        var fullKey = Decode(match.Groups[2].Value);
        var file = new MegaFile { key = new byte[16], nonce = fullKey[16..24], expectedMac = fullKey[24..32] };
        for (int i = 0; i < 16; i++) file.key[i] = (byte)(fullKey[i] ^ fullKey[i + 16]);
        // Never send the fragment/key, browser cookies, or credentials to the API/CDN.
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(Engine.ReadTimeout);
        using var request = new HttpRequestMessage(HttpMethod.Post, "https://g.api.mega.co.nz/cs?id=" + Environment.TickCount64);
        request.Content = new StringContent(JsonSerializer.Serialize(new[] { new { a = "g", g = 1, p = match.Groups[1].Value, ssl = 2 } }), Encoding.UTF8, "application/json");
        using var response = await Engine.Client.SendAsync(request, timeout.Token);
        if ((int)response.StatusCode == 509) throw new MegaQuotaException();
        response.EnsureSuccessStatusCode();
        using var doc = JsonDocument.Parse(await response.Content.ReadAsStringAsync(timeout.Token));
        var result = doc.RootElement;
        if (result.ValueKind == JsonValueKind.Array && result.GetArrayLength() > 0) result = result[0];
        if (result.ValueKind == JsonValueKind.Number) throw ApiError(result.GetInt32());
        if (result.ValueKind != JsonValueKind.Object) throw new IOException("MEGA returned an invalid file response.");
        if (result.TryGetProperty("e", out var error) && error.TryGetInt32(out int code) && code != 0) throw ApiError(code);
        if (result.TryGetProperty("d", out var disabled) && disabled.TryGetInt32(out int d) && d != 0) throw ApiError(-16);
        if (!result.TryGetProperty("g", out var g) || g.ValueKind != JsonValueKind.String ||
            !Uri.TryCreate(g.GetString(), UriKind.Absolute, out var address) || address.Scheme != "https")
            throw new IOException("MEGA did not provide a supported secure download address. Try again later.");
        file.Url = address.AbsoluteUri.TrimEnd('/');
        file.Size = result.GetProperty("s").GetInt64();
        if (file.Size < 0) throw new IOException("MEGA returned an invalid file size.");
        try
        {
            using var aes = Aes.Create();
            aes.Key = file.key;
            var attrs = Encoding.UTF8.GetString(aes.DecryptCbc(Decode(result.GetProperty("at").GetString()), new byte[16], PaddingMode.None)).TrimEnd('\0');
            if (!attrs.StartsWith("MEGA{")) throw new CryptographicException();
            using var metadata = JsonDocument.Parse(attrs[4..]);
            file.Name = Util.SafeFileName(metadata.RootElement.GetProperty("n").GetString());
        }
        catch (Exception e) when (e is CryptographicException or FormatException or JsonException or KeyNotFoundException)
        { throw new IOException("The MEGA decryption key or file metadata is invalid."); }
        return file;
    }

    static IOException ApiError(int code) => code == -17 ? new MegaQuotaException() : new IOException(code switch
    {
        -3 or -4 or -18 => "MEGA is busy. Try again later.",
        -9 => "This MEGA file was removed or the link is invalid.",
        -16 => "This MEGA file is blocked or unavailable.",
        _ => $"MEGA could not open this file (error {code})."
    });

    /// <summary>Decrypt to a separate file; only publish it after the whole-file MAC matches.
    /// Cancellation/failure leaves the resumable ciphertext untouched.</summary>
    public async Task DecryptAsync(string source, string destination, CancellationToken ct)
    {
        using var aes = Aes.Create();
        aes.Key = key;
        var mac = new byte[16];
        var iv = nonce.Concat(nonce).ToArray();
        await using var input = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read, 1024 * 1024, true);
        if (input.Length != Size) throw new IOException("The MEGA file is incomplete.");
        await using var output = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1024 * 1024, true);
        long pos = 0;
        for (int chunk = 1; pos < Size; chunk++)
        {
            ct.ThrowIfCancellationRequested();
            int n = (int)Math.Min(Size - pos, Math.Min(chunk, 8) * 128 * 1024L);
            int padded = (n + 15) / 16 * 16;
            var plain = new byte[padded];
            await input.ReadExactlyAsync(plain.AsMemory(0, n), ct);
            var counters = new byte[padded];
            for (int i = 0; i < padded; i += 16)
            {
                nonce.CopyTo(counters, i);
                BinaryPrimitives.WriteUInt64BigEndian(counters.AsSpan(i + 8, 8), (ulong)((pos + i) / 16));
            }
            var stream = aes.EncryptEcb(counters, PaddingMode.None);
            for (int i = 0; i < n; i++) plain[i] ^= stream[i];
            var chunkMac = aes.EncryptCbc(plain, iv, PaddingMode.None);
            for (int i = 0; i < 16; i++) mac[i] ^= chunkMac[padded - 16 + i];
            mac = aes.EncryptEcb(mac, PaddingMode.None);
            await output.WriteAsync(plain.AsMemory(0, n), ct);
            pos += n;
        }
        var condensed = new byte[8];
        for (int i = 0; i < 4; i++)
        {
            condensed[i] = (byte)(mac[i] ^ mac[i + 4]);
            condensed[i + 4] = (byte)(mac[i + 8] ^ mac[i + 12]);
        }
        if (!CryptographicOperations.FixedTimeEquals(condensed, expectedMac))
            throw new IOException("MEGA integrity verification failed. Use Redownload to fetch a fresh copy.");
        ct.ThrowIfCancellationRequested();
    }
}
