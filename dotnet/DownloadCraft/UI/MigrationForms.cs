using DownloadCraft.Core;

namespace DownloadCraft.UI;

public class FindForm : DialogBase
{
    public FindForm(MainForm app, ListView list) : base("Find download")
    {
        L("Name, address or description", 0);
        var query = Put(new TextBox { Width = S(360) }, 0, 1, 3);
        var state = L("", 1, 0, 4);
        int last = -1;
        Btn("Close", (_, _) => Close());
        Btn("Find next", (_, _) => {
            var value = query.Text.Trim();
            if (value.Length == 0) return;
            for (int n = 1; n <= list.Items.Count; n++) {
                int i = (last + n) % list.Items.Count;
                var row = list.Items[i]; var t = (DownloadItem)row.Tag;
                if (!(t.FileName + "\n" + t.Url + "\n" + t.Description).Contains(value, StringComparison.OrdinalIgnoreCase)) continue;
                foreach (ListViewItem r in list.Items) r.Selected = false;
                row.Selected = row.Focused = true; row.EnsureVisible(); last = i; state.Text = ""; return;
            }
            state.Text = Theme.T("No matching downloads in this category.");
        }, true);
        query.TextChanged += (_, _) => last = -1;
    }
}

public class MoveForm : DialogBase
{
    public MoveForm(MainForm app, DownloadItem item) : base("Move/Rename")
    {
        L("Save As", 0);
        var path = Put(new TextBox { Width = S(500), Text = item.Path }, 0, 1, 3);
        L("Stop the download and its queue before moving it. Existing files will not be overwritten.", 1, 0, 4);
        var state = L("", 2, 0, 4);
        Btn("Cancel", (_, _) => Close());
        Btn("OK", (_, _) => {
            try {
                Relocate(app.M, item, path.Text.Trim());
                app.M.SaveSoon(); app.RefreshList(true); Close();
            } catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException or InvalidOperationException) {
                state.Text = Theme.T(e.Message);
            }
        }, true);
    }

    public static void Relocate(Manager manager, DownloadItem item, string destination)
    {
        if (item.Running || manager.Queues.Any(q => q.Name == item.Queue && q.Running))
            throw new InvalidOperationException("Stop the download and its queue first.");
        if (!Path.IsPathFullyQualified(destination) || string.IsNullOrWhiteSpace(Path.GetFileName(destination)))
            throw new ArgumentException("Enter an absolute file path.");
        destination = Path.GetFullPath(destination);
        if (string.Equals(destination, Path.GetFullPath(item.Path), StringComparison.OrdinalIgnoreCase)) return;
        // Streaming caches contain paths; they cannot safely move mid-download.
        if (item.Kind == "media" && item.Status != "Complete")
            throw new InvalidOperationException("Finish the streaming download before moving it.");
        if (File.Exists(destination) || Directory.Exists(destination) || File.Exists(destination + ".dcpart")) throw new IOException("The destination already exists.");
        Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
        string source = item.Status == "Complete" ? item.Path : item.PartPath;
        string target = item.Status == "Complete" ? destination : destination + ".dcpart";
        if (File.Exists(source)) File.Move(source, target);
        else if (item.Status == "Complete" || item.Downloaded > 0) throw new IOException("The downloaded file could not be found.");
        item.SaveDir = Path.GetDirectoryName(destination); item.FileName = Path.GetFileName(destination);
        item.Category = Util.CategoryFor(item.FileName);
    }
}
