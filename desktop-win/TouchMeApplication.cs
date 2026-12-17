using System;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Core;
using Drawing = System.Drawing;
using Forms = System.Windows.Forms;

namespace TouchMe;

internal sealed class TouchMeApplication : Application
{
    private static readonly TimeSpan PoseSwitchInterval = TimeSpan.FromSeconds(180);

    private readonly AppState _state = new();
    private readonly RenderedHitTester _hitTester = new();

    private SpeechManager? _speech;
    private OverlayWindow? _window;
    private Forms.NotifyIcon? _trayIcon;
    private Forms.ContextMenuStrip? _trayMenu;
    private Drawing.Icon? _ownedTrayIcon;
    private DispatcherTimer? _pointerTimer;
    private DispatcherTimer? _poseSwitchTimer;

    private bool _webReady;
    private bool _isPointerCaptured;
    private bool _isSpeaking;
    private bool _isContextMenuOpen;
    private NativeMethods.POINT _lastPointerSent = new() { X = -99999, Y = -99999 };
    private NativeMethods.RECT? _lastPointerRect;

    public TouchMeApplication()
    {
        ShutdownMode = ShutdownMode.OnExplicitShutdown;
    }

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        RuntimeLogger.Reset();

        var resources = ResourceLocator.Resolve();
        if (resources is null)
        {
            RuntimeLogger.Log("Cannot locate stage.html and parts directory.");
            Forms.MessageBox.Show(
                "未找到 stage.html 或 parts 素材目录，请确认绿色包解压完整后重试。",
                "TouchMe",
                Forms.MessageBoxButtons.OK,
                Forms.MessageBoxIcon.Error);
            Shutdown(1);
            return;
        }

        var voiceDir = Path.Combine(resources.PartsDirectoryPath, "voice");
        _speech = new SpeechManager(Dispatcher, voiceDir);
        RuntimeLogger.Log($"TouchMe (Windows) launched. Voice: {_speech.SelectedVoiceDescription}");
        RuntimeLogger.Log($"Resources HTML={resources.StageHtmlPath} Parts={resources.PartsDirectoryPath} SharedRoot={resources.SharesRootDirectory}");

        SetupSpeechCallbacks();
        SetupTrayIcon();
        SetupWindow(resources);
        StartPointerLoop();
        ScheduleNextPoseSwitch(PoseSwitchInterval);

        try
        {
            await _window!.InitializeWebViewAsync();
        }
        catch (WebView2RuntimeNotFoundException ex)
        {
            RuntimeLogger.Log($"WebView2 Runtime not found: {ex.Message}");
            Forms.MessageBox.Show(
                "未检测到 Microsoft Edge WebView2 运行时。\n请先从微软官网安装 WebView2 Runtime（Windows 11 默认自带），再重新运行 TouchMe。",
                "TouchMe",
                Forms.MessageBoxButtons.OK,
                Forms.MessageBoxIcon.Warning);
            Shutdown(1);
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"WebView2 initialization error: {ex}");
            Forms.MessageBox.Show(
                $"初始化 WebView2 失败：{ex.Message}\n详细日志见：{RuntimeLogger.LogPath}",
                "TouchMe",
                Forms.MessageBoxButtons.OK,
                Forms.MessageBoxIcon.Error);
            Shutdown(1);
        }
    }

    protected override void OnExit(ExitEventArgs e)
    {
        _pointerTimer?.Stop();
        _poseSwitchTimer?.Stop();

        _speech?.Dispose();
        _speech = null;

        if (_trayIcon is not null)
        {
            _trayIcon.Visible = false;
            _trayIcon.Dispose();
            _trayIcon = null;
        }
        _trayMenu?.Dispose();
        _trayMenu = null;
        _ownedTrayIcon?.Dispose();
        _ownedTrayIcon = null;

        if (_window is not null)
        {
            try
            {
                _window.WebView.Dispose();
                _window.Close();
            }
            catch
            {
                // Ignore teardown errors.
            }
            _window = null;
        }

        base.OnExit(e);
    }

    private void SetupSpeechCallbacks()
    {
        if (_speech is null) return;
        _speech.SpeechStarted += id =>
        {
            _isSpeaking = true;
            _window?.EvalJS($"window.touchMeBridge && window.touchMeBridge.onNativeSpeechStart({id});");
        };
        _speech.SpeechProgress += (id, charIndex) =>
        {
            _window?.EvalJS($"window.touchMeBridge && window.touchMeBridge.onNativeSpeechProgress({id}, {charIndex});");
        };
        _speech.SpeechFinished += id =>
        {
            _isSpeaking = false;
            _window?.EvalJS($"window.touchMeBridge && window.touchMeBridge.onNativeSpeechEnd({id});");
        };
    }

    private void SetupWindow(ResolvedResources resources)
    {
        var window = new OverlayWindow(_state, resources);
        window.BridgeMessageReceived += HandleBridgeMessageJson;
        window.TapDetected += (cssX, cssY) =>
        {
            var js = string.Format(
                CultureInfo.InvariantCulture,
                "window.touchMeBridge && window.touchMeBridge.handleTap({0:F2}, {1:F2});",
                cssX,
                cssY);
            window.EvalJS(js);
        };
        window.WindowMoved += origin =>
        {
            _state.SavedOrigin = origin;
            RuntimeLogger.Log($"Window moved to ({origin.X}, {origin.Y})");
        };
        window.PointerCaptureChanged += capturing =>
        {
            _isPointerCaptured = capturing;
            UpdateHitTestAndPointer(forcePointerPush: false);
        };
        window.ContextMenuRequested += ShowCharacterContextMenu;

        _window = window;
        window.ShowOverlay();
    }

    private void SetupTrayIcon()
    {
        _trayMenu = new Forms.ContextMenuStrip();
        _trayMenu.Opening += (_, args) =>
        {
            TrayMenuBuilder.Populate(_trayMenu, _state, AutoStartManager.IsEnabled(), CreateMenuCallbacks());
            // WinForms pre-cancels Opening when the menu starts empty.
            args.Cancel = false;
        };
        _trayMenu.Opened += (_, _) => _isContextMenuOpen = true;
        _trayMenu.Closed += (_, _) =>
        {
            _isContextMenuOpen = false;
            UpdateHitTestAndPointer(forcePointerPush: false);
        };

        var icon = LoadAppIcon();
        _trayIcon = new Forms.NotifyIcon
        {
            Icon = icon,
            Text = "TouchMe · 金美庭",
            ContextMenuStrip = _trayMenu,
            Visible = true
        };
        _trayIcon.DoubleClick += (_, _) => Dispatcher.BeginInvoke(ToggleVisibility);
    }

    private Drawing.Icon LoadAppIcon()
    {
        try
        {
            var iconPath = Path.Combine(AppContext.BaseDirectory, "Assets", "touchme.ico");
            if (File.Exists(iconPath))
            {
                _ownedTrayIcon = new Drawing.Icon(iconPath);
                return _ownedTrayIcon;
            }
            var exePath = Environment.ProcessPath;
            if (!string.IsNullOrEmpty(exePath) && File.Exists(exePath))
            {
                var associated = Drawing.Icon.ExtractAssociatedIcon(exePath);
                if (associated is not null)
                {
                    _ownedTrayIcon = associated;
                    return _ownedTrayIcon;
                }
            }
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"Failed to load custom tray icon: {ex.Message}");
        }
        return Drawing.SystemIcons.Application;
    }

    private void ShowCharacterContextMenu(Drawing.Point screenPoint)
    {
        var menu = new Forms.ContextMenuStrip();
        TrayMenuBuilder.Populate(menu, _state, AutoStartManager.IsEnabled(), CreateMenuCallbacks());
        _isContextMenuOpen = true;
        menu.Closed += (_, _) =>
        {
            _isContextMenuOpen = false;
            Dispatcher.BeginInvoke(() =>
            {
                menu.Dispose();
                UpdateHitTestAndPointer(forcePointerPush: false);
            });
        };
        menu.Show(screenPoint);
        NativeMethods.SetForegroundWindow(menu.Handle);
    }

    private TrayMenuCallbacks CreateMenuCallbacks() => new()
    {
        ToggleVisibility = () => Dispatcher.BeginInvoke(ToggleVisibility),
        ToggleClickThroughLock = () => Dispatcher.BeginInvoke(ToggleClickThroughLock),
        SelectPose = pose => Dispatcher.BeginInvoke(() => SelectPose(pose)),
        ToggleAutoPoseSwitch = () => Dispatcher.BeginInvoke(ToggleAutoPoseSwitch),
        SelectSizePreset = preset => Dispatcher.BeginInvoke(() => SelectSizePreset(preset)),
        ResetToBottomRight = () => Dispatcher.BeginInvoke(ResetToBottomRight),
        ToggleAlwaysOnTop = () => Dispatcher.BeginInvoke(ToggleAlwaysOnTop),
        ToggleFollowMouse = () => Dispatcher.BeginInvoke(ToggleFollowMouse),
        ToggleAutoIdle = () => Dispatcher.BeginInvoke(ToggleAutoIdle),
        ToggleMute = () => Dispatcher.BeginInvoke(ToggleMute),
        ToggleAutoStart = () => Dispatcher.BeginInvoke(ToggleAutoStart),
        QuitApp = () => Dispatcher.BeginInvoke(() => Shutdown())
    };

    // MARK: - Menu Actions

    private void ToggleVisibility()
    {
        _state.IsVisible = !_state.IsVisible;
        if (_state.IsVisible)
        {
            _window?.ShowOverlay();
        }
        else
        {
            _speech?.Stop();
            _window?.HideOverlay();
        }
        UpdateHitTestAndPointer(forcePointerPush: false);
    }

    private void ToggleClickThroughLock()
    {
        _state.ClickThroughLocked = !_state.ClickThroughLocked;
        UpdateHitTestAndPointer(forcePointerPush: false);
    }

    private void SelectPose(CharacterPose pose)
    {
        _state.Pose = pose;
        SyncAllSettingsToWeb();
        UpdateHitTestAndPointer(forcePointerPush: true);
        ScheduleNextPoseSwitch(PoseSwitchInterval);
        RuntimeLogger.Log($"Manually switched pose to {pose.ToWireValue()}");
    }

    private void ToggleAutoPoseSwitch()
    {
        _state.AutoPoseSwitch = !_state.AutoPoseSwitch;
        if (_state.AutoPoseSwitch)
        {
            ScheduleNextPoseSwitch(PoseSwitchInterval);
        }
        else
        {
            _poseSwitchTimer?.Stop();
            _poseSwitchTimer = null;
        }
        RuntimeLogger.Log($"Auto pose switch {(_state.AutoPoseSwitch ? $"enabled (every {(int)PoseSwitchInterval.TotalSeconds}s)" : "disabled")}");
    }

    private void ScheduleNextPoseSwitch(TimeSpan delay)
    {
        _poseSwitchTimer?.Stop();
        _poseSwitchTimer = null;
        if (!_state.AutoPoseSwitch)
        {
            return;
        }
        var timer = new DispatcherTimer(DispatcherPriority.Normal, Dispatcher)
        {
            Interval = delay
        };
        timer.Tick += (_, _) =>
        {
            timer.Stop();
            PerformScheduledPoseSwitch();
        };
        _poseSwitchTimer = timer;
        timer.Start();
    }

    private void PerformScheduledPoseSwitch()
    {
        if (!_state.AutoPoseSwitch)
        {
            return;
        }
        if (!_state.IsVisible || !_webReady || _isPointerCaptured || _isSpeaking || _isContextMenuOpen)
        {
            ScheduleNextPoseSwitch(TimeSpan.FromSeconds(10));
            return;
        }

        _state.Pose = _state.Pose.NextPose();
        SyncAllSettingsToWeb();
        UpdateHitTestAndPointer(forcePointerPush: true);
        RuntimeLogger.Log($"Auto-switched pose to {_state.Pose.ToWireValue()}");
        ScheduleNextPoseSwitch(PoseSwitchInterval);
    }

    private void SelectSizePreset(WindowSizePreset preset)
    {
        _state.SizePreset = preset;
        _window?.ResizeKeepingBottomAnchor(preset);
        UpdateHitTestAndPointer(forcePointerPush: true);
    }

    private void ResetToBottomRight()
    {
        if (_window is null) return;
        _window.MoveToDefaultBottomRight();
        if (!_state.IsVisible)
        {
            _state.IsVisible = true;
            _window.ShowOverlay();
        }
        UpdateHitTestAndPointer(forcePointerPush: true);
    }

    private void ToggleAlwaysOnTop()
    {
        _state.AlwaysOnTop = !_state.AlwaysOnTop;
        _window?.ApplyAlwaysOnTop(_state.AlwaysOnTop);
    }

    private void ToggleFollowMouse()
    {
        _state.FollowMouse = !_state.FollowMouse;
        SyncAllSettingsToWeb();
        if (_state.FollowMouse)
        {
            UpdateHitTestAndPointer(forcePointerPush: true);
        }
    }

    private void ToggleAutoIdle()
    {
        _state.AutoIdle = !_state.AutoIdle;
        SyncAllSettingsToWeb();
    }

    private void ToggleMute()
    {
        _state.Muted = !_state.Muted;
        if (_state.Muted)
        {
            _speech?.Stop();
        }
        SyncAllSettingsToWeb();
    }

    private void ToggleAutoStart()
    {
        var next = !AutoStartManager.IsEnabled();
        AutoStartManager.SetEnabled(next);
    }

    // MARK: - 30Hz Pointer Tracking & Pixel-Level Click-Through

    private void StartPointerLoop()
    {
        _pointerTimer?.Stop();
        var timer = new DispatcherTimer(DispatcherPriority.Render, Dispatcher)
        {
            Interval = TimeSpan.FromMilliseconds(33)
        };
        timer.Tick += (_, _) => UpdateHitTestAndPointer(forcePointerPush: false);
        _pointerTimer = timer;
        timer.Start();
    }

    private void UpdateHitTestAndPointer(bool forcePointerPush)
    {
        if (_window is null)
        {
            return;
        }
        if (!NativeMethods.GetCursorPos(out var mouse))
        {
            return;
        }

        var rect = _window.GetPhysicalRect();
        var hitEnabled = _state.IsVisible && _webReady && !_state.ClickThroughLocked && !_isContextMenuOpen;
        var pointerJS = _hitTester.Update(_window, mouse, hitEnabled, _isPointerCaptured) ?? string.Empty;

        try
        {
            if (!_state.IsVisible || !_webReady || !_state.FollowMouse)
            {
                return;
            }

            var dpi = _window.GetDpiScale();
            var movedDist = Math.Sqrt(
                Math.Pow(mouse.X - _lastPointerSent.X, 2) +
                Math.Pow(mouse.Y - _lastPointerSent.Y, 2));
            var rectChanged = _lastPointerRect is not { } prev ||
                              prev.Left != rect.Left ||
                              prev.Top != rect.Top ||
                              prev.Right != rect.Right ||
                              prev.Bottom != rect.Bottom;

            if (!forcePointerPush && !rectChanged && movedDist < 1.5 * dpi)
            {
                return;
            }

            _lastPointerSent = mouse;
            _lastPointerRect = rect;

            var (headRatioX, headRatioYFromTop) = _state.Pose.GetHeadCenterRatio();
            var headCenterX = rect.Left + rect.Width * headRatioX;
            var headCenterY = rect.Top + rect.Height * headRatioYFromTop;
            var scaleX = Math.Max(rect.Width * 1.15, 420.0 * dpi);
            var scaleY = Math.Max(rect.Height * 0.75, 420.0 * dpi);

            var nx = Math.Tanh((mouse.X - headCenterX) / scaleX) * 1.15;
            var ny = Math.Tanh((mouse.Y - headCenterY) / scaleY) * 1.15;

            pointerJS += string.Format(
                CultureInfo.InvariantCulture,
                "window.touchMeBridge && window.touchMeBridge.setGlobalPointer({0:F4}, {1:F4});",
                nx,
                ny);
        }
        finally
        {
            if (_webReady && !string.IsNullOrEmpty(pointerJS))
            {
                _window.EvalJS(pointerJS);
            }
        }
    }

    // MARK: - JS Bridge

    private void HandleBridgeMessageJson(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object ||
                !root.TryGetProperty("type", out var typeProp) ||
                typeProp.ValueKind != JsonValueKind.String)
            {
                return;
            }

            switch (typeProp.GetString())
            {
                case "contextLost":
                    _webReady = false;
                    UpdateHitTestAndPointer(forcePointerPush: true);
                    RuntimeLogger.Log("WebGL context lost");
                    break;

                case "ready":
                    _webReady = true;
                    var texCount = root.TryGetProperty("textureCount", out var tc) && tc.TryGetInt32(out var n) ? n : 54;
                    RuntimeLogger.Log($"WebGL stage ready ({texCount} textures loaded, pose={_state.Pose.ToWireValue()}, autoPoseSwitch={_state.AutoPoseSwitch})");
                    SyncAllSettingsToWeb();
                    UpdateHitTestAndPointer(forcePointerPush: true);
                    break;

                case "hit":
                    if (_window is not null &&
                        root.TryGetProperty("revision", out var revProp) && revProp.TryGetInt32(out var rev) &&
                        root.TryGetProperty("opaque", out var opProp) && (opProp.ValueKind is JsonValueKind.True or JsonValueKind.False))
                    {
                        _hitTester.Receive(_window, rev, opProp.GetBoolean());
                    }
                    break;

                case "speak":
                    if (!_state.Muted &&
                        root.TryGetProperty("text", out var textProp) && textProp.ValueKind == JsonValueKind.String &&
                        root.TryGetProperty("id", out var idProp) && idProp.TryGetInt32(out var speechId))
                    {
                        var text = textProp.GetString() ?? string.Empty;
                        var voiceKey = root.TryGetProperty("voiceKey", out var vkProp) && vkProp.ValueKind == JsonValueKind.String
                            ? vkProp.GetString()
                            : null;
                        RuntimeLogger.Log($"Speak[{voiceKey ?? "tts"}]: {text}");
                        _speech?.Speak(text, speechId, voiceKey);
                    }
                    break;

                case "stopSpeak":
                    _isSpeaking = false;
                    _speech?.Stop();
                    break;

                case "tap":
                    var zone = root.TryGetProperty("zone", out var zProp) ? zProp.GetString() ?? "unknown" : "unknown";
                    var u = root.TryGetProperty("u", out var uProp) ? uProp.ToString() : "?";
                    var v = root.TryGetProperty("v", out var vProp) ? vProp.ToString() : "?";
                    RuntimeLogger.Log($"Tap hit zone={zone} u={u} v={v}");
                    break;

                case "error":
                    var msg = root.TryGetProperty("message", out var mProp) ? mProp.GetString() ?? "unknown" : "unknown";
                    RuntimeLogger.Log($"JS ERROR: {msg}");
                    break;
            }
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"Bridge message parse error: {ex.Message}");
        }
    }

    private void SyncAllSettingsToWeb()
    {
        if (!_webReady || _window is null)
        {
            return;
        }
        var js =
            "if (window.touchMeBridge) {" +
            $"window.touchMeBridge.setPose(\"{_state.Pose.ToWireValue()}\");" +
            $"window.touchMeBridge.setFollowMouse({(_state.FollowMouse ? "true" : "false")});" +
            $"window.touchMeBridge.setAutoIdle({(_state.AutoIdle ? "true" : "false")});" +
            $"window.touchMeBridge.setMuted({(_state.Muted ? "true" : "false")});" +
            "}";
        _window.EvalJS(js);
    }
}
