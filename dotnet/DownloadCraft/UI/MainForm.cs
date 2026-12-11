using System.Diagnostics;
using System.Text.Json.Nodes;
using DownloadCraft.Core;
using WinTimer = System.Windows.Forms.Timer;

namespace DownloadCraft.UI;

public class MainForm : ThemedForm, ILocalizedContent
{
    public readonly Manager M;
    readonly bool demo;
    readonly BufferedListView list = new();
    readonly TreeView cats = new ModernTreeView();
    readonly ToolStrip tb = new();
    readonly StatusStrip sb = new();
    readonly ToolStripStatusLabel stLeft = new(), stRight = new();
    readonly SplitContainer split = new();
    readonly Label sectionTitle = new(), sectionInfo = new();
    readonly Dictionary<string, ListViewItem> rows = new();
    readonly Dictionary<string, ToolStripButton> buttons = new();
    readonly Dictionary<string, ProgressForm> progress = new();
    readonly WinTimer tick = new() { Interval = 500 }, clip = new() { Interval = 1000 };
    readonly ImageList small = new() { ColorDepth = ColorDepth.Depth32Bit };
    NotifyIcon tray;
    string filter = "all", lastClip;
    int sortCol = -1;
    bool sortDesc, reallyExit;
    FloatingForm floating;
    string flashText;
    ToolStripMenuItem showCatsItem, limitItem;
    double flashUntil;
    DownloadQueue CurrentQueue => M.QueueNamed(filter.StartsWith("queue/") ? filter[6..] : M.Queues[0].Name);
    public Bridge Bridge;
    public SingleInstance Instance;

    public MainForm(Manager m, bool demo = false)
    {
        M = m;
        this.demo = demo;
        Icons.Scale = DeviceDpi / 96f;
        Text = AppInfo.Name;
        Icon = Icons.App();
        Font = new Font("Segoe UI", 9f);
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(S(1100), S(640));
        MinimumSize = new Size(S(720), S(420));
        BuildMenu();
        BuildToolbar();
        BuildBody();
        tb.SendToBack();                 // docking order: menu on top, then the toolbar, then the rest
        MainMenuStrip.SendToBack();
        if (demo) DemoData();
        RefreshList(true);
        tick.Tick += (_, _) => OnTick();
        if (!demo)
        {
            tick.Start();
            clip.Tick += (_, _) => OnClipboard();
            clip.Start();
            BuildTray();
            if (M.Settings.ShowFloating) Shown += (_, _) => SetFloating(true);
        }
    }

    protected override bool ShowWithoutActivation => demo;
    int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);

    // ------------------------------------------------------------------ building
    void BuildMenu()
    {
        var ms = new MenuStrip { Padding = new Padding(S(12), S(5), S(8), S(5)) };
        ToolStripMenuItem Item(string text, Action a, Keys k = Keys.None)
        {
            var i = new ToolStripMenuItem(text, null, (_, _) => a());
            if (k != Keys.None) i.ShortcutKeys = k;
            return i;
        }
        var tasks = new ToolStripMenuItem("Tasks");
        tasks.DropDownItems.AddRange(new ToolStripItem[] {
            Item("Add new download...", AddUrl, Keys.Control | Keys.N),
            Item("Add batch download...", () => new BatchForm(this).ShowDialog(this)),
            Item("Add batch download from clipboard", BatchClipboard),
            Item("Site grabber...", () => new GrabberForm(this).ShowDialog(this)),
            new ToolStripSeparator(),
            Item("Browser integration...", () => new BrowserForm(this).ShowDialog(this)),
            Item("Install shortcuts...", () => new InstallForm().ShowDialog(this)),
            Item("Import download links...", ImportLinks), Item("Export download links...", ExportLinks),
            new ToolStripSeparator(), Item("Exit", () => ExitApp()) });
        var file = new ToolStripMenuItem("File");
        file.DropDownItems.AddRange(new ToolStripItem[] {
            Item("Download now", ResumeSelected), Item("Stop download", StopSelected),
            Item("Properties...", ShowProperties), Item("Refresh download address...", RefreshAddress),
            Item("Verify checksum...", VerifySelected), Item("Remove", DeleteSelected),
            Item("Redownload", RedownloadSelected), new ToolStripSeparator(),
            Item("Open", OpenSelected), Item("Open with...", OpenWithSelected), Item("Open folder", OpenFolderSelected),
            Item("Move/Rename...", MoveSelected), Item("Copy address", CopyAddress) });
        var dl = new ToolStripMenuItem("Downloads");
        dl.DropDownItems.AddRange(new ToolStripItem[] {
            Item("Stop all", () => { M.StopAll(); RefreshList(); }), Item("Delete all completed", DeleteCompleted),
            new ToolStripSeparator(), Item("Scheduler...", () => new SchedulerForm(this).ShowDialog(this)),
            Item("Start queue", () => { M.StartQueue(CurrentQueue.Name); RefreshList(); }),
            Item("Stop queue", () => { M.StopQueue(CurrentQueue.Name); RefreshList(); }),
            Item("Download history...", () => new HistoryForm(this).Show(), Keys.Control | Keys.H),
            Item("Find...", FindDownload, Keys.Control | Keys.F),
            new ToolStripSeparator(), Item("Options...", ShowOptions) });
        var limiter = new ToolStripMenuItem("Speed Limiter");
        limitItem = new ToolStripMenuItem("Turn on") { Checked = M.Settings.GlobalLimitOn, CheckOnClick = true };
        limitItem.CheckedChanged += (_, _) => { M.Settings.GlobalLimitOn = limitItem.Checked; Engine.Apply(M.Settings); M.SaveSoon(); UpdateStatus(); };
        limiter.DropDownItems.Add(limitItem);
        limiter.DropDownItems.Add(Item("Settings...", () => ShowOptions("Connection")));
        dl.DropDownItems.Add(limiter);
        var view = new ToolStripMenuItem("View");
        var showCats = new ToolStripMenuItem("Show categories") { Checked = M.Settings.ShowCategories, CheckOnClick = true };
        showCats.CheckedChanged += (_, _) => { M.Settings.ShowCategories = showCats.Checked; split.Panel1Collapsed = !showCats.Checked; M.SaveSoon(); };
        view.DropDownItems.Add(showCats);
        showCatsItem = showCats;
        var showToolbar = new ToolStripMenuItem("Toolbar") { Checked = M.Settings.ShowToolbar, CheckOnClick = true };
        showToolbar.CheckedChanged += (_, _) => { tb.Visible = M.Settings.ShowToolbar = showToolbar.Checked; M.SaveSoon(); };
        view.DropDownItems.Add(showToolbar);
        var arrange = new ToolStripMenuItem("Arrange downloads by");
        foreach (var (label, column) in new[] { ("File Name", 0), ("Size", 2), ("Status", 3), ("Transfer rate", 5), ("Last Try Date", 6), ("Description", 7) }) {
            int col = column;
            arrange.DropDownItems.Add(Item(label, () => { sortDesc = sortCol == col && !sortDesc; sortCol = col; RefreshList(true); }));
        }
        view.DropDownItems.Add(arrange);
        var floatItem = new ToolStripMenuItem("Floating speed window") { Checked = M.Settings.ShowFloating, CheckOnClick = true };
        floatItem.CheckedChanged += (_, _) => SetFloating(floatItem.Checked);
        view.DropDownItems.Add(floatItem);
        var themeMenu = new ToolStripMenuItem("Theme");
        foreach (var (label, value) in new[] { ("Light", "light"), ("Dark", "dark"), ("System", "system") }) {
            var item = Item(label, () => { M.Settings.Theme = value; ApplyAppearance(); });
            themeMenu.DropDownItems.Add(item);
            themeMenu.DropDownOpening += (_, _) => item.Checked = M.Settings.Theme == value;
        }
        view.DropDownItems.Add(themeMenu);
        var languageMenu = new ToolStripMenuItem("Language");
        foreach (var (label, value) in new[] { ("English", "en"), ("Arabic", "ar") }) {
            var item = Item(label, () => { M.Settings.Language = value; ApplyAppearance(); });
            languageMenu.DropDownItems.Add(item);
            languageMenu.DropDownOpening += (_, _) => item.Checked = M.Settings.Language == value;
        }
        view.DropDownItems.Add(languageMenu);
        var help = new ToolStripMenuItem("Help");
        help.DropDownItems.Add(Item("Sample downloads for testing", () => new BatchForm(this, SampleData.AllLinks).ShowDialog(this)));
        help.DropDownItems.Add(Item("User Guide", () => new GuideForm(this).Show(), Keys.F1));
        help.DropDownItems.Add(Item("About Download Craft", () => MessageBox.Show(this,
            $"{AppInfo.Name} {AppInfo.Version}\n\nMulti-connection downloads, resume, queues, scheduling, streaming video and browser integration.\nSpeed depends on your connection and the download server.", AppInfo.Name)));
        ms.Items.AddRange(new ToolStripItem[] { tasks, file, dl, view, help });
        MainMenuStrip = ms;
        Controls.Add(ms);
    }

    void BuildToolbar()
    {
        tb.GripStyle = ToolStripGripStyle.Hidden;
        tb.Visible = M.Settings.ShowToolbar;
        tb.ImageScalingSize = new Size(S(24), S(24));
        tb.Renderer = new RibbonRenderer();
        tb.OverflowButton.AutoSize = false;
        tb.OverflowButton.Size = new Size(S(24), S(62));
        tb.Padding = new Padding(S(12), S(6), S(8), S(6));
        void Add(string key, string text, Action a)
        {
            var b = new ToolStripButton(text, RibbonRenderer.CreateGlyph(key, DeviceDpi / 96f), (_, _) => a())
            {
                TextImageRelation = TextImageRelation.ImageAboveText, DisplayStyle = ToolStripItemDisplayStyle.ImageAndText,
                AutoSize = false, Size = new Size(S(65), S(62)), ImageScaling = ToolStripItemImageScaling.None,
                Tag = key,
                ToolTipText = text,
                Margin = new Padding(S(1), S(2), S(1), S(2)),
            };
            buttons[key] = b;
            tb.Items.Add(b);
        }
        Add("add", "Add URL", AddUrl);
        Add("resume", "Resume", ResumeSelected);
        Add("stop", "Stop", StopSelected);
        Add("stop_all", "Stop All", () => { M.StopAll(); RefreshList(); });
        Add("delete", "Delete", DeleteSelected);
        Add("delete_completed", "Delete Done", DeleteCompleted);
        buttons["delete_completed"].ToolTipText = "Delete all completed";
        Add("options", "Options", () => ShowOptions());
        Add("scheduler", "Scheduler", () => new SchedulerForm(this).ShowDialog(this));
        Add("start_queue", "Start Queue", () => { M.StartQueue(CurrentQueue.Name); RefreshList(); });
        Add("stop_queue", "Stop Queue", () => { M.StopQueue(CurrentQueue.Name); RefreshList(); });
        Add("grabber", "Grabber", () => new GrabberForm(this).ShowDialog(this));
        Add("batch", "Batch", () => new BatchForm(this).ShowDialog(this));
        tb.Items.Add(new ToolStripSeparator());
        Add("history", "History", () => new HistoryForm(this).Show());
        Controls.Add(tb);
        tb.Dock = DockStyle.Top;
    }

    void BuildBody()
    {
        small.ImageSize = new Size(Icons.SmallPx, Icons.SmallPx);
        foreach (var k in new[] { "folder", "folder_all", "folder_done", "folder_unfinished", "queue", "grabber",
                                  "Compressed", "Documents", "Images", "Music", "Programs", "Video", "General" })
            small.Images.Add(k, Icons.Small(k));

        stLeft.Spring = true;
        stLeft.TextAlign = ContentAlignment.MiddleLeft;
        sb.Padding = new Padding(S(12), S(5), S(12), S(5));
        sb.SizingGrip = false;
        sb.Items.AddRange(new ToolStripItem[] { stLeft, stRight });
        Controls.Add(sb);

        split.Dock = DockStyle.Fill;
        split.FixedPanel = FixedPanel.Panel1;
        split.SplitterWidth = S(12);
        split.Panel1.Padding = new Padding(S(12), S(12), 0, S(12));
        split.Panel2.Padding = new Padding(0, S(12), S(12), S(12));
        split.Panel1Collapsed = !M.Settings.ShowCategories;
        var header = new Panel { Dock = DockStyle.Top, Height = S(40) };
        var categoryTitle = new Label
        {
            Text = "Categories", Dock = DockStyle.Fill, Padding = new Padding(S(8), 0, S(8), 0),
            TextAlign = ContentAlignment.MiddleLeft, Font = new Font(Font, FontStyle.Bold),
            BackColor = Color.FromArgb(233, 238, 245),
        };
        cats.Dock = DockStyle.Fill;
        cats.BorderStyle = BorderStyle.None;
        cats.ImageList = small;
        cats.HideSelection = false;
        cats.ItemHeight = S(29);
        cats.Indent = S(16);
        cats.ShowRootLines = false;
        cats.ShowLines = false;
        TreeNode Node(TreeNodeCollection parent, string key, string text, string icon)
        {
            var n = parent.Add(key, " " + text, icon, icon);
            return n;
        }
        var cl = new[] { "Compressed", "Documents", "Images", "Music", "Programs", "Video" };
        var all = Node(cats.Nodes, "all", "All Downloads", "folder_all");
        foreach (var c in cl) Node(all.Nodes, "all/" + c, c, c);
        var un = Node(cats.Nodes, "unfinished", "Unfinished", "folder_unfinished");
        foreach (var c in cl) Node(un.Nodes, "unfinished/" + c, c, c);
        var fin = Node(cats.Nodes, "finished", "Finished", "folder_done");
        foreach (var c in cl) Node(fin.Nodes, "finished/" + c, c, c);
        Node(cats.Nodes, "grabber", "Grabber projects", "grabber");
        var qs = Node(cats.Nodes, "queues", "Queues", "folder");
        foreach (var q in M.Queues) Node(qs.Nodes, "queue/" + q.Name, q.Name, "queue");
        all.Expand();
        qs.Expand();
        cats.SelectedNode = all;
        cats.AfterSelect += (_, e) => { filter = e.Node.Name; RefreshList(true); };
        var catPanel = new Panel { Dock = DockStyle.Fill, Padding = new Padding(S(4)), Tag = "surface" };
        catPanel.Controls.Add(cats);
        catPanel.Controls.Add(header);
        var closeCats = new Button { Text = "×", Dock = DockStyle.Right, Width = S(28), FlatStyle = FlatStyle.Flat, AccessibleName = "Hide categories" };
        closeCats.FlatAppearance.BorderSize = 0;
        closeCats.Click += (_, _) => showCatsItem.Checked = false;
        header.Controls.Add(categoryTitle);
        header.Controls.Add(closeCats);
        split.Panel1.Controls.Add(catPanel);

        list.Dock = DockStyle.Fill;
        list.View = View.Details;
        list.FullRowSelect = true;
        list.HideSelection = false;
        list.SetRowHeight(S(36));
        list.BorderStyle = BorderStyle.None;
        foreach (var (t, w, a) in new (string, int, HorizontalAlignment)[]
                 {
                     ("File Name", 270, HorizontalAlignment.Left), ("Q", 28, HorizontalAlignment.Center),
                     ("Size", 92, HorizontalAlignment.Right), ("Status", 92, HorizontalAlignment.Left),
                     ("Time left", 90, HorizontalAlignment.Left), ("Transfer rate", 104, HorizontalAlignment.Left),
                     ("Last Try Date", 150, HorizontalAlignment.Left), ("Description", 220, HorizontalAlignment.Left),
                 })
            list.Columns.Add(t, S(w), a);
        list.SelectedIndexChanged += (_, _) => UpdateButtons();
        list.DoubleClick += (_, _) => OnDouble();
        list.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Delete) DeleteSelected();
            if (e.KeyCode == Keys.Enter) OnDouble();
            if (e.Control && e.KeyCode == Keys.A) foreach (ListViewItem i in list.Items) i.Selected = true;
            if (e.KeyCode is Keys.Delete or Keys.Enter || (e.Control && e.KeyCode == Keys.A)) e.SuppressKeyPress = true;
        };
        list.ColumnClick += (_, e) => { sortDesc = sortCol == e.Column && !sortDesc; sortCol = e.Column; RefreshList(true); };
        list.ContextMenuStrip = BuildContextMenu();
        var downloadPanel = new Panel { Dock = DockStyle.Fill, Tag = "surface" };
        var section = new Panel { Dock = DockStyle.Top, Height = S(76), Padding = new Padding(S(16), S(12), S(16), S(8)), Tag = "surface" };
        sectionTitle.Dock = DockStyle.Top;
        sectionTitle.Height = S(28);
        sectionTitle.Font = new Font(Font.FontFamily, 15f, FontStyle.Bold);
        sectionInfo.Dock = DockStyle.Fill;
        sectionInfo.AutoEllipsis = true;
        sectionInfo.Tag = "muted";
        section.Controls.Add(sectionInfo);
        section.Controls.Add(sectionTitle);
        downloadPanel.Controls.Add(list);
        downloadPanel.Controls.Add(section);
        split.Panel2.Controls.Add(downloadPanel);
        Controls.Add(split);
        split.BringToFront();
        Load += (_, _) => { split.SplitterDistance = S(244); };
    }

    ContextMenuStrip BuildContextMenu()
    {
        var c = new ContextMenuStrip();
        c.Opening += (_, e) =>
        {
            c.Items.Clear();
            var sel = Selected();
            if (sel.Count == 0)
            {
                c.Items.Add("Add new download...", null, (_, _) => AddUrl());
                Theme.Apply(c);
                return;
            }
            var t = sel[0];
            bool done = t.Status == "Complete";
            c.Items.Add(new ToolStripMenuItem("Open", null, (_, _) => OpenSelected()) { Enabled = done });
            c.Items.Add(new ToolStripMenuItem("Open with...", null, (_, _) => OpenWithSelected()) { Enabled = done });
            c.Items.Add("Open folder", null, (_, _) => OpenFolderSelected());
            c.Items.Add("Move/Rename...", null, (_, _) => MoveSelected());
            c.Items.Add(new ToolStripSeparator());
            c.Items.Add(new ToolStripMenuItem("Resume download", null, (_, _) => ResumeSelected()) { Enabled = !done && !t.Running });
            c.Items.Add(new ToolStripMenuItem("Stop download", null, (_, _) => StopSelected()) { Enabled = t.Running });
            c.Items.Add("Redownload", null, (_, _) => RedownloadSelected());
            c.Items.Add("Properties...", null, (_, _) => ShowProperties());
            c.Items.Add("Refresh download address...", null, (_, _) => RefreshAddress());
            if (done) c.Items.Add("Verify checksum...", null, (_, _) => VerifySelected());
            c.Items.Add("Copy address", null, (_, _) => CopyAddress());
            c.Items.Add("Remove", null, (_, _) => DeleteSelected());
            c.Items.Add(new ToolStripSeparator());
            var q = new ToolStripMenuItem("Add to queue");
            foreach (var qq in M.Queues)
            {
                var name = qq.Name;
                q.DropDownItems.Add(name, null, (_, _) => { foreach (var s in Selected()) s.Queue = name; M.SaveSoon(); RefreshList(true); });
            }
            c.Items.Add(q);
            c.Items.Add("Delete from queue", null, (_, _) => { foreach (var s in Selected()) s.Queue = null; M.SaveSoon(); RefreshList(true); });
            Theme.Apply(c);
        };
        return c;
    }

    void BuildTray()
    {
        var menu = new ContextMenuStrip();
        menu.Items.Add("Open Download Craft", null, (_, _) => ShowMain());
        menu.Items.Add("Add new download...", null, (_, _) => { ShowMain(); AddUrl(); });
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Start queue", null, (_, _) => M.StartQueue(CurrentQueue.Name));
        menu.Items.Add("Stop all downloads", null, (_, _) => M.StopAll());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Exit", null, (_, _) => ExitApp());
        tray = new NotifyIcon { Icon = Icons.App(), Text = AppInfo.Name, Visible = true, ContextMenuStrip = menu };
        Theme.Apply(menu);
        tray.DoubleClick += (_, _) => ShowMain();
        tray.BalloonTipClicked += (_, _) => ShowMain();
    }

    // ------------------------------------------------------------------ the list
    List<DownloadItem> Filtered()
    {
        var parts = filter.Split('/', 2);
        string head = parts[0], sub = parts.Length > 1 ? parts[1] : null;
        IEnumerable<DownloadItem> q = M.Snapshot().Where(t =>
            head == "queue" ? t.Queue == sub :
            head == "grabber" ? t.Description.StartsWith("Grabber: ", StringComparison.Ordinal) :
            (head != "unfinished" || t.Status != "Complete") && (head != "finished" || t.Status == "Complete") &&
            (sub == null || t.Category == sub));
        if (sortCol >= 0)
        {
            Func<DownloadItem, IComparable> key = sortCol switch
            {
                0 => t => t.FileName.ToLowerInvariant(), 2 => t => t.Size, 3 => t => t.Status,
                5 => t => t.Speed, 6 => t => t.LastTry, 7 => t => t.Description, _ => t => t.Added,
            };
            q = sortDesc ? q.OrderByDescending(key) : q.OrderBy(key);
        }
        return q.ToList();
    }

    string[] Row(DownloadItem t)
    {
        string status = t.Status switch
        {
            _ when t.MegaQuotaLimited && !t.Running => "MEGA quota reached",
            "Complete" => "Complete", "Connecting" => "Connecting...", "Queued" => "Queued", "Error" => "Error",
            "Converting" => "Converting with FFmpeg...", "Cancelled" => "Cancelled",
            _ when t.Kind == "youtube" && t.Running => $"{t.Progress * 100:0.0}%",
            _ => t.Size > 0 && t.Downloaded > 0 ? $"{t.Progress * 100:0.00}%" : (t.Running ? "Receiving..." : "Stopped"),
        };
        int qi = t.Queue == null ? -1 : M.Queues.FindIndex(q => q.Name == t.Queue);
        return new[]
        {
            " " + t.FileName, qi >= 0 ? (qi + 1).ToString() : "", Util.Size(t.Size, ""), Theme.T(status),
            t.Running ? Util.Eta(t.Eta()) : "", t.Running ? Util.Rate(t.Speed) : "",
            Util.Date(t.Status == "Complete" && t.CompletedAt > 0 ? t.CompletedAt : t.LastTry), t.Description,
        };
    }

    public void RefreshList(bool force = false)
    {
        var items = Filtered();
        var want = items.Select(i => i.Id).ToList();
        list.BeginUpdate();
        try
        {
            foreach (var id in rows.Keys.Except(want).ToList())
            {
                list.Items.Remove(rows[id]);
                rows.Remove(id);
            }
            for (int i = 0; i < items.Count; i++)
            {
                var t = items[i];
                var vals = Row(t);
                var color = t.Status == "Error" ? Theme.Error : Theme.Text;
                if (!rows.TryGetValue(t.Id, out var row))
                {
                    row = new ListViewItem(vals, t.Category) { Name = t.Id, Tag = t, ForeColor = color };
                    rows[t.Id] = row;
                    list.Items.Insert(Math.Min(i, list.Items.Count), row);
                }
                else
                {
                    for (int c = 0; c < vals.Length; c++)
                        if (row.SubItems[c].Text != vals[c]) row.SubItems[c].Text = vals[c];
                    if (row.ImageKey != t.Category) row.ImageKey = t.Category;
                    if (row.ForeColor != color) row.ForeColor = color;
                }
            }
            if (force || list.Items.Cast<ListViewItem>().Select(r => r.Name).SequenceEqual(want) == false)
            {
                var order = want.Select(id => rows[id]).ToArray();
                if (!list.Items.Cast<ListViewItem>().SequenceEqual(order))
                {
                    var selected = Selected().Select(s => s.Id).ToHashSet();
                    list.Items.Clear();
                    list.Items.AddRange(order);
                    foreach (var r in order) r.Selected = selected.Contains(r.Name);
                }
            }
        }
        finally { list.EndUpdate(); }
        UpdateButtons();
        UpdateStatus();
    }

    List<DownloadItem> Selected() => list.SelectedItems.Cast<ListViewItem>().Select(r => (DownloadItem)r.Tag).ToList();

    void UpdateButtons()
    {
        var sel = Selected();
        var all = M.Snapshot();
        buttons["resume"].Enabled = sel.Any(t => !t.Running && t.Status != "Complete");
        buttons["stop"].Enabled = sel.Any(t => t.Running || t.Status is "Queued" or "Connecting");
        buttons["stop_all"].Enabled = all.Any(t => t.Running) || M.Queues.Any(q => q.Running);
        buttons["delete"].Enabled = sel.Count > 0;
        buttons["delete_completed"].Enabled = all.Any(t => t.Status == "Complete");
        buttons["start_queue"].Enabled = !CurrentQueue.Running;
        buttons["stop_queue"].Enabled = CurrentQueue.Running;
    }

    void UpdateStatus()
    {
        var all = M.Snapshot();
        var active = all.Where(t => t.Running).ToList();
        if (flashText != null && Util.Now() < flashUntil) stLeft.Text = flashText;
        else if (active.Count > 0) stLeft.Text = string.Format(Theme.T("Downloading {0} file(s)"), active.Count);
        else stLeft.Text = string.Format(Theme.T("Ready  -  {0} download(s), {1} complete"), all.Count, all.Count(t => t.Status == "Complete"));
        var parts = new List<string>();
        if (M.Settings.GlobalLimitOn) parts.Add(string.Format(Theme.T("Speed limiter: {0} KB/sec"), M.Settings.GlobalLimitKb));
        double sp = demo ? active.Sum(t => t.Speed) : M.TotalSpeed;
        if (sp > 0) parts.Add(string.Format(Theme.T("Total: {0}"), Util.Rate(sp)));
        stRight.Text = string.Join("     ", parts);
        sectionTitle.Text = cats.SelectedNode?.Text.Trim() ?? Theme.T("All Downloads");
        var visible = list.Items.Cast<ListViewItem>().Select(row => (DownloadItem)row.Tag).ToList();
        sectionInfo.Text = string.Format(Theme.T("{0} downloads · {1} active · {2} complete"),
            visible.Count, visible.Count(t => t.Running), visible.Count(t => t.Status == "Complete"));
    }

    public void Flash(string text, int secs = 6)
    {
        flashText = text;
        flashUntil = Util.Now() + secs;
        UpdateStatus();
    }

    // ------------------------------------------------------------------ timers
    void OnTick()
    {
        M.Tick();
        floating?.UpdateView();
        M.ScheduleTick(DateTime.Now);
        foreach (var q in M.SyncDue()) M.CheckForUpdates(q.Name);
        while (M.Events.TryDequeue(out var ev))
        {
            if (ev.Kind == "complete") OnComplete((DownloadItem)ev.Obj);
            else if (ev.Kind == "quota")
            {
                var t = (DownloadItem)ev.Obj;
                Flash(Theme.T("MEGA quota reached") + " - " + t.FileName, 15);
                if (!Visible) Notify(Theme.T("MEGA quota reached"), t.FileName + "\n" + Theme.T(MegaQuotaException.Explanation));
            }
            else if (ev.Kind == "error")
            {
                var t = (DownloadItem)ev.Obj;
                Flash($"Download failed: {t.FileName} - {t.Error}", 10);
                if (!Visible) Notify("Download failed", $"{t.FileName}\n{t.Error}");
            }
            else if (ev.Kind == "queue_done") {
                var q = (DownloadQueue)ev.Obj; Flash($"Queue '{q.Name}' finished");
                if (q.WhenDone == "exit") { ExitApp(true); return; }
                if (q.WhenDone == "shutdown") Desktop.Shutdown();
            }
            else if (ev.Kind is "checksum_bad" or "threat") {
                var t = (DownloadItem)ev.Obj;
                Notify("File needs attention", t.FileName + " - " + (ev.Kind == "threat" ? t.ScanText : "Checksum does not match"));
                Flash(t.FileName + " - " + (ev.Kind == "threat" ? t.ScanText : "Checksum does not match"), 30);
            }
            else if (ev.Kind == "sync_done") Flash("Synchronization check finished");
        }
        if (Visible) RefreshList();
        foreach (var p in progress.Values.ToList()) p.UpdateView();
        if (tray != null)
        {
            var act = M.Snapshot().Count(t => t.Running);
            var tip = act > 0 ? $"{AppInfo.Name} - {act} downloading, {Util.Rate(M.TotalSpeed)}" : $"{AppInfo.Name} - no active downloads";
            tray.Text = tip.Length > 63 ? tip[..63] : tip;
        }
    }

    void OnClipboard()
    {
        if (!M.Settings.MonitorClipboard) return;
        string text = null;
        try { if (Clipboard.ContainsText()) text = Clipboard.GetText(); } catch (Exception) { return; }
        if (lastClip == null) { lastClip = text ?? ""; return; }
        if (string.IsNullOrEmpty(text) || text == lastClip) return;
        lastClip = text;
        var u = text.Trim();
        if (Util.LooksLikeUrl(u) && Util.DownloadableExtensions.Contains(Util.ExtOf(u.Split('?')[0])) &&
            !M.Snapshot().Any(t => t.Url == u))
            NewDownload(u, popUp: true);
    }

    void OnComplete(DownloadItem t)
    {
        if (progress.Remove(t.Id, out var p)) p.Close();
        Flash($"Download complete: {t.FileName}");
        if (M.Settings.SoundOnComplete) System.Media.SystemSounds.Asterisk.Play();
        if (t.OpenWhenDone) OpenPath(t.Path);
        if (M.Settings.ShowCompleteDialog && t.ShowComplete) new CompleteForm(this, t).Show();
        else if (!Visible || !ContainsFocus) Notify("Download complete", $"{t.FileName}\n{Util.Size(t.Size)}");
        RefreshList();
    }

    public void Notify(string title, string text)
    {
        if (tray != null && M.Settings.NotifyOnComplete) tray.ShowBalloonTip(5000, title, text, ToolTipIcon.Info);
    }

    // ------------------------------------------------------------------ actions
    public void NewDownload(string url, string referer = "", Dictionary<string, string> headers = null,
                            string fileHint = "", string description = "", bool popUp = false, bool forceFile = false)
    {
        if (!forceFile && Util.ExtOf(url) is "m3u8" or "mpd") {
            var video = new VideoForm(this, url, referer, headers, description);
            video.Show(Visible ? this : null);
            if (popUp) video.PopToFront();
            return;
        }
        var f = new FileInfoForm(this, url, referer, headers, fileHint, description);
        f.Show(Visible ? this : null);
        if (popUp) f.PopToFront();
    }

    public void AddUrl()
    {
        using var f = new AddUrlForm();
        if (f.ShowDialog(this) == DialogResult.OK) NewDownload(f.Url, headers: f.Headers);
    }

    public void StartItem(DownloadItem t, bool show = true)
    {
        if (t.Status == "Complete") return;
        if (t.Resumable == false && t.Downloaded > 0 &&
            MessageBox.Show(this, $"The server does not support resuming for\n{t.FileName}\n\nThe download will start again from the beginning. Continue?",
                AppInfo.Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        M.Start(t);
        if (show && M.Settings.ShowProgressDialog) ShowProgress(t);
        RefreshList();
    }

    public void ShowProgress(DownloadItem t)
    {
        if (demo) return;
        if (progress.TryGetValue(t.Id, out var p) && !p.IsDisposed) { p.Show(); p.Activate(); return; }
        p = new ProgressForm(this, t);
        p.FormClosed += (_, _) => progress.Remove(t.Id);
        progress[t.Id] = p;
        p.Show(Visible ? this : null);
    }

    void ResumeSelected() { var s = Selected(); foreach (var t in s) if (!t.Running && t.Status != "Complete") StartItem(t, s.Count == 1); }
    void StopSelected() { foreach (var t in Selected()) M.Stop(t); RefreshList(); }

    void DeleteSelected()
    {
        var sel = Selected();
        if (sel.Count == 0) return;
        using var f = new DeleteForm(sel.Count == 1 ? sel[0].FileName : $"{sel.Count} selected downloads", sel.Any(t => t.Status == "Complete"));
        if (f.ShowDialog(this) != DialogResult.Yes) return;
        foreach (var t in sel)
        {
            if (progress.Remove(t.Id, out var p)) p.Close();
            M.Remove(t, f.DeleteFiles);
        }
        RefreshList(true);
    }

    void DeleteCompleted()
    {
        var done = M.Snapshot().Where(t => t.Status == "Complete").ToList();
        if (done.Count == 0) return;
        if (MessageBox.Show(this, $"Remove {done.Count} completed download(s) from the list?\n\nThe downloaded files stay on disk.",
                AppInfo.Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        foreach (var t in done) M.Remove(t);
        RefreshList(true);
    }

    void RedownloadSelected()
    {
        foreach (var t in Selected())
            if (MessageBox.Show(this, $"Download '{t.FileName}' again from the beginning?", AppInfo.Name,
                    MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes)
            {
                M.Redownload(t);
                ShowProgress(t);
            }
        RefreshList();
    }

    void OpenSelected() { foreach (var t in Selected().Take(1)) if (t.Status == "Complete") OpenPath(t.Path); }

    void OpenFolderSelected()
    {
        foreach (var t in Selected().Take(1))
        {
            if (File.Exists(t.Path)) Process.Start("explorer.exe", $"/select,\"{t.Path}\"");
            else if (Directory.Exists(t.SaveDir)) OpenPath(t.SaveDir);
        }
    }

    void CopyAddress()
    {
        var s = Selected();
        if (s.Count == 0) return;
        lastClip = string.Join("\r\n", s.Select(t => t.Url));
        Clipboard.SetText(lastClip);
    }

    void OnDouble()
    {
        var t = Selected().FirstOrDefault();
        if (t == null) return;
        if (t.Status == "Complete") ShowProperties();
        else if (t.Running) ShowProgress(t);
        else StartItem(t);
    }

    public static void OpenPath(string p)
    {
        try { Process.Start(new ProcessStartInfo(p) { UseShellExecute = true }); }
        catch (Exception) { /* nothing to open with */ }
    }

    void ShowOptions()
        => ShowOptions("General");

    void ShowOptions(string tab)
    {
        using var f = new OptionsForm(M.Settings, tab);
        if (f.ShowDialog(this) == DialogResult.OK)
        {
            Engine.Apply(M.Settings);
            M.SaveSoon();
            RefreshList();
            Theme.Configure(M.Settings);
            foreach (Form f2 in Application.OpenForms) Theme.Apply(f2);
            SetFloating(M.Settings.ShowFloating);
        }
    }

    public void ApplyLanguage()
    {
        tb.OverflowButton.ToolTipText = Theme.T("More commands");
        foreach (var button in buttons.Values)
            button.Width = Math.Max(S(65), TextRenderer.MeasureText(button.Text, tb.Font).Width + S(12));
        BackColor = split.BackColor = Theme.Canvas;
        split.Panel1.BackColor = split.Panel2.BackColor = Theme.Canvas;
        sectionInfo.ForeColor = Theme.Muted;
        list.Invalidate();
        if (tray?.ContextMenuStrip != null) Theme.Apply(tray.ContextMenuStrip);
        if (limitItem != null) limitItem.Checked = M.Settings.GlobalLimitOn;
        RefreshList();
    }

    void ApplyAppearance()
    {
        Theme.Configure(M.Settings);
        foreach (Form f in Application.OpenForms.Cast<Form>().ToArray()) Theme.Apply(f);
        M.SaveSoon();
    }

    void BatchClipboard()
    {
        string text = "";
        try { text = Clipboard.ContainsText() ? Clipboard.GetText() : ""; }
        catch (System.Runtime.InteropServices.ExternalException) { Flash(Theme.T("Clipboard unavailable. Paste links into the batch window.")); }
        new BatchForm(this, text).ShowDialog(this);
    }

    void FindDownload() => new FindForm(this, list).Show(this);
    void MoveSelected() { var t = Selected().FirstOrDefault(); if (t != null) new MoveForm(this, t).ShowDialog(this); }
    void OpenWithSelected()
    {
        var t = Selected().FirstOrDefault();
        if (t?.Status == "Complete" && File.Exists(t.Path))
            OpenWithPath(t.Path);
    }
    public static void OpenWithPath(string path) => Process.Start(new ProcessStartInfo("rundll32.exe") {
        ArgumentList = { "shell32.dll,OpenAs_RunDLL", path }, UseShellExecute = false });

    // ------------------------------------------------------------------ browser and other copies
    public void OnBrowser(string kind, JsonObject d)
    {
        if (kind == "youtube")
        {
            var item = M.AddYoutube((string)d["url"], (string)d["pageTitle"], new YoutubeChoice {
                Format = (string)d["format"], Extension = (string)d["extension"], Label = (string)d["label"],
                Item = int.TryParse(d["item"]?.ToString(), out var entry) ? entry : 0 },
                true, (string)d["cookies"], (string)d["userAgent"]);
            if (item.Running && M.Settings.ShowProgressDialog) ShowProgress(item);
            RefreshList(true);
            Flash(((string)d["site"] ?? "YouTube") + " download added to the queue.");
            return;
        }
        var headers = new Dictionary<string, string>();
        if (((string)d["cookies"] ?? "").Length > 0) headers["Cookie"] = (string)d["cookies"];
        if (((string)d["userAgent"] ?? "").Length > 0) headers["User-Agent"] = (string)d["userAgent"];
        string referer = (string)d["referrer"] ?? "", title = (string)d["pageTitle"] ?? "";
        if (kind == "download") NewDownload((string)d["url"], referer, headers, (string)d["filename"], title, true);
        else if (kind == "media" && (string)d["kind"] == "file")
        {
            var url = (string)d["url"];
            var ext = Util.ExtOf(url.Split('?')[0]);
            // Sites such as Reddit serve GIFs as MP4 video (".../clip.gif?format=mp4").
            if (System.Text.RegularExpressions.Regex.IsMatch(url, @"[?&]format=mp4(&|$)") || ((string)d["mime"] ?? "").StartsWith("video/mp4")) ext = "mp4";
            NewDownload(url, referer, headers, title.Length > 0 ? Util.SafeFileName(title) + "." + (ext.Length > 0 ? ext : "mp4") : "", title, true);
        }
        else if (kind == "media")
        {
            var video = new VideoForm(this, (string)d["url"], referer, headers, title);
            video.Show(); video.PopToFront();
        }
        else if (kind == "batch")
        {
            ShowMain();
            new BatchForm(this, string.Join("\n", d["urls"]!.AsArray().Select(x => (string)x)), referer, headers, true).ShowDialog(this);
            /*
            int n = 0;
            foreach (var u in d["urls"]!.AsArray().Select(x => (string)x)
                         .Where(u => Util.DownloadableExtensions.Contains(Util.ExtOf(new Uri(u).AbsolutePath))))
            {
                var name = Util.FileNameFromUrl(u);
                var cat = Util.CategoryFor(name);
                M.Add(u, name, M.SaveDirFor(cat), cat, title, referer, headers, false, M.Queues[0].Name);
                n++;
            }
            if (n > 0) M.StartQueue(CurrentQueue.Name);
            Flash($"Added {n} file(s) from the page to '{M.Queues[0].Name}'"); */
            RefreshList(true);
        }
    }

    public void OnInstanceMessage(string msg)
    {
        if (msg == "show") ShowMain();
        else if (msg.StartsWith("add ")) { ShowMain(); NewDownload(msg[4..].Trim()); }
    }

    public void ShowMain()
    {
        Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        Native.BringToFront(Handle);
        RefreshList(true);
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        tick.Stop(); clip.Stop(); floating?.Close(); tray?.Dispose();
        base.OnFormClosed(e);
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (!reallyExit && !demo && tray != null && M.Settings.MinimizeToTray && e.CloseReason == CloseReason.UserClosing)
        {
            e.Cancel = true;
            foreach (var p in progress.Values.ToList()) p.Close();
            Hide();
            if (!M.Settings.TrayHintShown)
            {
                M.Settings.TrayHintShown = true;
                M.SaveSoon();
                tray.ShowBalloonTip(5000, AppInfo.Name, "Still running here and downloading. Double-click to open; right-click for Exit.", ToolTipIcon.Info);
            }
            return;
        }
        base.OnFormClosing(e);
    }

    public void ExitApp(bool force = false)
    {
        var active = M.Snapshot().Where(t => t.Running).ToList();
        if (active.Count > 0 && !force)
        {
            ShowMain();
            if (MessageBox.Show(this, $"{active.Count} download(s) are in progress.\n\nStop them and exit? They can be resumed next time.",
                    AppInfo.Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        }
        M.StopAll();
        for (int i = 0; i < 30 && M.Snapshot().Any(t => t.Running); i++) Thread.Sleep(100);
        M.Save();
        floating?.Close();
        Bridge?.Stop();
        Instance?.Stop();
        if (tray != null) tray.Visible = false;
        reallyExit = true;
        Close();
        Application.Exit();
    }


    public void RebuildQueueNodes() {
        var qs = cats.Nodes["queues"]; if (qs == null) return;
        qs.Nodes.Clear();
        foreach (var q in M.Queues) qs.Nodes.Add(new TreeNode(" " + q.Name) { Name = "queue/" + q.Name, ImageKey = "queue", SelectedImageKey = "queue" });
        qs.Expand(); M.SaveSoon();
    }
    public void SetFloating(bool on) {
        M.Settings.ShowFloating = on; M.SaveSoon();
        if (!on) { floating?.Close(); floating = null; return; }
        if (floating == null || floating.IsDisposed) { floating = new FloatingForm(this); floating.Show(); }
    }
    void VerifySelected() {
        var t = Selected().FirstOrDefault();
        if (t != null && t.Status == "Complete" && System.IO.File.Exists(t.Path)) new ChecksumForm(this, t).Show();
    }
    void ShowProperties() { var t = Selected().FirstOrDefault(); if (t != null) new PropertiesForm(this, t).ShowDialog(this); }
    void RefreshAddress() { var t = Selected().FirstOrDefault(); if (t != null) new PropertiesForm(this, t, true).ShowDialog(this); }
    void ImportLinks() {
        using var d = new OpenFileDialog { Filter = "Link list|*.txt|All files|*.*" };
        if (d.ShowDialog(this) == DialogResult.OK) {
            try { new BatchForm(this, System.IO.File.ReadAllText(d.FileName)).ShowDialog(this); }
            catch (Exception e) { MessageBox.Show(this, e.Message, AppInfo.Name); }
        }
    }
    void ExportLinks() {
        using var d = new SaveFileDialog { Filter = "Link list|*.txt", FileName = "download-links.txt" };
        if (d.ShowDialog(this) == DialogResult.OK) {
            try { System.IO.File.WriteAllLines(d.FileName, M.Snapshot().Select(t => t.Url)); Flash("Download links exported"); }
            catch (Exception e) { MessageBox.Show(this, e.Message, AppInfo.Name); }
        }
    }

    // ------------------------------------------------------------------ pictures (--screenshot)
    void DemoData()
    {
        double now = Util.Now();
        var root = Util.DefaultDownloadRoot();
        var data = new (string, long, string, double, string)[]
        {
            ("orbit-studio-setup-x64.exe", 84_320_112, "Complete", now - 86400 * 3, "Image editor installer"),
            ("field-recordings-vol2.zip", 412_998_656, "Downloading", now - 12, "Sample pack"),
            ("quarterly-report-2026.pdf", 3_482_112, "Complete", now - 86400 * 2, ""),
            ("night-drive-mix.mp3", 9_871_360, "Complete", now - 86400, "Podcast episode"),
            ("mountain-lake-6000px.jpg", 3_996_102, "Complete", now - 5400, "Wallpaper"),
            ("travel-vlog-4k.mp4", 1_288_490_188, "Stopped", now - 3600 * 5, "4K version"),
            ("linux-workstation-24.10.iso", 5_871_302_656, "Downloading", now - 40, "Install image"),
            ("source-assets-pack.7z", 268_435_456, "Queued", now - 3600, ""),
            ("lecture-notes-week-7.docx", 1_204_224, "Complete", now - 7200, "Course material"),
            ("vector-icons-bundle.rar", 52_428_800, "Error", now - 900, "Mirror 2"),
            ("dev-tools-portable.msi", 147_849_216, "Complete", now - 86400 * 6, ""),
        };
        foreach (var (name, size, status, last, desc) in data)
        {
            var cat = Util.CategoryFor(name);
            var t = new DownloadItem
            {
                Url = "https://downloads.example.com/files/" + name, SaveDir = System.IO.Path.Combine(root, cat), FileName = name,
                Category = cat, Description = desc, Size = size, Status = status, LastTry = last, Added = last, Resumable = true,
                CompletedAt = status == "Complete" ? last : 0,
            };
            if (status == "Downloading")
            {
                double frac = name.Contains("zip") ? 0.3742 : 0.6815;
                t.Segments.Add(new Segment(0, size) { Pos = (long)(size * frac) });
                t.Speed = name.Contains("zip") ? 6.24 * 1048576 : 11.9 * 1048576;
                t.Running = true;
            }
            else if (status is "Stopped" or "Error")
                t.Segments.Add(new Segment(0, size) { Pos = (long)(size * (name.Contains("mp4") ? 0.1874 : 0.5203)) });
            else if (status == "Queued") t.Queue = M.Queues[0].Name;
            M.Items.Add(t);
        }
        M.Items.Sort((a, b) => a.Added.CompareTo(b.Added));
    }

    public void SelectFirstDownloading()
    {
        foreach (ListViewItem r in list.Items)
            if (((DownloadItem)r.Tag).Running) { r.Selected = true; break; }
    }
}
