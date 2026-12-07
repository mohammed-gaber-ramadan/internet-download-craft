using DownloadCraft.Core;

namespace DownloadCraft.UI;

public class PropertiesForm : DialogBase
{
    public PropertiesForm(MainForm app, DownloadItem item, bool refresh = false) : base(refresh ? "Refresh download address" : "Properties")
    {
        L(item.FileName, 0, 0, 4, null, true);
        L("Address", 1);
        var url = Put(new TextBox { Text = item.Url, Width = S(550) }, 1, 1, 3);
        L("Save As", 2); L(item.Path, 2, 1, 3);
        L("Description", 3);
        var description = Put(new TextBox { Text = item.Description, Width = S(550) }, 3, 1, 3);
        L("Expected checksum", 4);
        var checksum = Put(new TextBox { Text = item.ChecksumExpected, Width = S(550) }, 4, 1, 3);
        L("Paste MD5, SHA-1, SHA-256 or SHA-512 from the file's publisher.", 5, 1, 3);
        L("Stop an active download before changing its address. Resume only with a link to the same file.", 6, 0, 4);
        var state = L("", 7, 0, 4);
        L("Virus check", 8); L(item.ScanText.Length > 0 ? item.ScanText : item.ScanResult, 8, 1, 3);
        L("Checksum", 9); L(item.ChecksumResult, 9, 1, 3);
        if (item.SubtitlePath.Length > 0) { L("Subtitles", 10); L(item.SubtitlePath, 10, 1, 3); }
        Btn("Cancel", (_, _) => Close());
        Btn("OK", (_, _) =>
        {
            if (!Uri.TryCreate(url.Text.Trim(), UriKind.Absolute, out var uri) || uri.Scheme is not ("http" or "https" or "ftp"))
            { state.Text = "Enter a valid HTTP, HTTPS or FTP address."; return; }
            if (item.Running) { state.Text = "Stop the download first, then reopen Properties."; return; }
            if (item.Kind == "media" && url.Text.Trim() != item.Url) { state.Text = "Add the new video link as a new download so its pieces can be read again."; return; }
            if (checksum.Text.Trim().Length > 0 && Safety.CleanChecksum(checksum.Text).Item1 == null)
            { state.Text = "That doesn't look like a checksum."; return; }
            item.Url = url.Text.Trim(); item.Description = description.Text; item.ChecksumExpected = checksum.Text.Trim();
            app.M.SaveSoon(); app.RefreshList(true); Close();
        }, true);
    }
}
