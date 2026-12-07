using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text.Json;
using DownloadCraft.Core;
using Microsoft.Win32;

namespace DownloadCraft.UI;

public class ThemedForm : Form
{
    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Theme.ApplyFrame(this); }
    protected override void OnLoad(EventArgs e) { Theme.Apply(this); base.OnLoad(e); }
    protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
    {
        if (keyData == Keys.F1 && this is not GuideForm) {
            var main = Application.OpenForms.OfType<MainForm>().FirstOrDefault();
            if (main != null) { new GuideForm(main).Show(main); return true; }
        }
        if (keyData == Keys.Escape && this is not MainForm) { Close(); return true; }
        return base.ProcessCmdKey(ref msg, keyData);
    }
}

public interface ILocalizedContent { void ApplyLanguage(); }

public static class Theme
{
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
    public static void ApplyFrame(Form form)
    {
        if (!form.IsHandleCreated) return;
        int dark = Dark ? 1 : 0;
        // Unsupported Windows versions ignore these visual attributes.
        DwmSetWindowAttribute(form.Handle, 20, ref dark, sizeof(int));
        int caption = ColorTranslator.ToWin32(Surface), text = ColorTranslator.ToWin32(Text);
        DwmSetWindowAttribute(form.Handle, 35, ref caption, sizeof(int));
        DwmSetWindowAttribute(form.Handle, 36, ref text, sizeof(int));
    }
    public static bool Dark { get; private set; }
    public static bool Arabic { get; private set; }
    public static Color Canvas => Dark ? Color.FromArgb(23, 29, 39) : Color.FromArgb(242, 245, 250);
    public static Color Surface => Dark ? Color.FromArgb(31, 39, 52) : Color.White;
    public static Color Text => Dark ? Color.FromArgb(232, 238, 247) : Color.FromArgb(28, 42, 62);
    public static Color Muted => Dark ? Color.FromArgb(160, 175, 195) : Color.FromArgb(91, 108, 130);
    public static Color Border => Dark ? Color.FromArgb(48, 61, 79) : Color.FromArgb(227, 233, 241);
    public static Color Accent => Color.FromArgb(42, 105, 222);
    public static Color AccentPressed => Color.FromArgb(31, 81, 177);
    public static Color AccentText => Dark ? Color.FromArgb(146, 190, 255) : Color.FromArgb(33, 87, 180);
    public static Color Selection => Dark ? Color.FromArgb(41, 62, 93) : Color.FromArgb(232, 241, 255);
    public static Color Success => Dark ? Color.FromArgb(116, 220, 179) : Color.FromArgb(26, 114, 81);
    public static Color SuccessTint => Dark ? Color.FromArgb(32, 66, 57) : Color.FromArgb(232, 246, 239);
    public static Color Error => Dark ? Color.FromArgb(255, 162, 162) : Color.FromArgb(173, 52, 52);
    public static Color ErrorTint => Dark ? Color.FromArgb(78, 43, 49) : Color.FromArgb(253, 236, 236);
    static readonly ConditionalWeakTable<object, Caption> captions = new();
    static readonly ConditionalWeakTable<object, Caption> placeholders = new();
    static readonly ConditionalWeakTable<object, Caption> tooltips = new();
    static readonly ConditionalWeakTable<ComboBox, object> formattedCombos = new();
    static readonly Dictionary<string, string> arabic = Load();
    class Caption { public string Text, Displayed; public Caption(string text) { Text = Displayed = text; } }
    static Dictionary<string, string> Load()
    {
        using var stream = typeof(Theme).Assembly.GetManifestResourceStream("DownloadCraft.Assets.text.json");
        if (stream == null) return new();
        using var doc = JsonDocument.Parse(stream);
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var pair in doc.RootElement.GetProperty("ar").EnumerateObject()) result[pair.Name] = pair.Value.GetString();
        return result;
    }
    public static string T(string text)
    {
        string key = text.Trim() switch { "Delete Done" => "Delete Co...", "Site grabber..." => "Run site grabber...", "Properties..." => "Properties", _ => text.Trim() };
        return Arabic && arabic.TryGetValue(key, out var value) ? value : text;
    }
    static string Translate(object owner, string text)
    {
        var caption = captions.GetValue(owner, _ => new Caption(text));
        // Compare against the last displayed value, including alias translations.
        // Comparing only dictionary keys made Delete Done/Properties stick in Arabic.
        if (text != caption.Displayed && text != caption.Text) caption.Text = text;
        return caption.Displayed = T(caption.Text);
    }
    public static void Configure(Settings settings)
    {
        Dark = settings.Theme == "dark";
        if (settings.Theme == "system")
        {
            try { using var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"); Dark = key?.GetValue("AppsUseLightTheme") is int value && value == 0; }
            catch (System.Security.SecurityException) { }
            catch (UnauthorizedAccessException) { }
        }
        Arabic = settings.Language == "ar";
    }
    public static void Apply(Control control)
    {
        // Changing the mirrored HWND can reset the tree's expansion state.
        static IEnumerable<TreeNode> Nodes(TreeNodeCollection nodes) => nodes.Cast<TreeNode>().SelectMany(n => new[] { n }.Concat(Nodes(n.Nodes)));
        static IEnumerable<TreeView> Trees(Control c) => c.Controls.Cast<Control>().SelectMany(child => (child is TreeView t ? new[] { t } : Enumerable.Empty<TreeView>()).Concat(Trees(child)));
        var expanded = control is Form ? Trees(control).SelectMany(t => Nodes(t.Nodes)).Where(n => n.IsExpanded).ToArray() : Array.Empty<TreeNode>();
        if (control is Form form) { form.RightToLeft = Arabic ? RightToLeft.Yes : RightToLeft.No; form.RightToLeftLayout = Arabic; ApplyFrame(form); }
        // Addresses, paths, hashes and numbers stay readable in either language.
        if (control is TextBox or NumericUpDown) control.RightToLeft = RightToLeft.No;
        if (control is TextBox textBox && textBox.PlaceholderText.Length > 0) {
            var original = placeholders.GetValue(textBox, _ => new Caption(textBox.PlaceholderText));
            textBox.PlaceholderText = T(original.Text);
        }
        // Format the visible choice; retain the underlying English value and index.
        if (control is ComboBox combo && !formattedCombos.TryGetValue(combo, out _)) {
            formattedCombos.Add(combo, new object());
            combo.FormattingEnabled = true;
            combo.Format += (_, e) => { if (e.ListItem is string value) e.Value = T(value); };
        }
        if (control is ListView rtlList) {
            rtlList.RightToLeftLayout = Arabic;
            // GDI+ owner-draw rectangles and mirrored HWNDs use different origins.
            // Let the native RTL control draw cells, retaining its icons and row spacing.
            if (rtlList is BufferedListView) rtlList.OwnerDraw = !Arabic;
        }
        if (control is TreeView rtlTree) {
            rtlTree.RightToLeftLayout = Arabic;
            if (rtlTree is ModernTreeView) rtlTree.DrawMode = Arabic ? TreeViewDrawMode.Normal : TreeViewDrawMode.OwnerDrawText;
        }
        var bg = Surface;
        var fg = Text;
        bool input = control is TextBoxBase or ListView or TreeView or ListBox or ComboBox or NumericUpDown or RichTextBox;
        control.BackColor = input ? Surface : bg;
        control.ForeColor = control.Tag as string == "muted" ? Muted : fg;
        if (control is Label or ButtonBase or TabPage or Form or GroupBox) control.Text = Translate(control, control.Text);
        if (control is Button button) {
            bool primary = button.FindForm()?.AcceptButton == button;
            button.FlatStyle = FlatStyle.Flat;
            button.UseVisualStyleBackColor = false;
            button.BackColor = primary ? Accent : Surface;
            button.ForeColor = primary ? Color.White : Text;
            button.FlatAppearance.BorderColor = primary ? Accent : Border;
            button.FlatAppearance.MouseOverBackColor = primary ? AccentPressed : Selection;
            button.FlatAppearance.MouseDownBackColor = primary ? AccentPressed : Canvas;
        }
        if (control is ToolStrip strip)
        {
            strip.Renderer = new RibbonRenderer();
            foreach (ToolStripItem item in strip.Items) ApplyItem(item);
        }
        if (control is ListView list)
        {
            foreach (ColumnHeader column in list.Columns) column.Text = Translate(column, column.Text);
            if (list is not BufferedListView && !headers.TryGetValue(list, out _)) {
                headers.Add(list, new object());
                list.OwnerDraw = true;
                list.DrawItem += (_, e) => e.DrawDefault = true;
                list.DrawSubItem += (_, e) => e.DrawDefault = true;
                list.DrawColumnHeader += (_, e) => {
                    using var brush = new SolidBrush(Canvas);
                    e.Graphics.FillRectangle(brush, e.Bounds);
                    var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix;
                    if (Arabic) flags |= TextFormatFlags.RightToLeft | TextFormatFlags.Right;
                    TextRenderer.DrawText(e.Graphics, e.Header.Text, list.Font, Rectangle.Inflate(e.Bounds, -6, 0), Muted, flags);
                };
            }
        }
        if (control is TreeView tree)
        {
            void Walk(TreeNodeCollection nodes) { foreach (TreeNode node in nodes) { node.Text = Translate(node, node.Text); Walk(node.Nodes); } }
            Walk(tree.Nodes);
        }
        foreach (Control child in control.Controls) Apply(child);
        if (control.ContextMenuStrip != null) Apply(control.ContextMenuStrip);
        if (control is ILocalizedContent content) content.ApplyLanguage();
        foreach (var node in expanded) node.Expand();
        control.Invalidate();
    }
    static void ApplyItem(ToolStripItem item)
    {
        item.Text = Translate(item, item.Text);
        if (!string.IsNullOrEmpty(item.ToolTipText)) {
            var original = tooltips.GetValue(item, _ => new Caption(item.ToolTipText));
            item.ToolTipText = T(original.Text);
        }
        item.ForeColor = Text;
        item.BackColor = Color.Transparent;
        if (item is ToolStripDropDownItem menu) foreach (ToolStripItem child in menu.DropDownItems) ApplyItem(child);
    }
    static readonly ConditionalWeakTable<ListView, object> headers = new();
}
