using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Input;
using System.Windows.Interop;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using Drawing = System.Drawing;
using Forms = System.Windows.Forms;
using Media = System.Windows.Media;

namespace TouchMe;

internal sealed class OverlayWindow : Window
{
    private const string VirtualHost = "touchme.local";
    private const double DragThresholdDip = 5.0;

    private readonly AppState _state;
    private readonly ResolvedResources _resources;

    private IntPtr _hwnd;
    private bool _isClickThrough = true;
    private bool _isDraggingWindow;
    private bool _isPointerDown;
    private NativeMethods.POINT _pointerDownScreenPhys;
    private NativeMethods.POINT _windowOriginAtDownPhys;
    private Point _pointerDownLocalCss;

    public WebView2CompositionControl WebView { get; }
    public bool IsClickThrough => _isClickThrough;

    public event Action<string>? BridgeMessageReceived;
    public event Action<double, double>? TapDetected;
    public event Action<NativeMethods.POINT>? WindowMoved;
    public event Action<bool>? PointerCaptureChanged;
    public event Action<Drawing.Point>? ContextMenuRequested;

    public OverlayWindow(AppState state, ResolvedResources resources)
    {
        _state = state;
        _resources = resources;

        var initialSize = _state.SizePreset.GetLogicalSize();

        Title = "TouchMe";
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Media.Brushes.Transparent;
        ShowInTaskbar = false;
        ShowActivated = false;
        ResizeMode = ResizeMode.NoResize;
        WindowStartupLocation = WindowStartupLocation.Manual;
        Topmost = _state.AlwaysOnTop;
        Width = initialSize.Width;
        Height = initialSize.Height;

        WebView = new WebView2CompositionControl
        {
            DefaultBackgroundColor = Drawing.Color.Transparent,
            AllowExternalDrop = false,
            Focusable = false,
            HorizontalAlignment = HorizontalAlignment.Stretch,
            VerticalAlignment = VerticalAlignment.Stretch
        };

        Content = WebView;

        SourceInitialized += OnSourceInitialized;
        PreviewMouseLeftButtonDown += OnPreviewMouseLeftButtonDown;
        PreviewMouseMove += OnPreviewMouseMove;
        PreviewMouseLeftButtonUp += OnPreviewMouseLeftButtonUp;
        LostMouseCapture += OnLostMouseCapture;
        PreviewMouseRightButtonDown += OnPreviewMouseRightButtonDown;
        PreviewMouseRightButtonUp += OnPreviewMouseRightButtonUp;
        PreviewMouseWheel += OnPreviewMouseWheel;
    }

    public async Task InitializeWebViewAsync()
    {
        var userDataDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "TouchMe",
            "WebView2");
        Directory.CreateDirectory(userDataDir);

        var envOptions = new CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required");
        var env = await CoreWebView2Environment.CreateAsync(null, userDataDir, envOptions);

        WebView.DefaultBackgroundColor = Drawing.Color.Transparent;
        await WebView.EnsureCoreWebView2Async(env);

        var core = WebView.CoreWebView2;
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.IsZoomControlEnabled = false;
        core.Settings.IsPinchZoomEnabled = false;
        core.Settings.IsBuiltInErrorPageEnabled = false;
        core.Settings.AreBrowserAcceleratorKeysEnabled = false;
        core.Profile.PreferredColorScheme = CoreWebView2PreferredColorScheme.Auto;

        core.WebMessageReceived += (_, e) =>
        {
            if (!string.IsNullOrEmpty(e.WebMessageAsJson))
            {
                BridgeMessageReceived?.Invoke(e.WebMessageAsJson);
            }
        };

        core.NavigationCompleted += (_, e) =>
        {
            if (e.IsSuccess)
            {
                RuntimeLogger.Log($"WebView2 navigation completed: {core.Source}");
            }
            else
            {
                RuntimeLogger.Log($"WebView2 navigation failed: {e.WebErrorStatus}");
            }
        };

        if (_resources.SharesRootDirectory)
        {
            core.SetVirtualHostNameToFolderMapping(
                VirtualHost,
                _resources.SharedRootDirectory,
                CoreWebView2HostResourceAccessKind.Allow);
        }
        else
        {
            core.AddWebResourceRequestedFilter($"https://{VirtualHost}/*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (_, e) => HandleDevResourceRequest(env, e);
        }

        core.Navigate($"https://{VirtualHost}/stage.html");
    }

    private void HandleDevResourceRequest(CoreWebView2Environment env, CoreWebView2WebResourceRequestedEventArgs e)
    {
        if (!Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var uri))
        {
            return;
        }

        var path = uri.AbsolutePath;
        string? targetFile = null;
        string mimeType;

        if (path == "/" || path == "/stage.html")
        {
            targetFile = _resources.StageHtmlPath;
            mimeType = "text/html; charset=utf-8";
        }
        else if (path.StartsWith("/parts/", StringComparison.OrdinalIgnoreCase))
        {
            var rel = path["/parts/".Length..];
            if (string.IsNullOrEmpty(rel) || rel.Contains("..") || rel.Contains('\\'))
            {
                return;
            }
            targetFile = Path.Combine(_resources.PartsDirectoryPath, rel.Replace('/', Path.DirectorySeparatorChar));
            mimeType = "image/png";
        }
        else
        {
            return;
        }

        if (!File.Exists(targetFile))
        {
            e.Response = env.CreateWebResourceResponse(Stream.Null, 404, "Not Found", "Content-Type: text/plain");
            return;
        }

        var bytes = File.ReadAllBytes(targetFile);
        var stream = new MemoryStream(bytes, writable: false);
        var headers = $"Content-Type: {mimeType}\r\nAccess-Control-Allow-Origin: *\r\nCache-Control: no-cache";
        e.Response = env.CreateWebResourceResponse(stream, 200, "OK", headers);
    }

    public void EvalJS(string script)
    {
        if (WebView.CoreWebView2 is null || string.IsNullOrEmpty(script))
        {
            return;
        }
        _ = WebView.CoreWebView2.ExecuteScriptAsync(script);
    }

    private void OnSourceInitialized(object? sender, EventArgs e)
    {
        _hwnd = new WindowInteropHelper(this).Handle;
        var source = HwndSource.FromHwnd(_hwnd);
        source?.AddHook(WndProc);

        // Keeps WS_EX_LAYERED untouched (managed by AllowsTransparency=true) and adds
        // tool-window + no-activate + initial click-through styles.
        var exStyle = NativeMethods.GetWindowLongPtr(_hwnd, NativeMethods.GWL_EXSTYLE);
        exStyle |= NativeMethods.WS_EX_TOOLWINDOW | NativeMethods.WS_EX_NOACTIVATE | NativeMethods.WS_EX_TRANSPARENT;
        NativeMethods.SetWindowLongPtr(_hwnd, NativeMethods.GWL_EXSTYLE, exStyle);
        _isClickThrough = true;

        ApplyAlwaysOnTop(_state.AlwaysOnTop);
        ApplyInitialBounds();
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == NativeMethods.WM_MOUSEACTIVATE)
        {
            handled = true;
            return new IntPtr(NativeMethods.MA_NOACTIVATE);
        }
        return IntPtr.Zero;
    }

    public double GetDpiScale()
    {
        if (_hwnd != IntPtr.Zero)
        {
            var dpi = NativeMethods.GetDpiForWindow(_hwnd);
            if (dpi >= 96)
            {
                return dpi / 96.0;
            }
        }
        var source = PresentationSource.FromVisual(this);
        return source?.CompositionTarget?.TransformToDevice.M11 ?? 1.0;
    }

    public NativeMethods.RECT GetPhysicalRect()
    {
        if (_hwnd != IntPtr.Zero && NativeMethods.GetWindowRect(_hwnd, out var rect))
        {
            return rect;
        }
        var scale = GetDpiScale();
        var left = (int)Math.Round(Left * scale);
        var top = (int)Math.Round(Top * scale);
        var w = (int)Math.Round(ActualWidth * scale);
        var h = (int)Math.Round(ActualHeight * scale);
        return new NativeMethods.RECT { Left = left, Top = top, Right = left + w, Bottom = top + h };
    }

    public (double X, double Y) PhysicalPointToCss(NativeMethods.POINT pt, NativeMethods.RECT rect)
    {
        var logicalW = WebView.ActualWidth > 0 ? WebView.ActualWidth : _state.SizePreset.GetLogicalSize().Width;
        var logicalH = WebView.ActualHeight > 0 ? WebView.ActualHeight : _state.SizePreset.GetLogicalSize().Height;
        var x = (pt.X - rect.Left) * logicalW / Math.Max(1, rect.Width);
        var y = (pt.Y - rect.Top) * logicalH / Math.Max(1, rect.Height);
        return (x, y);
    }

    public void SetClickThrough(bool clickThrough)
    {
        if (_hwnd == IntPtr.Zero || _isClickThrough == clickThrough)
        {
            return;
        }

        // Toggle ONLY WS_EX_TRANSPARENT while keeping WS_EX_LAYERED permanently on,
        // avoiding DWM composition-tree rebuild flashes.
        var exStyle = NativeMethods.GetWindowLongPtr(_hwnd, NativeMethods.GWL_EXSTYLE);
        if (clickThrough)
        {
            exStyle |= NativeMethods.WS_EX_TRANSPARENT;
        }
        else
        {
            exStyle &= ~NativeMethods.WS_EX_TRANSPARENT;
        }
        NativeMethods.SetWindowLongPtr(_hwnd, NativeMethods.GWL_EXSTYLE, exStyle);
        _isClickThrough = clickThrough;
    }

    public void ApplyAlwaysOnTop(bool enabled)
    {
        Topmost = enabled;
        if (_hwnd == IntPtr.Zero)
        {
            return;
        }
        var zOrder = enabled ? NativeMethods.HWND_TOPMOST : NativeMethods.HWND_NOTOPMOST;
        NativeMethods.SetWindowPos(
            _hwnd,
            zOrder,
            0,
            0,
            0,
            0,
            NativeMethods.SWP_NOMOVE | NativeMethods.SWP_NOSIZE | NativeMethods.SWP_NOACTIVATE);
    }

    public void ShowOverlay()
    {
        if (!IsVisible)
        {
            Show();
        }
        ApplyAlwaysOnTop(_state.AlwaysOnTop);
    }

    public void HideOverlay()
    {
        EndPointerInteraction(commitMove: false);
        Hide();
    }

    public void ResizeKeepingBottomAnchor(WindowSizePreset preset)
    {
        var oldRect = GetPhysicalRect();
        var dpi = GetDpiScale();
        var (logicalW, logicalH) = preset.GetLogicalSize();
        var newWidthPhys = (int)Math.Round(logicalW * dpi);
        var newHeightPhys = (int)Math.Round(logicalH * dpi);

        var oldMidX = oldRect.Left + oldRect.Width * 0.5;
        var candidate = new NativeMethods.POINT
        {
            X = (int)Math.Round(oldMidX - newWidthPhys * 0.5),
            Y = oldRect.Bottom - newHeightPhys
        };
        var clamped = ClampOrigin(candidate, newWidthPhys, newHeightPhys);

        Width = logicalW;
        Height = logicalH;
        SetPhysicalBounds(clamped.X, clamped.Y, newWidthPhys, newHeightPhys);
        _state.SavedOrigin = clamped;
    }

    public void MoveToDefaultBottomRight()
    {
        var rect = GetPhysicalRect();
        var screen = GetScreenForRect(rect) ?? Forms.Screen.PrimaryScreen;
        var dpi = GetDpiScale();
        var origin = DefaultBottomRightOrigin(rect.Width, rect.Height, dpi, screen);
        SetPhysicalPosition(origin.X, origin.Y);
        _state.SavedOrigin = origin;
    }

    private void ApplyInitialBounds()
    {
        var dpi = GetDpiScale();
        var (logicalW, logicalH) = _state.SizePreset.GetLogicalSize();
        var widthPhys = (int)Math.Round(logicalW * dpi);
        var heightPhys = (int)Math.Round(logicalH * dpi);

        var origin = _state.SavedOrigin is { } saved
            ? ClampOrigin(saved, widthPhys, heightPhys)
            : DefaultBottomRightOrigin(widthPhys, heightPhys, dpi, Forms.Screen.PrimaryScreen);

        SetPhysicalBounds(origin.X, origin.Y, widthPhys, heightPhys);
    }

    private void SetPhysicalPosition(int x, int y)
    {
        if (_hwnd == IntPtr.Zero) return;
        NativeMethods.SetWindowPos(
            _hwnd,
            IntPtr.Zero,
            x,
            y,
            0,
            0,
            NativeMethods.SWP_NOSIZE | NativeMethods.SWP_NOZORDER | NativeMethods.SWP_NOACTIVATE);
    }

    private void SetPhysicalBounds(int x, int y, int width, int height)
    {
        if (_hwnd == IntPtr.Zero) return;
        NativeMethods.SetWindowPos(
            _hwnd,
            IntPtr.Zero,
            x,
            y,
            width,
            height,
            NativeMethods.SWP_NOZORDER | NativeMethods.SWP_NOACTIVATE);
    }

    private static Forms.Screen? GetScreenForRect(NativeMethods.RECT rect)
    {
        var center = new Drawing.Point(rect.Left + rect.Width / 2, rect.Top + rect.Height / 2);
        return Forms.Screen.AllScreens.FirstOrDefault(s => s.Bounds.Contains(center))
               ?? Forms.Screen.PrimaryScreen
               ?? Forms.Screen.AllScreens.FirstOrDefault();
    }

    private static NativeMethods.POINT DefaultBottomRightOrigin(int widthPhys, int heightPhys, double dpi, Forms.Screen? screen)
    {
        var work = (screen ?? Forms.Screen.PrimaryScreen)?.WorkingArea ?? new Drawing.Rectangle(0, 0, 1920, 1040);
        var rightMarginPhys = (int)Math.Round(14.0 * dpi);
        return new NativeMethods.POINT
        {
            X = work.Right - widthPhys - rightMarginPhys,
            Y = work.Bottom - heightPhys
        };
    }

    private static NativeMethods.POINT ClampOrigin(NativeMethods.POINT origin, int widthPhys, int heightPhys)
    {
        var center = new Drawing.Point(origin.X + widthPhys / 2, origin.Y + heightPhys / 2);
        var target = Forms.Screen.AllScreens.FirstOrDefault(s => s.Bounds.Contains(center))
                     ?? Forms.Screen.PrimaryScreen
                     ?? Forms.Screen.AllScreens.FirstOrDefault();
        if (target is null)
        {
            return origin;
        }

        var work = target.WorkingArea;
        var keepVisibleX = (int)Math.Round(Math.Min(90.0 * (widthPhys / 340.0), widthPhys * 0.35));
        var keepVisibleY = (int)Math.Round(Math.Min(120.0 * (heightPhys / 682.0), heightPhys * 0.30));

        var minX = work.Left - widthPhys + keepVisibleX;
        var maxX = work.Right - keepVisibleX;
        var minY = work.Top - heightPhys + keepVisibleY;
        var maxY = work.Bottom - keepVisibleY;

        return new NativeMethods.POINT
        {
            X = Math.Clamp(origin.X, minX, maxX),
            Y = Math.Clamp(origin.Y, minY, maxY)
        };
    }

    // MARK: - Mouse Drag, Tap & Right-Click (1:1 mirror of StageWebView.swift)

    private void OnPreviewMouseWheel(object sender, MouseWheelEventArgs e)
    {
        e.Handled = true;
    }

    private void OnPreviewMouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (!NativeMethods.GetCursorPos(out var screenPt))
        {
            return;
        }

        var rect = GetPhysicalRect();
        _pointerDownScreenPhys = screenPt;
        _windowOriginAtDownPhys = new NativeMethods.POINT { X = rect.Left, Y = rect.Top };
        _pointerDownLocalCss = e.GetPosition(WebView);
        _isPointerDown = true;
        _isDraggingWindow = false;

        CaptureMouse();
        PointerCaptureChanged?.Invoke(true);
        e.Handled = true;
    }

    private void OnPreviewMouseMove(object sender, MouseEventArgs e)
    {
        if (!_isPointerDown || e.LeftButton != MouseButtonState.Pressed)
        {
            return;
        }
        if (!NativeMethods.GetCursorPos(out var current))
        {
            return;
        }

        var dx = current.X - _pointerDownScreenPhys.X;
        var dy = current.Y - _pointerDownScreenPhys.Y;

        if (!_isDraggingWindow)
        {
            var thresholdPhys = DragThresholdDip * GetDpiScale();
            if (Math.Sqrt((double)dx * dx + (double)dy * dy) < thresholdPhys)
            {
                return;
            }
            _isDraggingWindow = true;
            Cursor = Cursors.SizeAll;
        }

        var rect = GetPhysicalRect();
        var candidate = new NativeMethods.POINT
        {
            X = _windowOriginAtDownPhys.X + dx,
            Y = _windowOriginAtDownPhys.Y + dy
        };
        var clamped = ClampOrigin(candidate, rect.Width, rect.Height);
        SetPhysicalPosition(clamped.X, clamped.Y);
        e.Handled = true;
    }

    private void OnPreviewMouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (!_isPointerDown)
        {
            return;
        }

        var wasDragging = _isDraggingWindow;
        var tapCss = _pointerDownLocalCss;
        EndPointerInteraction(commitMove: wasDragging);
        e.Handled = true;

        if (!wasDragging)
        {
            TapDetected?.Invoke(tapCss.X, tapCss.Y);
        }
    }

    private void OnLostMouseCapture(object sender, MouseEventArgs e)
    {
        if (_isPointerDown)
        {
            EndPointerInteraction(commitMove: _isDraggingWindow);
        }
    }

    private void EndPointerInteraction(bool commitMove)
    {
        var wasDown = _isPointerDown;
        _isPointerDown = false;
        _isDraggingWindow = false;
        Cursor = Cursors.Arrow;

        if (IsMouseCaptured)
        {
            ReleaseMouseCapture();
        }
        if (wasDown)
        {
            PointerCaptureChanged?.Invoke(false);
        }
        if (commitMove)
        {
            var rect = GetPhysicalRect();
            WindowMoved?.Invoke(new NativeMethods.POINT { X = rect.Left, Y = rect.Top });
        }
    }

    private void OnPreviewMouseRightButtonDown(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
    }

    private void OnPreviewMouseRightButtonUp(object sender, MouseButtonEventArgs e)
    {
        e.Handled = true;
        ContextMenuRequested?.Invoke(Forms.Cursor.Position);
    }
}
