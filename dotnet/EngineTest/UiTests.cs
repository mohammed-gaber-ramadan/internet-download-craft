using DownloadCraft.Core;
using DownloadCraft.UI;
using System.Reflection;

public static class UiTests
{
    static IEnumerable<Control> Walk(Control parent) => parent.Controls.Cast<Control>().SelectMany(c => new[] { c }.Concat(Walk(c)));
    static IEnumerable<ToolStripItem> Items(ToolStrip strip) => strip.Items.Cast<ToolStripItem>().SelectMany(i => new[] { i }.Concat(i is ToolStripDropDownItem d ? Items(d.DropDown) : Array.Empty<ToolStripItem>()));
    static bool Key(Form form, Keys keys) {
        object[] values = { Message.Create(form.Handle, 0x100, (IntPtr)(int)(keys & Keys.KeyCode), IntPtr.Zero), keys };
        return (bool)typeof(Form).GetMethod("ProcessCmdKey", BindingFlags.NonPublic | BindingFlags.Instance)!.Invoke(form, values)!;
    }
    static void Modal(string name, Action action, Type expected) {
        bool seen = false;
        int ticks = 0;
        using var timer = new System.Windows.Forms.Timer { Interval = 30 };
        timer.Tick += (_, _) => { var f = Application.OpenForms.Cast<Form>().FirstOrDefault(f => f.GetType() == expected); if (f != null) { seen = true; f.Close(); }
            else if (++ticks == 50) Console.WriteLine("Waiting for " + expected.Name + ": " + string.Join(", ", Application.OpenForms.Cast<Form>().Select(w => w.GetType().Name + " " + w.Text)));
        };
        timer.Start(); action(); timer.Stop(); Check(name, seen);
    }
    public static int Run(string[] args)
    {
        int result = 1;
        var thread = new Thread(() => {
            try { Test(args[1], args[2]); result = 0; }
            catch (Exception e) { Console.WriteLine("FAIL UI integration: " + e); }
        });
        thread.SetApartmentState(ApartmentState.STA); thread.Start(); thread.Join();
        return result;
    }
    static void Check(string name, bool value) { if (!value) throw new Exception(name); Console.WriteLine("PASS " + name); }
    static void PumpUntil(Func<bool> ready)
    {
        var deadline = DateTime.UtcNow.AddSeconds(20);
        while (!ready() && DateTime.UtcNow < deadline) { Application.DoEvents(); Thread.Sleep(20); }
        Check("UI operation finishes before timeout", ready());
    }
    static void BrowserConnection(MainForm main, string output)
    {
        Check("browser bridge retains extension port 47614 and native handoff uses 47615",
            Bridge.Port == 47614 && SingleInstance.Port == 47615);
        // A Download Craft already running on this computer holds the standard ports; test on free ones then.
        static int Free() { var l = new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback, 0); l.Start(); int p = ((System.Net.IPEndPoint)l.LocalEndpoint).Port; l.Stop(); return p; }
        var instance = new SingleInstance(_ => { });
        int bridgePort = Bridge.Port;
        var bridge = new Bridge((_, _) => { }, () => true);
        bool standard = instance.Start();
        if (!standard) { Console.WriteLine("NOTE standard ports busy (Download Craft is running); using free ports"); instance = new SingleInstance(_ => { }, Free()); }
        if (!standard || !bridge.Start()) { bridge.Stop(); bridgePort = Free(); bridge = new Bridge((_, _) => { }, () => true, bridgePort); standard = false; }
        try {
            Check("native single-instance listener starts", standard || instance.Start());
            Check("browser bridge starts alongside native single-instance listener", standard || bridge.Start());
            main.Bridge = bridge;
            using var dialog = new BrowserForm(main);
            dialog.Show(main); Application.DoEvents();
            Check("Browser integration dialog reports connection ready",
                Walk(dialog).OfType<Label>().Any(l => l.Text.Contains("Ready - waiting")) &&
                !Walk(dialog).OfType<Label>().Any(l => l.Text.Contains("not running")));
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(3) };
            http.DefaultRequestHeaders.Add("Origin", "chrome-extension://native-ui-test");
            http.DefaultRequestHeaders.Add("User-Agent", "Chrome/NativeUiTest");
            using var response = http.GetAsync($"http://127.0.0.1:{bridgePort}/ping").GetAwaiter().GetResult();
            Check("browser ping returns HTTP 200 while native handoff listener is active",
                response.StatusCode == System.Net.HttpStatusCode.OK);
            PumpUntil(() => Walk(dialog).OfType<Label>().Any(l => l.Text.Contains("Connected: Chrome")));
            Check("Browser integration dialog reports connected Chrome",
                Walk(dialog).OfType<Label>().Any(l => l.Text.Contains("Connected: Chrome")));
            Native.Capture(dialog.Handle, Path.Combine(output, "browser-connection.png"));
            dialog.Close();
        }
        finally { main.Bridge = null; bridge.Stop(); instance.Stop(); }
    }
    static void SubtitleSelection(MainForm main, string baseUrl, string output)
    {
        using var form = new VideoForm(main, baseUrl + "/subtitles/master.m3u8");
        form.Show(main);
        var captions = Walk(form).OfType<ComboBox>().Single(c => c.Name == "Subtitles");
        var quality = Walk(form).OfType<ListView>().Single();
        PumpUntil(() => captions.Enabled);
        Check("subtitle choice defaults to None", captions.SelectedIndex == 0 && captions.Items.Count == 2);
        captions.SelectedIndex = 1;
        main.M.Settings.Language = "ar"; Theme.Configure(main.M.Settings); Theme.Apply(form); Application.DoEvents();
        Check("subtitle label is translated without changing selection", captions.SelectedIndex == 1 && Walk(form).OfType<Label>().Any(l => l.Text == "الترجمة"));
        form.Refresh(); Application.DoEvents();
        Native.Capture(form.Handle, Path.Combine(output, "video-subtitles-ar.png"));
        main.M.Settings.Language = "en"; Theme.Configure(main.M.Settings); Theme.Apply(form); Application.DoEvents();
        quality.Items[1].Selected = true; Application.DoEvents();
        Check("quality without subtitle group disables choice", !captions.Enabled && captions.SelectedIndex == 0 && captions.Items.Count == 1);
        quality.Items[0].Selected = true; Application.DoEvents(); captions.SelectedIndex = 1;
        form.Refresh(); Application.DoEvents();
        Check("subtitle dropdown displays selected language", captions.Text == "English (en)");
        Native.Capture(form.Handle, Path.Combine(output, "video-subtitles.png"));
        Walk(form).OfType<Button>().Single(b => b.Text == "Download Later").PerformClick(); Application.DoEvents();
        var item = main.M.Snapshot().Single(i => i.Kind == "media");
        Check("Download Later saves selected subtitle track", item.Media.Subtitle?.Url == baseUrl + "/subtitles/en.m3u8" && !item.Running);
        main.M.Remove(item);
    }
    static void Test(string baseUrl, string output)
    {
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
        ApplicationConfiguration.Initialize();
        Console.WriteLine("Starting native UI checks");
        var manager = new Manager(null, persist: false);
        manager.Settings.SaveRoot = output; manager.Settings.AvEnabled = false;
        Theme.Configure(manager.Settings);
        using var main = new MainForm(manager, demo: true);
        main.Show(); manager.Items.Clear(); main.RefreshList(true);
        BrowserConnection(main, output);
        SubtitleSelection(main, baseUrl, output);
        var ribbon = Walk(main).OfType<ToolStrip>().Single(t => t is not MenuStrip && t is not StatusStrip && t is not ContextMenuStrip);
        var downloads = Walk(main).OfType<ListView>().Single();
        var categories = Walk(main).OfType<TreeView>().Single();
        Check("ribbon preserves reference order including Batch and History", ribbon.Items.OfType<ToolStripButton>().Select(b => b.Text).SequenceEqual(new[] {
            "Add URL", "Resume", "Stop", "Stop All", "Delete", "Delete Done", "Options", "Scheduler", "Start Queue", "Stop Queue", "Grabber", "Batch", "History" }));
        Check("all ribbon icons and full tooltips are present", ribbon.Items.OfType<ToolStripButton>().All(b => b.Image.Width > 1 && !string.IsNullOrEmpty(b.ToolTipText)));
        Modal("Batch ribbon opens native batch", () => ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Batch").PerformClick(), typeof(BatchForm));
        ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "History").PerformClick();
        var history = Application.OpenForms.OfType<HistoryForm>().Single(); history.Close(); Check("History ribbon opens native history", history.IsDisposed);
        Modal("Ctrl+N opens native Add URL", () => Key(main, Keys.Control | Keys.N), typeof(AddUrlForm));
        Check("Ctrl+F dispatches", Key(main, Keys.Control | Keys.F));
        var find = Application.OpenForms.OfType<FindForm>().Single(); find.Close();
        Check("Ctrl+H dispatches", Key(main, Keys.Control | Keys.H)); Application.OpenForms.OfType<HistoryForm>().Single().Close();
        Check("F1 dispatches", Key(main, Keys.F1)); var keyGuide = Application.OpenForms.OfType<GuideForm>().Single();
        Check("Esc closes guide", Key(keyGuide, Keys.Escape) && keyGuide.IsDisposed);
        Console.WriteLine("Reading native menu actions");
        var menu = Items(main.MainMenuStrip).OfType<ToolStripMenuItem>().ToList();
        Console.WriteLine("Opening clipboard batch");
        Modal("clipboard batch menu opens native batch", () => menu.Single(i => i.Text == "Add batch download from clipboard").PerformClick(), typeof(BatchForm));
        var limiter = menu.Single(i => i.Text == "Turn on"); limiter.PerformClick();
        Check("limiter menu applies manager setting", manager.Settings.GlobalLimitOn); limiter.PerformClick();
        var toolbarToggle = menu.Single(i => i.Text == "Toolbar"); toolbarToggle.PerformClick(); Check("View hides ribbon", !ribbon.Visible); toolbarToggle.PerformClick();
        var closeCats = Walk(main).OfType<Button>().Single(b => b.Text == "×"); closeCats.PerformClick();
        Check("category close control hides panel", !categories.Visible); menu.Single(i => i.Text == "Show categories").PerformClick();
        Check("View restores categories", categories.Visible);
        using (var batch = new BatchForm(main, baseUrl + "/range/a.zip\n" + baseUrl + "/range/b.zip")) {
            batch.Show(main); Application.DoEvents();
            Walk(batch).OfType<CheckBox>().Single(c => c.Text == "Start the queue now").Checked = false;
            Walk(batch).OfType<Button>().Single(b => b.Text == "Add to queue").PerformClick();
            Check("batch adds both links without starting a stopped queue", manager.Items.Count == 2 && manager.Items.All(t => !t.Running && t.Queue == manager.Queues[0].Name));
        }
        using (var grab = new GrabberForm(main)) {
            grab.Show(main); Application.DoEvents();
            var fields = Walk(grab).OfType<TextBox>().ToList(); fields[0].Text = baseUrl + "/page"; fields[1].Text = "zip";
            var button = Walk(grab).OfType<Button>().Single(b => b.Text == "Grab"); button.PerformClick();
            PumpUntil(() => button.Enabled);
            var files = Walk(grab).OfType<ListView>().Single();
            Check("site grabber resolves and filters sample page links", files.Items.Count == 1 && files.Items[0].SubItems[1].Text == baseUrl + "/range/from-page.zip");
        }
        using (var guide = new GuideForm(main)) {
            guide.Show(main); Application.DoEvents();
            var chapters = Walk(guide).OfType<ListBox>().Single(); int count = chapters.Items.Count;
            Walk(guide).OfType<TextBox>().Single().Text = "checksum";
            Check("guide loads all chapters and search filters them", count >= 20 && chapters.Items.Count > 0 && chapters.Items.Count < count);
            Check("sample links are embedded for native practice downloads", SampleData.AllLinks.Contains("https://") && SampleData.Value("ftp").StartsWith("ftp://"));
            Walk(guide).OfType<TextBox>().Single().Clear();
            var rich = Walk(guide).OfType<RichTextBox>().Single(); rich.Select(0, 1);
            Check("guide title has visible heading style and contents label", rich.SelectionFont.Bold && rich.SelectionFont.Size > guide.Font.Size && Walk(guide).OfType<Label>().Any(l => l.Text == "Table of contents"));
            Check("HTML guide has linked contents and semantic subheadings", guide.BuildHtml().Contains("href='#chapter-20'") && guide.BuildHtml().Contains("<h3>"));
            var englishHtml = guide.BuildHtml();
            Check("HTML guide shows lists, numbered steps and tip/important boxes", englishHtml.Contains("<ul><li>") && englishHtml.Contains("<ol><li>")
                && englishHtml.Contains("class='tip'><strong>Tip:</strong>") && englishHtml.Contains("class='warn'><strong>Important:</strong>") && !englishHtml.Contains("**"));
            Walk(guide).OfType<Button>().Single(b => b.Text == "Download videos from YouTube, Instagram, TikTok...").PerformClick();
            Check("video websites button opens the chapter listing every site", rich.Text.StartsWith("Video websites") && new[] { "YouTube", "Instagram", "Facebook", "X (Twitter)", "TikTok", "LinkedIn",
                "Vimeo", "Reddit", "Dailymotion", "Twitch", "Kick", "SoundCloud", "Mixcloud", "Bandcamp", "Pinterest", "Tumblr", "Bluesky", "9GAG", "Imgur", "Bilibili", "VK", "OK.ru",
                "Rumble", "Odysee", "Streamable", "TED", "Loom", "RedGifs" }.All(site => rich.Text.Contains(site)) && rich.Text.Contains("•  RedGifs - "));
            Check("bullets are drawn as bullets, with the markup removed", rich.Text.Contains("•  YouTube - ") && !rich.Text.Contains("\n- ") && !rich.Text.Contains("**"));
            var line = rich.Text.IndexOf("•  YouTube"); rich.Select(line, 1);
            Check("bullet lines are indented", rich.SelectionIndent > 0);
            Check("tips are labelled", rich.Text.Contains("Tip: In a feed or timeline"));
            chapters.SelectedIndex = 0;
            Walk(guide).OfType<Button>().Single(b => b.Text == "Get the most out of Download Craft").PerformClick();
            Check("quick wins button opens its chapter", rich.Text.StartsWith("Get the most out of Download Craft") && rich.Text.Contains("10. Make it yours"));
            Check("guide covers MEGA and LinkedIn", chapters.Items.Cast<string>().Contains("MEGA file links") && englishHtml.Contains("LinkedIn videos"));
        }
        var grabbed = manager.Items[0]; grabbed.Description = "Grabber: Local samples"; main.RefreshList(true);
        categories.SelectedNode = categories.Nodes["grabber"];
        Check("Grabber projects filters actual grabbed downloads", downloads.Items.Count == 1 && downloads.Items[0].Tag == grabbed);
        categories.SelectedNode = categories.Nodes["all"];
        Key(main, Keys.Control | Keys.F); find = Application.OpenForms.OfType<FindForm>().Single();
        Walk(find).OfType<TextBox>().Single().Text = "Local samples";
        Walk(find).OfType<Button>().Single(b => b.Text == "Find next").PerformClick();
        Check("Find matches descriptions and selects the result", downloads.SelectedItems.Count == 1 && downloads.SelectedItems[0].Tag == grabbed); find.Close();
        typeof(Control).GetMethod("OnKeyDown", BindingFlags.NonPublic | BindingFlags.Instance)!.Invoke(downloads, new object[] { new KeyEventArgs(Keys.Control | Keys.A) });
        Check("Ctrl+A selects all visible downloads", downloads.SelectedItems.Count == manager.Items.Count);
        int beforeDelete = manager.Items.Count;
        Modal("Delete key opens confirmation", () => typeof(Control).GetMethod("OnKeyDown", BindingFlags.NonPublic | BindingFlags.Instance)!.Invoke(downloads, new object[] { new KeyEventArgs(Keys.Delete) }), typeof(DeleteForm));
        Check("cancelled removal keeps downloads", manager.Items.Count == beforeDelete);
        var part = manager.Items[0]; part.Status = "Stopped";
        Directory.CreateDirectory(part.SaveDir);
        File.WriteAllText(part.PartPath, "partial bytes"); string oldPart = part.PartPath;
        part.Segments.Add(new Segment(0, 100) { Pos = 13 });
        string renamed = Path.Combine(output, "renamed.zip"); MoveForm.Relocate(manager, part, renamed);
        Check("move/rename retains partial file and ranges", File.ReadAllText(part.PartPath) == "partial bytes" && !File.Exists(oldPart) && part.Downloaded == 13);
        File.WriteAllText(Path.Combine(output, "exists.zip"), "existing");
        bool refused = false; try { MoveForm.Relocate(manager, part, Path.Combine(output, "exists.zip")); } catch (IOException) { refused = true; }
        Check("move/rename refuses overwrite without changing source", refused && File.Exists(part.PartPath) && part.FileName == "renamed.zip");
        // Exercise the actual native add/later/ribbon/queue path against a throttled range server.
        manager.Settings.ShowProgressDialog = false;
        using (var info = new FileInfoForm(main, baseUrl + "/download.bin")) {
            info.Show(main); Application.DoEvents();
            PumpUntil(() => Walk(info).OfType<Label>().Any(l => l.Text.Contains("resume supported")));
            Walk(info).OfType<Button>().Single(b => b.Text == "Download Later").PerformClick();
        }
        var transfer = manager.Items.Last();
        Check("Download Later creates a stopped native queue item", transfer.Queue == manager.Queues[0].Name && !transfer.Running);
        main.RefreshList(true);
        foreach (ListViewItem row in downloads.Items) row.Selected = row.Tag == transfer;
        var resumeButton = ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Resume");
        resumeButton.PerformClick(); PumpUntil(() => transfer.Downloaded > 0);
        ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Stop").PerformClick();
        PumpUntil(() => !transfer.Running); long partialBytes = transfer.Downloaded;
        Check("Stop ribbon retains a real partial download", partialBytes > 0 && partialBytes < transfer.Size && File.Exists(transfer.PartPath));
        main.RefreshList(); resumeButton.PerformClick(); PumpUntil(() => transfer.Status == "Complete");
        Check("Resume ribbon completes the file byte-exact", File.ReadAllBytes(transfer.Path).SequenceEqual(Enumerable.Repeat((byte)'Z', 2 * 1024 * 1024)));
        foreach (var item in manager.Items.Where(i => i != transfer)) item.Queue = null;
        var queued = manager.Add(baseUrl + "/download.bin?queue", "queue.bin", output, start: false, queue: manager.Queues[1].Name);
        main.RebuildQueueNodes(); categories.SelectedNode = categories.Nodes["queues"].Nodes["queue/" + manager.Queues[1].Name];
        main.RefreshList(); ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Start Queue").PerformClick();
        PumpUntil(() => queued.Downloaded > 0);
        Check("Start Queue ribbon uses selected synchronization queue", manager.Queues[1].Running && !manager.Queues[0].Running);
        ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Stop Queue").PerformClick(); PumpUntil(() => !queued.Running);
        Check("Stop Queue ribbon leaves selected queue stopped", !manager.Queues[1].Running);
        main.RefreshList(); ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Start Queue").PerformClick(); PumpUntil(() => queued.Running);
        main.RefreshList(); ribbon.Items.OfType<ToolStripButton>().Single(b => b.Text == "Stop All").PerformClick(); PumpUntil(() => !queued.Running);
        Check("Stop All ribbon stops downloads and queues", manager.Items.All(i => !i.Running) && manager.Queues.All(q => !q.Running));
        categories.SelectedNode = categories.Nodes["all"]; main.RefreshList(true);
        foreach (ListViewItem row in downloads.Items) row.Selected = row.Tag == transfer;
        Modal("Enter on a completed download opens Properties", () => typeof(Control).GetMethod("OnKeyDown", BindingFlags.NonPublic | BindingFlags.Instance)!.Invoke(downloads, new object[] { new KeyEventArgs(Keys.Enter) }), typeof(PropertiesForm));
        using (var complete = new CompleteForm(main, transfer)) {
            complete.Show(main); Application.DoEvents();
            Check("completion window retains open-with, checksum and safety results", Walk(complete).OfType<Button>().Any(b => b.Text == "Open with...") && Walk(complete).OfType<Button>().Any(b => b.Text == "Verify checksum...") && Walk(complete).OfType<Label>().Any(l => l.Text == "Virus check"));
            complete.Close();
        }
        // Retain every canonical English caption, including aliases that previously stuck in Arabic.
        var originalCaptions = Items(main.MainMenuStrip).Concat(ribbon.Items.Cast<ToolStripItem>()).Where(i => i is not ToolStripSeparator).ToDictionary(i => i, i => i.Text);
        typeof(MainForm).GetMethod("BuildTray", BindingFlags.Instance | BindingFlags.NonPublic)!.Invoke(main, null);
        var tray = (NotifyIcon)typeof(MainForm).GetField("tray", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(main)!;
        foreach (var item in Items(tray.ContextMenuStrip).Where(i => i is not ToolStripSeparator)) originalCaptions[item] = item.Text;
        using (var options = new OptionsForm(manager.Settings, "Proxy")) {
            options.Show(main); Application.DoEvents();
            Check("guide proxy link targets the connection settings", Walk(options).OfType<TabControl>().Single().SelectedTab.Text == "Connection");
            var combos = Walk(options).OfType<ComboBox>().ToList();
            combos.Single(c => c.Items.Contains("Dark")).SelectedItem = "Dark";
            combos.Single(c => c.Items.Contains("العربية (Arabic)")).SelectedIndex = 1;
            Walk(options).OfType<CheckBox>().Single(c => c.Text == "Floating speed window").Checked = true;
            Walk(options).OfType<Button>().Single(b => b.Text == "OK").PerformClick();
            Check("options saves theme, language and floating control", manager.Settings.Theme == "dark" && manager.Settings.Language == "ar" && manager.Settings.ShowFloating);
        }
        Theme.Configure(manager.Settings); Theme.Apply(main);
        Check("Arabic mirrors the native window and translates the menus", main.RightToLeftLayout && main.MainMenuStrip.Items[0].Text == Theme.T("Tasks"));
        using (var options = new OptionsForm(manager.Settings)) {
            options.Show(main); Application.DoEvents();
            var captions = Walk(options).Where(c => c is Label or ButtonBase or TabPage).Select(c => c.Text).Where(t => !string.IsNullOrWhiteSpace(t));
            Check("all configuration captions and tabs are Arabic", options.RightToLeftLayout && captions.All(t => t.Any(ch => ch >= '\u0600' && ch <= '\u06ff')));
            var themes = Walk(options).OfType<ComboBox>().Single(c => c.Items.Contains("Dark"));
            Check("translated theme choices keep their stable values", themes.GetItemText("Dark") == "داكن" && (string)themes.SelectedItem == "Dark");
            themes.SelectedIndex = 2;
            Walk(options).OfType<RadioButton>().Single(c => c.Text == Theme.T("SOCKS5 proxy")).Checked = true;
            Check("Arabic proxy address and save paths stay left to right", Walk(options).OfType<TextBox>().All(t => t.RightToLeft == RightToLeft.No));
            Native.Capture(options.Handle, Path.Combine(output, "arabic-settings.png"));
            Walk(options).OfType<Button>().Single(b => b.Text == Theme.T("OK")).PerformClick();
            Check("saving translated choices retains engine settings", manager.Settings.Theme == "system" && manager.Settings.ProxyMode == "socks5" && manager.Settings.Language == "ar" && manager.Settings.SaveRoot == output);
            manager.Settings.ProxyMode = "system";
        }
        using (var guide = new GuideForm(main)) {
            guide.Show(main); Application.DoEvents();
            var chapters = Walk(guide).OfType<ListBox>().Single();
            var body = Walk(guide).OfType<RichTextBox>().Single();
            var search = Walk(guide).OfType<TextBox>().Single();
            Check("Arabic guide loads all 24 translated chapters", chapters.Items.Count == 24 && chapters.Items.Cast<string>().All(t => t.Any(ch => ch >= '\u0600' && ch <= '\u06ff')));
            Check("Arabic guide displays translated content", body.Text.Contains("تنزيل الملفات"));
            Check("Arabic guide reading and search direction", body.RightToLeft == RightToLeft.Yes && search.RightToLeft == RightToLeft.Yes && search.PlaceholderText == Theme.T("Search the guide..."));
            Native.Capture(guide.Handle, Path.Combine(output, "arabic-guide.png"));
            Walk(guide).OfType<Button>().Single(b => b.Text == "ابدأ بتنزيلك الأول").PerformClick();
            Check("translated first-download button navigates to its chapter", chapters.SelectedIndex == 1 && body.Text.Contains("انسخ رابطًا"));
            chapters.SelectedIndex = 0;
            Walk(guide).OfType<Button>().Single(b => b.Text == "تنزيلات للتدريب").PerformClick();
            Check("translated practice button opens practice chapter", chapters.SelectedIndex == 22);
            chapters.SelectedIndex = 0;
            Walk(guide).OfType<Button>().Single(b => b.Text == "نزّل الفيديو من YouTube وInstagram وTikTok...").PerformClick();
            Check("translated video websites button opens its chapter with labelled tips", chapters.SelectedIndex == 9 && body.Text.Contains("•  RedGifs - ") && body.Text.Contains("نصيحة: "));
            search.Text = "البصمة";
            Check("Arabic search finds translated chapter content", chapters.Items.Count > 0 && chapters.Items.Count < 24);
            search.Text = "no-such-chapter-987654321";
            Check("empty search clears chapter actions and explains result", chapters.Items.Count == 0 && body.Text == Theme.T("No matching chapters.") && !Walk(guide).OfType<Button>().Any(b => b.Text == "جرّب تنزيلًا مع التحقق من البصمة"));
            string html = guide.BuildHtml();
            File.WriteAllText(Path.Combine(output, "guide-ar.html"), html);
            Check("Arabic print export includes every chapter with RTL and no internal actions", html.Contains("lang='ar' dir='rtl'") && html.Split("<section>").Length == 25 && System.Net.WebUtility.HtmlDecode(html).Contains("حل المشكلات") && System.Net.WebUtility.HtmlDecode(html).Contains("<strong>مهم:</strong>") && !html.Contains("@ practice:"));
            search.Clear(); chapters.SelectedIndex = 15;
            manager.Settings.Language = "en"; Theme.Configure(manager.Settings); Theme.Apply(guide);
            Check("an open guide switches back to English and keeps the chapter", !guide.RightToLeftLayout && chapters.SelectedIndex == 15 && body.Text.Contains("checksum") && body.RightToLeft == RightToLeft.No && search.PlaceholderText == "Search the guide...");
            Check("English print export retains all chapters", guide.BuildHtml().Contains("lang='en' dir='ltr'") && guide.BuildHtml().Split("<section>").Length == 25);
            manager.Settings.Language = "ar"; Theme.Configure(manager.Settings); Theme.Apply(guide);
            Check("an open guide switches to Arabic again", chapters.SelectedIndex == 15 && body.Text.Contains("البصمة") && guide.Text == Theme.T("User Guide - Download Craft"));
        }
        using (var address = new AddUrlForm()) { address.Show(main); Application.DoEvents(); Check("Arabic address input stays left to right", Walk(address).OfType<TextBox>().All(t => t.RightToLeft == RightToLeft.No)); }
        manager.Settings.Theme = "light"; manager.Settings.Language = "en"; Theme.Configure(manager.Settings); Theme.Apply(main);
        Check("switching language restores English captions", !main.RightToLeftLayout && main.MainMenuStrip.Items[0].Text == "Tasks");
        for (int round = 0; round < 3; round++) {
            originalCaptions.Single(p => p.Value == "Arabic").Key.PerformClick();
            Check("View Language applies Arabic immediately", manager.Settings.Language == "ar");
            Check("every menu and ribbon label becomes Arabic round " + round, originalCaptions.Keys.All(i => i.Text.Any(ch => ch >= '\u0600' && ch <= '\u06ff')));
            downloads.ContextMenuStrip.Show(downloads, new Point(20, 20)); Application.DoEvents();
            Check("new context menu labels are Arabic", Items(downloads.ContextMenuStrip).Where(i => i is not ToolStripSeparator).All(i => i.Text.Any(ch => ch >= '\u0600' && ch <= '\u06ff')));
            downloads.ContextMenuStrip.Close();
            originalCaptions.Single(p => p.Value == "English").Key.PerformClick();
            Check("all menu and ribbon captions restore exactly round " + round, originalCaptions.All(p => p.Key.Text == p.Value));
        }
        main.Close();
    }
}
