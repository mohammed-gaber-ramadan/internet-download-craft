using DownloadCraft.Core;

namespace DownloadCraft.UI;

/// <summary>The per-download window: status, speed, time left, and what every connection is doing.</summary>
public class ProgressForm : ThemedForm
{
    readonly MainForm app;
    readonly DownloadItem t;
    readonly Dictionary<string, Label> vals = new();
    readonly Panel bar = new(), segbar = new();
    readonly ListView conns = new() { View = View.Details, FullRowSelect = true, HeaderStyle = ColumnHeaderStyle.Nonclickable };
    readonly Button pause = new(), details = new(), cancel = new();
    readonly Panel detailPanel = new();
    readonly Label quotaHelp = new() { AutoSize = true };
    readonly CheckBox limOn = new() { Text = "Use speed limiter for this download", AutoSize = true };
    readonly NumericUpDown limKb = new() { Minimum = 1, Maximum = 1_000_000, Increment = 50, Value = 200 };

    int S(int v) => (int)Math.Round(v * DeviceDpi / 96f);

    public ProgressForm(MainForm app, DownloadItem item)
    {
        this.app = app;
        t = item;
        Font = new Font("Segoe UI", 9f);
        Icon = Icons.App();
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(S(560), S(560));
        var tabs = new TabControl { Dock = DockStyle.Fill, Padding = new Point(S(10), S(4)) };
        var page = new TabPage("Download status") { Padding = new Padding(S(10)) };
        tabs.TabPages.Add(page);

        var grid = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true, ColumnCount = 2 };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        var url = new Label { Text = t.Url, AutoEllipsis = true, AutoSize = false, Width = S(510), Height = S(22), ForeColor = Color.FromArgb(11, 87, 201) };
        grid.Controls.Add(url, 0, 0);
        grid.SetColumnSpan(url, 2);
        int r = 1;
        foreach (var name in new[] { "Status", "File size", "Downloaded", "Transfer rate", "Time left", "Resume capability", "Connections" })
        {
            grid.Controls.Add(new Label { Text = name, AutoSize = true, Margin = new Padding(0, S(3), S(16), S(3)) }, 0, r);
            var v = new Label { AutoSize = true, Margin = new Padding(0, S(3), 0, S(3)) };
            if (name == "Status") { v.Font = new Font(Font, FontStyle.Bold); v.MaximumSize = new Size(S(360), 0); }
            grid.Controls.Add(v, 1, r);
            vals[name] = v;
            r++;
        }
        quotaHelp.MaximumSize = new Size(S(510), 0);
        quotaHelp.Margin = new Padding(0, S(8), 0, S(8));
        grid.Controls.Add(quotaHelp, 0, r);
        grid.SetColumnSpan(quotaHelp, 2);
        bar.Height = S(18);
        bar.Dock = DockStyle.Top;
        bar.Margin = new Padding(0, S(8), 0, S(8));
        bar.Paint += (_, e) => PaintBar(e.Graphics);
        var buttons = new Panel { Dock = DockStyle.Top, Height = S(40) };
        details.Text = "<< Hide details";
        details.SetBounds(0, S(6), S(130), S(28));
        cancel.Text = "Cancel";
        pause.Text = "Pause";
        cancel.Size = pause.Size = new Size(S(92), S(28));
        cancel.Anchor = pause.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        buttons.Controls.AddRange(new Control[] { details, pause, cancel });
        buttons.Resize += (_, _) =>
        {
            cancel.Location = new Point(buttons.Width - cancel.Width, S(6));
            pause.Location = new Point(cancel.Left - pause.Width - S(6), S(6));
        };
        details.Click += (_, _) =>
        {
            detailPanel.Visible = !detailPanel.Visible;
            details.Text = detailPanel.Visible ? "<< Hide details" : "Show details >>";
            ClientSize = new Size(ClientSize.Width, detailPanel.Visible ? S(560) : S(330));
        };
        pause.Click += (_, _) =>
        {
            if (t.Running) app.M.Stop(t); else app.StartItem(t, false);
            UpdateView();
        };
        cancel.Click += (_, _) => { if (t.Kind == "youtube") app.M.Cancel(t); else app.M.Stop(t); Close(); };

        detailPanel.Dock = DockStyle.Fill;
        var dl = new Label { Text = "Start positions and download progress by connections", Dock = DockStyle.Top, Height = S(22) };
        segbar.Dock = DockStyle.Top;
        segbar.Height = S(20);
        segbar.Paint += (_, e) => PaintSegments(e.Graphics);
        var gap = new Panel { Dock = DockStyle.Top, Height = S(6) };
        conns.Dock = DockStyle.Fill;
        conns.Columns.Add("N.", S(44));
        conns.Columns.Add("Downloaded", S(120), HorizontalAlignment.Right);
        conns.Columns.Add("Info", S(320));
        detailPanel.Controls.Add(conns);
        detailPanel.Controls.Add(gap);
        detailPanel.Controls.Add(segbar);
        detailPanel.Controls.Add(dl);

        page.Controls.Add(detailPanel);
        page.Controls.Add(buttons);
        page.Controls.Add(new Panel { Dock = DockStyle.Top, Height = S(8) });
        page.Controls.Add(bar);
        page.Controls.Add(new Panel { Dock = DockStyle.Top, Height = S(8) });
        page.Controls.Add(grid);

        var lim = new TabPage("Speed Limiter") { Padding = new Padding(S(12)) };
        var lf = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown };
        limOn.Checked = t.SpeedLimit > 0;
        if (t.SpeedLimit > 0) limKb.Value = Math.Max(1, t.SpeedLimit / 1024);
        var lr = new FlowLayoutPanel { AutoSize = true };
        lr.Controls.Add(new Label { Text = "Maximum download speed", AutoSize = true, Margin = new Padding(0, S(6), S(8), 0) });
        lr.Controls.Add(limKb);
        lr.Controls.Add(new Label { Text = "KB/sec", AutoSize = true, Margin = new Padding(S(4), S(6), 0, 0) });
        var apply = new Button { Text = "Apply", AutoSize = true };
        apply.Click += (_, _) => { t.SpeedLimit = limOn.Checked ? (long)limKb.Value * 1024 : 0; t.Limiter.Rate = t.SpeedLimit; app.M.SaveSoon(); };
        limOn.CheckedChanged += (_, _) => apply.PerformClick();
        lf.Controls.AddRange(new Control[] { limOn, lr, apply });
        lim.Controls.Add(lf);
        tabs.TabPages.Add(lim);

        var done = new TabPage("Options on completion") { Padding = new Padding(S(12)) };
        var df = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown };
        var show = new CheckBox { Text = "Show download complete dialog", AutoSize = true, Checked = t.ShowComplete };
        var open = new CheckBox { Text = "Open the file when the download is complete", AutoSize = true, Checked = t.OpenWhenDone };
        show.CheckedChanged += (_, _) => t.ShowComplete = show.Checked;
        open.CheckedChanged += (_, _) => t.OpenWhenDone = open.Checked;
        df.Controls.AddRange(new Control[] { show, open });
        done.Controls.Add(df);
        tabs.TabPages.Add(done);

        Controls.Add(tabs);
        Padding = new Padding(S(8));
        UpdateView();
    }

    public void UpdateView()
    {
        if (IsDisposed) return;
        double pct = t.Progress * 100;
        Text = t.Size > 0 ? $"{pct:0}% {t.FileName}" : t.FileName;
        string status = t.Status switch
        {
            _ when t.MegaQuotaLimited && !t.Running => "MEGA quota reached",
            "Error" => "Error: " + t.Error, "Connecting" => "Connecting...", "Complete" => "Complete",
            "Converting" => "Converting with FFmpeg...", "Cancelled" => "Cancelled",
            _ => t.Running ? "Receiving data..." : "Paused",
        };
        vals["Status"].Text = Theme.T(status.Length > 90 ? status[..90] : status);
        quotaHelp.Text = Theme.T(MegaQuotaException.Explanation);
        quotaHelp.Visible = t.MegaQuotaLimited && !t.Running;
        vals["Status"].ForeColor = t.Status == "Error" ? Color.FromArgb(179, 38, 30) : (Theme.Dark ? Color.Gainsboro : SystemColors.ControlText);
        vals["File size"].Text = Util.Size(t.Size);
        long dl = t.Downloaded;
        vals["Downloaded"].Text = t.Size > 0 ? $"{Util.Size(dl)}  ( {pct:0.00} % )" : Util.Size(dl);
        vals["Transfer rate"].Text = t.Running ? Util.Rate(t.Speed) : "-";
        vals["Time left"].Text = t.Running ? (Util.Eta(t.Eta()) is var e && e.Length > 0 ? e : "-") : "-";
        vals["Resume capability"].Text = Theme.T(t.Resumable == true ? "Yes" : t.Resumable == false ? "No" : "Unknown");
        vals["Resume capability"].ForeColor = t.Resumable == true ? Color.FromArgb(26, 127, 32) : Color.FromArgb(179, 38, 30);
        vals["Connections"].Text = string.IsNullOrEmpty(t.ConnNote) ? t.ConnTarget.ToString() : t.ConnNote;
        pause.Text = Theme.T(t.Running ? "Pause" : (t.Status == "Error" ? "Retry" : "Resume"));
        bar.Invalidate();
        segbar.Invalidate();
        List<Segment> segs;
        lock (t.Lock) segs = t.Segments.Where(s => s.Active || s.Pos > s.Start).ToList();
        conns.BeginUpdate();
        while (conns.Items.Count > segs.Count) conns.Items.RemoveAt(conns.Items.Count - 1);
        for (int i = 0; i < segs.Count; i++)
        {
            var s = segs[i];
            var info = s.Active ? s.Info : (s.End >= 0 && s.Pos >= s.End ? "Finished" : "Waiting");
            var row = new[] { (i + 1).ToString(), Util.Size(s.Pos - s.Start), info };
            if (i >= conns.Items.Count) conns.Items.Add(new ListViewItem(row));
            else for (int c = 0; c < 3; c++) if (conns.Items[i].SubItems[c].Text != row[c]) conns.Items[i].SubItems[c].Text = row[c];
        }
        conns.EndUpdate();
    }

    void PaintBar(Graphics g)
    {
        var rc = new Rectangle(0, 0, bar.Width - 1, bar.Height - 1);
        g.FillRectangle(Brushes.White, rc);
        g.DrawRectangle(new Pen(Color.FromArgb(138, 154, 176)), rc);
        int w = (int)((bar.Width - 4) * t.Progress);
        if (w > 0)
        {
            using var br = new System.Drawing.Drawing2D.LinearGradientBrush(new Rectangle(2, 2, Math.Max(1, w), bar.Height - 4),
                Color.FromArgb(90, 170, 250), Color.FromArgb(50, 110, 210), 90f);
            g.FillRectangle(br, 2, 2, w, bar.Height - 4);
        }
    }

    void PaintSegments(Graphics g)
    {
        var rc = new Rectangle(0, 0, segbar.Width - 1, segbar.Height - 1);
        g.FillRectangle(Brushes.White, rc);
        g.DrawRectangle(new Pen(Color.FromArgb(138, 154, 176)), rc);
        if (t.Size <= 0) return;
        double sc = (segbar.Width - 2) / (double)t.Size;
        List<Segment> segs;
        lock (t.Lock) segs = t.Segments.ToList();
        using var act = new SolidBrush(Color.FromArgb(47, 127, 224));
        using var idle = new SolidBrush(Color.FromArgb(127, 169, 216));
        using var mark = new Pen(Color.FromArgb(192, 57, 43));
        foreach (var s in segs)
        {
            float x0 = 1 + (float)(s.Start * sc), x1 = 1 + (float)(s.Pos * sc);
            if (x1 > x0) g.FillRectangle(s.Active ? act : idle, x0, 2, x1 - x0, segbar.Height - 5);
            g.DrawLine(mark, x0, 1, x0, segbar.Height - 2);
        }
    }
}
