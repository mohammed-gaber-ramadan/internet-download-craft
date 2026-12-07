using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace DownloadCraft.Core;

/// <summary>Small Windows helpers: window pictures, z-order and bringing a window to the front.</summary>
public static class Native
{
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd, out RECT r);
    [DllImport("user32.dll", EntryPoint = "GetWindowLongW")] static extern int GetWindowLong(IntPtr hwnd, int index);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, IntPtr pid);
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool attach);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr hwnd);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out RECT r, int size);

    [StructLayout(LayoutKind.Sequential)]
    struct RECT { public int Left, Top, Right, Bottom; }

    public static void SendToBottom(IntPtr hwnd) => SetWindowPos(hwnd, new IntPtr(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);

    /// <summary>Render a window (even when covered) and save it as PNG.</summary>
    public static bool Capture(IntPtr hwnd, string path)
    {
        if (!GetWindowRect(hwnd, out var r)) return false;
        int w = r.Right - r.Left, h = r.Bottom - r.Top;
        if (w <= 0 || h <= 0) return false;
        using var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb);
        using (var g = Graphics.FromImage(bmp))
        {
            var hdc = g.GetHdc();
            bool ok = PrintWindow(hwnd, hdc, 2);
            g.ReleaseHdc(hdc);
            if (!ok) return false;
        }
        // PrintWindow writes mirrored HWNDs backwards into a non-mirrored bitmap DC.
        if ((GetWindowLong(hwnd, -20) & 0x00400000) != 0) bmp.RotateFlip(RotateFlipType.RotateNoneFlipX);
        Rectangle crop = new(0, 0, w, h);
        if (DwmGetWindowAttribute(hwnd, 9, out var f, Marshal.SizeOf<RECT>()) == 0 && f.Right > f.Left)
            crop = new Rectangle(Math.Max(0, f.Left - r.Left), Math.Max(0, f.Top - r.Top),
                                 Math.Min(w, f.Right - f.Left), Math.Min(h, f.Bottom - f.Top));
        Directory.CreateDirectory(System.IO.Path.GetDirectoryName(System.IO.Path.GetFullPath(path)));
        using var outBmp = bmp.Clone(crop, PixelFormat.Format24bppRgb);
        outBmp.Save(path, ImageFormat.Png);
        return true;
    }

    /// <summary>Come in front of the browser and take the keyboard.</summary>
    public static void BringToFront(IntPtr hwnd)
    {
        var fg = GetForegroundWindow();
        uint mine = GetCurrentThreadId(), theirs = fg == IntPtr.Zero ? 0 : GetWindowThreadProcessId(fg, IntPtr.Zero);
        bool attached = theirs != 0 && theirs != mine && AttachThreadInput(mine, theirs, true);
        BringWindowToTop(hwnd);
        SetForegroundWindow(hwnd);
        if (attached) AttachThreadInput(mine, theirs, false);
    }
}
