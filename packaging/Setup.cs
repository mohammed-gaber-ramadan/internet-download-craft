// .NET Framework 4.x setup bootstrapper, available on Windows 10/11.
// Installs per-user; removes only validated manifest files, retaining user data.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Download Craft Setup")]
[assembly: AssemblyProduct("Download Craft")]
[assembly: AssemblyVersion("3.3.4.0")]
[assembly: AssemblyFileVersion("3.3.4.0")]

static class Setup
{
    const string Version = "3.3.4";
    const string Manifest = "installed-files.txt";
    static string testRoot;
    static string RegPath { get { return testRoot == null ? @"Software\Microsoft\Windows\CurrentVersion\Uninstall\DownloadCraft"
        : @"Software\DownloadCraft\ReleaseTests\" + new DirectoryInfo(testRoot).Name; } }
    static string StartFolder { get { return testRoot == null ? Environment.GetFolderPath(Environment.SpecialFolder.Programs) : Path.Combine(testRoot, "StartMenu"); } }
    static string DesktopFolder { get { return testRoot == null ? Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory) : Path.Combine(testRoot, "Desktop"); } }
    static void TestWorkspace(string target)
    {
        string sandbox = Environment.GetEnvironmentVariable("DOWNLOADCRAFT_SETUP_TEST_ROOT");
        if (string.IsNullOrEmpty(sandbox) || !Full(target).StartsWith(Full(sandbox), StringComparison.OrdinalIgnoreCase))
            throw new IOException("Test operation is outside its workspace.");
        testRoot = sandbox;
    }
    static string Exe { get { return Assembly.GetExecutingAssembly().Location; } }
    static string DefaultTarget { get {
        // Keep the existing per-user identity and location, including a previously registered location.
        try {
            using (var key = Registry.CurrentUser.OpenSubKey(RegPath)) {
                string previous = key == null ? null : key.GetValue("InstallLocation") as string;
                if (!string.IsNullOrEmpty(previous) && File.Exists(Path.Combine(previous, Manifest)) &&
                    File.Exists(Path.Combine(previous, "Download Craft.exe"))) return Path.GetFullPath(previous);
            }
        } catch (System.Security.SecurityException) { } catch (UnauthorizedAccessException) { }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "DownloadCraft");
    } }

    // Explicit extraction-only mode lets release checks exercise the real payload without
    // touching the user's installed app, shortcuts, startup setting or registry.
    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try
        {
#if UNINSTALL
            if (args.Length == 3 && args[0] == "--remove")
            {
                int pid = int.Parse(args[2]);
                try { if (!Process.GetProcessById(pid).WaitForExit(15000)) throw new IOException("The uninstaller is still running."); } catch (ArgumentException) { }
                Remove(args[1]);
                MessageBox.Show("Download Craft was removed. Your downloaded files and settings were kept.", "Download Craft");
                return 0;
            }
            if (args.Length == 2 && args[0] == "--test-remove")
            {
                TestWorkspace(args[1]);
                Remove(args[1]);
                return 0;
            }
            if (MessageBox.Show("Remove Download Craft? Downloaded files and settings will be kept.\n\nExit Download Craft first.",
                "Remove Download Craft", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 0;
            string helper = Path.Combine(Path.GetTempPath(), "DownloadCraft-Uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
            File.Copy(Exe, helper);
            Process.Start(new ProcessStartInfo(helper, "--remove \"" + Path.GetDirectoryName(Exe) + "\" " + Process.GetCurrentProcess().Id) { UseShellExecute = false });
            return 0;
#else
            if (args.Length == 2 && args[0] == "--test-install")
            {
                TestWorkspace(args[1]);
                Install(args[1], true, true, true);
                return 0;
            }
            if (args.Length == 2 && args[0] == "--extract")
            {
                Install(args[1], false, false, false);
                return 0;
            }
            Application.Run(new SetupForm());
            return 0;
#endif
        }
        catch (Exception e)
        {
            // Tests fail with an exit code rather than blocking on a modal dialog.
            if (args.Length > 0 && (args[0] == "--extract" || args[0].StartsWith("--test-")))
            {
                string errors = Environment.GetEnvironmentVariable("DOWNLOADCRAFT_SETUP_TEST_ROOT");
                if (!string.IsNullOrEmpty(errors) && Directory.Exists(errors))
                    File.WriteAllText(Path.Combine(errors, "setup-error.log"), e.ToString());
                return 1;
            }
            MessageBox.Show(e.Message, "Download Craft", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static string Full(string dir) { return Path.GetFullPath(dir).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar; }
    static string SafePath(string dir, string relative)
    {
        if (string.IsNullOrWhiteSpace(relative) || Path.IsPathRooted(relative) || relative.Contains(":") ||
            relative.Split('/', '\\').Any(p => p == ".." || p == "." || p.Length == 0))
            throw new IOException("Invalid package path.");
        string result = Path.GetFullPath(Path.Combine(dir, relative.Replace('/', Path.DirectorySeparatorChar)));
        if (!result.StartsWith(Full(dir), StringComparison.OrdinalIgnoreCase)) throw new IOException("Package path escapes installation folder.");
        // Never follow a junction/symlink during installation or removal.
        string current = result;
        while (!string.IsNullOrEmpty(current))
        {
            if ((File.Exists(current) || Directory.Exists(current)) && (File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("A package path is a symbolic link: " + current);
            current = Path.GetDirectoryName(current);
        }
        return result;
    }
    static List<string> Files(string dir)
    {
        var files = File.ReadAllLines(Path.Combine(dir, Manifest)).Where(s => !string.IsNullOrWhiteSpace(s)).ToList();
        files.Add(Manifest);
        foreach (string name in files) SafePath(dir, name);
        if (!files.Contains("Download Craft.exe") || !files.Contains("Uninstall.exe"))
            throw new IOException("The installation manifest is incomplete.");
        return files.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
    }
    static void CheckUnlocked(string dir, IEnumerable<string> files)
    {
        foreach (string name in files)
        {
            string p = SafePath(dir, name);
            if (File.Exists(p)) using (File.Open(p, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { }
        }
    }
#if !UNINSTALL
    static void Install(string target, bool register, bool start, bool desktop)
    {
        target = Path.GetFullPath(target);
        if (Directory.Exists(target) && Directory.EnumerateFileSystemEntries(target).Any() && !File.Exists(Path.Combine(target, Manifest)))
            throw new IOException("This folder already contains unrelated files. Choose an empty folder.");
        string stage = Path.Combine(Path.GetTempPath(), "DownloadCraft-Setup-" + Guid.NewGuid().ToString("N"));
        string backup = Path.Combine(stage, "backup");
        string payload = Path.Combine(stage, "payload");
        var copied = new List<string>();
        var existed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            Directory.CreateDirectory(payload);
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
            using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
            {
                foreach (var entry in zip.Entries)
                {
                    string dest = SafePath(payload, entry.FullName);
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    using (var source = entry.Open())
                    using (var output = File.Create(dest)) source.CopyTo(output);
                }
            }
            var next = Files(payload);
            var old = File.Exists(Path.Combine(target, Manifest)) ? Files(target) : new List<string>();
            CheckUnlocked(target, old.Union(next));
            foreach (string name in next)
            {
                string dest = SafePath(target, name);
                if (File.Exists(dest))
                {
                    string save = SafePath(backup, name);
                    Directory.CreateDirectory(Path.GetDirectoryName(save));
                    File.Copy(dest, save);
                    existed.Add(name);
                }
            }
            try
            {
                foreach (string name in next)
                {
                    string dest = SafePath(target, name);
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    copied.Add(name);
                    File.Copy(SafePath(payload, name), dest, true);
                }
            }
            catch
            {
                foreach (string name in copied.AsEnumerable().Reverse())
                {
                    string dest = SafePath(target, name);
                    if (existed.Contains(name)) File.Copy(SafePath(backup, name), dest, true);
                    else if (File.Exists(dest)) File.Delete(dest);
                }
                throw;
            }
            foreach (string name in old.Except(next, StringComparer.OrdinalIgnoreCase))
                if (File.Exists(SafePath(target, name))) File.Delete(SafePath(target, name));
            if (register) Register(target, start, desktop);
        }
        finally { if (Directory.Exists(stage)) Directory.Delete(stage, true); }
    }
    static void Shortcut(string folder, string target)
    {
        Directory.CreateDirectory(folder);
        Type t = Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell = Activator.CreateInstance(t);
        dynamic link = shell.CreateShortcut(Path.Combine(folder, "Download Craft.lnk"));
        link.TargetPath = Path.Combine(target, "Download Craft.exe");
        link.WorkingDirectory = target;
        link.Description = "Download Craft";
        link.IconLocation = Path.Combine(target, "Download Craft.exe") + ",0";
        link.Save();
        Marshal.FinalReleaseComObject(link);
        Marshal.FinalReleaseComObject(shell);
    }
    static void Register(string target, bool start, bool desktop)
    {
        var values = new Dictionary<string, object> {
            { "DisplayName", "Download Craft" }, { "DisplayVersion", Version }, { "Publisher", "Download Craft" },
            { "InstallLocation", target }, { "DisplayIcon", Path.Combine(target, "Download Craft.exe") },
            { "UninstallString", "\"" + Path.Combine(target, "Uninstall.exe") + "\"" },
            { "NoModify", 1 }, { "NoRepair", 1 },
            { "EstimatedSize", (int)(Directory.EnumerateFiles(target, "*", SearchOption.AllDirectories).Sum(p => new FileInfo(p).Length) / 1024) }
        };
        // The managed build sandbox denies registry writes. Exercise identical metadata in
        // workspace-only tests; normal installation uses the real current-user Apps key.
        if (testRoot != null)
            File.WriteAllLines(Path.Combine(testRoot, "uninstall-registration.txt"), values.Select(kv => kv.Key + "=" + kv.Value));
        else using (var key = Registry.CurrentUser.CreateSubKey(RegPath))
            foreach (var kv in values) key.SetValue(kv.Key, kv.Value, kv.Value is int ? RegistryValueKind.DWord : RegistryValueKind.String);
        if (start) Shortcut(StartFolder, target);
        if (desktop) Shortcut(DesktopFolder, target);
    }
    sealed class SetupForm : Form
    {
        readonly CheckBox start = new CheckBox { Text = "Add a Start menu shortcut", Checked = true, AutoSize = true };
        readonly CheckBox desktop = new CheckBox { Text = "Add a desktop shortcut", Checked = true, AutoSize = true };
        readonly Button install = new Button { Text = "Install", AutoSize = true };
        readonly Label status = new Label { AutoSize = true, MaximumSize = new Size(505, 0), Text = "Ready to install." };
        readonly ProgressBar progress = new ProgressBar { Dock = DockStyle.Fill, Visible = false, Style = ProgressBarStyle.Marquee };
        bool busy;
        public SetupForm()
        {
            string target = DefaultTarget;
            bool upgrade = File.Exists(Path.Combine(target, Manifest));
            if (upgrade) {
                install.Text = "Upgrade";
                status.Text = "Existing installation found. Settings and downloads will be kept. Exit Download Craft first.";
                start.Checked = File.Exists(Path.Combine(StartFolder, "Download Craft.lnk"));
                desktop.Checked = File.Exists(Path.Combine(DesktopFolder, "Download Craft.lnk"));
            }
            Text = "Download Craft " + Version + " Setup";
            Icon = Icon.ExtractAssociatedIcon(Exe);
            Font = new Font("Segoe UI", 10);
            ClientSize = new Size(560, 350);
            AutoScaleMode = AutoScaleMode.Dpi;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(24), ColumnCount = 1, RowCount = 8 };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            layout.Controls.Add(new Label { Text = upgrade ? "Upgrade Download Craft" : "Install Download Craft", Font = new Font(Font, FontStyle.Bold), AutoSize = true });
            layout.Controls.Add(new Label { Text = "Includes the required runtime. No administrator rights needed.", AutoSize = true });
            layout.Controls.Add(new Label { Text = "Install for this Windows account:\n" + target, AutoSize = true, Margin = new Padding(0, 14, 0, 14), MaximumSize = new Size(505, 0) });
            layout.Controls.Add(start);
            layout.Controls.Add(desktop);
            layout.Controls.Add(status);
            layout.Controls.Add(progress);
            layout.Controls.Add(install);
            Controls.Add(layout);
            FormClosing += delegate(object s, FormClosingEventArgs e) { if (busy) e.Cancel = true; };
            install.Click += async delegate
            {
                if (install.Text == "Finish") { Close(); return; }
                bool addStart = start.Checked, addDesktop = desktop.Checked;
                busy = true;
                install.Enabled = start.Enabled = desktop.Enabled = false;
                progress.Visible = true;
                status.Text = "Installing. Please wait...";
                try
                {
                    await Task.Run(() => Install(target, false, false, false));
                    Register(target, addStart, addDesktop);
                    status.MaximumSize = new Size(505, 0);
                    status.Text = "Ready. Open Download Craft. Reload its extension at chrome://extensions and refresh the MEGA tab. See README.txt for first-time setup.";
                    install.Text = "Finish";
                }
                catch (Exception e)
                {
                    status.Text = "Installation could not finish. Exit Download Craft and try again.";
                    MessageBox.Show(this, e.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                busy = false;
                install.Enabled = start.Enabled = desktop.Enabled = true;
                progress.Visible = false;
            };
        }
    }
#endif
    static void RemoveFiles(string target)
    {
        var files = Files(target);
        CheckUnlocked(target, files);
        foreach (string name in files)
        {
            string p = SafePath(target, name);
            if (File.Exists(p)) File.Delete(p);
        }
        // Remove only empty directories. Never recursively delete an install folder.
        foreach (string d in files.Select(n => Path.GetDirectoryName(SafePath(target, n))).Distinct().OrderByDescending(s => s.Length))
        {
            string current = d;
            while (current.StartsWith(Full(target), StringComparison.OrdinalIgnoreCase) && Directory.Exists(current) && !Directory.EnumerateFileSystemEntries(current).Any())
            { Directory.Delete(current); current = Path.GetDirectoryName(current); }
        }
        if (Directory.Exists(target) && !Directory.EnumerateFileSystemEntries(target).Any()) Directory.Delete(target);
    }
    static void RemoveShortcut(string folder, string target)
    {
        string file = Path.Combine(folder, "Download Craft.lnk");
        if (!File.Exists(file)) return;
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link = shell.CreateShortcut(file);
        string linked = link.TargetPath;
        Marshal.FinalReleaseComObject(link);
        Marshal.FinalReleaseComObject(shell);
        if (string.Equals(linked, Path.Combine(target, "Download Craft.exe"), StringComparison.OrdinalIgnoreCase)) File.Delete(file);
    }
    static void Remove(string target)
    {
        RemoveFiles(target);
        RemoveShortcut(StartFolder, target);
        RemoveShortcut(DesktopFolder, target);
        using (var run = testRoot == null ? Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run", true) : null)
        {
            string value = run == null ? null : run.GetValue("DownloadCraft") as string;
            if (value != null && value.StartsWith("\"" + Path.Combine(target, "Download Craft.exe") + "\"", StringComparison.OrdinalIgnoreCase))
                run.DeleteValue("DownloadCraft", false);
        }
        if (testRoot != null)
        {
            File.Delete(Path.Combine(testRoot, "uninstall-registration.txt"));
            return;
        }
        using (var key = Registry.CurrentUser.OpenSubKey(RegPath))
        {
            if (key == null || !string.Equals(key.GetValue("InstallLocation") as string, target, StringComparison.OrdinalIgnoreCase)) return;
        }
        Registry.CurrentUser.DeleteSubKeyTree(RegPath, false);
    }
}
