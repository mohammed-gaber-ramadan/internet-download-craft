using System.Text.RegularExpressions;
using DownloadCraft.Core;

namespace DownloadCraft.UI;

// ============================================================================ video quality
public class VideoForm : DialogBase
{
    readonly MainForm app;
    readonly string url, referer, title;
    readonly Dictionary<string, string> headers;
    readonly Label state;
    readonly ListView q = new() { View = View.Details, FullRowSelect = true, HideSelection = false, MultiSelect = false };
    readonly ComboBox audio = new() { DropDownStyle = ComboBoxStyle.DropDownList, Enabled = false };
    readonly ComboBox subtitles = new() { Name = "Subtitles", DropDownStyle = ComboBoxStyle.DropDownList, Enabled = false };
    readonly TextBox path = new();
    readonly Label note;
    readonly Button start, later, asFile;
    MediaInfo info;

    public VideoForm(MainForm app, string url, string referer = "", Dictionary<string, string> headers = null, string title = "")
        : base("Download video")
    {
        this.app = app;
        this.url = url;
        this.referer = referer ?? "";
        this.headers = headers ?? new();
        this.title = title ?? "";
        ShowInTaskbar = true;
        StartPosition = FormStartPosition.CenterScreen;
        var host = Util.HostOf(this.referer.Length > 0 ? this.referer : url);
        L((this.title.Length > 0 ? (this.title.Length > 80 ? this.title[..80] : this.title) : "Streaming video") + "     " + host, 0, 0, 4, null, true);
        state = L("Reading the video information...", 1, 0, 4, Color.FromArgb(154, 103, 0));
        q.Width = S(600);
        q.Height = S(170);
        foreach (var (t, w, a) in new (string, int, HorizontalAlignment)[] { ("Quality", 150, HorizontalAlignment.Left),
                 ("Resolution", 100, HorizontalAlignment.Left), ("Bit rate", 90, HorizontalAlignment.Right),
                 ("Estimated size", 110, HorizontalAlignment.Right), ("Format", 90, HorizontalAlignment.Left) })
            q.Columns.Add(t, S(w), a);
        Put(q, 2, 0, 4);
        L("Audio", 3);
        audio.Width = S(320);
        Put(audio, 3, 1, 3);
        L("Subtitles", 4);
        subtitles.Width = S(320);
        Put(subtitles, 4, 1, 3);
        L("Save As", 5);
        var name = this.title.Length > 0 ? Util.SafeFileName(this.title) : Path.GetFileNameWithoutExtension(Util.FileNameFromUrl(url));
        if (name.Length == 0 || new[] { "master", "index", "playlist", "manifest", "video" }.Contains(name.ToLowerInvariant()))
            name = Util.SafeFileName((host.Length > 0 ? host : "stream") + " video");
        path.Text = Path.Combine(app.M.SaveDirFor("Video"), (name.Length > 120 ? name[..120] : name) + ".mp4");
        path.Width = S(520);
        Put(path, 5, 1, 2);
        var browse = Put(new Button { Text = "...", Width = S(32) }, 5, 3);
        browse.Click += (_, _) =>
        {
            using var d = new SaveFileDialog { FileName = Path.GetFileName(path.Text), InitialDirectory = Path.GetDirectoryName(path.Text), Filter = "Video|*.mp4;*.ts|All files|*.*" };
            if (d.ShowDialog(this) == DialogResult.OK) path.Text = d.FileName;
        };
        L("Selected subtitles are saved beside the video as a .vtt file.", 6, 0, 4);
        note = L("", 7, 0, 4, Color.FromArgb(85, 85, 85));
        Btn("Cancel", (_, _) => Close());
        start = Btn("Start Download", (_, _) => AddIt(true), true);
        later = Btn("Download Later", (_, _) => AddIt(false));
        asFile = Btn("Download as a normal file", (_, _) => { Close(); app.NewDownload(url, referer, headers, "", title, false, true); });
        start.Enabled = later.Enabled = false;
        asFile.Visible = false;
        q.SelectedIndexChanged += (_, _) => QualityChanged();
        _ = LoadAsync();
    }

    async Task LoadAsync()
    {
        try { info = await Task.Run(() => Media.DescribeAsync(url, headers, referer)); }
        catch (Exception e)
        {
            if (IsDisposed) return;
            state.Text = e.Message;
            state.ForeColor = Color.FromArgb(179, 38, 30);
            asFile.Visible = e is MediaException && (e.Message.Contains("not a") || e.Message.Contains("streaming video (HLS"));
            return;
        }
        if (IsDisposed) return;
        var ff = Media.FindFfmpeg(app.M.Settings) != null;
        string fmt = info.Container == "mp4" || (ff && app.M.Settings.VideoToMp4) ? "MP4" : "TS (MPEG)";
        state.Text = $"Length {(int)info.Duration / 60} min {(int)info.Duration % 60} s  -  {info.Qualities.Count} quality option(s). Pick one:";
        state.ForeColor = Color.FromArgb(26, 127, 32);
        foreach (var x in info.Qualities)
            q.Items.Add(new ListViewItem(new[] { x.Label.Split("  (")[0], x.Resolution, x.Bandwidth > 0 ? $"{x.Bandwidth / 1e6:0.00} Mbps" : "",
                                                  x.EstSize > 0 ? "~" + Util.Size(x.EstSize) : "", fmt }));
        q.Items[0].Selected = true;
        start.Enabled = later.Enabled = true;
        path.Text = Path.ChangeExtension(path.Text, fmt == "MP4" ? ".mp4" : ".ts");
    }

    Quality Selected => info == null || q.SelectedIndices.Count == 0 ? null : info.Qualities[q.SelectedIndices[0]];
    List<AudioChoice> Audios => Selected?.AudioGroup == null ? new() : info.Audios.Where(a => a.Group == Selected.AudioGroup).ToList();

    List<SubtitleChoice> Subtitles => Selected?.SubtitleGroup == null ? new() : info.Subtitles.Where(s => s.Group == Selected.SubtitleGroup).ToList();

    void QualityChanged()
    {
        // Mirroring the list briefly clears its selection while Windows recreates the handle.
        if (Selected == null) return;
        string previous = subtitles.SelectedItem as string;
        subtitles.Items.Clear();
        subtitles.Items.Add("None");
        foreach (var s in Subtitles) subtitles.Items.Add(s.Label);
        subtitles.SelectedIndex = previous != null && subtitles.Items.Contains(previous) ? subtitles.Items.IndexOf(previous) : 0;
        subtitles.Enabled = Subtitles.Count > 0;
        var auds = Audios;
        audio.Items.Clear();
        if (auds.Count > 0)
        {
            foreach (var a in auds) audio.Items.Add(a.Label);
            audio.SelectedIndex = Math.Max(0, auds.FindIndex(a => a.Default));
            audio.Enabled = true;
            note.Text = $"Video and sound come separately; they will be joined into one file with {(Media.FindFfmpeg(app.M.Settings) != null ? "ffmpeg" : "the built-in joiner")}.";
        }
        else
        {
            audio.Items.Add("Included in the video");
            audio.SelectedIndex = 0;
            audio.Enabled = false;
            note.Text = "";
        }
    }

    void AddIt(bool startNow)
    {
        var qq = Selected;
        if (qq == null) return;
        var auds = Audios;
        var a = auds.Count > 0 ? auds[Math.Max(0, audio.SelectedIndex)] : null;
        long est = qq.EstSize + (a != null && a.Bandwidth > 0 ? (long)(a.Bandwidth * info.Duration / 8) : 0);
        var p = path.Text.Trim();
        var t = app.M.AddMedia(url, Path.GetFileName(p), Path.GetDirectoryName(p), new MediaChoice { Video = qq.Video, Audio = a?.Track, Subtitle = subtitles.SelectedIndex > 0 ? Subtitles[subtitles.SelectedIndex - 1].Track : null, Quality = qq.Label },
                               title.Length > 120 ? title[..120] : title, referer, headers, false, startNow ? null : app.M.Queues[0].Name, est);
        Close();
        if (startNow) app.StartItem(t);
        else { t.Status = app.M.Queues[0].Running ? "Queued" : "Stopped"; app.M.PumpQueues(); app.Flash($"Added to '{app.M.Queues[0].Name}'."); }
        app.RefreshList(true);
    }
}

// ============================================================================ verify checksum
public class ChecksumForm : DialogBase
{
    readonly DownloadItem t;
    readonly MainForm app;
    readonly ProgressBar bar = new() { Maximum = 1000 };
    readonly Dictionary<string, TextBox> vals = new();
    readonly TextBox expect = new();
    readonly Label verdict;
    readonly CancellationTokenSource cts = new();
    Dictionary<string, string> result;

    public ChecksumForm(MainForm app, DownloadItem item) : base($"Verify checksum - {item.FileName}")
    {
        t = item;
        this.app = app;
        L(t.FileName, 0, 0, 4, null, true);
        L(t.Path, 1, 0, 4, Color.FromArgb(90, 102, 120));
        bar.Width = S(560);
        Put(bar, 2, 0, 4);
        int r = 3;
        foreach (var a in new[] { "md5", "sha1", "sha256" })
        {
            L(Safety.Names[a], r);
            var tb = new TextBox { ReadOnly = true, Width = S(470), Text = "calculating..." };
            Put(tb, r, 1, 3);
            vals[a] = tb;
            r++;
        }
        L("Compare with", r);
        expect.Width = S(470);
        expect.Text = t.ChecksumExpected;
        Put(expect, r, 1, 3);
        verdict = L("Paste the checksum from the website to compare.", r + 1, 1, 3, Color.FromArgb(102, 102, 102), true);
        expect.TextChanged += (_, _) => Compare();
        Btn("Close", (_, _) => Close());
        Btn("Copy SHA-256", (_, _) => { if (result != null) Clipboard.SetText(result["sha256"]); });
        FormClosed += (_, _) => cts.Cancel();
        _ = Task.Run(() =>
        {
            try
            {
                var res = Safety.Hash(t.Path, new[] { "md5", "sha1", "sha256" }, p => BeginInvoke(() => bar.Value = (int)(p * 1000)), cts.Token);
                BeginInvoke(() => { result = res; foreach (var kv in res) vals[kv.Key].Text = kv.Value; bar.Value = 1000; Compare(); });
            }
            catch (OperationCanceledException) { }
            catch (Exception e) { BeginInvoke(() => { verdict.Text = "Could not read the file: " + e.Message; verdict.ForeColor = Color.FromArgb(179, 38, 30); }); }
        });
    }

    void Compare()
    {
        if (result == null) return;
        var (algo, want) = Safety.CleanChecksum(expect.Text);
        if (algo == null)
        {
            if (expect.Text.Trim().Length > 0) { verdict.Text = "That doesn't look like a checksum."; verdict.ForeColor = Color.FromArgb(154, 103, 0); }
            return;
        }
        if (!result.ContainsKey(algo)) result[algo] = Safety.Hash(t.Path, new[] { algo })[algo];
        bool ok = result[algo] == want;
        verdict.Text = ok ? $"✔ {Safety.Names[algo]} matches - the file is intact." : $"✖ {Safety.Names[algo]} does NOT match - the file is damaged or different.";
        verdict.ForeColor = ok ? Color.FromArgb(26, 127, 32) : Color.FromArgb(179, 38, 30);
        t.ChecksumExpected = want;
        t.ChecksumResult = ok ? "OK" : "Mismatch";
        app.M.SaveSoon();
        app.RefreshList(true);
    }
}

// ============================================================================ history
public class HistoryForm : ThemedForm
{
    readonly MainForm app;
    readonly TextBox search = new() { Width = 260 };
    readonly ComboBox period = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 130 };
    readonly ComboBox type = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 130 };
    readonly ListView list = new BufferedListView { View = View.Details, FullRowSelect = true, HideSelection = false };
    readonly Label count = new() { AutoSize = true, ForeColor = Color.FromArgb(90, 102, 120) };
    readonly Panel stats = new() { Dock = DockStyle.Fill, AutoScroll = true };
    readonly TabControl tabs = new() { Dock = DockStyle.Fill };
    static readonly (string, int?)[] Periods = { ("All time", null), ("Today", 1), ("Last 7 days", 7), ("Last 30 days", 30) };

    int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);

    public HistoryForm(MainForm app)
    {
        this.app = app;
        Text = "Download history - Download Craft";
        Icon = Icons.App();
        Font = new Font("Segoe UI", 9f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(S(1040), S(620));
        StartPosition = FormStartPosition.CenterScreen;
        var p1 = new TabPage("Downloads") { Padding = new Padding(S(8)) };
        var top = new FlowLayoutPanel { Dock = DockStyle.Top, Height = S(34), WrapContents = false };
        top.Controls.Add(new Label { Text = "Search", AutoSize = true, Margin = new Padding(0, S(6), S(4), 0) });
        search.Width = S(260);
        top.Controls.Add(search);
        top.Controls.Add(new Label { Text = "Period", AutoSize = true, Margin = new Padding(S(12), S(6), S(4), 0) });
        foreach (var (n, _) in Periods) period.Items.Add(n);
        period.SelectedIndex = 0;
        top.Controls.Add(period);
        top.Controls.Add(new Label { Text = "Type", AutoSize = true, Margin = new Padding(S(12), S(6), S(4), 0) });
        type.Items.Add("All types");
        type.Items.AddRange(Util.Categories);
        type.SelectedIndex = 0;
        top.Controls.Add(type);
        count.Margin = new Padding(S(16), S(6), 0, 0);
        top.Controls.Add(count);
        list.Dock = DockStyle.Fill;
        list.SmallImageList = new ImageList { ImageSize = new Size(Icons.SmallPx, Icons.SmallPx), ColorDepth = ColorDepth.Depth32Bit };
        foreach (var c in Util.Categories) list.SmallImageList.Images.Add(c, Icons.Small(c));
        foreach (var (t, w, a) in new (string, int, HorizontalAlignment)[] { ("File Name", 300, HorizontalAlignment.Left),
                 ("Size", 90, HorizontalAlignment.Right), ("Finished on", 150, HorizontalAlignment.Left), ("Time taken", 90, HorizontalAlignment.Left),
                 ("Average speed", 110, HorizontalAlignment.Right), ("Website", 170, HorizontalAlignment.Left) })
            list.Columns.Add(t, S(w), a);
        var side = new FlowLayoutPanel { Dock = DockStyle.Right, Width = S(170), FlowDirection = FlowDirection.TopDown, Padding = new Padding(S(8), 0, 0, 0) };
        void Act(string text, Action a) { var b = new Button { Text = text, Width = S(155), Height = S(28) }; b.Click += (_, _) => a(); side.Controls.Add(b); }
        Act("Open", () => { foreach (var h in Sel().Take(1)) if (File.Exists(h.Path)) MainForm.OpenPath(h.Path); else MessageBox.Show(this, $"The file is no longer at\n{h.Path}", AppInfo.Name); });
        Act("Open folder", () => { foreach (var h in Sel().Take(1)) System.Diagnostics.Process.Start("explorer.exe", File.Exists(h.Path) ? $"/select,\"{h.Path}\"" : $"\"{Path.GetDirectoryName(h.Path)}\""); });
        Act("Download again", () => { foreach (var h in Sel().Take(1)) app.NewDownload(h.Url); });
        Act("Copy address", () => { var s = Sel(); if (s.Count > 0) Clipboard.SetText(string.Join("\r\n", s.Select(h => h.Url))); });
        Act("Remove from history", () => { app.M.History.Remove(Sel().Select(h => h.Id)); Reload(); });
        Act("Clear history...", () =>
        {
            if (MessageBox.Show(this, "Forget the whole download history?\n\nThe downloaded files stay on your disk.", AppInfo.Name, MessageBoxButtons.YesNo) == DialogResult.Yes)
            { app.M.History.Clear(); Reload(); DrawStats(); }
        });
        side.Controls.Add(new Label { Text = "Removing from history never deletes the file.", Width = S(155), Height = S(40), ForeColor = Color.FromArgb(90, 102, 120) });
        p1.Controls.Add(list);
        p1.Controls.Add(side);
        p1.Controls.Add(top);
        tabs.TabPages.Add(p1);
        var p2 = new TabPage("Statistics") { Padding = new Padding(S(10)) };
        p2.Controls.Add(stats);
        tabs.TabPages.Add(p2);
        Controls.Add(tabs);
        search.TextChanged += (_, _) => Reload();
        period.SelectedIndexChanged += (_, _) => Reload();
        type.SelectedIndexChanged += (_, _) => Reload();
        list.DoubleClick += (_, _) => { foreach (var h in Sel().Take(1)) if (File.Exists(h.Path)) MainForm.OpenPath(h.Path); };
        tabs.SelectedIndexChanged += (_, _) => { if (tabs.SelectedIndex == 1) DrawStats(); };
        Reload();
    }

    List<HistoryItem> Sel() => list.SelectedItems.Cast<ListViewItem>().Select(r => (HistoryItem)r.Tag).ToList();

    public void Reload()
    {
        var items = app.M.History.Search(search.Text, Periods[period.SelectedIndex].Item2, type.SelectedIndex > 0 ? (string)type.SelectedItem : null);
        list.BeginUpdate();
        list.Items.Clear();
        foreach (var h in items.Take(5000))
            list.Items.Add(new ListViewItem(new[] { " " + h.Name, Util.Size(h.Size), Util.Date(h.Finished), Util.Eta(h.Seconds) is var e && e.Length > 0 ? e : "<1 sec",
                                                   Util.Rate(h.Speed), h.Host }, h.Category) { Tag = h });
        list.EndUpdate();
        count.Text = $"{items.Count} download(s), {Util.Size(items.Sum(i => i.Size))}";
    }

    public void ShowStatistics() { tabs.SelectedIndex = 1; DrawStats(); }

    void DrawStats()
    {
        stats.Controls.Clear();
        var st = app.M.History.GetStats();
        var pic = new PictureBox { Dock = DockStyle.Fill };
        stats.Controls.Add(pic);
        int w = Math.Max(stats.ClientSize.Width, S(980)), h = S(520);
        var bmp = new Bitmap(w, h);
        using (var g = Graphics.FromImage(bmp))
        {
            var dark = Theme.Dark;
            Color bg = dark ? Color.FromArgb(31, 35, 41) : Color.White, card = dark ? Color.FromArgb(39, 44, 52) : Color.FromArgb(244, 247, 251),
                  fg = dark ? Color.FromArgb(230, 233, 238) : Color.FromArgb(27, 37, 51), dim = dark ? Color.FromArgb(163, 173, 187) : Color.FromArgb(90, 102, 120),
                  accent = dark ? Color.FromArgb(90, 168, 255) : Color.FromArgb(14, 79, 181), line = dark ? Color.FromArgb(59, 67, 80) : Color.FromArgb(219, 227, 238);
            g.Clear(bg);
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
            using var f9 = new Font("Segoe UI", 9f); using var f16 = new Font("Segoe UI", 16f, FontStyle.Bold); using var f10b = new Font("Segoe UI", 10f, FontStyle.Bold);
            using var f7 = new Font("Segoe UI", 7f);
            using var bFg = new SolidBrush(fg); using var bDim = new SolidBrush(dim); using var bAcc = new SolidBrush(accent);
            using var bCard = new SolidBrush(card); using var pLine = new Pen(line);
            var cards = new[] { ("Today", st.Today), ("Last 7 days", st.Week), ("Last 30 days", st.Month), ("All time", st.All) };
            int cw = (w - S(50)) / 4;
            for (int i = 0; i < 4; i++)
            {
                var r = new Rectangle(S(8) + i * (cw + S(10)), S(4), cw, S(90));
                g.FillRectangle(bCard, r); g.DrawRectangle(pLine, r);
                g.DrawString(cards[i].Item1, f9, bDim, r.X + S(12), r.Y + S(8));
                g.DrawString(Util.Size(cards[i].Item2.Item2, "0 Bytes"), f16, bAcc, r.X + S(12), r.Y + S(26));
                g.DrawString($"{cards[i].Item2.Item1} file(s)", f9, bFg, r.X + S(12), r.Y + S(62));
            }
            int y = S(110);
            void Fact(string k, string v) { g.DrawString(k, f9, bDim, S(12), y); g.DrawString(v, f9, bFg, S(150), y); y += S(20); }
            Fact("Average speed", st.AvgSpeed > 0 ? Util.Rate(st.AvgSpeed) : "-");
            if (st.Fastest != null) Fact("Fastest download", $"{st.Fastest.Name}  -  {Util.Rate(st.Fastest.Speed)}");
            if (st.Largest != null) Fact("Largest file", $"{st.Largest.Name}  -  {Util.Size(st.Largest.Size)}");
            int cy = S(190), chartW = S(560), chartH = S(240);
            g.DrawString("Downloaded per day (last 14 days)", f10b, bFg, S(8), cy);
            var cr = new Rectangle(S(8), cy + S(24), chartW, chartH);
            g.DrawRectangle(pLine, cr);
            long top = Math.Max(1, st.PerDay.Max(d => d.Size));
            float bw = (chartW - S(20)) / (float)st.PerDay.Count;
            int bottom = cr.Bottom - S(34);
            using var bBar = new SolidBrush(Color.FromArgb(47, 127, 224));
            for (int i = 0; i < st.PerDay.Count; i++)
            {
                var (label, size, _) = st.PerDay[i];
                float x0 = cr.X + S(10) + i * bw + bw * 0.18f, x1 = cr.X + S(10) + (i + 1) * bw - bw * 0.18f;
                float bh = (bottom - cr.Y - S(22)) * size / (float)top;
                if (size > 0)
                {
                    g.FillRectangle(bBar, x0, bottom - bh, x1 - x0, bh);
                    var txt = Util.Size(size).Split(' ')[0];
                    g.DrawString(txt, f7, bDim, (x0 + x1) / 2 - g.MeasureString(txt, f7).Width / 2, bottom - bh - S(14));
                }
                var parts = label.Split(' ');
                g.DrawString(parts[0], f7, bDim, (x0 + x1) / 2 - g.MeasureString(parts[0], f7).Width / 2, bottom + S(4));
                g.DrawString(parts[1], f9, bFg, (x0 + x1) / 2 - g.MeasureString(parts[1], f9).Width / 2, bottom + S(16));
            }
            int rx = S(600), ry = cy;
            void Share(string head, List<(string, long)> rows)
            {
                g.DrawString(head, f10b, bFg, rx, ry); ry += S(24);
                long tot = Math.Max(1, rows.Sum(r => r.Item2));
                if (rows.Count == 0) { g.DrawString("Nothing yet", f9, bDim, rx, ry); ry += S(26); return; }
                foreach (var (n, s) in rows.Take(6))
                {
                    g.DrawString(n.Length > 22 ? n[..22] : n, f9, bFg, rx, ry);
                    g.FillRectangle(bCard, rx + S(160), ry + S(3), S(150), S(12));
                    using var green = new SolidBrush(Color.FromArgb(47, 180, 42));
                    g.FillRectangle(green, rx + S(160), ry + S(3), S(150) * s / (float)tot, S(12));
                    g.DrawString(Util.Size(s), f9, bDim, rx + S(318), ry);
                    ry += S(22);
                }
                ry += S(10);
            }
            Share("By type", st.Categories);
            Share("Top websites", st.Hosts);
        }
        pic.Image = bmp;
    }
}

// ============================================================================ scheduler
public class SchedulerForm : ThemedForm
{
    readonly MainForm app;
    readonly ListBox queues = new();
    readonly CheckBox startOn = new() { Text = "Start download at", AutoSize = true }, stopOn = new() { Text = "Stop download at", AutoSize = true };
    readonly DateTimePicker startT = new() { Format = DateTimePickerFormat.Custom, CustomFormat = "HH:mm", ShowUpDown = true, Width = 80 };
    readonly DateTimePicker stopT = new() { Format = DateTimePickerFormat.Custom, CustomFormat = "HH:mm", ShowUpDown = true, Width = 80 };
    readonly RadioButton once = new() { Text = "One-time downloading", AutoSize = true }, daily = new() { Text = "Daily", AutoSize = true };
    readonly CheckBox[] days = new CheckBox[7];
    readonly NumericUpDown parallel = new() { Minimum = 1, Maximum = 10, Width = 50 };
    readonly ComboBox done = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 200 };
    readonly CheckBox syncOn = new() { Text = "Check finished files on their websites every", AutoSize = true };
    readonly NumericUpDown syncH = new() { Minimum = 1, Maximum = 720, Width = 60 };
    readonly Label syncInfo = new() { AutoSize = true, ForeColor = Color.FromArgb(90, 102, 120) };
    readonly ListView files = new() { View = View.Details, FullRowSelect = true };
    readonly System.Windows.Forms.Timer watch = new() { Interval = 500 };
    static readonly string[] Days = { "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
    static readonly string[] Done = { "Do nothing", "Exit Download Craft", "Turn off computer" };
    static readonly string[] DoneKeys = { "nothing", "exit", "shutdown" };

    int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);
    DownloadQueue Cur => app.M.Queues[Math.Max(0, queues.SelectedIndex)];

    public SchedulerForm(MainForm app)
    {
        this.app = app;
        Text = "Scheduler";
        Icon = Icons.App();
        Font = new Font("Segoe UI", 9f);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(S(820), S(470));
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        StartPosition = FormStartPosition.CenterParent;
        var left = new Panel { Dock = DockStyle.Left, Width = S(200), Padding = new Padding(S(10)) };
        queues.Dock = DockStyle.Fill;
        foreach (var q in app.M.Queues) queues.Items.Add(q.Name);
        var newQ = new Button { Text = "New queue", Dock = DockStyle.Bottom, Height = S(30) };
        newQ.Click += (_, _) =>
        {
            var q = new DownloadQueue { Name = $"Queue {app.M.Queues.Count + 1}" };
            app.M.Queues.Add(q);
            queues.Items.Add(q.Name);
            queues.SelectedIndex = queues.Items.Count - 1;
            app.RebuildQueueNodes();
        };
        left.Controls.Add(queues);
        left.Controls.Add(new Label { Text = "Queues", Dock = DockStyle.Top, Height = S(22) });
        left.Controls.Add(newQ);
        var tabs = new TabControl { Dock = DockStyle.Fill };
        var sp = new TabPage("Schedule") { Padding = new Padding(S(12)) };
        var g = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, AutoSize = true };
        g.Controls.Add(startOn, 0, 0); g.Controls.Add(startT, 1, 0);
        g.Controls.Add(once, 0, 1); g.SetColumnSpan(once, 3);
        g.Controls.Add(daily, 0, 2);
        var df = new FlowLayoutPanel { AutoSize = true, Width = S(520) };
        for (int i = 0; i < 7; i++) { days[i] = new CheckBox { Text = Days[i], AutoSize = true }; df.Controls.Add(days[i]); }
        g.Controls.Add(df, 0, 3); g.SetColumnSpan(df, 3);
        g.Controls.Add(stopOn, 0, 4); g.Controls.Add(stopT, 1, 4);
        g.Controls.Add(new Label { Text = "Download", AutoSize = true, Margin = new Padding(0, S(8), 0, 0) }, 0, 5);
        var pf = new FlowLayoutPanel { AutoSize = true };
        pf.Controls.Add(parallel); pf.Controls.Add(new Label { Text = "files at the same time", AutoSize = true, Margin = new Padding(S(4), S(6), 0, 0) });
        g.Controls.Add(pf, 1, 5); g.SetColumnSpan(pf, 2);
        g.Controls.Add(new Label { Text = "When done", AutoSize = true, Margin = new Padding(0, S(8), 0, 0) }, 0, 6);
        done.Items.AddRange(Done);
        g.Controls.Add(done, 1, 6); g.SetColumnSpan(done, 2);
        var sync = new GroupBox { Text = "Synchronization", AutoSize = true, Width = S(560), Padding = new Padding(S(8)) };
        var sf = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true };
        sf.Controls.Add(syncOn); sf.Controls.Add(syncH);
        sf.Controls.Add(new Label { Text = "hours, and download new versions", AutoSize = true, Margin = new Padding(S(4), S(6), 0, 0) });
        sf.SetFlowBreak(sf.Controls[^1], true);
        sf.Controls.Add(syncInfo);
        var checkNow = new Button { Text = "Check now", AutoSize = true, Margin = new Padding(S(20), 0, 0, 0) };
        checkNow.Click += (_, _) => { Apply(); app.M.CheckForUpdates(Cur.Name); watch.Start(); };
        sf.Controls.Add(checkNow);
        sync.Controls.Add(sf);
        g.Controls.Add(sync, 0, 7); g.SetColumnSpan(sync, 3);
        sp.Controls.Add(g);
        tabs.TabPages.Add(sp);
        var fp = new TabPage("Files in the queue") { Padding = new Padding(S(10)) };
        files.Dock = DockStyle.Fill;
        files.Columns.Add("File Name", S(240)); files.Columns.Add("Size", S(90), HorizontalAlignment.Right);
        files.Columns.Add("Status", S(90)); files.Columns.Add("Last check", S(180));
        var fb = new FlowLayoutPanel { Dock = DockStyle.Right, Width = S(110), FlowDirection = FlowDirection.TopDown };
        void FBtn(string t, Action a) { var b = new Button { Text = t, Width = S(100) }; b.Click += (_, _) => a(); fb.Controls.Add(b); }
        FBtn("Move up", () => MoveItem(-1)); FBtn("Move down", () => MoveItem(1));
        FBtn("Remove", () => { foreach (ListViewItem r in files.SelectedItems) ((DownloadItem)r.Tag).Queue = null; LoadFiles(); app.RefreshList(true); });
        fp.Controls.Add(files); fp.Controls.Add(fb);
        tabs.TabPages.Add(fp);
        var bottom = new FlowLayoutPanel { Dock = DockStyle.Bottom, FlowDirection = FlowDirection.RightToLeft, Height = S(44), Padding = new Padding(S(8)) };
        void BBtn(string t, Action a) { var b = new Button { Text = t, Width = S(90), Height = S(28) }; b.Click += (_, _) => a(); bottom.Controls.Add(b); }
        BBtn("Close", () => { Apply(); Close(); });
        BBtn("Apply", Apply);
        BBtn("Stop", () => { app.M.StopQueue(Cur.Name); LoadFiles(); app.RefreshList(); });
        BBtn("Start now", () => { Apply(); app.M.StartQueue(Cur.Name); LoadFiles(); app.RefreshList(); });
        Controls.Add(tabs); Controls.Add(left); Controls.Add(bottom);
        queues.SelectedIndexChanged += (_, _) => Load2();
        watch.Tick += (_, _) => { LoadFiles(); if (!Cur.Checking) watch.Stop(); };
        FormClosed += (_, _) => watch.Stop();
        queues.SelectedIndex = 0;
    }

    static DateTime T(string hm) => DateTime.Today.Add(TimeSpan.TryParse(hm, out var t) ? t : TimeSpan.Zero);

    void Load2()
    {
        var q = Cur;
        startOn.Checked = q.ScheduleStart; startT.Value = T(q.StartTime);
        stopOn.Checked = q.ScheduleStop; stopT.Value = T(q.StopTime);
        daily.Checked = q.Daily; once.Checked = !q.Daily;
        for (int i = 0; i < 7; i++) days[i].Checked = q.Days.Length > i && q.Days[i];
        parallel.Value = Math.Clamp(q.MaxParallel, 1, 10);
        done.SelectedIndex = Math.Max(0, Array.IndexOf(DoneKeys, q.WhenDone));
        syncOn.Checked = q.Sync && q.SyncEveryHours > 0;
        syncH.Value = Math.Clamp(q.SyncEveryHours > 0 ? q.SyncEveryHours : 24, 1, 720);
        LoadFiles();
    }

    void LoadFiles()
    {
        var q = Cur;
        files.Items.Clear();
        foreach (var t in app.M.Snapshot().Where(t => t.Queue == q.Name))
            files.Items.Add(new ListViewItem(new[] { t.FileName, Util.Size(t.Size, ""), t.Status, t.SyncStatus }) { Tag = t });
        syncInfo.Text = q.Checking ? "Checking now..." : q.LastSync > 0 ? "Last checked " + Util.Date(q.LastSync) : "Not checked yet";
    }

    void Apply()
    {
        var q = Cur;
        q.ScheduleStart = startOn.Checked; q.StartTime = startT.Value.ToString("HH:mm");
        q.ScheduleStop = stopOn.Checked; q.StopTime = stopT.Value.ToString("HH:mm");
        q.Daily = daily.Checked;
        q.Days = days.Select(d => d.Checked).ToArray();
        q.MaxParallel = (int)parallel.Value;
        q.WhenDone = DoneKeys[Math.Max(0, done.SelectedIndex)];
        q.Sync = syncOn.Checked;
        q.SyncEveryHours = syncOn.Checked ? (int)syncH.Value : 0;
        if (q.Sync && q.LastSync <= 0) q.LastSync = Util.Now();
        q.LastStartedDay = null;
        app.M.SaveSoon();
    }

    void MoveItem(int d)
    {
        if (files.SelectedItems.Count == 0) return;
        var t = (DownloadItem)files.SelectedItems[0].Tag;
        lock (app.M.Items)
        {
            var members = app.M.Items.Where(x => x.Queue == t.Queue).ToList();
            int i = members.IndexOf(t), j = i + d;
            if (j < 0 || j >= members.Count) return;
            int a = app.M.Items.IndexOf(t), b = app.M.Items.IndexOf(members[j]);
            (app.M.Items[a], app.M.Items[b]) = (app.M.Items[b], app.M.Items[a]);
        }
        LoadFiles();
        foreach (ListViewItem r in files.Items) r.Selected = r.Tag == t;
        app.RefreshList(true);
    }
}

// ============================================================================ grabber
public class GrabberForm : DialogBase
{
    readonly MainForm app;
    readonly TextBox url = new(), types = new();
    readonly CheckBox deep = new() { Text = "Also explore pages linked from the start page (same site, one level)", AutoSize = true };
    readonly ListView found = new() { View = View.Details, CheckBoxes = true, FullRowSelect = true };
    readonly Label state;
    readonly Button go;
    string pageTitle = "";

    public GrabberForm(MainForm app) : base("Grabber - find files on a web site")
    {
        this.app = app;
        L("Start page address", 0);
        url.Width = S(560);
        try { var c = Clipboard.GetText().Trim(); if (Util.LooksLikeUrl(c)) url.Text = c; } catch (Exception) { }
        Put(url, 0, 1, 3);
        L("File types", 1);
        types.Width = S(560);
        types.Text = app.M.Settings.GrabberTypes;
        Put(types, 1, 1, 3);
        Put(deep, 2, 1, 2);
        go = Put(new Button { Text = "Grab", Width = S(90) }, 2, 3);
        found.Width = S(700);
        found.Height = S(300);
        found.Columns.Add("Type", S(70));
        found.Columns.Add("Address", S(600));
        Put(found, 3, 0, 4);
        state = L("Enter a page address and press Grab.", 4, 0, 4, Color.FromArgb(85, 85, 85));
        Btn("Close", (_, _) => Close());
        Btn("Download checked", (_, _) => DownloadChecked(), true);
        Btn("Uncheck all", (_, _) => { foreach (ListViewItem i in found.Items) i.Checked = false; });
        Btn("Check all", (_, _) => { foreach (ListViewItem i in found.Items) i.Checked = true; });
        go.Click += async (_, _) => await GrabAsync();
    }

    async Task GrabAsync()
    {
        var start = url.Text.Trim();
        if (!start.Contains("://")) start = "https://" + start;
        var exts = Regex.Split(types.Text, @"[\s,;]+").Select(x => x.Trim('.', '*', ' ').ToLowerInvariant()).Where(x => x.Length > 0).ToHashSet();
        if (exts.Count == 0) return;
        app.M.Settings.GrabberTypes = types.Text;
        found.Items.Clear();
        go.Enabled = false;
        state.Text = "Reading the page...";
        bool explore = deep.Checked;
        try
        {
            var (files, pages) = await Task.Run(async () =>
            {
                var result = new SortedDictionary<string, string>();
                var seen = new HashSet<string>();
                var toVisit = new List<string> { start };
                for (int depth = 0; depth <= (explore ? 1 : 0) && toVisit.Count > 0; depth++)
                {
                    var next = new List<string>();
                    foreach (var p in toVisit.Take(40))
                    {
                        if (!seen.Add(p)) continue;
                        string html, final;
                        try
                        {
                            var (d, f, ct) = await Media.FetchAsync(p, null, "");
                            if (!ct.Contains("html") && !ct.Contains("xml")) continue;
                            html = System.Text.Encoding.UTF8.GetString(d);
                            final = f;
                        }
                        catch (Exception) when (p != start) { continue; }
                        if (p == start)
                        {
                            var tm = Regex.Match(html, @"<title[^>]*>(.*?)</title>", RegexOptions.IgnoreCase | RegexOptions.Singleline);
                            pageTitle = tm.Success ? System.Net.WebUtility.HtmlDecode(tm.Groups[1].Value.Trim()) : "";
                        }
                        var host = new Uri(final).Host;
                        foreach (Match lm in Regex.Matches(html, @"(?:href|src|data-src)\s*=\s*[""']([^""'#]+)", RegexOptions.IgnoreCase))
                        {
                            if (!Uri.TryCreate(new Uri(final), System.Net.WebUtility.HtmlDecode(lm.Groups[1].Value.Trim()), out var abs)) continue;
                            if (abs.Scheme is not ("http" or "https")) continue;
                            var e = Util.ExtOf(abs.AbsolutePath);
                            if (exts.Contains(e)) result.TryAdd(abs.ToString(), e);
                            else if (explore && abs.Host == host && (e.Length == 0 || e is "html" or "htm" or "php" or "aspx")) next.Add(abs.ToString());
                        }
                    }
                    toVisit = next;
                }
                return (result, seen.Count);
            });
            foreach (var (u, e) in files) found.Items.Add(new ListViewItem(new[] { e.ToUpperInvariant(), u }) { Checked = true });
            state.Text = $"Found {files.Count} file(s) on {pages} page(s).";
        }
        catch (Exception e) { state.Text = "Could not read the page: " + e.Message; }
        finally { go.Enabled = true; }
    }

    void DownloadChecked()
    {
        var urls = found.CheckedItems.Cast<ListViewItem>().Select(i => i.SubItems[1].Text).ToList();
        if (urls.Count == 0) return;
        var qn = app.M.Queues[0].Name;
        var label = "Grabber: " + (pageTitle.Length > 0 ? (pageTitle.Length > 60 ? pageTitle[..60] : pageTitle) : Util.HostOf(url.Text));
        foreach (var u in urls)
        {
            var name = Util.FileNameFromUrl(u);
            var cat = Util.CategoryFor(name);
            app.M.Add(u, name, app.M.SaveDirFor(cat), cat, label, url.Text.Trim(), null, false, qn);
        }
        app.M.StartQueue(qn);
        app.Flash($"Grabber added {urls.Count} file(s) to '{qn}'");
        app.RefreshList(true);
        Close();
    }
}

// ============================================================================ batch
public class BatchForm : DialogBase
{
    readonly MainForm app;
    readonly TabControl tabs = new();
    readonly TextBox pattern = new(), list = new() { Multiline = true, ScrollBars = ScrollBars.Vertical, Font = new Font("Consolas", 9f) };
    readonly NumericUpDown from = new() { Maximum = 999999, Value = 1 }, to = new() { Maximum = 999999, Value = 10 }, width = new() { Maximum = 10 };
    readonly RadioButton numbers = new() { Text = "Numbers  from", AutoSize = true, Checked = true }, letters = new() { Text = "Letters  from  a  to  z", AutoSize = true };
    readonly CheckBox startQ = new() { Text = "Start the queue now", AutoSize = true, Checked = true };
    readonly Label preview;
    readonly string referer;
    readonly Dictionary<string, string> headers;

    public BatchForm(MainForm app, string listText = null, string referer = "", Dictionary<string, string> headers = null, bool filterTypes = false)
        : base("Add batch download")
    {
        this.app = app;
        this.referer = referer ?? "";
        this.headers = headers;
        tabs.Width = S(640);
        tabs.Height = S(240);
        var p1 = new TabPage("Address pattern") { Padding = new Padding(S(10)) };
        var f1 = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        f1.Controls.Add(new Label { Text = "Address with a wildcard (*), for example  https://example.com/pics/photo*.jpg", AutoSize = true });
        pattern.Width = S(600);
        f1.Controls.Add(pattern);
        var r1 = new FlowLayoutPanel { AutoSize = true };
        r1.Controls.AddRange(new Control[] { numbers, from, new Label { Text = "to", AutoSize = true, Margin = new Padding(S(6), S(6), S(6), 0) }, to,
                                              new Label { Text = "wildcard size", AutoSize = true, Margin = new Padding(S(10), S(6), S(6), 0) }, width });
        from.Width = to.Width = S(70);
        width.Width = S(50);
        f1.Controls.Add(r1);
        f1.Controls.Add(letters);
        p1.Controls.Add(f1);
        var p2 = new TabPage("List of addresses") { Padding = new Padding(S(10)) };
        list.Dock = DockStyle.Fill;
        p2.Controls.Add(list);
        p2.Controls.Add(new Label { Text = "One address per line:", Dock = DockStyle.Top, Height = S(20) });
        tabs.TabPages.Add(p1);
        tabs.TabPages.Add(p2);
        Grid.Controls.Add(tabs, 0, 0);
        Grid.SetColumnSpan(tabs, 4);
        Put(startQ, 1, 0, 4);
        preview = L("", 2, 0, 4, Color.FromArgb(85, 85, 85));
        if (!string.IsNullOrEmpty(listText))
        {
            var urls = Regex.Matches(listText, "(?:https?|ftp)://[^\\s\"'<>]+").Select(m => m.Value).Distinct().ToList();
            int all = urls.Count;
            if (filterTypes) urls = urls.Where(u => Util.DownloadableExtensions.Contains(Util.ExtOf(new Uri(u).AbsolutePath))).ToList();
            list.Text = string.Join("\r\n", urls);
            tabs.SelectedIndex = 1;
            if (filterTypes) Text = $"Download links from the page - {urls.Count} file(s) of {all} link(s)";
        }
        Btn("Cancel", (_, _) => Close());
        Btn("Add to queue", (_, _) => Ok(), true);
        Btn("Preview", (_, _) => ShowPreview());
    }

    List<string> Urls()
    {
        if (tabs.SelectedIndex == 1)
            return list.Lines.Select(l => l.Trim()).Where(Util.LooksLikeUrl).ToList();
        var p = pattern.Text.Trim();
        if (!p.Contains('*')) return new();
        if (letters.Checked) return Enumerable.Range('a', 26).Select(c => p.Replace("*", ((char)c).ToString())).ToList();
        long a = (long)from.Value, z = (long)to.Value;
        if (z < a || z - a > 10000) return new();
        return Enumerable.Range(0, (int)(z - a + 1)).Select(i => p.Replace("*", (a + i).ToString().PadLeft((int)width.Value, '0'))).ToList();
    }

    void ShowPreview()
    {
        var u = Urls();
        preview.Text = u.Count == 0 ? "No addresses yet." : $"{u.Count} address(es): {u[0]}" + (u.Count > 1 ? $"  ...  {u[^1]}" : "");
    }

    void Ok()
    {
        var urls = Urls();
        if (urls.Count == 0) { ShowPreview(); return; }
        var qn = app.M.Queues[0].Name;
        foreach (var u in urls)
        {
            var name = Util.FileNameFromUrl(u);
            var cat = Util.CategoryFor(name);
            app.M.Add(u, name, app.M.SaveDirFor(cat), cat, "", referer, headers == null ? null : new(headers), false, qn);
        }
        if (startQ.Checked) app.M.StartQueue(qn);
        app.Flash($"Added {urls.Count} download(s) to '{qn}'");
        app.RefreshList(true);
        Close();
    }
}

// ============================================================================ browser integration
public class BrowserForm : DialogBase
{
    readonly MainForm app;
    readonly Label status;
    readonly System.Windows.Forms.Timer timer = new() { Interval = 1000 };

    static readonly Dictionary<string, string[]> Steps = new()
    {
        ["chrome"] = new[] { "Press 'Open the extensions page' below (or type chrome://extensions in the address bar).", "Turn on 'Developer mode' (switch at the top right).",
                             "Press 'Load unpacked' and choose the extension folder shown below.", "After an upgrade, reload the extension (version 1.5.0) and refresh the MEGA tab. Use this folder if the old entry points elsewhere.", "Keep Download Craft running. Enable Catch downloads; use minimum size 0 for MEGA file buttons.", "Pin the Download Craft button next to the address bar (puzzle icon > pin)." },
        ["edge"] = new[] { "Press 'Open the extensions page' below (or type edge://extensions in the address bar).", "Turn on 'Developer mode' (switch on the left side).",
                           "Press 'Load unpacked' and choose the extension folder shown below.", "Show the Download Craft button in the toolbar (puzzle icon > eye icon)." },
        ["firefox"] = new[] { "Press 'Open the extensions page' below (or type about:debugging in the address bar).",
                              "Press 'Load Temporary Add-on...' and open manifest.json in the extension folder below.",
                              "Firefox removes add-ons loaded this way when it closes; load it again after restarting Firefox." },
    };

    public BrowserForm(MainForm app) : base("Browser integration")
    {
        this.app = app;
        L("Catch downloads from your web browser", 0, 0, 4, null, true);
        L("With the extension, clicked downloads go straight to Download Craft, links, pictures and videos get\n" +
          "'Download with Download Craft' on their right-click menu, and your login cookies come along.", 1, 0, 4, Color.FromArgb(68, 68, 68));
        status = L("", 2, 0, 4, null, true);
        var tabs = new TabControl { Width = S(660), Height = S(260) };
        foreach (var (key, name, _, _, _) in Desktop.Browsers)
        {
            var page = new TabPage(name) { Padding = new Padding(S(10)) };
            var f = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoScroll = true };
            int i = 1;
            foreach (var s in Steps[key]) f.Controls.Add(new Label { Text = $"{i++}.  {s}", AutoSize = true, MaximumSize = new Size(S(620), 0), Margin = new Padding(0, S(2), 0, S(2)) });
            var folder = Desktop.ExtensionFolder(key == "firefox" ? "firefox" : "chromium") ?? "(the extension folder was not found next to the program)";
            f.Controls.Add(new Label { Text = "Extension folder:", AutoSize = true, Margin = new Padding(0, S(10), 0, 0) });
            f.Controls.Add(new TextBox { Text = folder, ReadOnly = true, Width = S(620) });
            var row = new FlowLayoutPanel { AutoSize = true };
            var found = Desktop.FindBrowser(key) != null;
            var open = new Button { Text = "Open the extensions page", AutoSize = true, Enabled = found };
            var k = key;
            open.Click += (_, _) => { if (!Desktop.OpenExtensionsPage(k)) MessageBox.Show(this, "Could not open the browser.", AppInfo.Name); };
            var copy = new Button { Text = "Copy folder path", AutoSize = true };
            copy.Click += (_, _) => Clipboard.SetText(folder);
            var openF = new Button { Text = "Open folder", AutoSize = true };
            openF.Click += (_, _) => { if (Directory.Exists(folder)) MainForm.OpenPath(folder); };
            row.Controls.AddRange(new Control[] { open, copy, openF });
            f.Controls.Add(row);
            if (!found) f.Controls.Add(new Label { Text = $"{name} was not found on this computer.", AutoSize = true, ForeColor = Color.FromArgb(179, 38, 30) });
            page.Controls.Add(f);
            tabs.TabPages.Add(page);
        }
        Grid.Controls.Add(tabs, 0, 3);
        Grid.SetColumnSpan(tabs, 4);
        L("The connection only accepts this computer's browser extensions - web pages can't use it.", 4, 0, 4, Color.FromArgb(102, 102, 102));
        Btn("Close", (_, _) => Close(), true);
        timer.Tick += (_, _) => Refresh2();
        timer.Start();
        FormClosed += (_, _) => timer.Stop();
        Refresh2();
    }

    void Refresh2()
    {
        var b = app.Bridge;
        if (b == null) { status.Text = $"✖ The browser connection is not running (another program may be using port {Bridge.Port})."; status.ForeColor = Color.FromArgb(179, 38, 30); return; }
        Dictionary<string, double> c;
        lock (b.Contacts) c = new(b.Contacts);
        if (c.Count > 0) { status.Text = "✔ Connected: " + string.Join(", ", c.OrderBy(x => x.Key).Select(x => $"{x.Key} ({(int)(Util.Now() - x.Value)} s ago)")); status.ForeColor = Color.FromArgb(26, 127, 32); }
        else { status.Text = "● Ready - waiting for the extension to connect..."; status.ForeColor = Color.FromArgb(154, 103, 0); }
    }
}

// ============================================================================ install
public class InstallForm : DialogBase
{
    readonly CheckBox start = new() { Text = "Start menu shortcut  (search for \"Download Craft\" in Start)", AutoSize = true };
    readonly CheckBox desk = new() { Text = "Desktop shortcut", AutoSize = true };
    readonly CheckBox boot = new() { Text = "Start with Windows (opens quietly in the tray)", AutoSize = true };
    readonly Label state;

    public InstallForm() : base("Install Download Craft")
    {
        L("Install Download Craft like a normal Windows program", 0, 0, 4, null, true);
        bool any = File.Exists(Desktop.StartMenuShortcut) || File.Exists(Desktop.DesktopShortcut) || Desktop.StartupEnabled();
        start.Checked = any ? File.Exists(Desktop.StartMenuShortcut) : true;
        desk.Checked = any ? File.Exists(Desktop.DesktopShortcut) : true;
        boot.Checked = Desktop.StartupEnabled();
        Put(start, 1, 0, 4); Put(desk, 2, 0, 4); Put(boot, 3, 0, 4);
        L($"The program stays in:\n{Path.GetDirectoryName(Desktop.ExePath)}", 4, 0, 4, Color.FromArgb(85, 85, 85));
        state = L("", 5, 0, 4, Color.FromArgb(26, 127, 32));
        Btn("Close", (_, _) => Close());
        Btn("Remove all", (_, _) => { start.Checked = desk.Checked = boot.Checked = false; Apply(); state.Text = "Shortcuts and start with Windows were removed."; });
        Btn("Apply", (_, _) => Apply(), true);
    }

    void Apply()
    {
        var problems = new List<string>();
        foreach (var (cb, lnk) in new[] { (start, Desktop.StartMenuShortcut), (desk, Desktop.DesktopShortcut) })
            if (cb.Checked) { if (!Desktop.CreateShortcut(lnk)) problems.Add("could not create " + Path.GetFileName(Path.GetDirectoryName(lnk)) + " shortcut"); }
            else Desktop.RemoveShortcut(lnk);
        if (boot.Checked != Desktop.StartupEnabled() && !Desktop.SetStartup(boot.Checked)) problems.Add("could not change start with Windows");
        state.Text = problems.Count == 0 ? "Done." : "Some steps failed: " + string.Join("; ", problems);
        state.ForeColor = problems.Count == 0 ? Color.FromArgb(26, 127, 32) : Color.FromArgb(179, 38, 30);
    }
}

// ============================================================================ floating speed window
public class FloatingForm : ThemedForm
{
    readonly MainForm app;
    readonly Label speed = new() { AutoSize = true, Font = new Font("Segoe UI", 10f, FontStyle.Bold), ForeColor = Color.FromArgb(11, 63, 134) };
    readonly Label info = new() { AutoSize = true, Font = new Font("Segoe UI", 8f), ForeColor = Color.FromArgb(74, 86, 104) };
    readonly Panel bar = new() { Width = 6, Dock = DockStyle.Right };
    double frac;
    Point drag;
    bool dragging;

    protected override bool ShowWithoutActivation => true;
    protected override CreateParams CreateParams { get { var p = base.CreateParams; p.ExStyle |= 0x80; return p; } }   // no taskbar button

    public FloatingForm(MainForm app)
    {
        this.app = app;
        FormBorderStyle = FormBorderStyle.None;
        TopMost = true;
        ShowInTaskbar = false;
        BackColor = Color.FromArgb(244, 248, 253);
        Opacity = 0.94;
        int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);
        Size = new Size(S(210), S(46));
        StartPosition = FormStartPosition.Manual;
        var wa = Screen.PrimaryScreen.WorkingArea;
        Location = new Point(wa.Right - Width - S(30), wa.Top + S(80));
        var pic = new PictureBox { Image = Icons.Small("folder_unfinished"), SizeMode = PictureBoxSizeMode.CenterImage, Width = S(28), Dock = DockStyle.Left };
        var box = new Panel { Dock = DockStyle.Fill, Padding = new Padding(S(2), S(4), 0, 0) };
        speed.Location = new Point(0, S(4));
        info.Location = new Point(0, S(24));
        box.Controls.Add(speed);
        box.Controls.Add(info);
        bar.Paint += (_, e) =>
        {
            e.Graphics.Clear(Color.FromArgb(223, 230, 239));
            int h = (int)(bar.Height * frac);
            using var b = new SolidBrush(Color.FromArgb(47, 127, 224));
            e.Graphics.FillRectangle(b, 0, bar.Height - h, bar.Width, h);
        };
        Controls.Add(box);
        Controls.Add(bar);
        Controls.Add(pic);
        Paint += (_, e) => { using var p = new Pen(Color.FromArgb(29, 95, 184)); e.Graphics.DrawRectangle(p, 0, 0, Width - 1, Height - 1); };
        var menu = new ContextMenuStrip();
        menu.Items.Add("Open Download Craft", null, (_, _) => app.ShowMain());
        menu.Items.Add("Stop all", null, (_, _) => app.M.StopAll());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Hide this window", null, (_, _) => app.SetFloating(false));
        foreach (Control c in new Control[] { this, box, speed, info, pic })
        {
            c.ContextMenuStrip = menu;
            c.MouseDown += (_, e) => { if (e.Button == MouseButtons.Left) { dragging = true; drag = e.Location; } };
            c.MouseMove += (s, e) => { if (dragging) Location = new Point(Location.X + e.X - drag.X, Location.Y + e.Y - drag.Y); };
            c.MouseUp += (_, _) => dragging = false;
            c.DoubleClick += (_, _) => app.ShowMain();
        }
        UpdateView();
    }

    public void UpdateView()
    {
        var active = app.M.Snapshot().Where(t => t.Running).ToList();
        double sp = active.Sum(t => t.Speed);
        speed.Text = sp > 0 ? Util.Rate(sp) : "0 KB/sec";
        long size = active.Where(t => t.Size > 0).Sum(t => t.Size), done = active.Where(t => t.Size > 0).Sum(t => t.Downloaded);
        frac = size > 0 ? done / (double)size : 0;
        info.Text = active.Count > 0 ? $"{active.Count} downloading  -  {frac * 100:0}%" : "No active downloads";
        bar.Invalidate();
    }
}
