// The Windows app: starts Studio in the background, shows it in a window of its own and stops it again.
// Written for the C# compiler that every Windows has. The page is shown by WebView2, the part of Edge that Windows 11 brings along
// and Windows 10 nearly always has. Where it is missing, Studio opens in the browser instead.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

partial class App : Form {
    static readonly string data = Folder();                // the log, where the window was, and what the pages keep
    static readonly string asideFile = Path.Combine(data, "open.txt");
    readonly string home = AppDomain.CurrentDomain.BaseDirectory;
    readonly string logFile = Path.Combine(data, "log.txt");
    readonly string placeFile = Path.Combine(data, "window.txt");
    readonly Panel waiting = new Panel();                  // covers Studio until it is ready, and after it stopped
    readonly PictureBox mark = new PictureBox();
    readonly Label title = new Label(), status = new Label();
    readonly Button open = new Button();
    readonly WebView2 view = new WebView2();               // Studio
    readonly List<WebView2> previews = new List<WebView2>();   // tours and pictures that Studio opens
    readonly object logLock = new object();
    CoreWebView2Environment edge;
    StreamWriter log;                                      // what Studio says since its last start
    Process studio;                                        // it stops when its input closes, also if this app crashes
    string file;                                           // a project file that was double-clicked, until Studio knows it
    string address, origin, projects, job = "";            // origin: the address also after Studio stopped. job: the long task Studio is busy with
    bool inBrowser;                                        // WebView2 is missing, so the browser shows Studio
    bool ready, shown, asking, agreed, quitting;

    static string Folder() {
#if CHECK
        var trial = Environment.GetEnvironmentVariable("DRAFTTOUR_CHECK");     // a trial leaves the person's own files alone
        if (trial != null) return Path.Combine(trial, "data");
#endif
        var mine = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        uint length = 256;
        var package = new StringBuilder((int)length);
        // From the Microsoft Store: Windows keeps a Store app's files here whatever it asks for, and takes them away with the app.
        // Naming the place itself means that the log is where the window says it is.
        if (GetCurrentPackageFamilyName(ref length, package) == 0) mine = Path.Combine(mine, "Packages", package.ToString(), "LocalCache", "Local");
        return Path.Combine(mine, "DraftTour");
    }

    [System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
    static extern int GetCurrentPackageFamilyName(ref uint length, StringBuilder name);

    App() {
        Text = "DraftTour";
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        MinimumSize = new Size(900, 600);
        BackColor = Color.White;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        title.Text = "DraftTour";
        title.Font = new Font("Segoe UI Semibold", 16);
        title.TextAlign = status.TextAlign = ContentAlignment.MiddleCenter;
        title.Size = new Size(460, 36);
        status.Size = new Size(680, 112);                  // wide enough for where the log is
        open.Size = new Size(160, 42);
        open.Click += delegate { Again(); };
        AcceptButton = open;
        waiting.Dock = view.Dock = DockStyle.Fill;
        waiting.BackColor = Color.FromArgb(0xf8, 0xf7, 0xf4);      // the paper and the ink of Studio's own pages
        waiting.ForeColor = Color.FromArgb(0x1d, 0x1b, 0x19);
        mark.Size = new Size(104, 104);
        mark.SizeMode = PictureBoxSizeMode.Zoom;
        mark.Image = new Bitmap(System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream("icon.png"));
        waiting.Controls.AddRange(new Control[] { mark, title, status, open });
        waiting.Resize += delegate { Centre(); };
        view.Visible = false;
        Controls.Add(waiting);
        Controls.Add(view);
        Load += delegate { Place(); Centre(); Start(); Prepare(); };
        Shown += delegate { Fit(); };
        FormClosing += Closing_;
    }

    // Studio, the program behind the window

    void Start() {
        address = null;
        job = "";
        Cover("Starting…", null);
        try {
            Directory.CreateDirectory(data);
            lock (logLock) {
                if (log != null) log.Dispose();
                log = new StreamWriter(new FileStream(logFile, FileMode.Create, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false)) { AutoFlush = true };
            }
            var how = new ProcessStartInfo(Path.Combine(home, "python", "python.exe"), "-s -E -B -u -X utf8 build.py --studio --app") {
                WorkingDirectory = Path.Combine(home, "program"), UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
            how.EnvironmentVariables["MPLCONFIGDIR"] = Path.Combine(data, "matplotlib");
            how.EnvironmentVariables["DRAFTTOUR_TRACE"] = Path.Combine(home, "trace.exe");
            how.EnvironmentVariables["DRAFTTOUR_CYCLES"] = Path.Combine(home, @"cycles\cycles.exe");
            how.EnvironmentVariables["DRAFTTOUR_LOG"] = logFile;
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
            Cover("Studio could not start: " + error.Message, "Try again");
        }
    }

    void Later(MethodInvoker work) {                       // other threads must not touch the window
        try { BeginInvoke(work); } catch (InvalidOperationException) { }
    }

    void Note(string line) {
        lock (logLock) { try { if (log != null) log.WriteLine(line); } catch (IOException) { } catch (ObjectDisposedException) { } }
    }

    void Heard(Process process, string line) {
        Note(line);
        var found = Regex.Match(line, @"^Open ((http://127\.0\.0\.1:\d+/)\S*) ");
        if (!found.Success && line != "Offered" && !line.StartsWith("Job: ") && !line.StartsWith("Projects are kept in ")) return;
        Later(delegate {
            if (studio != process) return;
            if (line.StartsWith("Job: ")) job = line.Substring(5);
            if (line.StartsWith("Projects are kept in ")) projects = line.Substring(21);
            if (line == "Offered") Go();                   // the start screen shows what is in the file
            if (!found.Success || address != null) return;
            address = found.Groups[1].Value;               // with the key that lets this window in
            origin = found.Groups[2].Value;
            if (file == null) Go(); else Offer();
        });
    }

    /// A project file that was double-clicked. A second start leaves its name in a file for the one that is running.
    void Offer() {
        if (file == null || address == null || studio == null) return;
        var line = Encoding.UTF8.GetBytes("Open " + file + "\n");
        file = null;
        try {
            studio.StandardInput.BaseStream.Write(line, 0, line.Length);
            studio.StandardInput.BaseStream.Flush();
        } catch (IOException) { }
    }

    static string Given(string[] args) {
        try { return args.Length > 0 && File.Exists(args[0]) ? Path.GetFullPath(args[0]) : null; } catch (Exception) { return null; }
    }

    void TakeFile() {
        try {
            if (!File.Exists(asideFile)) return;
            file = File.ReadAllText(asideFile);
            File.Delete(asideFile);
            Offer();
        } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    async void Ended() {
        var gone = address;
        studio = null;
        address = null;
        job = "";
        if (quitting) return;
        if (gone != null && await Unsaved() == true) {    // the plan stays on screen, so that it can still be exported
            Ask("alert", "Studio stopped", "Your plan has changes that are not saved. Choose Export YAML to keep them, then close DraftTour and open it again.", this, false);
            return;
        }
        Cover("Studio stopped. Your saved projects are safe.\nThe details are in " + logFile, "Start again");
        Activate();
    }

    /// The button of the start screen, and what a second start of the app does.
    void Again() {
        if (address == null) {
            if (studio == null && !quitting) Start();
        } else if (inBrowser) Browser(address);
        else if (ready && !shown) {
            Cover("Starting…", null);
            view.CoreWebView2.Navigate(address);
        }
    }

    void Cover(string text, string button) {
        status.Text = text;
        open.Text = button ?? "";
        open.Visible = button != null;
        shown = false;
        Text = "DraftTour";
        waiting.Visible = true;
        view.Visible = false;
    }

    // The window

    async Task Begin() {
        edge = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data, "WebView2"), null);
        await view.EnsureCoreWebView2Async(edge);
        Setup(view);
#if CHECK
        await Watch(view.CoreWebView2, true);
#endif
        view.CoreWebView2.NavigationCompleted += Arrived;
    }

    async void Prepare() {
        try {
            if (Environment.GetEnvironmentVariable("DRAFTTOUR_BROWSER") != null) throw new InvalidOperationException("DRAFTTOUR_BROWSER is set.");
            var begun = Begin();
            if (await Task.WhenAny(begun, Task.Delay(30000)) != begun) throw new TimeoutException("WebView2 did not start.");
            await begun;
            ready = true;
        } catch (Exception error) {                        // WebView2 is missing or broken: the browser shows Studio, as it always could
            inBrowser = true;
            Note("Studio opens in the browser, because it cannot be shown here: " + error.Message);
            MinimumSize = Size.Empty;
            WindowState = FormWindowState.Normal;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            status.Width = title.Width;
            ClientSize = new Size(status.Width + 40, title.Height + status.Height + open.Height + 80);
            CenterToScreen();
        }
        Go();
    }

    void Go() {
        if (address == null) return;
        if (inBrowser) {
            Cover("Studio is running in your browser.\nKeep this window open while you work.", "Open Studio");
            Browser(address);
        } else if (ready) view.CoreWebView2.Navigate(address);
    }

    void Arrived(object sender, CoreWebView2NavigationCompletedEventArgs e) {
        if (address == null || quitting || shown) return;
        if (!e.IsSuccess) {
            Cover("Studio did not answer.", "Try again");
            return;
        }
        shown = true;
        Text = Named(view);
        view.Visible = true;
        waiting.Visible = false;
        view.Focus();
    }

    void Setup(WebView2 web) {
        var core = web.CoreWebView2;
        var set = core.Settings;
        set.AreDevToolsEnabled = Environment.GetEnvironmentVariable("DRAFTTOUR_INSPECT") != null;
        set.AreDefaultScriptDialogsEnabled = false;        // a page's questions come from the app, not from "127.0.0.1 says"
        set.IsStatusBarEnabled = false;
        set.IsSwipeNavigationEnabled = false;
        set.IsPasswordAutosaveEnabled = false;
        set.IsGeneralAutofillEnabled = false;
        set.UserAgent = set.UserAgent + " DraftTour";
        core.DocumentTitleChanged += delegate {
            var form = web.FindForm();
            if (form != null && (web != view || shown)) form.Text = Named(web);
        };
        core.NavigationStarting += delegate(object from, CoreWebView2NavigationStartingEventArgs e) {
            if (Ours(e.Uri)) return;
            e.Cancel = true;
            Outside(e.Uri);
        };
        core.NewWindowRequested += delegate(object from, CoreWebView2NewWindowRequestedEventArgs e) { NewWindow(e); };
        core.ScriptDialogOpening += delegate(object from, CoreWebView2ScriptDialogOpeningEventArgs e) { Question(web, e); };
        core.DownloadStarting += delegate(object from, CoreWebView2DownloadStartingEventArgs e) { Download(web, e); };
        core.PermissionRequested += delegate(object from, CoreWebView2PermissionRequestedEventArgs e) {
            // Studio's pages may save one file after another. A browser would ask first: "This site wants to download multiple files".
            if (e.PermissionKind == CoreWebView2PermissionKind.MultipleAutomaticDownloads && Ours(e.Uri)) e.State = CoreWebView2PermissionState.Allow;
        };
        core.ProcessFailed += delegate(object from, CoreWebView2ProcessFailedEventArgs e) {
            if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) core.Reload();
        };
    }

    /// A window is called what its page is called.
    static string Named(WebView2 web) {
        var name = web.CoreWebView2.DocumentTitle;
        return string.IsNullOrEmpty(name) || name.Contains("://") || name.StartsWith("127.0.0.1") ? "DraftTour" : name;      // a page without a name is called by its address
    }

    /// Studio's own pages and what they make stay in the app. Everything else belongs in the browser.
    bool Ours(string url) {
        return url == "" || url.StartsWith("blob:") || url.StartsWith("about:") || url.StartsWith("data:") || origin != null && url.StartsWith(origin);
    }

    void Outside(string url) {
        if (!url.StartsWith("http://") && !url.StartsWith("https://") && !url.StartsWith("mailto:")) return;
#if CHECK
        if (Trial("outside", url) != null) return;
#endif
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception) { }
    }

    void Browser(string url) {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch (Exception) { Cover("Open this address in your browser:\n" + url, "Open Studio"); }
    }

    /// A link that opens a new tab: a tour or a picture gets a window, a web address goes to the browser.
    async void NewWindow(CoreWebView2NewWindowRequestedEventArgs e) {
        if (!Ours(e.Uri)) {
            e.Handled = true;
            Outside(e.Uri);
            return;
        }
        var wait = e.GetDeferral();
        try {
            var window = new Form { Text = "DraftTour", Icon = Icon, Font = Font, BackColor = Color.White, StartPosition = FormStartPosition.Manual,
                                    Bounds = WindowState == FormWindowState.Normal ? new Rectangle(Left + 40, Top + 40, Math.Max(600, Width - 80), Math.Max(400, Height - 80)) : RestoreBounds };
            var web = new WebView2 { Dock = DockStyle.Fill };
            window.Controls.Add(web);
            window.FormClosed += delegate { previews.Remove(web); web.Dispose(); };
            window.Show();
            await web.EnsureCoreWebView2Async(edge);
            Setup(web);
#if CHECK
            await Watch(web.CoreWebView2, false);
#endif
            web.CoreWebView2.WindowCloseRequested += delegate { window.Close(); };
            previews.Add(web);
            e.NewWindow = web.CoreWebView2;
            e.Handled = true;
        } catch (Exception error) { Note("A window could not open: " + error.Message); }
        finally { wait.Complete(); }
    }

    // Questions and files the pages ask for

    bool Ask(string kind, string heading, string text, IWin32Window owner, bool cancel = true) {
#if CHECK
        var answer = Trial(kind, text == "" ? heading : heading + " " + text);
        if (answer != null) return answer is bool && (bool)answer;
#endif
        return MessageBox.Show(owner, text == "" ? heading : text, text == "" ? "DraftTour" : heading, cancel ? MessageBoxButtons.OKCancel : MessageBoxButtons.OK,
                               cancel ? MessageBoxIcon.Question : MessageBoxIcon.Information) == DialogResult.OK;
    }

    void Question(WebView2 web, CoreWebView2ScriptDialogOpeningEventArgs e) {
        var wait = e.GetDeferral();
        Later(delegate {                                   // after this event: a question inside it would hold up the page's own messages
            try {
                var owner = web.FindForm();
                if (e.Kind == CoreWebView2ScriptDialogKind.Alert) Ask("alert", e.Message, "", owner, false);
                else if (e.Kind == CoreWebView2ScriptDialogKind.Confirm) { if (Ask("confirm", e.Message, "", owner)) e.Accept(); }
                else if (e.Kind == CoreWebView2ScriptDialogKind.Beforeunload) { if (Ask("leave", "Leave this plan?", "Its changes are not saved.", owner)) e.Accept(); }
                else {
                    var typed = Typed(e.Message, e.DefaultText, owner);
                    if (typed != null) { e.ResultText = typed; e.Accept(); }
                }
            } finally { wait.Complete(); }
        });
    }

    /// What the person types when a page asks for a line of text. null: they chose Cancel.
    string Typed(string question, string start, IWin32Window owner) {
#if CHECK
        var answer = Trial("prompt", question);
        if (answer != null) return answer as string;
#endif
        using (var box = new Form { Text = "DraftTour", Font = Font, FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false, ShowInTaskbar = false,
                                    StartPosition = FormStartPosition.CenterParent, AutoScaleMode = AutoScaleMode.Dpi, AutoScaleDimensions = new SizeF(96, 96), ClientSize = new Size(420, 150) }) {
            var label = new Label { Text = question, Bounds = new Rectangle(16, 12, 388, 48) };
            var field = new TextBox { Text = start ?? "", Bounds = new Rectangle(16, 64, 388, 28) };
            var yes = new Button { Text = "OK", DialogResult = DialogResult.OK, Bounds = new Rectangle(208, 104, 94, 32) };
            var no = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, Bounds = new Rectangle(310, 104, 94, 32) };
            box.Controls.AddRange(new Control[] { label, field, yes, no });
            box.AcceptButton = yes;
            box.CancelButton = no;
            return box.ShowDialog(owner) == DialogResult.OK ? field.Text : null;
        }
    }

    void Download(WebView2 web, CoreWebView2DownloadStartingEventArgs e) {
        var wait = e.GetDeferral();
        var name = Path.GetFileName(e.ResultFilePath);
        Later(delegate {
            try {
                string to = null;
                var decided = false;
#if CHECK
                var answer = Trial("save", name);
                if (answer != null) {
                    decided = true;
                    if (answer is string) to = Path.Combine((string)answer, name);
                }
#endif
                if (!decided) {
                    using (var dialog = new SaveFileDialog { FileName = name, Filter = "All files|*.*", OverwritePrompt = true }) {
                        if (dialog.ShowDialog(web.FindForm()) == DialogResult.OK) to = dialog.FileName;
                    }
                }
                if (to == null) e.Cancel = true;
                else {
                    e.ResultFilePath = to;
                    e.Handled = true;                      // no list of downloads as a browser has: the person just chose the place
                }
            } finally { wait.Complete(); }
        });
    }

    // Closing, which asks only when something would be lost

    /// Whether the plan on screen has changes that are not saved. null: the page did not answer in time.
    async Task<bool?> Unsaved() {
        if (!shown) return false;                          // no page of Studio is on screen
        try {
            var answer = view.CoreWebView2.ExecuteScriptAsync("typeof unsavedWork==='function'&&unsavedWork()");
            if (await Task.WhenAny(answer, Task.Delay(3000)) != answer) return null;
            return await answer == "true";
        } catch (Exception) { return false; }
    }

    async void AskToQuit() {
        var lost = new List<string>();
        if (inBrowser) lost.Add("Save your plan in the browser first. Pages that are still open cannot save after this, and pictures or light in progress stop.");
        else {
            var unsaved = await Unsaved();
            if (unsaved == null) lost.Add("Studio is busy, so it cannot tell whether your plan is saved.");
            if (unsaved == true) lost.Add("Your plan has changes that are not saved.");
            if (job != "") lost.Add("“" + job + "” is still running and stops here.");
        }
        var go = lost.Count == 0 || Ask("quit", "Quit DraftTour?", string.Join("\n", lost), this);
        asking = false;
        if (!go) return;
        agreed = true;
        Close();
    }

    void Closing_(object sender, FormClosingEventArgs e) {
        var running = studio != null && !studio.HasExited;
        // Signing out or shutting down must not wait for an answer.
        // The page has to say whether the plan is saved: close again when that is known. A plan can be on screen after Studio stopped.
        if (e.CloseReason == CloseReason.UserClosing && !agreed && (running || shown)) {
            e.Cancel = true;
            if (!asking) {
                asking = true;
                AskToQuit();
            }
            return;
        }
        quitting = true;
        Remember();
        if (!running) return;
        try {
            studio.StandardInput.Close();
            if (!studio.WaitForExit(8000)) studio.Kill();
        } catch (InvalidOperationException) { } catch (IOException) { } catch (System.ComponentModel.Win32Exception) { }
    }

    // Where the window is

    void Centre() {
        int x = waiting.ClientSize.Width / 2, y = Math.Max(0, (waiting.ClientSize.Height - mark.Height - title.Height - status.Height - open.Height - 22) / 2);
        mark.Location = new Point(x - mark.Width / 2, y);
        title.Location = new Point(x - title.Width / 2, mark.Bottom + 6);
        status.Location = new Point(x - status.Width / 2, title.Bottom + 6);
        open.Location = new Point(x - open.Width / 2, status.Bottom + 10);
    }

    /// It opens where and as large as it was left.
    void Place() {
        var screen = Screen.PrimaryScreen.WorkingArea;
        Size = new Size(Math.Max(MinimumSize.Width, Math.Min(1480, screen.Width - 80)), Math.Max(MinimumSize.Height, Math.Min(960, screen.Height - 40)));
        Location = new Point(screen.X + Math.Max(0, (screen.Width - Width) / 2), screen.Y + Math.Max(0, (screen.Height - Height) / 2));
        try {
            var was = File.ReadAllText(placeFile).Split(' ');
            var box = new Rectangle(int.Parse(was[0]), int.Parse(was[1]), int.Parse(was[2]), int.Parse(was[3]));
            foreach (var one in Screen.AllScreens) {
                if (one.WorkingArea.IntersectsWith(box) && box.Width >= MinimumSize.Width && box.Height >= MinimumSize.Height) { Bounds = box; break; }
            }
            if (was[4] == "max") WindowState = FormWindowState.Maximized;
        } catch (Exception) { }                            // nothing kept yet, or not by this version
    }

    /// On a screen that shows everything larger, Windows may have made the window larger than the screen.
    void Fit() {
        if (WindowState != FormWindowState.Normal) return;
        var screen = Screen.FromControl(this).WorkingArea;
        var box = Bounds;
        box.Width = Math.Min(box.Width, screen.Width);
        box.Height = Math.Min(box.Height, screen.Height);
        box.X = Math.Max(screen.X, Math.Min(box.X, screen.Right - box.Width));
        box.Y = Math.Max(screen.Y, Math.Min(box.Y, screen.Bottom - box.Height));
        Bounds = box;
    }

    void Remember() {
        if (inBrowser || WindowState == FormWindowState.Minimized) return;
        var box = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
        try { File.WriteAllText(placeFile, string.Join(" ", box.X, box.Y, box.Width, box.Height, WindowState == FormWindowState.Maximized ? "max" : "normal")); }
        catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static void Main(string[] args) {
        bool first;
        // A second start only shows the one that is running.
        var name = @"Local\DraftTour.Studio";
#if CHECK
        if (Environment.GetEnvironmentVariable("DRAFTTOUR_CHECK") != null) name += ".Trial";      // beside the app the person has open
#endif
        using (var again = new EventWaitHandle(false, EventResetMode.AutoReset, name, out first)) {
            if (!first) {
                if (Given(args) != null) try { Directory.CreateDirectory(data); File.WriteAllText(asideFile, Given(args)); } catch (IOException) { }
                again.Set();
                return;
            }
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            var app = new App { file = Given(args) };
            ThreadPool.RegisterWaitForSingleObject(again, delegate { app.Later(delegate {
                if (app.WindowState == FormWindowState.Minimized) app.WindowState = FormWindowState.Normal;
                app.Activate();
                app.TakeFile();
                if (app.inBrowser || app.studio == null && !app.shown) app.Again();     // not over a plan that still has to be exported
            }); }, null, -1, false);
            Application.Run(app);
        }
    }
}

#if CHECK
// For tests/app_window.py, which tries the real window. Only windows/build.ps1 -Check builds this in.
// Commands arrive as the file "in" of the folder DRAFTTOUR_CHECK names, answers leave as "out", and questions are answered from "answers.json".
partial class App {
    readonly string trying = Environment.GetEnvironmentVariable("DRAFTTOUR_CHECK");
    readonly List<string[]> asked = new List<string[]>();
    readonly System.Web.Script.Serialization.JavaScriptSerializer json = new System.Web.Script.Serialization.JavaScriptSerializer();
    readonly System.Windows.Forms.Timer listener = new System.Windows.Forms.Timer { Interval = 100 };
    bool busy;

    /// The answer to a question that a person would get. null: this is no trial, so ask the person.
    object Trial(string kind, string text) {
        if (trying == null) return null;
        asked.Add(new[] { kind, text });
        try {
            var answers = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(trying, "answers.json")));
            object answer;
            return answers.TryGetValue(kind, out answer) && answer != null ? answer : false;
        } catch (Exception) { return false; }
    }

    protected override void OnShown(EventArgs e) {
        base.OnShown(e);
        if (trying == null) return;
        listener.Tick += async delegate {
            var file = Path.Combine(trying, "in");
            if (busy || !File.Exists(file)) return;
            busy = true;
            try {
                var text = File.ReadAllText(file);
                File.Delete(file);
                object answer;
                try { answer = await Command(text); } catch (Exception error) { answer = Error(error.Message); }
                var part = Path.Combine(trying, "out.part");
                File.WriteAllText(part, json.Serialize(answer));
                File.Delete(Path.Combine(trying, "out"));
                File.Move(part, Path.Combine(trying, "out"));
            } catch (Exception error) { Note("The trial: " + error.Message); } finally { busy = false; }
        };
        listener.Start();
    }

    static Dictionary<string, object> Error(string text) {
        var error = new Dictionary<string, object>();
        error["error"] = text;
        return error;
    }

    protected override bool ShowWithoutActivation { get { return trying != null; } }      // a trial does not take the keyboard

    /// What a trial needs of a page: its errors, and for Studio also the files it asks for.
    async Task Watch(CoreWebView2 core, bool files) {
        if (trying == null) return;
        try {
            await core.AddScriptToExecuteOnDocumentCreatedAsync("window.pageErrors=[];addEventListener('error',e=>pageErrors.push(String(e.message)));addEventListener('unhandledrejection',e=>pageErrors.push(String(e.reason)));");
            if (!files) return;
            // A file chooser cannot be pressed by a script, so the trial hands the files over itself.
            core.GetDevToolsProtocolEventReceiver("Page.fileChooserOpened").DevToolsProtocolEventReceived += delegate(object from, CoreWebView2DevToolsProtocolEventReceivedEventArgs e) {
                var chosen = Trial("open", "") as System.Collections.IEnumerable;
                if (chosen == null || chosen is string) return;
                var call = new Dictionary<string, object>();
                call["files"] = chosen;
                call["backendNodeId"] = json.Deserialize<Dictionary<string, object>>(e.ParameterObjectAsJson)["backendNodeId"];
                core.CallDevToolsProtocolMethodAsync("DOM.setFileInputFiles", json.Serialize(call));
            };
            await core.CallDevToolsProtocolMethodAsync("Page.enable", "{}");
            await core.CallDevToolsProtocolMethodAsync("Page.setInterceptFileChooserDialog", "{\"enabled\":true}");
            await core.CallDevToolsProtocolMethodAsync("Emulation.setFocusEmulationEnabled", "{\"enabled\":true}");      // keys arrive also when another window has the keyboard
        } catch (Exception error) { Note("The trial cannot watch the page: " + error.Message); }
    }

    /// Run the body of a function in the page, as if the person had just clicked, and wait for what it returns.
    async Task<object> Run(CoreWebView2 core, string body) {
        var call = new Dictionary<string, object>();
        call["expression"] = "(async()=>{" + body + "\n})()";
        call["awaitPromise"] = call["returnByValue"] = call["userGesture"] = true;
        var work = core.CallDevToolsProtocolMethodAsync("Runtime.evaluate", json.Serialize(call));
        if (await Task.WhenAny(work, Task.Delay(10000)) != work) return Error("the page gave no answer");   // a page that leaves in the middle may never answer
        var answer = json.Deserialize<Dictionary<string, object>>(await work);
        if (answer.ContainsKey("exceptionDetails")) {
            var details = (Dictionary<string, object>)answer["exceptionDetails"];
            var thrown = details.ContainsKey("exception") ? details["exception"] as Dictionary<string, object> : null;
            return Error(thrown != null && thrown.ContainsKey("description") ? (string)thrown["description"] : Convert.ToString(details["text"]));
        }
        var result = (Dictionary<string, object>)answer["result"];
        return result.ContainsKey("value") ? result["value"] : null;
    }

    async Task<object> Command(string text) {
        var at = text.IndexOf('\n');
        string word = (at < 0 ? text : text.Substring(0, at)).Trim(), rest = at < 0 ? "" : text.Substring(at + 1);
        var web = word.EndsWith("2") ? (previews.Count > 0 ? previews[previews.Count - 1] : null) : view;
        switch (word) {
        case "state":
            var state = new Dictionary<string, object>();
            var others = new List<string[]>();
            foreach (var one in previews) others.Add(new[] { one.FindForm().Text, one.CoreWebView2.Source });
            state["waiting"] = waiting.Visible;
            state["status"] = status.Text;
            state["button"] = open.Visible ? open.Text : "";
            state["url"] = ready ? view.CoreWebView2.Source : "";
            state["title"] = Text;
            state["job"] = job;
            state["asked"] = asked;
            state["running"] = studio != null && !studio.HasExited;
            state["pid"] = studio == null ? 0 : studio.Id;
            state["projects"] = projects ?? "";
            state["size"] = new[] { Width, Height };
            state["previews"] = others;
            state["browser"] = inBrowser;
            return state;
        case "js":
        case "js2":
            if (web == null || web.CoreWebView2 == null) return Error("no such window");
            return await Run(web.CoreWebView2, rest);
        case "shot":
        case "shot2":
            if (web == null) return Error("no such window");
            if (web == view && waiting.Visible) {
                using (var picture = new Bitmap(waiting.Width, waiting.Height)) {
                    waiting.DrawToBitmap(picture, waiting.ClientRectangle);
                    picture.Save(rest, System.Drawing.Imaging.ImageFormat.Png);
                }
            } else {
                using (var file = File.Create(rest)) await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, file);
            }
            return true;
        case "key":                                        // "z control shift": a keystroke as the page gets it
            var words = new List<string>(rest.Split(' '));
            foreach (var kind in new[] { "rawKeyDown", "keyUp" }) {
                var call = new Dictionary<string, object>();
                call["type"] = kind;
                call["modifiers"] = (words.Contains("option") ? 1 : 0) | (words.Contains("control") ? 2 : 0) | (words.Contains("shift") ? 8 : 0);
                call["key"] = words.Contains("shift") ? words[0].ToUpperInvariant() : words[0];
                call["code"] = "Key" + words[0].ToUpperInvariant();
                call["windowsVirtualKeyCode"] = (int)char.ToUpperInvariant(words[0][0]);
                await view.CoreWebView2.CallDevToolsProtocolMethodAsync("Input.dispatchKeyEvent", json.Serialize(call));
            }
            return "sent";
        case "again":
            open.PerformClick();
            return "pressed";
        case "close":
            if (rest.Trim() != "2") Later(delegate { Close(); });
            else if (previews.Count > 0) previews[previews.Count - 1].FindForm().Close();
            return "asked to close";
        default:
            return word == "menu" ? (object)"missing" : Error("unknown command");
        }
    }
}
#endif
