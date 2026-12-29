using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace GTA6MapCompanion
{
    static class Program
    {
        private const string WindowTitle = "GTA VI 全收集互动地图";
        private static string _wv2Dir;

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool SetDllDirectory(string lpPathName);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindow(string lpClassName, string lpWindowName);

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr dpiContext);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        private static void EnableHighDpi()
        {
            try
            {
                // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4 (Windows 10 1703+)
                if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
            }
            catch { }
            try
            {
                SetProcessDPIAware();
            }
            catch { }
        }

        [STAThread]
        static void Main()
        {
            EnableHighDpi();
            bool createdNew;
            using (var mutex = new Mutex(true, "Local\\GTA6MapCompanion_DesktopApp_v2", out createdNew))
            {
                if (!createdNew)
                {
                    IntPtr existing = FindWindow(null, WindowTitle);
                    if (existing != IntPtr.Zero)
                    {
                        ShowWindow(existing, 9); // SW_RESTORE
                        SetForegroundWindow(existing);
                    }
                    return;
                }

                string exeDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
                string appDir = ResolveAppDir(exeDir);
                if (string.IsNullOrEmpty(appDir))
                {
                    MessageBox.Show(
                        "未找到程序核心目录（app\\app.py 或 app.py）。\n请勿单独移动 GTA6MapCompanion.exe，需与 app 文件夹放在同一目录下。",
                        WindowTitle,
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return;
                }

                _wv2Dir = ResolveWebView2Dir(exeDir, appDir);
                if (!string.IsNullOrEmpty(_wv2Dir))
                {
                    SetDllDirectory(_wv2Dir);
                    AppDomain.CurrentDomain.AssemblyResolve += OnAssemblyResolve;
                }

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                RunDesktopApp(exeDir, appDir);
            }
        }

        private static Assembly OnAssemblyResolve(object sender, ResolveEventArgs args)
        {
            if (string.IsNullOrEmpty(_wv2Dir)) return null;
            try
            {
                string name = new AssemblyName(args.Name).Name + ".dll";
                string candidate = Path.Combine(_wv2Dir, name);
                if (File.Exists(candidate))
                {
                    return Assembly.LoadFrom(candidate);
                }
            }
            catch { }
            return null;
        }

        private static string ResolveAppDir(string exeDir)
        {
            string sub = Path.Combine(exeDir, "app");
            if (File.Exists(Path.Combine(sub, "app.py"))) return sub;
            if (File.Exists(Path.Combine(exeDir, "app.py"))) return exeDir;
            return null;
        }

        private static string ResolveWebView2Dir(string exeDir, string appDir)
        {
            string[] candidates = new[]
            {
                Path.Combine(appDir, "runtime", "webview2"),
                Path.Combine(exeDir, "runtime", "webview2"),
                Path.Combine(exeDir, "launcher", "webview2"),
                exeDir,
            };
            foreach (string d in candidates)
            {
                if (File.Exists(Path.Combine(d, "Microsoft.Web.WebView2.WinForms.dll")))
                {
                    return d;
                }
            }
            return null;
        }

        // 单独拆出方法，确保 JIT 在 AssemblyResolve 注册之后才解析 WebView2 类型
        private static void RunDesktopApp(string exeDir, string appDir)
        {
            using (var form = new MainWindow(exeDir, appDir))
            {
                Application.Run(form);
            }
        }
    }

    sealed class MainWindow : Form
    {
        private readonly string _exeDir;
        private readonly string _appDir;
        private readonly int _port;
        private readonly string _localUrl;
        private Process _serverProc;
        private WebView2 _webView;
        private Label _splashLabel;
        private float _dpiScale = 1f;
        private Size _normalMinSize;
        private Rectangle _normalBounds;
        private FormWindowState _normalWindowState = FormWindowState.Normal;
        private Rectangle _miniBounds = Rectangle.Empty;
        private Point _iconLocation = Point.Empty;
        private string _viewMode = "normal"; // "normal" | "minimap" | "icon"
        private bool _isWindowActive = true;
        private System.Windows.Forms.Timer _animTimer;
        private Rectangle _animStart;
        private Rectangle _animTarget;
        private int _animTick;
        private int _animTotalTicks = 10;
        private Action _animDone;

        [DllImport("user32.dll", CharSet = CharSet.Auto)]
        private static extern bool DestroyIcon(IntPtr handle);

        [DllImport("user32.dll")]
        private static extern bool ReleaseCapture();

        [DllImport("user32.dll", CharSet = CharSet.Auto)]
        private static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);

        public MainWindow(string exeDir, string appDir)
        {
            _exeDir = exeDir;
            _appDir = appDir;
            _port = PickAvailablePort(8765);
            _localUrl = "http://127.0.0.1:" + _port;

            Text = "GTA VI 全收集互动地图";
            try
            {
                using (var g = CreateGraphics()) { _dpiScale = Math.Max(1f, g.DpiX / 96f); }
            }
            catch { }
            var workArea = Screen.PrimaryScreen.WorkingArea;
            Width = Math.Min((int)(1380 * _dpiScale), (int)(workArea.Width * 0.92));
            Height = Math.Min((int)(860 * _dpiScale), (int)(workArea.Height * 0.92));
            _normalMinSize = new Size((int)(840 * _dpiScale), (int)(560 * _dpiScale));
            MinimumSize = _normalMinSize;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(20, 22, 26);
            Icon = CreateAppIcon();

            _splashLabel = new Label
            {
                Text = "正在启动 GTA VI 本地互动地图引擎...",
                Dock = DockStyle.Fill,
                TextAlign = ContentAlignment.MiddleCenter,
                ForeColor = Color.FromArgb(240, 192, 90),
                BackColor = Color.FromArgb(20, 22, 26),
                Font = new Font("Microsoft YaHei UI", 13f, FontStyle.Bold),
            };
            Controls.Add(_splashLabel);

            Shown += OnWindowShown;
            Activated += (s, e) => { _isWindowActive = true; UpdateWebViewMemoryLevel(); };
            Deactivate += (s, e) => { _isWindowActive = false; UpdateWebViewMemoryLevel(); };
            Resize += (s, e) => UpdateWebViewMemoryLevel();
            FormClosing += (s, e) => StopServer();
        }

        private async void OnWindowShown(object sender, EventArgs e)
        {
            string pythonExe = FindPython();
            string appPy = Path.Combine(_appDir, "app.py");

            if (!StartServer(pythonExe, appPy))
            {
                Close();
                return;
            }

            await Task.Run(() => WaitForServerReady(20000));

            try
            {
                await InitWebViewAsync();
            }
            catch (Exception ex)
            {
                // 若目标电脑极老且未安装 Edge WebView2 Runtime，降级为 Edge 独立应用窗口
                _splashLabel.Text = "未检测到系统 WebView2 运行时，正在以独立应用窗口模式启动...";
                if (!LaunchEdgeAppFallback(_localUrl))
                {
                    MessageBox.Show(
                        "初始化桌面视图失败：\n" + ex.Message + "\n\n请安装 Microsoft Edge WebView2 Runtime 后重试。",
                        Text,
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning
                    );
                }
            }
        }

        private async Task InitWebViewAsync()
        {
            string userDataDir = Path.Combine(_appDir, "data", "webview2_cache");
            Directory.CreateDirectory(userDataDir);

            _webView = new WebView2
            {
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = Color.FromArgb(20, 22, 26),
            };

            const string extraArgs =
                "--disable-features=Translate,msWebOOUI,msPdfOOUI,MediaRouter,OptimizationHints " +
                "--disable-extensions --disable-component-update --disable-background-networking";
            var envOptions = new CoreWebView2EnvironmentOptions(extraArgs);
            var env = await CoreWebView2Environment.CreateAsync(null, userDataDir, envOptions);
            await _webView.EnsureCoreWebView2Async(env);
            UpdateWebViewMemoryLevel();

            var settings = _webView.CoreWebView2.Settings;
            settings.IsStatusBarEnabled = false;
            settings.IsZoomControlEnabled = false;
            settings.AreBrowserAcceleratorKeysEnabled = true;
            settings.IsWebMessageEnabled = true;

            await _webView.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync("window.__GTA_DESKTOP_HOST__ = true;");
            _webView.CoreWebView2.WebMessageReceived += OnWebMessageReceived;

            // 点击外部链接（如游民原页）时交给系统默认浏览器打开，不在应用内弹出新窗
            _webView.CoreWebView2.NewWindowRequested += (s, ev) =>
            {
                ev.Handled = true;
                if (!string.IsNullOrEmpty(ev.Uri))
                {
                    try { Process.Start(new ProcessStartInfo(ev.Uri) { UseShellExecute = true }); } catch { }
                }
            };

            _webView.CoreWebView2.NavigationCompleted += (s, ev) =>
            {
                if (_splashLabel != null && _splashLabel.Visible)
                {
                    _splashLabel.Visible = false;
                }
            };

            Controls.Add(_webView);
            _webView.BringToFront();
            _webView.CoreWebView2.Navigate(_localUrl);
        }

        private void OnWebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            string msg = null;
            try { msg = e.TryGetWebMessageAsString(); } catch { }
            if (string.IsNullOrEmpty(msg)) return;

            if (msg == "mode:minimap" || msg == "mini:on")
            {
                SwitchViewMode("minimap");
            }
            else if (msg == "mode:icon")
            {
                SwitchViewMode("icon");
            }
            else if (msg == "mode:normal" || msg == "mini:off")
            {
                SwitchViewMode("normal");
            }
            else if (msg == "window:drag")
            {
                try
                {
                    ReleaseCapture();
                    SendMessage(Handle, 0xA1, 0x2, 0);
                }
                catch { }
            }
            else if (msg == "topmost:on")
            {
                TopMost = true;
                UpdateWindowTitle();
                NotifyWebDesktopState();
            }
            else if (msg == "topmost:off")
            {
                TopMost = false;
                UpdateWindowTitle();
                NotifyWebDesktopState();
            }
            else if (msg.StartsWith("opacity:", StringComparison.OrdinalIgnoreCase))
            {
                double val;
                if (double.TryParse(msg.Substring(8), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out val))
                {
                    Opacity = Math.Max(0.45, Math.Min(1.0, val));
                    NotifyWebDesktopState();
                }
            }
        }

        private void UpdateWindowTitle()
        {
            if (_viewMode == "minimap")
                Text = TopMost ? "GTA VI 小地图 (置顶)" : "GTA VI 小地图";
            else if (_viewMode == "icon")
                Text = "GTA VI 地图";
            else
                Text = TopMost ? "GTA VI 全收集互动地图 (置顶)" : "GTA VI 全收集互动地图";
        }

        private void ApplyRoundedRegion(int radiusPx)
        {
            if (radiusPx <= 0)
            {
                Region = null;
                return;
            }
            using (var gp = new GraphicsPath())
            {
                int w = Width, h = Height, d = radiusPx * 2;
                gp.AddArc(0, 0, d, d, 180, 90);
                gp.AddArc(w - d, 0, d, d, 270, 90);
                gp.AddArc(w - d, h - d, d, d, 0, 90);
                gp.AddArc(0, h - d, d, d, 90, 90);
                gp.CloseFigure();
                Region = new Region(gp);
            }
        }

        private void AnimateBoundsTo(Rectangle target, int durationMs, Action onDone)
        {
            if (_animTimer != null)
            {
                _animTimer.Stop();
                _animTimer.Dispose();
                _animTimer = null;
            }
            _animStart = Bounds;
            _animTarget = target;
            _animTick = 0;
            _animTotalTicks = Math.Max(6, durationMs / 15);
            _animDone = onDone;

            _animTimer = new System.Windows.Forms.Timer { Interval = 15 };
            _animTimer.Tick += (s, ev) =>
            {
                _animTick++;
                double t = Math.Min(1.0, (double)_animTick / _animTotalTicks);
                double ease = 1.0 - Math.Pow(1.0 - t, 3.0);
                int nx = _animStart.X + (int)Math.Round((_animTarget.X - _animStart.X) * ease);
                int ny = _animStart.Y + (int)Math.Round((_animTarget.Y - _animStart.Y) * ease);
                int nw = Math.Max(48, _animStart.Width + (int)Math.Round((_animTarget.Width - _animStart.Width) * ease));
                int nh = Math.Max(48, _animStart.Height + (int)Math.Round((_animTarget.Height - _animStart.Height) * ease));
                Bounds = new Rectangle(nx, ny, nw, nh);
                if (_viewMode == "icon") ApplyRoundedRegion((int)(20 * _dpiScale));
                if (t >= 1.0)
                {
                    _animTimer.Stop();
                    _animTimer.Dispose();
                    _animTimer = null;
                    Bounds = _animTarget;
                    var cb = _animDone;
                    _animDone = null;
                    if (cb != null) cb();
                }
            };
            _animTimer.Start();
        }

        private void UpdateWebViewMemoryLevel()
        {
            try
            {
                if (_webView == null || _webView.CoreWebView2 == null) return;
                bool shouldLow =
                    WindowState == FormWindowState.Minimized ||
                    !_isWindowActive ||
                    _viewMode == "icon";
                var target = shouldLow
                    ? CoreWebView2MemoryUsageTargetLevel.Low
                    : CoreWebView2MemoryUsageTargetLevel.Normal;
                if (_webView.CoreWebView2.MemoryUsageTargetLevel != target)
                {
                    _webView.CoreWebView2.MemoryUsageTargetLevel = target;
                }
            }
            catch { }
        }

        private void SwitchViewMode(string targetMode)
        {
            if (_viewMode == targetMode) return;
            string prevMode = _viewMode;

            // 保存当前状态位置
            if (prevMode == "normal")
            {
                _normalWindowState = WindowState;
                _normalBounds = (WindowState == FormWindowState.Normal) ? Bounds : RestoreBounds;
                if (WindowState != FormWindowState.Normal)
                    WindowState = FormWindowState.Normal;
            }
            else if (prevMode == "minimap" && WindowState == FormWindowState.Normal)
            {
                _miniBounds = Bounds;
            }
            else if (prevMode == "icon")
            {
                _iconLocation = Location;
            }

            _viewMode = targetMode;
            UpdateWebViewMemoryLevel();
            var wa = Screen.FromControl(this).WorkingArea;

            if (targetMode == "minimap")
            {
                Region = null;
                if (FormBorderStyle != FormBorderStyle.None)
                    FormBorderStyle = FormBorderStyle.None;
                MinimumSize = new Size((int)(300 * _dpiScale), (int)(220 * _dpiScale));
                Rectangle dst;
                if (_miniBounds != Rectangle.Empty && _miniBounds.Width >= 260 && _miniBounds.Height >= 180)
                {
                    dst = _miniBounds;
                }
                else
                {
                    int mw = Math.Min((int)(420 * _dpiScale), wa.Width - 32);
                    int mh = Math.Min((int)(310 * _dpiScale), wa.Height - 32);
                    int margin = (int)(18 * _dpiScale);
                    dst = new Rectangle(wa.Right - mw - margin, wa.Bottom - mh - margin, mw, mh);
                }
                TopMost = true;
                UpdateWindowTitle();
                NotifyWebDesktopState();
                AnimateBoundsTo(dst, 165, () => ApplyRoundedRegion((int)(14 * _dpiScale)));
            }
            else if (targetMode == "icon")
            {
                int sz = (int)(66 * _dpiScale);
                MinimumSize = new Size(sz, sz);
                Point loc;
                if (_iconLocation != Point.Empty && wa.Contains(_iconLocation.X + 16, _iconLocation.Y + 16))
                {
                    loc = _iconLocation;
                }
                else
                {
                    int margin = (int)(22 * _dpiScale);
                    loc = new Point(wa.Right - sz - margin, wa.Bottom - sz - margin);
                }
                FormBorderStyle = FormBorderStyle.None;
                TopMost = true;
                UpdateWindowTitle();
                NotifyWebDesktopState();
                AnimateBoundsTo(new Rectangle(loc.X, loc.Y, sz, sz), 150, () => ApplyRoundedRegion((int)(20 * _dpiScale)));
            }
            else // normal
            {
                Region = null;
                if (FormBorderStyle != FormBorderStyle.Sizable)
                    FormBorderStyle = FormBorderStyle.Sizable;
                TopMost = false;
                Opacity = 1.0;
                MinimumSize = _normalMinSize;
                Rectangle dst = (_normalBounds.Width >= 400 && _normalBounds.Height >= 300)
                    ? _normalBounds
                    : new Rectangle(wa.X + (wa.Width - 1200) / 2, wa.Y + (wa.Height - 780) / 2, 1200, 780);
                UpdateWindowTitle();
                NotifyWebDesktopState();
                AnimateBoundsTo(dst, 175, () =>
                {
                    if (_normalWindowState == FormWindowState.Maximized)
                        WindowState = FormWindowState.Maximized;
                });
            }
        }

        private void NotifyWebDesktopState()
        {
            if (_webView == null || _webView.CoreWebView2 == null) return;
            try
            {
                string js = string.Format(
                    System.Globalization.CultureInfo.InvariantCulture,
                    "window.__onDesktopState && window.__onDesktopState('{0}', {1}, {2:0.00});",
                    _viewMode,
                    TopMost ? "true" : "false",
                    Opacity
                );
                _webView.CoreWebView2.ExecuteScriptAsync(js);
            }
            catch { }
        }

        private static bool LaunchEdgeAppFallback(string url)
        {
            string[] edges = new[]
            {
                @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                @"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            };
            foreach (string edge in edges)
            {
                if (File.Exists(edge))
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo(edge, "--app=" + url) { UseShellExecute = false });
                        return true;
                    }
                    catch { }
                }
            }
            return false;
        }

        private string FindPython()
        {
            string[] candidates = new[]
            {
                Path.Combine(_appDir, "runtime", "python", "python.exe"),
                Path.Combine(_exeDir, "runtime", "python", "python.exe"),
                Path.GetFullPath(Path.Combine(_appDir, "..", "Save Garage", "app", "python", "python.exe")),
            };
            foreach (string p in candidates)
            {
                if (File.Exists(p)) return p;
            }
            return "python.exe";
        }

        private bool StartServer(string pythonExe, string appPy)
        {
            try
            {
                string logDir = Path.Combine(_appDir, "data");
                Directory.CreateDirectory(logDir);
                string logPath = Path.Combine(logDir, "server.log");

                var psi = new ProcessStartInfo
                {
                    FileName = pythonExe,
                    Arguments = string.Format("\"{0}\" --host 0.0.0.0 --port {1} --no-browser", appPy, _port),
                    WorkingDirectory = _appDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WindowStyle = ProcessWindowStyle.Hidden,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                };
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

                _serverProc = new Process { StartInfo = psi, EnableRaisingEvents = true };
                StreamWriter logWriter = null;
                try
                {
                    logWriter = new StreamWriter(logPath, false, System.Text.Encoding.UTF8) { AutoFlush = true };
                }
                catch { }

                _serverProc.OutputDataReceived += (s, e) =>
                {
                    if (e.Data != null && logWriter != null)
                    {
                        try { logWriter.WriteLine(e.Data); } catch { }
                    }
                };
                _serverProc.ErrorDataReceived += (s, e) =>
                {
                    if (e.Data != null && logWriter != null)
                    {
                        try { logWriter.WriteLine("[ERR] " + e.Data); } catch { }
                    }
                };

                _serverProc.Start();
                _serverProc.BeginOutputReadLine();
                _serverProc.BeginErrorReadLine();
                return true;
            }
            catch (Exception ex)
            {
                MessageBox.Show("启动本地地图服务失败：\n" + ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return false;
            }
        }

        private void StopServer()
        {
            try
            {
                if (_serverProc != null && !_serverProc.HasExited)
                {
                    _serverProc.Kill();
                    _serverProc.WaitForExit(2000);
                }
            }
            catch { }
        }

        private static int PickAvailablePort(int preferred)
        {
            try
            {
                var l = new TcpListener(IPAddress.Loopback, preferred);
                l.Start();
                l.Stop();
                return preferred;
            }
            catch
            {
                var l = new TcpListener(IPAddress.Loopback, 0);
                l.Start();
                int p = ((IPEndPoint)l.LocalEndpoint).Port;
                l.Stop();
                return p;
            }
        }

        private void WaitForServerReady(int timeoutMs)
        {
            var sw = Stopwatch.StartNew();
            while (sw.ElapsedMilliseconds < timeoutMs)
            {
                try
                {
                    using (var client = new TcpClient())
                    {
                        var res = client.BeginConnect("127.0.0.1", _port, null, null);
                        if (res.AsyncWaitHandle.WaitOne(200))
                        {
                            client.EndConnect(res);
                            return;
                        }
                    }
                }
                catch { }
                Thread.Sleep(200);
            }
        }

        private static Icon CreateAppIcon()
        {
            using (var bmp = new Bitmap(32, 32))
            using (var g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.Clear(Color.Transparent);
                using (var bg = new SolidBrush(Color.FromArgb(24, 26, 32)))
                using (var pen = new Pen(Color.FromArgb(240, 192, 90), 2.5f))
                {
                    g.FillEllipse(bg, 2, 2, 28, 28);
                    g.DrawEllipse(pen, 2, 2, 28, 28);
                }
                using (var font = new Font("Segoe UI", 13f, FontStyle.Bold, GraphicsUnit.Pixel))
                using (var brush = new SolidBrush(Color.FromArgb(240, 192, 90)))
                using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                {
                    g.DrawString("VI", font, brush, new RectangleF(1, 2, 30, 28), sf);
                }
                IntPtr hIcon = bmp.GetHicon();
                Icon icon = (Icon)Icon.FromHandle(hIcon).Clone();
                DestroyIcon(hIcon);
                return icon;
            }
        }
    }
}
