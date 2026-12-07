using DownloadCraft.Core;

namespace DownloadCraft.UI;

/// <summary>Shared look for the small windows.</summary>
public class DialogBase : ThemedForm
{
    protected readonly TableLayoutPanel Grid = new() { Dock = DockStyle.Fill, AutoSize = true, ColumnCount = 4 };
    protected readonly FlowLayoutPanel ButtonsRow = new()
    {
        Dock = DockStyle.Bottom, FlowDirection = FlowDirection.RightToLeft, AutoSize = true, WrapContents = false,
    };

    public DialogBase(string title)
    {
        Text = title;
        Font = new Font("Segoe UI", 9f);
        Icon = Icons.App();
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.CenterParent;
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        Padding = new Padding(S(12));
        Grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        Grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        Grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        Grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        ButtonsRow.Padding = new Padding(0, S(10), 0, 0);
        Controls.Add(Grid);
        Controls.Add(ButtonsRow);
        KeyPreview = true;
        KeyDown += (_, e) => { if (e.KeyCode == Keys.Escape) Close(); };
    }

    protected int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);

    protected Label L(string text, int row, int col = 0, int span = 1, Color? color = null, bool bold = false)
    {
        var l = new Label
        {
            Text = text, AutoSize = true, Anchor = AnchorStyles.Left, Margin = new Padding(0, S(5), S(8), S(5)),
            ForeColor = color ?? SystemColors.ControlText,
        };
        if (bold) l.Font = new Font(Font, FontStyle.Bold);
        Grid.Controls.Add(l, col, row);
        if (span > 1) Grid.SetColumnSpan(l, span);
        return l;
    }

    protected T Put<T>(T c, int row, int col, int span = 1) where T : Control
    {
        c.Margin = new Padding(0, S(3), 0, S(3));
        if (c is TextBox or ComboBox) c.Anchor = AnchorStyles.Left | AnchorStyles.Right;
        Grid.Controls.Add(c, col, row);
        if (span > 1) Grid.SetColumnSpan(c, span);
        return c;
    }

    protected Button Btn(string text, EventHandler onClick, bool accept = false)
    {
        var b = new Button { Text = text, AutoSize = true, MinimumSize = new Size(S(88), S(28)), Margin = new Padding(S(6), 0, 0, 0) };
        b.Click += onClick;
        ButtonsRow.Controls.Add(b);
        if (accept) AcceptButton = b;
        return b;
    }

    public void PopToFront()
    {
        TopMost = true;
        var t = new System.Windows.Forms.Timer { Interval = 60 };
        t.Tick += (_, _) => { t.Stop(); if (!IsDisposed) { Native.BringToFront(Handle); Activate(); } };
        t.Start();
        var off = new System.Windows.Forms.Timer { Interval = 1500 };
        off.Tick += (_, _) => { off.Stop(); if (!IsDisposed) TopMost = false; };
        off.Start();
    }
}

public class AddUrlForm : DialogBase
{
    readonly TextBox url = new() { Width = 520 };
    readonly CheckBox auth = new() { Text = "Use authorization", AutoSize = true };
    readonly TextBox user = new() { Width = 220, Enabled = false }, pass = new() { Width = 220, Enabled = false, UseSystemPasswordChar = true };
    public string Url => url.Text.Trim();
    public Dictionary<string, string> Headers { get; } = new();

    public AddUrlForm() : base("Enter new address to download")
    {
        url.Width = S(520);
        L("Address", 0);
        Put(url, 0, 1, 3);
        try { var c = Clipboard.GetText().Trim(); if (Util.LooksLikeUrl(c)) url.Text = c; } catch (Exception) { }
        Put(auth, 1, 1);
        L("Login", 2);
        Put(user, 2, 1);
        L("Password", 3);
        Put(pass, 3, 1);
        auth.CheckedChanged += (_, _) => user.Enabled = pass.Enabled = auth.Checked;
        Btn("Cancel", (_, _) => { DialogResult = DialogResult.Cancel; Close(); });
        Btn("OK", (_, _) => Ok(), true);
        Shown += (_, _) => { url.Focus(); url.SelectAll(); };
    }

    void Ok()
    {
        var u = Url;
        if (!u.Contains("://")) url.Text = u = "http://" + u;
        if (!Util.LooksLikeUrl(u))
        {
            MessageBox.Show(this, "Please enter a valid http, https or ftp address.", AppInfo.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        if (auth.Checked && user.Text.Length > 0)
            Headers["Authorization"] = "Basic " + Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes($"{user.Text}:{pass.Text}"));
        DialogResult = DialogResult.OK;
        Close();
    }
}

public class FileInfoForm : DialogBase
{
    readonly MainForm app;
    readonly TextBox url = new(), path = new(), desc = new() { Multiline = true, Height = 54 };
    readonly ComboBox cat = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 180 };
    readonly CheckBox remember = new() { AutoSize = true };
    readonly Label size;
    readonly Button later;
    readonly string referer, hint;
    readonly Dictionary<string, string> headers;
    ProbeInfo info;
    bool nameEdited;
    public string ExpectedChecksum { get; set; } = "";

    public FileInfoForm(MainForm app, string address, string referer = "", Dictionary<string, string> headers = null,
                        string fileHint = "", string description = "") : base("Download File Info")
    {
        this.app = app;
        this.referer = referer ?? "";
        this.headers = headers ?? new();
        hint = !string.IsNullOrEmpty(fileHint) && fileHint.Contains('.') ? fileHint : "";
        ShowInTaskbar = true;
        url.Width = S(500);
        path.Width = S(460);
        desc.Width = S(500);
        desc.Height = S(54);
        var name = hint.Length > 0 ? hint : Util.FileNameFromUrl(address);
        var c0 = Util.CategoryFor(name);
        L("URL", 0); url.Text = address; Put(url, 0, 1, 3);
        L("Category", 1); cat.Items.AddRange(Util.Categories); cat.SelectedItem = c0; Put(cat, 1, 1);
        L("Save As", 2); path.Text = System.IO.Path.Combine(app.M.SaveDirFor(c0), name); Put(path, 2, 1, 2);
        var browse = Put(new Button { Text = "...", Width = S(32) }, 2, 3);
        remember.Text = $"Remember this path for \"{c0}\" category";
        Put(remember, 3, 1, 3);
        L("Description", 4); desc.Text = description ?? ""; Put(desc, 4, 1, 3);
        size = L("File size:  checking...", 5, 1, 2, Color.FromArgb(85, 85, 85));
        if (this.headers.ContainsKey("Cookie") || this.referer.Length > 0)
            L("✓ From the browser" + (this.headers.ContainsKey("Cookie") ? " (with your login cookies)" : ""), 5, 3, 1, Color.FromArgb(26, 127, 32));
        cat.SelectedIndexChanged += (_, _) =>
        {
            var n = System.IO.Path.GetFileName(path.Text);
            path.Text = System.IO.Path.Combine(app.M.SaveDirFor((string)cat.SelectedItem), n);
            remember.Text = $"Remember this path for \"{cat.SelectedItem}\" category";
        };
        path.KeyPress += (_, _) => nameEdited = true;
        browse.Click += (_, _) =>
        {
            using var d = new SaveFileDialog { FileName = System.IO.Path.GetFileName(path.Text), InitialDirectory = System.IO.Path.GetDirectoryName(path.Text) };
            if (d.ShowDialog(this) == DialogResult.OK) { path.Text = d.FileName; nameEdited = true; }
        };
        Btn("Cancel", (_, _) => Close());
        Btn("Start Download", (_, _) => AddIt(true), true);
        later = Btn("Download Later", (_, _) => AddIt(false));
        StartPosition = FormStartPosition.CenterScreen;
        _ = ProbeAsync(address);
    }

    async Task ProbeAsync(string address)
    {
        var tmp = new DownloadItem { Url = address, Referer = referer, Headers = headers };
        try { info = await Task.Run(() => Engine.ProbeAsync(tmp)); }
        catch (Exception e)
        {
            if (!IsDisposed) BeginInvoke(() => { size.Text = $"File size:  unknown ({e.Message})"; size.ForeColor = Color.FromArgb(179, 38, 30); });
            return;
        }
        if (IsDisposed) return;
        BeginInvoke(() =>
        {
            size.Text = $"File size:  {Util.Size(info.Size)}    ({(info.Resumable ? "resume supported" : "resume NOT supported")})";
            if (nameEdited) return;
            var name = info.FileName;
            if (hint.Length > 0 && (!name.Contains('.') || name == "index.html")) name = hint;
            var c = Util.CategoryFor(name);
            cat.SelectedItem = c;
            path.Text = System.IO.Path.Combine(app.M.SaveDirFor(c), name);
        });
    }

    void AddIt(bool start)
    {
        var p = path.Text.Trim();
        if (url.Text.Trim().Length == 0 || p.Length == 0) return;
        if (app.M.Snapshot().Any(t => t.Url == url.Text.Trim() && t.Status != "Complete") &&
            MessageBox.Show(this, "This address is already in the download list.\n\nAdd it again as a new download?", AppInfo.Name,
                MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        var dir = System.IO.Path.GetDirectoryName(p) ?? app.M.Settings.SaveRoot;
        if (remember.Checked) app.M.Settings.CategoryPaths[(string)cat.SelectedItem] = dir;
        var t = app.M.Add(url.Text.Trim(), System.IO.Path.GetFileName(p), dir, (string)cat.SelectedItem, desc.Text.Trim(),
                          referer, headers, false, start ? null : app.M.Queues[0].Name, info?.Size ?? -1,
                          info == null ? null : info.Resumable);
        t.ChecksumExpected = ExpectedChecksum;
        Close();
        if (start) app.StartItem(t);
        else
        {
            t.Status = app.M.Queues[0].Running ? "Queued" : "Stopped";
            app.M.PumpQueues();
            app.Flash($"Added to '{app.M.Queues[0].Name}'. Press Start Queue to begin.");
            app.RefreshList(true);
        }
    }
}

public class CompleteForm : DialogBase
{
    public CompleteForm(MainForm app, DownloadItem t) : base("Download complete")
    {
        ShowInTaskbar = true;
        StartPosition = FormStartPosition.CenterScreen;
        var head = new Label
        {
            Text = "   Download complete", Image = Icons.Small(t.Category), ImageAlign = ContentAlignment.MiddleLeft,
            Font = new Font("Segoe UI", 11f, FontStyle.Bold), AutoSize = false, Height = S(44), Width = S(520),
            TextAlign = ContentAlignment.MiddleLeft, BackColor = Color.White, BorderStyle = BorderStyle.FixedSingle,
            Margin = new Padding(0, 0, 0, S(10)),
        };
        Grid.Controls.Add(head, 0, 0);
        Grid.SetColumnSpan(head, 4);
        L("Downloaded", 1); L(Util.Size(t.Size), 1, 1, 3);
        L("Address", 2); L(t.Url.Length > 80 ? t.Url[..80] + "..." : t.Url, 2, 1, 3, Color.FromArgb(11, 87, 201));
        L("The file saved as", 3); L(t.Path, 3, 1, 3);
        L("Virus check", 5); L(t.ScanText.Length > 0 ? t.ScanText : t.ScanResult, 5, 1, 3);
        L("Checksum", 6); L(t.ChecksumResult, 6, 1, 3);
        var dont = new CheckBox { Text = "Don't show this dialog again", AutoSize = true };
        dont.CheckedChanged += (_, _) => { app.M.Settings.ShowCompleteDialog = !dont.Checked; app.M.SaveSoon(); };
        Put(dont, 4, 0, 4);
        Btn("Close", (_, _) => Close());
        Btn("Open with...", (_, _) => { MainForm.OpenWithPath(t.Path); Close(); });
        Btn("Verify checksum...", (_, _) => new ChecksumForm(app, t).Show(app));
        Btn("Open folder", (_, _) =>
        {
            System.Diagnostics.Process.Start("explorer.exe", $"/select,\"{t.Path}\"");
            Close();
        });
        Btn("Open", (_, _) => { MainForm.OpenPath(t.Path); Close(); }, true);
        Shown += (_, _) => PopToFront();
    }
}

public class DeleteForm : DialogBase
{
    readonly CheckBox files = new() { Text = "Also delete the downloaded file(s) from disk", AutoSize = true };
    public bool DeleteFiles => files.Checked;

    public DeleteForm(string what, bool anyComplete) : base("Confirm deletion")
    {
        L($"Are you sure you want to remove {what} from the list?", 0, 0, 4);
        if (anyComplete) Put(files, 1, 0, 4);
        L("Unfinished parts are always deleted.", 2, 0, 4, Color.FromArgb(85, 85, 85));
        Btn("No", (_, _) => { DialogResult = DialogResult.No; Close(); });
        Btn("Yes", (_, _) => { DialogResult = DialogResult.Yes; Close(); }, true);
    }
}

public class OptionsForm : ThemedForm
{
    readonly Settings s;

    public OptionsForm(Settings settings, string page = null)
    {
        s = settings;
        Text = "Download Craft Configuration";
        Font = new Font("Segoe UI", 9f);
        Icon = Icons.App();
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.CenterParent;
        AutoScaleMode = AutoScaleMode.Dpi;
        int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);
        ClientSize = new Size(S(620), S(430));
        var tabs = new TabControl { Dock = DockStyle.Fill, Padding = new Point(S(10), S(4)) };

        FlowLayoutPanel Page(string title)
        {
            var p = new TabPage(title) { Padding = new Padding(S(10)) };
            var f = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoScroll = true };
            p.Controls.Add(f);
            tabs.TabPages.Add(p);
            return f;
        }
        CheckBox Check(FlowLayoutPanel f, string text, bool value)
        {
            var c = new CheckBox { Text = text, Checked = value, AutoSize = true, MaximumSize = new Size(S(550), 0), Margin = new Padding(0, S(3), 0, S(3)) };
            f.Controls.Add(c);
            return c;
        }
        Label Head(FlowLayoutPanel f, string text)
        {
            var l = new Label { Text = text, AutoSize = true, Font = new Font(Font, FontStyle.Bold), Margin = new Padding(0, S(8), 0, S(2)) };
            f.Controls.Add(l);
            return l;
        }
        FlowLayoutPanel Row(FlowLayoutPanel f)
        {
            var r = new FlowLayoutPanel { AutoSize = true, WrapContents = false, Margin = new Padding(0, S(3), 0, S(3)) };
            f.Controls.Add(r);
            return r;
        }

        var g = Page("General");
        Head(g, "Catching downloads");
        var clip = Check(g, "Watch the clipboard and offer to download copied file links", s.MonitorClipboard);
        Head(g, "Windows");
        var prog = Check(g, "Show the progress window when a download starts", s.ShowProgressDialog);
        var comp = Check(g, "Show the 'Download complete' window", s.ShowCompleteDialog);
        Head(g, "Desktop");
        var tray = Check(g, "Closing the window keeps Download Craft running in the tray", s.MinimizeToTray);
        var note = Check(g, "Show a Windows notification when a download finishes", s.NotifyOnComplete);
        var snd = Check(g, "Play a sound when a download finishes", s.SoundOnComplete);

        var c = Page("Connection");
        var r1 = Row(c);
        r1.Controls.Add(new Label { Text = "Max. connections number", AutoSize = true, Anchor = AnchorStyles.Left, Margin = new Padding(0, S(6), S(8), 0) });
        var conns = new NumericUpDown { Minimum = 1, Maximum = 32, Value = Math.Clamp(s.MaxConns, 1, 32), Width = S(60) };
        r1.Controls.Add(conns);
        var auto = Check(c, "Find the best number automatically (starts at 8, tries up to 16 or the number above)", s.AutoConns);
        Head(c, "Speed limiter");
        var lim = Check(c, "Use speed limiter for all downloads", s.GlobalLimitOn);
        var r2 = Row(c);
        r2.Controls.Add(new Label { Text = "Maximum download speed (KB/sec)", AutoSize = true, Margin = new Padding(0, S(6), S(8), 0) });
        var kb = new NumericUpDown { Minimum = 1, Maximum = 10_000_000, Value = Math.Max(1, s.GlobalLimitKb), Width = S(90), Increment = 50 };
        r2.Controls.Add(kb);
        Head(c, "Proxy");
        var modes = new[] { ("system", "Use the Windows proxy settings (recommended)"), ("none", "No proxy"),
                            ("http", "HTTP proxy"), ("socks5", "SOCKS5 proxy") };
        var radios = new List<(string, RadioButton)>();
        foreach (var (k, t) in modes)
        {
            var rb = new RadioButton { Text = t, AutoSize = true, Checked = s.ProxyMode == k, Margin = new Padding(0, S(2), 0, S(2)) };
            c.Controls.Add(rb);
            radios.Add((k, rb));
        }
        var r3 = Row(c);
        r3.Controls.Add(new Label { Text = "Address", AutoSize = true, Margin = new Padding(S(18), S(6), S(6), 0) });
        var host = new TextBox { Text = s.ProxyHost, Width = S(200) };
        r3.Controls.Add(host);
        r3.Controls.Add(new Label { Text = "Port", AutoSize = true, Margin = new Padding(S(12), S(6), S(6), 0) });
        var port = new NumericUpDown { Minimum = 1, Maximum = 65535, Value = Math.Clamp(s.ProxyPort, 1, 65535), Width = S(80) };
        r3.Controls.Add(port);

        var sv = Page("Save To");
        sv.Controls.Add(new Label { Text = "Default download directory", AutoSize = true });
        var r4 = Row(sv);
        var root = new TextBox { Text = s.SaveRoot, Width = S(440) };
        var br = new Button { Text = "Browse...", AutoSize = true };
        br.Click += (_, _) =>
        {
            using var d = new FolderBrowserDialog { SelectedPath = root.Text };
            if (d.ShowDialog(this) == DialogResult.OK) root.Text = d.SelectedPath;
        };
        r4.Controls.Add(root);
        r4.Controls.Add(br);
        var catf = Check(sv, "Save each category in its own folder (Compressed, Documents, Music...)", s.CategoryFolders);
        var forget = new Button { Text = "Forget remembered category paths", AutoSize = true, Margin = new Padding(0, S(8), 0, 0) };
        forget.Click += (_, _) => { s.CategoryPaths.Clear(); MessageBox.Show(this, Theme.T("Remembered category paths were cleared."), AppInfo.Name); };
        sv.Controls.Add(forget);

        var appearance = Page("Appearance");
        Head(appearance, "Theme");
        var themes = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = S(200) };
        themes.Items.AddRange(new object[] { "Light", "Dark", "System" });
        themes.SelectedIndex = Math.Max(0, Array.IndexOf(new[] { "light", "dark", "system" }, s.Theme));
        appearance.Controls.Add(themes);
        Head(appearance, "Language");
        var language = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = S(200) };
        language.Items.AddRange(new object[] { "English", "العربية (Arabic)" }); language.SelectedIndex = s.Language == "ar" ? 1 : 0;
        appearance.Controls.Add(language);
        appearance.Controls.Add(new Label { Text = "Arabic includes settings and the User Guide.", AutoSize = true });
        var floating = Check(appearance, "Floating speed window", s.ShowFloating);

        var video = Page("Video and safety");
        var videoButton = Check(video, "Show browser video download button", s.VideoButton);
        var toMp4 = Check(video, "Convert video to MP4 when possible", s.VideoToMp4);
        var useFfmpeg = Check(video, "Use ffmpeg when available", s.UseFfmpeg);
        Head(video, "ffmpeg path (blank to find automatically)");
        var ffmpeg = new TextBox { Text = s.FfmpegPath, Width = S(500) }; video.Controls.Add(ffmpeg);
        var verify = Check(video, "Verify supplied checksums after download", s.VerifyChecksums);
        var scan = Check(video, "Scan downloaded files with Windows Defender", s.AvEnabled);
        var keepHistory = Check(video, "Keep download history", s.KeepHistory);

        var bottom = new FlowLayoutPanel { Dock = DockStyle.Bottom, FlowDirection = FlowDirection.RightToLeft, Height = S(44), Padding = new Padding(S(8)) };
        var cancel = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, Width = S(88), Height = S(28) };
        var ok = new Button { Text = "OK", Width = S(88), Height = S(28) };
        ok.Click += (_, _) =>
        {
            s.MonitorClipboard = clip.Checked; s.ShowProgressDialog = prog.Checked; s.ShowCompleteDialog = comp.Checked;
            s.MinimizeToTray = tray.Checked; s.NotifyOnComplete = note.Checked; s.SoundOnComplete = snd.Checked;
            s.MaxConns = (int)conns.Value; s.AutoConns = auto.Checked; s.GlobalLimitOn = lim.Checked; s.GlobalLimitKb = (int)kb.Value;
            s.ProxyMode = radios.First(x => x.Item2.Checked).Item1; s.ProxyHost = host.Text.Trim(); s.ProxyPort = (int)port.Value;
            s.SaveRoot = root.Text.Trim().Length > 0 ? root.Text.Trim() : s.SaveRoot; s.CategoryFolders = catf.Checked;
            s.Theme = new[] { "light", "dark", "system" }[themes.SelectedIndex]; s.Language = language.SelectedIndex == 1 ? "ar" : "en";
            s.ShowFloating = floating.Checked; s.VideoButton = videoButton.Checked; s.VideoToMp4 = toMp4.Checked;
            s.UseFfmpeg = useFfmpeg.Checked; s.FfmpegPath = ffmpeg.Text.Trim(); s.VerifyChecksums = verify.Checked;
            s.AvEnabled = scan.Checked; s.KeepHistory = keepHistory.Checked;
            DialogResult = DialogResult.OK;
            Close();
        };
        bottom.Controls.Add(cancel);
        bottom.Controls.Add(ok);
        Controls.Add(tabs);
        Controls.Add(bottom);
        if (page != null) {
            string title = page == "Proxy" ? "Connection" : page;
            var selected = tabs.TabPages.Cast<TabPage>().FirstOrDefault(p => p.Text == title);
            if (selected != null) tabs.SelectedTab = selected;
        }
        AcceptButton = ok;
        CancelButton = cancel;
    }
}
