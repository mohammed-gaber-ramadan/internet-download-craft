using System.Text.RegularExpressions;
using DownloadCraft.Core;

namespace DownloadCraft.UI;

public class GuideForm : ThemedForm, ILocalizedContent
{
    readonly ListBox chapters = new() { Dock = DockStyle.Fill, HorizontalScrollbar = true };
    readonly TextBox search = new() { Dock = DockStyle.Top, PlaceholderText = "Search the guide..." };
    readonly RichTextBox body = new() { Dock = DockStyle.Fill, ReadOnly = true, DetectUrls = true, BorderStyle = BorderStyle.None };
    readonly List<(string Title, string Body)> pages = new();
    readonly FlowLayoutPanel actions = new() { Dock = DockStyle.Bottom, AutoSize = true, MaximumSize = new Size(0, 150), AutoScroll = true };
    readonly MainForm app;
    bool? loadedArabic;
    readonly Font headingFont = new("Segoe UI", 13f, FontStyle.Bold);
    readonly Font subheadingFont = new("Segoe UI", 11f, FontStyle.Bold);
    readonly Font boldFont = new("Segoe UI", 10f, FontStyle.Bold);

    public GuideForm(MainForm app)
    {
        this.app = app;
        Text = "User Guide - Download Craft";
        Icon = Icons.App(); Font = new Font("Segoe UI", 10f);
        ClientSize = new Size(960, 650); MinimumSize = new Size(640, 400);
        StartPosition = FormStartPosition.CenterParent;
        var split = new SplitContainer { Dock = DockStyle.Fill, SplitterDistance = 250, Panel1MinSize = 180 };
        split.Panel1.Controls.Add(chapters); split.Panel1.Controls.Add(search);
        split.Panel1.Controls.Add(new Label { Text = "Table of contents", Dock = DockStyle.Top, Height = 32,
            Font = boldFont, TextAlign = ContentAlignment.MiddleLeft, Padding = new Padding(6) });
        body.Padding = new Padding(14); split.Panel2.Padding = new Padding(14); split.Panel2.Controls.Add(body);
        split.Panel2.Controls.Add(actions);
        var buttons = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 42 };
        void Button(string title, Action action) { var b = new Button { Text = title, AutoSize = true }; b.Click += (_, _) => action(); buttons.Controls.Add(b); }
        Button("Previous", () => { if (chapters.SelectedIndex > 0) chapters.SelectedIndex--; });
        Button("Next", () => { if (chapters.SelectedIndex < chapters.Items.Count - 1) chapters.SelectedIndex++; });
        Button("Add a download...", app.AddUrl);
        Button("Open as web page", Export);
        Button("Close", Close);
        Controls.Add(split); Controls.Add(buttons);
        Load += (_, _) => { split.SplitterDistance = Math.Max(180, split.Width / 3); };
        search.TextChanged += (_, _) => Reload();
        chapters.SelectedIndexChanged += (_, _) => ShowChapter();
        body.LinkClicked += (_, e) => { if (Uri.TryCreate(e.LinkText, UriKind.Absolute, out var uri) && uri.Scheme is "https" or "http") MainForm.OpenPath(uri.AbsoluteUri); };
        ApplyLanguage();
    }
    public void ApplyLanguage()
    {
        if (loadedArabic != Theme.Arabic) {
            int previous = chapters.SelectedItem is string selected ? pages.FindIndex(p => p.Title == selected) : 0;
            loadedArabic = Theme.Arabic;
            pages.Clear();
            using var stream = typeof(GuideForm).Assembly.GetManifestResourceStream(Theme.Arabic ? "DownloadCraft.Assets.guide-ar.txt" : "DownloadCraft.Assets.guide.txt");
            using var reader = new StreamReader(stream!);
            foreach (var chapter in Regex.Split(reader.ReadToEnd(), @"(?m)^= ").Skip(1)) {
                int end = chapter.IndexOf('\n');
                if (end < 0) continue;
                string title = chapter[..end].Split('|')[0].Trim();
                string content = chapter[(end + 1)..];
                pages.Add((title, title + "\n\n" + content.Trim()));
            }
            search.Clear(); Reload();
            if (chapters.Items.Count > 0) chapters.SelectedIndex = Math.Clamp(previous, 0, chapters.Items.Count - 1);
        }
        search.RightToLeft = Theme.Arabic ? RightToLeft.Yes : RightToLeft.No;
        body.SelectAll();
        body.SelectionAlignment = Theme.Arabic ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        body.Select(0, 0);
    }
    void ShowChapter()
    {
        actions.Controls.Clear();
        if (chapters.SelectedItem is not string title) { body.Text = Theme.T("No matching chapters."); return; }
        var text = pages.First(p => p.Title == title).Body;
        body.RightToLeft = Theme.Arabic ? RightToLeft.Yes : RightToLeft.No;
        RenderChapter(text);
        foreach (Match match in Regex.Matches(text, @"(?m)^@ ([^|]+)\|([^|]+)"))
        {
            string action = match.Groups[1].Value.Trim();
            var button = new Button { Text = match.Groups[2].Value.Trim(), AutoSize = true, MaximumSize = new Size(420, 0) };
            button.Click += (_, _) => RunAction(action); actions.Controls.Add(button);
        }
        Theme.Apply(actions);
        body.SelectAll();
        body.SelectionAlignment = Theme.Arabic ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        body.Select(0, 0);
        body.ScrollToCaret();
    }
    void RenderChapter(string text)
    {
        var plain = new System.Text.StringBuilder();
        var styles = new List<(int Start, int Length, Font Font)>();
        bool title = true;
        foreach (var raw in text.Replace("\r", "").Split('\n')) {
            if (raw.StartsWith("@ ")) continue;
            bool heading = raw.StartsWith("== ");
            string line = heading ? raw[3..] : raw;
            line = line.TrimStart('>', '!').TrimEnd();
            int start = plain.Length;
            var clean = Regex.Replace(line, @"\*\*(.*?)\*\*", "$1").Replace("`", "");
            plain.AppendLine(clean);
            if (title || heading) styles.Add((start, clean.Length, title ? headingFont : subheadingFont));
            else {
                int removed = 0;
                foreach (Match m in Regex.Matches(line.Replace("`", ""), @"\*\*(.*?)\*\*")) {
                    styles.Add((start + m.Index - removed, m.Groups[1].Length, boldFont)); removed += 4;
                }
            }
            title = false;
        }
        body.Text = plain.ToString(); body.SelectAll(); body.SelectionFont = Font;
        foreach (var style in styles) { body.Select(style.Start, style.Length); body.SelectionFont = style.Font; }
    }
    void RunAction(string action)
    {
        var parts = action.Split(':', 2); string arg = parts.Length > 1 ? parts[1] : "";
        switch (parts[0])
        {
            case "chapter":
                search.Clear();
                int index = arg == "first" ? 1 : pages.Count - 2;
                if (index >= 0) chapters.SelectedIndex = index;
                break;
            case "options": new OptionsForm(app.M.Settings, arg).ShowDialog(app); Theme.Configure(app.M.Settings); foreach (Form f in Application.OpenForms) Theme.Apply(f); app.SetFloating(app.M.Settings.ShowFloating); app.M.SaveSoon(); Engine.Apply(app.M.Settings); break;
            case "browser": new BrowserForm(app).ShowDialog(app); break;
            case "scheduler": new SchedulerForm(app).ShowDialog(app); break;
            case "install": new InstallForm().ShowDialog(app); break;
            case "history": new HistoryForm(app).Show(app); break;
            case "roadmap": MessageBox.Show(this, Theme.T("C#/.NET is the primary product and the only version receiving further development. Python is being retired. Next: connection reuse and more languages. Later: live recording, subtitles and extension publishing."), "Download Craft"); break;
            case "open_downloads": Directory.CreateDirectory(app.M.Settings.SaveRoot); MainForm.OpenPath(app.M.Settings.SaveRoot); break;
            case "practice":
                if (arg is "batch" or "queue") { new BatchForm(app, SampleData.AllLinks).ShowDialog(app); break; }
                if (arg == "stream") { app.NewDownload(SampleData.Value("stream")); break; }
                string url = arg == "image" ? SampleData.Image : SampleData.Value(arg == "ftp" ? "ftp" : "video_file");
                var info = new FileInfoForm(app, url) { ExpectedChecksum = arg == "image" ? "" : SampleData.Value(arg == "ftp" ? "ftp_sha256" : "video_file_sha256") };
                info.Show(app); break;
        }
    }
    void Export()
    {
        using var save = new SaveFileDialog { Filter = Theme.T("Web page|*.html"), FileName = Theme.Arabic ? "Download Craft User Guide - ar.html" : "Download Craft User Guide.html" };
        if (save.ShowDialog(this) != DialogResult.OK) return;
        try {
            File.WriteAllText(save.FileName, BuildHtml());
            MainForm.OpenPath(save.FileName);
        } catch (Exception e) { MessageBox.Show(this, e.Message, Theme.T("Could not export guide")); }
    }
    public string BuildHtml()
    {
        ApplyLanguage();
        string Encode(string value) => System.Net.WebUtility.HtmlEncode(value);
        string Inline(string value) => Regex.Replace(Encode(value), @"\*\*(.*?)\*\*", "<strong>$1</strong>");
        string content = string.Join("", pages.Select((p, index) => "<section><h2 id='chapter-" + index + "'>" + Encode(p.Title) + "</h2>" +
            string.Join("", p.Body[(p.Title.Length + 2)..].Replace("\r", "").Split('\n').Where(l => !l.StartsWith("@ ")).Select(l =>
                l.StartsWith("== ") ? "<h3>" + Inline(l[3..]) + "</h3>" : "<p>" + Inline(l.TrimStart('>', '!')) + "</p>")) + "</section>"));
        string contents = "<nav aria-label='" + Encode(Theme.T("Table of contents")) + "'><h2>" + Encode(Theme.T("Table of contents")) + "</h2><ol>" +
            string.Join("", pages.Select((p, index) => "<li><a href='#chapter-" + index + "'>" + Encode(p.Title) + "</a></li>")) + "</ol></nav>";
        return "<!doctype html><html lang='" + (Theme.Arabic ? "ar' dir='rtl" : "en' dir='ltr") + "'><head><meta charset='utf-8'><title>" + Encode(Theme.T("Download Craft User Guide")) +
            "</title><style>body{font:16px/1.8 Segoe UI,sans-serif;max-width:960px;margin:2em auto;padding:0 1em}p{white-space:pre-wrap;overflow-wrap:anywhere}section{break-inside:auto}h2,h3{break-after:avoid}nav{padding:1em;border:1px solid #ccc}a{color:#075cb5}</style></head><body><h1>" +
            Encode(Theme.T("Download Craft User Guide")) + "</h1>" + contents + content + "</body></html>";
    }
    void Reload()
    {
        chapters.Items.Clear();
        foreach (var page in pages.Where(p => p.Body.Contains(search.Text, StringComparison.OrdinalIgnoreCase))) chapters.Items.Add(page.Title);
        if (chapters.Items.Count > 0) chapters.SelectedIndex = 0;
        else { body.Text = Theme.T("No matching chapters."); actions.Controls.Clear(); }
    }
    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        if (disposing) { headingFont.Dispose(); subheadingFont.Dispose(); boldFont.Dispose(); }
    }
}
