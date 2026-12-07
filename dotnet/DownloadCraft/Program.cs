using DownloadCraft.Core;
using DownloadCraft.UI;

namespace DownloadCraft;

/// <summary>
/// Download Craft 3 for .NET.
///   "Download Craft.exe"                    open the download manager
///   "Download Craft.exe" --screenshot a.png  open with sample downloads, draw about 120 frames,
///                                            save a picture of the window and exit
///   "Download Craft.exe" --minimized         start quietly in the tray
/// </summary>
static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        string shot = null;
        int i = Array.IndexOf(args, "--screenshot");
        if (i >= 0) shot = Path.GetFullPath(i + 1 < args.Length ? args[i + 1] : "screenshot.png");
        bool minimized = args.Contains("--minimized");
        var urls = args.Where(a => a.Contains("://")).ToList();

        // Release tests can run beside an owner's open preview without handing it test URLs.
        int TestPort(string variable, int fallback) => int.TryParse(Environment.GetEnvironmentVariable(variable), out int p)
            && p >= 1024 && p <= 65535 ? p : fallback;
        int instancePort = TestPort("DOWNLOADCRAFT_TEST_INSTANCE_PORT", SingleInstance.Port);
        int bridgePort = TestPort("DOWNLOADCRAFT_TEST_BRIDGE_PORT", Bridge.Port);
        SingleInstance instance = null;
        MainForm form = null;
        if (shot == null)
        {
            instance = new SingleInstance(msg => form?.BeginInvoke(() => form.OnInstanceMessage(msg)), instancePort);
            if (!instance.Start())
            {
                // another Download Craft is running: hand it our request and leave
                if (SingleInstance.HandOver(urls.Count > 0 ? "add " + urls[0] : (minimized ? "noop" : "show"), instancePort)) return 0;
                instance = null;
            }
        }

        ApplicationConfiguration.Initialize();
        if (shot == null && Util.Portable)
        {
            try
            {
                Directory.CreateDirectory(Util.DataDir());
                string probe = Path.Combine(Util.DataDir(), ".write-" + Guid.NewGuid().ToString("N"));
                using (new FileStream(probe, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1, FileOptions.DeleteOnClose)) { }
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                MessageBox.Show("Extract the entire portable ZIP to a writable folder before opening Download Craft.\n\n" + e.Message,
                    "Download Craft", MessageBoxButtons.OK, MessageBoxIcon.Error);
                instance?.Stop();
                return 1;
            }
        }
        var manager = new Manager(shot == null ? Util.DataDir() : null, persist: shot == null);
        string Option(string name) { int n = Array.IndexOf(args, name); return n >= 0 && n + 1 < args.Length ? args[n + 1] : null; }
        if (Option("--theme") is string theme) manager.Settings.Theme = theme;
        if (Option("--lang") is string language) manager.Settings.Language = language;
        Theme.Configure(manager.Settings);
        form = new MainForm(manager, demo: shot != null) { Instance = instance };
        if (shot == null)
        {
            form.Bridge = new Bridge((kind, data) => form.BeginInvoke(() => form.OnBrowser(kind, data)),
                                     () => manager.Settings.VideoButton, bridgePort);
            if (!form.Bridge.Start()) form.Bridge = null;
            foreach (var u in urls) form.Shown += (_, _) => form.NewDownload(u);
            if (minimized)
            {
                form.WindowState = FormWindowState.Minimized;
                form.ShowInTaskbar = false;
                form.Shown += (_, _) => { form.Hide(); form.ShowInTaskbar = true; form.WindowState = FormWindowState.Normal; };
            }
            Application.Run(form);
            manager.StopAll();
            for (int n = 0; n < 50 && manager.Snapshot().Any(t => t.Running); n++) Thread.Sleep(100);
            manager.Save();
            form.Bridge?.Stop();
            instance?.Stop();
            return 0;
        }

        // picture mode: open without taking focus, behind other windows, keep drawing, save, exit
        int code = 1, frames = 0;
        if (args.Contains("--ui-shots"))          // also pictures of the main windows (for testing)
        {
            var dir = Path.GetDirectoryName(shot);
            form.Shown += (_, _) =>
            {
                var shots = new (string, Func<Form>)[]
                {
                    ("net_fileinfo", () => new FileInfoForm(form, "http://127.0.0.1:9/files/report.pdf")),
                    ("net_progress", () => new ProgressForm(form, manager.Items.First(t => t.Running))),
                    ("net_complete", () => new CompleteForm(form, manager.Items.First(t => t.Status == "Complete"))),
                    ("net_options", () => new OptionsForm(manager.Settings)),
                    ("net_addurl", () => new AddUrlForm()),
                    ("net_scheduler", () => new SchedulerForm(form)),
                    ("net_batch", () => new BatchForm(form)),
                    ("net_grabber", () => new GrabberForm(form)),
                    ("net_history", () => new HistoryForm(form)),
                    ("net_guide", () => new GuideForm(form)),
                    ("net_browser", () => new BrowserForm(form)),
                    ("net_install", () => new InstallForm()),
                    ("net_floating", () => new FloatingForm(form)),
                };
                foreach (var (name, make) in shots)
                {
                    var f = make();
                    f.StartPosition = FormStartPosition.Manual;
                    f.Location = new Point(40, 40);
                    f.Show();
                    for (int k = 0; k < 20; k++) { Application.DoEvents(); Thread.Sleep(15); }
                    if (f is ProgressForm p) p.UpdateView();
                    f.Refresh();
                    Native.Capture(f.Handle, Path.Combine(dir, name + ".png"));
                    f.Close();
                }
            };
        }
        var timer = new System.Windows.Forms.Timer { Interval = 16 };
        form.Shown += (_, _) =>
        {
            if (int.TryParse(Option("--width"), out int width) && int.TryParse(Option("--height"), out int height))
                form.Size = new Size(Math.Clamp(width, 720, 3840), Math.Clamp(height, 420, 2160));
            Native.SendToBottom(form.Handle);
            form.SelectFirstDownloading();
            timer.Start();
        };
        timer.Tick += (_, _) =>
        {
            frames++;
            form.Invalidate(true);
            if (frames == 5) Native.SendToBottom(form.Handle);
            if (frames < 120) return;
            timer.Stop();
            form.Refresh();
            code = Native.Capture(form.Handle, shot) ? 0 : 1;
            if (code != 0) Console.Error.WriteLine("screenshot failed");
            form.Close();
        };
        Application.Run(form);
        return code;
    }
}
