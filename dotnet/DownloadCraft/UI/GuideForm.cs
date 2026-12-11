using System.Text.RegularExpressions;
using DownloadCraft.Core;

namespace DownloadCraft.UI;

public class GuideForm : ThemedForm, ILocalizedContent
{
    readonly ListBox chapters = new() { Dock = DockStyle.Fill, HorizontalScrollbar = true };
    readonly TextBox search = new() { Dock = DockStyle.Top, PlaceholderText = "Search the guide..." };
    readonly RichTextBox body = new() { Dock = DockStyle.Fill, ReadOnly = true, DetectUrls = true, BorderStyle = BorderStyle.None };
    readonly List<(string Title, string Body, string Key)> pages = new();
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
                var header = chapter[..end].Split('|');
                string title = header[0].Trim();
                string content = chapter[(end + 1)..];
                // "= Title | icon | key": the optional key lets buttons jump to a chapter in either language.
                pages.Add((title, title + "\n\n" + content.Trim(), header.Length > 2 ? header[2].Trim() : ""));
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
    /// <summary>What a guide line is: "== " heading, "- " bullet, "1. " step, "> " tip, "! " important note, or text.</summary>
    static (string Kind, string Text) Classify(string line)
    {
        if (line.StartsWith("== ")) return ("heading", line[3..]);
        if (line.StartsWith("- ")) return ("bullet", line[2..]);
        if (Regex.IsMatch(line, @"^\d+\. ")) return ("step", line);
        if (line.StartsWith("> ")) return ("tip", line[2..]);
        if (line.StartsWith("! ")) return ("warning", line[2..]);
        return ("text", line.TrimStart('>', '!').TrimStart());
    }

    void RenderChapter(string text)
    {
        var plain = new System.Text.StringBuilder();
        var runs = new List<(int Start, int Length, Font Font, Color? Color)>();
        var paragraphs = new List<(int Start, int Length, int Indent, int Hanging)>();
        string previous = null;
        foreach (var raw in text.Replace("\r", "").Split('\n')) {
            var trimmed = raw.TrimEnd();
            if (trimmed.StartsWith("@ ") || (previous != null && trimmed.Length == 0)) continue;
            var (kind, line) = previous == null ? ("title", trimmed) : Classify(trimmed);
            // Air between blocks: before headings and notes, between paragraphs, and around lists.
            bool gap = kind switch {
                "heading" or "tip" or "warning" => true,
                "text" => previous != "heading",
                "bullet" or "step" => previous is "title" or "tip" or "warning",
                _ => false,
            };
            if (gap) plain.Append('\n');
            string prefix = kind switch { "bullet" => "•  ", "tip" => Theme.T("Tip:") + " ", "warning" => Theme.T("Important:") + " ", _ => "" };
            string bare = line.Replace("`", "");
            string clean = Regex.Replace(bare, @"\*\*(.*?)\*\*", "$1");
            int start = plain.Length;
            plain.Append(prefix).Append(clean).Append('\n');
            int length = prefix.Length + clean.Length;
            if (kind == "title") runs.Add((start, length, headingFont, null));
            else if (kind == "heading") runs.Add((start, length, subheadingFont, Theme.AccentText));
            else {
                if (kind is "tip" or "warning") runs.Add((start, prefix.Length, boldFont, kind == "tip" ? Theme.AccentText : Theme.Error));
                int removed = 0;
                foreach (Match m in Regex.Matches(bare, @"\*\*(.*?)\*\*")) {
                    runs.Add((start + prefix.Length + m.Index - removed, m.Groups[1].Length, boldFont, null)); removed += 4;
                }
            }
            if (kind is "bullet" or "step") paragraphs.Add((start, length, 16, 18));
            else if (kind is "tip" or "warning") paragraphs.Add((start, length, 8, 0));
            previous = kind;
        }
        body.Text = plain.ToString();
        body.SelectAll(); body.SelectionFont = Font; body.SelectionColor = body.ForeColor; body.SelectionIndent = 0; body.SelectionHangingIndent = 0;
        foreach (var p in paragraphs) { body.Select(p.Start, p.Length); body.SelectionIndent = p.Indent; body.SelectionHangingIndent = p.Hanging; }
        foreach (var run in runs) {
            body.Select(run.Start, run.Length); body.SelectionFont = run.Font;
            if (run.Color is Color color) body.SelectionColor = color;
        }
    }
    void RunAction(string action)
    {
        var parts = action.Split(':', 2); string arg = parts.Length > 1 ? parts[1] : "";
        switch (parts[0])
        {
            case "chapter":
                search.Clear();
                int index = arg == "first" ? 1 : pages.FindIndex(p => p.Key == arg);
                if (index < 0 && arg == "practice") index = pages.Count - 2;
                if (index >= 0) chapters.SelectedIndex = index;
                break;
            case "options": new OptionsForm(app.M.Settings, arg).ShowDialog(app); Theme.Configure(app.M.Settings); foreach (Form f in Application.OpenForms) Theme.Apply(f); app.SetFloating(app.M.Settings.ShowFloating); app.M.SaveSoon(); Engine.Apply(app.M.Settings); break;
            case "browser": new BrowserForm(app).ShowDialog(app); break;
            case "scheduler": new SchedulerForm(app).ShowDialog(app); break;
            case "install": new InstallForm().ShowDialog(app); break;
            case "history": new HistoryForm(app).Show(app); break;
            case "roadmap": MessageBox.Show(this, Theme.T("Coming next: automatic updates of Download Craft itself, and the browser extension in the Chrome and Edge stores so it installs and updates with one click."), "Download Craft"); break;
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
        string Inline(string value) => Regex.Replace(Encode(value.Replace("`", "")), @"\*\*(.*?)\*\*", "<strong>$1</strong>");
        string Chapter(string body)
        {
            var html = new System.Text.StringBuilder();
            string list = null;
            void Close() { if (list != null) html.Append("</").Append(list).Append('>'); list = null; }
            foreach (var raw in body.Replace("\r", "").Split('\n')) {
                var trimmed = raw.TrimEnd();
                if (trimmed.Length == 0 || trimmed.StartsWith("@ ")) continue;
                var (kind, line) = Classify(trimmed);
                string wanted = kind == "bullet" ? "ul" : kind == "step" ? "ol" : null;
                if (wanted != list) { Close(); if (wanted != null) { html.Append('<').Append(wanted).Append('>'); list = wanted; } }
                html.Append(kind switch {
                    "heading" => "<h3>" + Inline(line) + "</h3>",
                    "bullet" => "<li>" + Inline(line) + "</li>",
                    "step" => "<li>" + Inline(Regex.Replace(line, @"^\d+\. ", "")) + "</li>",
                    "tip" => "<p class='tip'><strong>" + Encode(Theme.T("Tip:")) + "</strong> " + Inline(line) + "</p>",
                    "warning" => "<p class='warn'><strong>" + Encode(Theme.T("Important:")) + "</strong> " + Inline(line) + "</p>",
                    _ => "<p>" + Inline(line) + "</p>",
                });
            }
            Close();
            return html.ToString();
        }
        string content = string.Join("", pages.Select((p, index) => "<section><h2 id='chapter-" + index + "'>" + Encode(p.Title) + "</h2>" +
            Chapter(p.Body[(p.Title.Length + 2)..]) + "</section>"));
        string contents = "<nav aria-label='" + Encode(Theme.T("Table of contents")) + "'><h2>" + Encode(Theme.T("Table of contents")) + "</h2><ol>" +
            string.Join("", pages.Select((p, index) => "<li><a href='#chapter-" + index + "'>" + Encode(p.Title) + "</a></li>")) + "</ol></nav>";
        return "<!doctype html><html lang='" + (Theme.Arabic ? "ar' dir='rtl" : "en' dir='ltr") + "'><head><meta charset='utf-8'><title>" + Encode(Theme.T("Download Craft User Guide")) +
            "</title><style>body{font:16px/1.8 Segoe UI,Tahoma,sans-serif;max-width:960px;margin:2em auto;padding:0 1em;color:#1c2a3e}" +
            "p,li{overflow-wrap:anywhere}li{margin:.3em 0}h2{color:#2157b4;border-bottom:2px solid #e3e9f1;padding-bottom:.2em;margin-top:2em}h3{color:#2157b4;margin-bottom:.3em}" +
            ".tip,.warn{padding:.6em 1em;border-radius:6px;border-inline-start:4px solid}.tip{background:#eef5ff;border-color:#2a69de}.warn{background:#fdecec;border-color:#ad3434}" +
            "section{break-inside:auto}h2,h3{break-after:avoid}nav{padding:1em;border:1px solid #ccc;border-radius:6px}a{color:#075cb5}</style></head><body><h1>" +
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
