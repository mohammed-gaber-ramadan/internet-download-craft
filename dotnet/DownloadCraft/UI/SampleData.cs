using System.Text.Json;

namespace DownloadCraft.UI;

public static class SampleData
{
    static readonly JsonDocument data = Load();
    static JsonDocument Load()
    {
        using var stream = typeof(SampleData).Assembly.GetManifestResourceStream("DownloadCraft.Assets.text.json");
        return JsonDocument.Parse(stream!);
    }
    public static string Value(string key) => data.RootElement.GetProperty("samples").GetProperty(key).GetString();
    public static string Image => data.RootElement.GetProperty("samples").GetProperty("images")[1][1].GetString();
    public static string AllLinks => string.Join("\n", data.RootElement.GetProperty("samples").GetProperty("all").EnumerateArray().Select(x => x[1].GetString()));
}
