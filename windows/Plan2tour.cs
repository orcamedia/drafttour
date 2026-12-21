// The Windows app: starts Studio in the background, opens it in the browser and stops it again.
// Written for the C# compiler that every Windows has, so nothing else is needed to build it.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

class App : Form {
    readonly string home = AppDomain.CurrentDomain.BaseDirectory;
    readonly string logFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Plan2tour", "log.txt");
    readonly Label status = new Label();
    readonly Button open = new Button();
    readonly object logLock = new object();
    StreamWriter log;                                      // what Studio says since its last start
    Process studio;                                        // it stops when its input closes, also if this app crashes
    string address;
    bool quitting;

    App() {
        Text = "Plan2tour";
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        ClientSize = new Size(400, 250);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.White;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var title = new Label { Text = "Plan2tour", Font = new Font("Segoe UI Semibold", 16), TextAlign = ContentAlignment.MiddleCenter, Bounds = new Rectangle(20, 22, 360, 36) };
        status.Bounds = new Rectangle(20, 64, 360, 112);
        status.TextAlign = ContentAlignment.MiddleCenter;
        open.Bounds = new Rectangle(120, 186, 160, 42);
        open.Click += delegate { OpenStudio(); };
        AcceptButton = open;
        Controls.AddRange(new Control[] { title, status, open });
        Load += delegate { Start(); };
        FormClosing += Closing_;
    }

    void Start() {
        address = null;
        Show_("Starting…", "Open Studio", false);
        try {
            Directory.CreateDirectory(Path.GetDirectoryName(logFile));
            lock (logLock) {
                if (log != null) log.Dispose();
                log = new StreamWriter(new FileStream(logFile, FileMode.Create, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false)) { AutoFlush = true };
            }
            var how = new ProcessStartInfo(Path.Combine(home, "python", "python.exe"), "-s -E -B -u -X utf8 build.py --studio --app") {
                WorkingDirectory = Path.Combine(home, "program"), UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
            how.EnvironmentVariables["MPLCONFIGDIR"] = Path.Combine(Path.GetDirectoryName(logFile), "matplotlib");
            how.EnvironmentVariables["PLAN2TOUR_TRACE"] = Path.Combine(home, "trace.exe");
            how.EnvironmentVariables["PLAN2TOUR_LOG"] = logFile;
            how.EnvironmentVariables["NODE"] = Path.Combine(home, @"python\Lib\site-packages\playwright\driver\node.exe");
            var process = new Process { StartInfo = how, EnableRaisingEvents = true };
            DataReceivedEventHandler heard = delegate(object from, DataReceivedEventArgs e) { if (e.Data != null) Heard(process, e.Data); };
            process.OutputDataReceived += heard;
            process.ErrorDataReceived += heard;
            process.Exited += delegate { Later(delegate { if (studio == process) Ended(); }); };
            studio = process;
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
        } catch (Exception error) {
            studio = null;
            Show_("Studio could not start: " + error.Message, "Try again", true);
        }
    }

    void Later(MethodInvoker work) {                       // other threads must not touch the window
        try { BeginInvoke(work); } catch (InvalidOperationException) { }
    }

    void Heard(Process process, string line) {
        lock (logLock) { try { log.WriteLine(line); } catch (IOException) { } catch (ObjectDisposedException) { } }
        var found = Regex.Match(line, @"^Open (http://127\.0\.0\.1:\d+/) ");
        if (!found.Success) return;
        Later(delegate {
            if (studio != process || address != null) return;
            address = found.Groups[1].Value;
            Show_("Studio is running in your browser.\nKeep this window open while you work.", "Open Studio", true);
            OpenStudio();
        });
    }

    void Ended() {
        studio = null;
        address = null;
        if (quitting) return;
        Show_("Studio stopped. Your saved projects are safe.\nThe details are in " + logFile, "Start again", true);
        Activate();
    }

    void OpenStudio() {
        if (address != null) {
            try { Process.Start(new ProcessStartInfo(address) { UseShellExecute = true }); }
            catch (Exception) { Show_("Open this address in your browser:\n" + address, "Open Studio", true); }
        } else if (studio == null) Start();
    }

    void Closing_(object sender, FormClosingEventArgs e) {
        if (studio == null || studio.HasExited) return;
        // Signing out or shutting down must not wait for an answer.
        if (e.CloseReason == CloseReason.UserClosing && MessageBox.Show(this, "Save your plan in the browser first. Pages that are still open cannot save after this, and pictures or light in progress stop.",
                "Quit Plan2tour?", MessageBoxButtons.OKCancel, MessageBoxIcon.Question) != DialogResult.OK) { e.Cancel = true; return; }
        quitting = true;
        try {
            studio.StandardInput.Close();
            if (!studio.WaitForExit(8000)) studio.Kill();
        } catch (InvalidOperationException) { } catch (IOException) { } catch (System.ComponentModel.Win32Exception) { }
    }

    void Show_(string text, string button, bool enabled) {
        status.Text = text;
        open.Text = button;
        open.Enabled = enabled;
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static void Main() {
        bool first;
        // A second start only shows the one that is running.
        using (var again = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\Plan2tour.Studio", out first)) {
            if (!first) { again.Set(); return; }
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            var app = new App();
            ThreadPool.RegisterWaitForSingleObject(again, delegate { app.Later(delegate {
                if (app.WindowState == FormWindowState.Minimized) app.WindowState = FormWindowState.Normal;
                app.Activate();
                app.OpenStudio();
            }); }, null, -1, false);
            Application.Run(app);
        }
    }
}
