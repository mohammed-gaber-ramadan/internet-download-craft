using System.Diagnostics;
using Microsoft.Win32;

namespace DownloadCraft.Core;

/// <summary>Start with Windows, Start menu / desktop shortcuts, browsers and the extension folder.</summary>
public static class Desktop
{
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string RunValue = "DownloadCraft";

    public static string ExePath => Environment.ProcessPath ?? Application.ExecutablePath;

    public static bool StartupEnabled()
    {
        using var k = Registry.CurrentUser.OpenSubKey(RunKey);
        return k?.GetValue(RunValue) != null;
    }

    public static bool SetStartup(bool on)
    {
        try
        {
            using var k = Registry.CurrentUser.OpenSubKey(RunKey, true) ?? Registry.CurrentUser.CreateSubKey(RunKey);
            if (on) k.SetValue(RunValue, $"\"{ExePath}\" --minimized");
            else if (k.GetValue(RunValue) != null) k.DeleteValue(RunValue);
            return true;
        }
        catch (Exception) { return false; }
    }

    public static string StartMenuShortcut =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Download Craft.lnk");
    public static string DesktopShortcut =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Download Craft.lnk");

    public static bool CreateShortcut(string lnk)
    {
        try
        {
            var t = Type.GetTypeFromProgID("WScript.Shell");
            dynamic shell = Activator.CreateInstance(t);
            dynamic s = shell.CreateShortcut(lnk);
            s.TargetPath = ExePath;
            s.WorkingDirectory = Path.GetDirectoryName(ExePath);
            s.Description = "Fast multi-connection download manager";
            s.IconLocation = ExePath + ",0";
            s.Save();
            return File.Exists(lnk);
        }
        catch (Exception) { return false; }
    }

    public static void RemoveShortcut(string lnk) { try { if (File.Exists(lnk)) File.Delete(lnk); } catch (IOException) { } }

    // ---- browsers
    public static readonly (string Key, string Name, string Exe, string Rel, string Page)[] Browsers =
    {
        ("chrome", "Google Chrome", "chrome.exe", @"Google\Chrome\Application\chrome.exe", "chrome://extensions"),
        ("edge", "Microsoft Edge", "msedge.exe", @"Microsoft\Edge\Application\msedge.exe", "edge://extensions"),
        ("firefox", "Mozilla Firefox", "firefox.exe", @"Mozilla Firefox\firefox.exe", "about:debugging#/runtime/this-firefox"),
    };

    public static string FindBrowser(string key)
    {
        var b = Browsers.First(x => x.Key == key);
        foreach (var hive in new[] { Registry.CurrentUser, Registry.LocalMachine })
        {
            using var k = hive.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\App Paths\" + b.Exe);
            var p = (k?.GetValue(null) as string)?.Trim('"');
            if (p != null && File.Exists(p)) return p;
        }
        foreach (var root in new[] { Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                                     Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                                     Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData) })
        {
            var p = Path.Combine(root, b.Rel);
            if (File.Exists(p)) return p;
        }
        return null;
    }

    public static bool OpenExtensionsPage(string key)
    {
        var exe = FindBrowser(key);
        if (exe == null) return false;
        try { Process.Start(exe, Browsers.First(x => x.Key == key).Page); return true; } catch (Exception) { return false; }
    }

    /// <summary>The extension's folder for a browser family (chromium or firefox): next to the program or in the project.</summary>
    public static string ExtensionFolder(string family)
    {
        var dir = Path.GetDirectoryName(ExePath);
        for (int i = 0; i < 6 && dir != null; i++)
        {
            var p = Path.Combine(dir, "extension", family);
            if (File.Exists(Path.Combine(p, "manifest.json"))) return p;
            dir = Path.GetDirectoryName(dir);
        }
        return null;
    }

    public static void Shutdown() =>
        Process.Start(new ProcessStartInfo("shutdown", "/s /t 60 /c \"Downloads finished. The computer will turn off in 60 seconds.\"")
        { CreateNoWindow = true, UseShellExecute = false });
}
