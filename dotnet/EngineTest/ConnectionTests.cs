using DownloadCraft.Core;
using System.Security.Cryptography;

static class ConnectionTests
{
    public static async Task<int> Run(string[] args)
    {
        var manager = new Manager(null, persist: false);
        manager.Settings.AvEnabled = false;
        manager.Settings.AutoConns = false;
        manager.Settings.MaxConns = 1;
        Engine.Apply(manager.Settings);
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(40));
        byte[] expected = Enumerable.Range(0, 3 * 1024 * 1024).Select(i => (byte)(i % 251)).ToArray();
        string hash = Convert.ToHexString(SHA256.HashData(expected));
        foreach (string mode in new[] { "keep", "chunked", "close", "plain" })
        {
            string url = args[1] + "/" + mode;
            for (int i = 0; i < 3; i++)
            {
                var probe = await Engine.ProbeAsync(new DownloadItem { Url = url }, timeout.Token);
                if (probe.Size != expected.Length || probe.Resumable != (mode != "plain"))
                    throw new Exception($"Incorrect metadata: {mode}");
            }
            var item = manager.Add(url, mode + ".bin", args[2], start: false);
            // Exercise several existing pieces using one worker, as with a resumed file.
            if (mode != "plain")
            {
                item.Size = expected.Length;
                item.Resumable = true;
                for (int offset = 0; offset < expected.Length; offset += 512 * 1024)
                    item.Segments.Add(new Segment(offset, offset + 512 * 1024));
                using var file = File.Create(item.PartPath);
                file.SetLength(expected.Length);
            }
            manager.Start(item);
            while (item.Running) await Task.Delay(20, timeout.Token);
            if (item.Status != "Complete" || Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(item.Path))) != hash)
                throw new Exception($"Download failed or incorrect: {mode}: {item.Status} {item.Error}");
            Console.WriteLine($"PASS {mode}: metadata and byte-exact download across successive pieces");
        }
        return 0;
    }
}
