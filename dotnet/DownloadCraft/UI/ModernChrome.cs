using System.Drawing.Drawing2D;
using DownloadCraft.Core;

namespace DownloadCraft.UI;

// Native controls keep their keyboard, accessibility, selection and menu behavior.
// Only their painting changes; every command still uses its original handler.
static class Chrome
{
    public static GraphicsPath Rounded(RectangleF r, float radius)
    {
        float d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
        var path = new GraphicsPath();
        path.AddArc(r.X, r.Y, d, d, 180, 90);
        path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }
    public static void Fill(Graphics g, Rectangle r, Color color, int radius = 6)
    {
        if (r.Width <= 0 || r.Height <= 0) return;
        using var path = Rounded(r, radius);
        using var brush = new SolidBrush(color);
        g.FillPath(brush, path);
    }
}

class ToolbarColors : ProfessionalColorTable
{
    public override Color ToolStripDropDownBackground => Theme.Surface;
    public override Color ImageMarginGradientBegin => Theme.Surface;
    public override Color ImageMarginGradientMiddle => Theme.Surface;
    public override Color ImageMarginGradientEnd => Theme.Surface;
    public override Color MenuStripGradientBegin => Theme.Surface;
    public override Color MenuStripGradientEnd => Theme.Surface;
    public override Color StatusStripGradientBegin => Theme.Surface;
    public override Color StatusStripGradientEnd => Theme.Surface;
    public override Color MenuItemSelected => Theme.Selection;
    public override Color MenuItemSelectedGradientBegin => Theme.Selection;
    public override Color MenuItemSelectedGradientEnd => Theme.Selection;
    public override Color MenuItemPressedGradientBegin => Theme.Selection;
    public override Color MenuItemPressedGradientMiddle => Theme.Selection;
    public override Color MenuItemPressedGradientEnd => Theme.Selection;
    public override Color MenuItemBorder => Theme.Border;
    public override Color MenuBorder => Theme.Border;
    public override Color SeparatorDark => Theme.Border;
    public override Color SeparatorLight => Theme.Surface;
    public override Color ToolStripBorder => Theme.Border;
    public override Color CheckBackground => Theme.Selection;
    public override Color CheckSelectedBackground => Theme.Selection;
    public override Color CheckPressedBackground => Theme.Selection;
}

class RibbonRenderer : ToolStripProfessionalRenderer
{
    public RibbonRenderer() : base(new ToolbarColors()) { RoundedEdges = false; }
    static bool Primary(ToolStripItem item) => item is ToolStripButton && item.Tag as string == "add";
    protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e)
    {
        using var brush = new SolidBrush(Theme.Surface);
        e.Graphics.FillRectangle(brush, e.AffectedBounds);
    }
    protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
    {
        if (e.ToolStrip is ToolStripDropDown) { base.OnRenderToolStripBorder(e); return; }
        using var pen = new Pen(Theme.Border);
        e.Graphics.DrawLine(pen, 0, e.ToolStrip.Height - 1, e.ToolStrip.Width, e.ToolStrip.Height - 1);
    }
    protected override void OnRenderArrow(ToolStripArrowRenderEventArgs e) { e.ArrowColor = Theme.Text; base.OnRenderArrow(e); }
    protected override void OnRenderOverflowButtonBackground(ToolStripItemRenderEventArgs e)
    {
        var r = new Rectangle(0, 0, e.Item.Width - 1, e.Item.Height - 1);
        Chrome.Fill(e.Graphics, r, e.Item.Selected ? Theme.Selection : Theme.Surface);
        using var pen = new Pen(Theme.Text, 1.6f);
        float x = r.Width / 2f, y = r.Height / 2f;
        e.Graphics.DrawLines(pen, new PointF[] { new(x - 4, y - 2), new(x, y + 2), new(x + 4, y - 2) });
    }
    protected override void OnRenderButtonBackground(ToolStripItemRenderEventArgs e)
    {
        var r = new Rectangle(1, 0, e.Item.Width - 2, e.Item.Height - 1);
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        if (Primary(e.Item)) Chrome.Fill(e.Graphics, r, e.Item.Pressed ? Theme.AccentPressed : Theme.Accent);
        else if (e.Item.Selected || e.Item.Pressed) Chrome.Fill(e.Graphics, r, Theme.Selection);
    }
    protected override void OnRenderItemImage(ToolStripItemImageRenderEventArgs e)
    {
        if (e.Item is ToolStripButton && e.Item.Tag is string key) {
            float scale = e.ImageRectangle.Width / 24f;
            var state = e.Graphics.Save();
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            e.Graphics.TranslateTransform(e.ImageRectangle.X, e.ImageRectangle.Y);
            e.Graphics.ScaleTransform(scale, scale);
            Glyph(e.Graphics, key, !e.Item.Enabled ? Theme.Muted : Primary(e.Item) ? Color.White : Theme.Text);
            e.Graphics.Restore(state);
        }
        else base.OnRenderItemImage(e);
    }
    public static Image CreateGlyph(string key, float scale)
    {
        var image = new Bitmap((int)(24 * scale), (int)(24 * scale));
        using var g = Graphics.FromImage(image);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.ScaleTransform(scale, scale);
        Glyph(g, key, key == "add" ? Color.White : Theme.Text);
        return image;
    }
    protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
    {
        e.TextColor = !e.Item.Enabled ? Theme.Muted : Primary(e.Item) ? Color.White : Theme.Text;
        if (e.Item is ToolStripButton) {
            // Reserve the upper half for the icon, even without an Image property.
            int top = (int)(34 * e.ToolStrip.DeviceDpi / 96f);
            e.TextRectangle = new Rectangle(0, top, e.Item.Width, e.Item.Height - top);
            e.TextFormat = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis;
        }
        base.OnRenderItemText(e);
    }
    static void Glyph(Graphics g, string key, Color color)
    {
        using var p = new Pen(color, 1.7f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round };
        void Line(float a, float b, float c, float d) => g.DrawLine(p, a, b, c, d);
        void Box(float a, float b, float c, float d) => g.DrawRectangle(p, a, b, c, d);
        void Play(float x, float y) => g.DrawPolygon(p, new PointF[] { new(x, y), new(x + 7, y + 5), new(x, y + 10) });
        switch (key) {
            case "add": Line(12, 4, 12, 20); Line(4, 12, 20, 12); break;
            case "resume": Line(12, 3, 12, 15); Line(7, 10, 12, 15); Line(12, 15, 17, 10); Line(4, 17, 4, 21); Line(4, 21, 20, 21); Line(20, 21, 20, 17); break;
            case "stop": Box(5, 5, 14, 14); break;
            case "stop_all": Box(7, 7, 14, 14); Line(3, 17, 3, 3); Line(3, 3, 17, 3); break;
            case "delete": Line(4, 6, 20, 6); Line(9, 3, 15, 3); g.DrawLines(p, new Point[] { new(6, 6), new(7, 21), new(17, 21), new(18, 6) }); Line(10, 10, 10, 17); Line(14, 10, 14, 17); break;
            case "delete_completed": g.DrawEllipse(p, 3, 3, 18, 18); Line(7, 12, 11, 16); Line(11, 16, 17, 9); break;
            case "options": Line(3, 6, 21, 6); Line(3, 12, 21, 12); Line(3, 18, 21, 18); Box(7, 4, 3, 4); Box(15, 10, 3, 4); Box(6, 16, 3, 4); break;
            case "scheduler": g.DrawEllipse(p, 3, 3, 18, 18); Line(12, 7, 12, 12); Line(12, 12, 16, 14); break;
            case "start_queue": Line(3, 5, 21, 5); Line(3, 10, 10, 10); Line(3, 15, 9, 15); Line(3, 20, 9, 20); Play(14, 10); break;
            case "stop_queue": Line(3, 5, 21, 5); Line(3, 10, 10, 10); Line(3, 15, 9, 15); Line(3, 20, 9, 20); Box(14, 12, 7, 8); break;
            case "grabber": g.DrawEllipse(p, 3, 3, 14, 14); Line(15, 15, 22, 22); Line(10, 6, 10, 14); Line(6, 10, 14, 10); break;
            case "batch": Box(7, 3, 14, 16); Line(3, 7, 3, 22); Line(3, 22, 17, 22); Line(11, 8, 17, 8); Line(11, 12, 17, 12); Line(11, 16, 15, 16); break;
            case "history": g.DrawArc(p, 3, 3, 18, 18, -70, 295); Line(3, 4, 3, 10); Line(3, 10, 8, 10); Line(12, 7, 12, 12); Line(12, 12, 16, 14); break;
        }
    }
}

class ModernTreeView : TreeView
{
    public ModernTreeView() { DrawMode = TreeViewDrawMode.OwnerDrawText; }
    protected override void OnDrawNode(DrawTreeNodeEventArgs e)
    {
        bool selected = e.Node == SelectedNode;
        var rect = e.Bounds;
        rect.Y += 2; rect.Height -= 4;
        using var brush = new SolidBrush(BackColor);
        e.Graphics.FillRectangle(brush, e.Bounds);
        if (selected) Chrome.Fill(e.Graphics, rect, Theme.Selection);
        TextRenderer.DrawText(e.Graphics, e.Node.Text, Font, rect, selected ? Theme.AccentText : Theme.Text,
            TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | (Theme.Arabic ? TextFormatFlags.RightToLeft | TextFormatFlags.Right : 0));
        if (selected && Focused) ControlPaint.DrawFocusRectangle(e.Graphics, rect, Theme.AccentText, Theme.Selection);
    }
}

class BufferedListView : ListView
{
    readonly ImageList spacing = new() { ImageSize = new Size(1, 36) };
    readonly List<Image> rowIcons = new();
    public BufferedListView() { DoubleBuffered = true; OwnerDraw = true; SmallImageList = spacing; }
    public void SetRowHeight(int height)
    {
        spacing.ImageSize = new Size(Icons.SmallPx, height);
        foreach (string key in new[] { "Compressed", "Documents", "Images", "Music", "Programs", "Video", "General" }) {
            var image = new Bitmap(Icons.SmallPx, height);
            using (var g = Graphics.FromImage(image)) g.DrawImage(Icons.Small(key), 0, (height - Icons.SmallPx) / 2, Icons.SmallPx, Icons.SmallPx);
            rowIcons.Add(image); // ImageList defers copying these until its HWND is created.
            spacing.Images.Add(key, image);
        }
    }
    protected override void Dispose(bool disposing) {
        base.Dispose(disposing);
        if (disposing) { spacing.Dispose(); foreach (var image in rowIcons) image.Dispose(); }
    }
    protected override void OnDrawColumnHeader(DrawListViewColumnHeaderEventArgs e)
    {
        using var brush = new SolidBrush(Theme.Canvas);
        e.Graphics.FillRectangle(brush, e.Bounds);
        using var pen = new Pen(Theme.Border);
        e.Graphics.DrawLine(pen, e.Bounds.Left, e.Bounds.Bottom - 1, e.Bounds.Right, e.Bounds.Bottom - 1);
        var r = Rectangle.Inflate(e.Bounds, e.Header.TextAlign == HorizontalAlignment.Center ? -3 : -10, 0);
        TextRenderer.DrawText(e.Graphics, e.Header.Text, Font, r, Theme.Muted, Flags(e.Header.TextAlign));
    }
    static TextFormatFlags Flags(HorizontalAlignment align) => TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix |
        (Theme.Arabic ? TextFormatFlags.RightToLeft : 0) |
        (align == HorizontalAlignment.Center ? TextFormatFlags.HorizontalCenter : align == HorizontalAlignment.Right || Theme.Arabic ? TextFormatFlags.Right : TextFormatFlags.Left);
    protected override void OnDrawItem(DrawListViewItemEventArgs e) { /* Each native subitem paints its own cell. */ }
    protected override void OnDrawSubItem(DrawListViewSubItemEventArgs e)
    {
        var g = e.Graphics;
        bool selected = e.Item.Selected;
        var bg = selected ? Theme.Selection : Theme.Surface;
        using var brush = new SolidBrush(bg);
        g.FillRectangle(brush, e.Bounds);
        using var border = new Pen(Theme.Border);
        g.DrawLine(border, e.Bounds.Left, e.Bounds.Bottom - 1, e.Bounds.Right, e.Bounds.Bottom - 1);
        var r = Rectangle.Inflate(e.Bounds, Columns[e.ColumnIndex].TextAlign == HorizontalAlignment.Center ? -3 : -10, 0);
        Color fg = e.ColumnIndex == 0 ? Theme.Text : Theme.Muted;
        if (e.Item.Tag is DownloadItem item) {
            if (e.ColumnIndex == 0) {
                var icon = Icons.Small(item.Category);
                int x = Theme.Arabic ? r.Right - icon.Width : r.Left;
                g.DrawImage(icon, x, r.Top + (r.Height - icon.Height) / 2, icon.Width, icon.Height);
                if (Theme.Arabic) r.Width -= icon.Width + 8;
                else { r.X += icon.Width + 8; r.Width -= icon.Width + 8; }
            }
            if (e.ColumnIndex == 3) {
                fg = item.Status == "Error" ? Theme.Error : item.Status == "Complete" ? Theme.Success : item.Running ? Theme.AccentText : Theme.Muted;
                var pill = new Rectangle(r.Left, r.Top + (r.Height - Font.Height - 8) / 2, Math.Min(r.Width, TextRenderer.MeasureText(e.SubItem.Text, Font).Width + 12), Font.Height + 8);
                if (Theme.Arabic) pill.X = r.Right - pill.Width;
                Chrome.Fill(g, pill, item.Status == "Complete" ? Theme.SuccessTint : item.Status == "Error" ? Theme.ErrorTint : Theme.Canvas, 5);
                TextRenderer.DrawText(g, e.SubItem.Text, Font, pill, fg, Flags(HorizontalAlignment.Center));
                if (item.Status != "Complete" && item.Size > 0 && item.Downloaded > 0) {
                    var track = new Rectangle(r.Left, e.Bounds.Bottom - 5, Math.Max(0, r.Width), 2);
                    using var trackBrush = new SolidBrush(Theme.Border);
                    g.FillRectangle(trackBrush, track);
                    track.Width = (int)(track.Width * Math.Clamp(item.Progress, 0, 1));
                    if (Theme.Arabic) track.X = r.Right - track.Width;
                    using var fill = new SolidBrush(Theme.Accent);
                    g.FillRectangle(fill, track);
                }
                return;
            }
        }
        if (r.Width > 0) TextRenderer.DrawText(g, e.SubItem.Text, Font, r, fg, Flags(Columns[e.ColumnIndex].TextAlign));
        if (selected && e.ColumnIndex == 0 && Focused) {
            var marker = new Rectangle(Theme.Arabic ? e.Bounds.Right - 3 : e.Bounds.Left, e.Bounds.Top + 6, 3, e.Bounds.Height - 12);
            using var accent = new SolidBrush(Theme.Accent);
            g.FillRectangle(accent, marker);
        }
    }
}
