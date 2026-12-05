// Installer and uninstaller in one source. With app.zip inside it installs, without it it removes the app.
// Built by build.py with the C# compiler that is part of every Windows, so it stays at C# 5.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Карта проектов")]
[assembly: AssemblyProduct("Карта проектов")]
[assembly: AssemblyFileVersion("2.0.0.0")]

static class Program
{
    const string Name = "Карта проектов", Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjectMap";
    public static readonly string Dest = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\ProjectMap");
    static string At(string p) { return Path.Combine(Dest, p); }
    static string[] Links()
    {
        return Array.ConvertAll(new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs }, f => Path.Combine(Environment.GetFolderPath(f), Name + ".lnk"));
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool quiet = Array.IndexOf(args, "/quiet") >= 0;
        Application.EnableVisualStyles();
        try
        {
            if (Payload() == null) { Uninstall(quiet); return 0; }
            if (quiet) { Install((step, part) => { }); return 0; }
            Application.Run(new Window());
            return 0;
        }
        catch (Exception e)
        {
            if (!quiet) MessageBox.Show(e.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static Stream Payload() { return Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"); }

    // Reports the step (0 files, 1 protection, 2 shortcut, 3 done) and the finished part of it.
    public static void Install(Action<int, double> report)
    {
        CloseApp();
        foreach (string d in new[] { "runtime", "app" }) Remove(At(d));
        long size = 0;
        using (ZipArchive zip = new ZipArchive(Payload()))
        {
            int n = 0;
            foreach (ZipArchiveEntry e in zip.Entries)
            {
                string path = At(e.FullName.Replace('/', '\\'));
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (Stream from = e.Open()) using (Stream to = File.Create(path)) from.CopyTo(to);
                size += e.Length;
                report(0, (double)++n / zip.Entries.Count);
            }
        }
        report(1, 0);
        App("--protect");
        report(2, 0);
        foreach (string link in Links()) Shortcut(link);
        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Key))
        {
            k.SetValue("DisplayName", Name);
            k.SetValue("DisplayIcon", At(@"app\web\galaxy.ico"));
            k.SetValue("DisplayVersion", "2.0");
            k.SetValue("InstallLocation", Dest);
            k.SetValue("UninstallString", "\"" + At("uninstall.exe") + "\"");
            k.SetValue("EstimatedSize", (int)(size / 1024));
            k.SetValue("NoModify", 1);
            k.SetValue("NoRepair", 1);
        }
        report(3, 1);
    }

    static void Uninstall(bool quiet)
    {
        if (!quiet && MessageBox.Show("Удалить приложение вместе с его карточками и настройками?\n\nВаши проекты и файлы останутся на месте.", Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return;
        CloseApp();
        try { App("--forget"); } catch (Exception) { } // closes the access to the project folders
        foreach (string link in Links()) File.Delete(link);
        Registry.CurrentUser.DeleteSubKeyTree(Key, false);
        foreach (string d in new[] { "runtime", "app", "data" }) Remove(At(d));
        // This file is still running, so it is removed a moment later. "rmdir" without /s only takes an empty folder.
        ProcessStartInfo i = new ProcessStartInfo("cmd.exe", "/c ping -n 3 127.0.0.1 >nul & del \"" + At("uninstall.exe") + "\" & rmdir \"" + Dest + "\"");
        i.CreateNoWindow = true; i.UseShellExecute = false; i.WorkingDirectory = Path.GetTempPath();
        Process.Start(i);
        if (!quiet) MessageBox.Show("Приложение удалено.", Name);
    }

    static void App(string arg)
    {
        ProcessStartInfo i = new ProcessStartInfo(At(@"runtime\pythonw.exe"), "\"" + At(@"app\app.py") + "\" " + arg);
        i.UseShellExecute = false; i.WorkingDirectory = At("app");
        using (Process p = Process.Start(i))
            if (!p.WaitForExit(60000) || p.ExitCode != 0) throw new Exception("Windows не дала настроить защиту папок. Приложение не установлено.");
    }
    public static void Open()
    {
        ProcessStartInfo i = new ProcessStartInfo(At(@"runtime\pythonw.exe"), "\"" + At(@"app\app.py") + "\"");
        i.UseShellExecute = false; i.WorkingDirectory = At("app");
        Process.Start(i);
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    static void CloseApp()
    {
        IntPtr h = FindWindow("Chrome_WidgetWin_1", Name);
        if (h != IntPtr.Zero) { PostMessage(h, 0x10, IntPtr.Zero, IntPtr.Zero); Thread.Sleep(600); }
        foreach (Process p in Process.GetProcessesByName("pythonw"))
            try { if (p.MainModule.FileName.StartsWith(Dest + "\\", StringComparison.OrdinalIgnoreCase)) { p.Kill(); p.WaitForExit(5000); } } catch (Exception) { }
        if (Directory.Exists(Dest)) File.Delete(At("session.json"));
    }
    static void Remove(string dir)
    {
        for (int i = 0; Directory.Exists(dir); i++)
            try { Directory.Delete(dir, true); }
            catch (Exception) { if (i > 20) throw new Exception("Файлы приложения заняты. Закройте его окно и попробуйте ещё раз."); Thread.Sleep(200); }
    }

    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLink
    {
        void GetPath(IntPtr a, int b, IntPtr c, int d); void GetIDList(out IntPtr a); void SetIDList(IntPtr a); void GetDescription(IntPtr a, int b);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s); void GetWorkingDirectory(IntPtr a, int b);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s); void GetArguments(IntPtr a, int b);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s); void GetHotkey(out short a); void SetHotkey(short a); void GetShowCmd(out int a); void SetShowCmd(int a);
        void GetIconLocation(IntPtr a, int b, out int c); void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, int a); void Resolve(IntPtr a, int b); void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink { }
    static void Shortcut(string file)
    {
        IShellLink l = (IShellLink)new ShellLink();
        l.SetPath(At(@"runtime\pythonw.exe")); l.SetArguments("\"" + At(@"app\app.py") + "\""); l.SetWorkingDirectory(At("app")); l.SetIconLocation(At(@"app\web\galaxy.ico"), 0);
        ((IPersistFile)l).Save(file, true);
    }
}

// The steps are stops on a line, the same way the app shows projects.
class Window : Form
{
    static readonly Color Ink = Color.FromArgb(14, 20, 32), Back = Color.FromArgb(238, 241, 244), Soft = Color.FromArgb(86, 96, 114), Track = Color.FromArgb(210, 216, 224);
    static readonly string[] Stops = { "Файлы", "Защита", "Ярлык", "Готово" };
    static readonly string[] Says = {
        "Копирую файлы программы.",
        "Закрываю программе доступ к диску. Она увидит только те папки, которые вы выберете.",
        "Ставлю ярлык на рабочий стол.",
        "Всё готово. Дальше выберите внешний вид и папки." };
    readonly Button go = new Button();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly Stopwatch clock = Stopwatch.StartNew();
    readonly float k;
    string text = "Займёт 11 МБ. Права администратора не нужны.\nВаши файлы приложение только читает и никуда не отправляет.";
    double target = 0, shown = 0, last = 0;
    bool busy, done;

    public Window()
    {
        using (Graphics g = CreateGraphics()) k = g.DpiX / 96f;
        Text = "Установка"; Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); BackColor = Back; DoubleBuffered = true;
        FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen; ClientSize = new Size((int)(640 * k), (int)(400 * k));
        go.Text = "Установить"; go.FlatStyle = FlatStyle.Flat; go.FlatAppearance.BorderSize = 0; go.BackColor = Ink; go.ForeColor = Color.White; go.Cursor = Cursors.Hand;
        go.Font = new Font("Segoe UI", 11f, FontStyle.Bold); go.SetBounds((int)(452 * k), (int)(330 * k), (int)(150 * k), (int)(44 * k));
        using (GraphicsPath p = Round(new RectangleF(0, 0, go.Width, go.Height), 9 * k)) go.Region = new Region(p);
        go.Click += (s, e) => { if (done) { Program.Open(); Close(); } else Start(); };
        Controls.Add(go); AcceptButton = go;
        FormClosing += (s, e) => e.Cancel = busy;
        timer.Interval = 15; timer.Tick += (s, e) => Invalidate(); timer.Start();
    }

    void Start()
    {
        busy = true; go.Visible = false;
        Thread t = new Thread(() =>
        {
            string error = null; int at = -1;
            try
            {
                Program.Install((step, part) =>
                {
                    if (step != at) { if (at >= 0) Thread.Sleep(650); at = step; Say(Says[step]); } // long enough to read what is going on
                    target = step + part * .9;
                });
            }
            catch (Exception e) { error = e.Message; }
            BeginInvoke((Action)(() =>
            {
                busy = false; done = error == null; go.Visible = true; go.Text = done ? "Открыть" : "Ещё раз"; go.Focus();
                if (done) target = 3; else { text = error; target = 0; }
            }));
        });
        t.SetApartmentState(ApartmentState.STA); // shortcuts need it
        t.Start();
    }
    void Say(string s) { BeginInvoke((Action)(() => text = s)); }

    static GraphicsPath Round(RectangleF r, float q)
    {
        GraphicsPath p = new GraphicsPath(); q *= 2;
        p.AddArc(r.X, r.Y, q, q, 180, 90); p.AddArc(r.Right - q, r.Y, q, q, 270, 90); p.AddArc(r.Right - q, r.Bottom - q, q, q, 0, 90); p.AddArc(r.X, r.Bottom - q, q, q, 90, 90); p.CloseFigure();
        return p;
    }
    // The line runs in from the left, turns up and passes the four stops.
    static PointF On(double x) { float f = (float)x; return f < 40 ? new PointF(f, 268) : f < 84 ? new PointF(f, 268 - (f - 40)) : new PointF(f, 224); }
    static float StopX(int i) { return 108 + i * 141; }
    void Line(Graphics g, Color c, float w, double to)
    {
        using (Pen p = new Pen(c, w)) using (GraphicsPath path = new GraphicsPath())
        {
            p.LineJoin = LineJoin.Round; p.StartCap = p.EndCap = LineCap.Round;
            PointF[] all = { On(-20), On(40), On(84), On(680) };
            for (int i = 0; i < 3 && all[i].X < to; i++) path.AddLine(all[i], all[i + 1].X < to ? all[i + 1] : On(to));
            g.DrawPath(p, path);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        double now = clock.Elapsed.TotalSeconds, dt = Math.Min(.05, now - last); last = now;
        shown += (target - shown) * (1 - Math.Exp(-dt * 5));
        double intro = 1 - Math.Pow(1 - Math.Min(1, now / 1.1), 3);
        Graphics g = e.Graphics; g.ScaleTransform(k, k); g.SmoothingMode = SmoothingMode.AntiAlias; g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        using (Font big = new Font("Bahnschrift", 34, FontStyle.Bold, GraphicsUnit.Pixel)) using (Brush b = new SolidBrush(Ink)) g.DrawString("Карта проектов", big, b, 32, 30);
        using (Font f = new Font("Segoe UI", 16, FontStyle.Regular, GraphicsUnit.Pixel)) using (Brush b = new SolidBrush(Soft)) g.DrawString(text, f, b, new RectangleF(35, 82, 570, 80));
        Color[] others = { Color.FromArgb(0, 87, 184), Color.FromArgb(0, 132, 61) };
        for (int i = 0; i < 2; i++) using (Pen p = new Pen(others[i], 8)) { p.EndCap = LineCap.Round; float y = 286 + i * 18; g.DrawLine(p, -10, y, (float)(intro * (i == 0 ? 420 : 300)), y); }
        Line(g, Track, 10, -20 + intro * 700);
        double x = busy || done ? StopX(0) + shown * 141 : -20 + intro * 60;
        if (done && shown > 2.97) x = 680;
        Line(g, Color.FromArgb(228, 0, 43), 12, x);
        using (Font f = new Font("Bahnschrift", 15, FontStyle.Regular, GraphicsUnit.Pixel)) using (Brush ink = new SolidBrush(Ink)) using (StringFormat mid = new StringFormat())
        {
            mid.Alignment = StringAlignment.Center;
            for (int i = 0; i < 4; i++)
            {
                float sx = StopX(i), r = (float)(Math.Max(0, Math.Min(1, intro * 2.2 - i * .3)) * 9);
                bool here = busy && (int)(target + .001) == i;
                if (here) { float q = r + 6 + (float)(3 * Math.Sin(now * 5)); using (Brush halo = new SolidBrush(Color.FromArgb(60, 228, 0, 43))) g.FillEllipse(halo, sx - q, 224 - q, 2 * q, 2 * q); }
                if (r < 1) continue;
                using (Pen p = new Pen(Ink, 4)) { g.FillEllipse((busy || done) && x > sx + 4 ? ink : Brushes.White, sx - r, 224 - r, 2 * r, 2 * r); g.DrawEllipse(p, sx - r, 224 - r, 2 * r, 2 * r); }
                g.DrawString(Stops[i], f, ink, sx, 188, mid);
            }
        }
    }
}
