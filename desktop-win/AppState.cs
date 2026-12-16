using System;
using System.IO;
using System.Text.Json;

namespace TouchMe;

internal enum CharacterPose
{
    Crossed,
    Sitting,
    PurpleSofa,
    PurpleKneel,
    PurpleFloor
}

internal enum WindowSizePreset
{
    Small,
    Medium,
    Large
}

internal static class CharacterPoseExtensions
{
    public static readonly CharacterPose[] All =
    [
        CharacterPose.Crossed,
        CharacterPose.Sitting,
        CharacterPose.PurpleSofa,
        CharacterPose.PurpleKneel,
        CharacterPose.PurpleFloor
    ];

    public static string ToWireValue(this CharacterPose pose) => pose switch
    {
        CharacterPose.Crossed => "crossed",
        CharacterPose.Sitting => "sitting",
        CharacterPose.PurpleSofa => "purple_sofa",
        CharacterPose.PurpleKneel => "purple_kneel",
        CharacterPose.PurpleFloor => "purple_floor",
        _ => "crossed"
    };

    public static CharacterPose ParseWireValue(string? raw) => raw switch
    {
        "crossed" => CharacterPose.Crossed,
        "sitting" => CharacterPose.Sitting,
        "purple_sofa" => CharacterPose.PurpleSofa,
        "purple_kneel" => CharacterPose.PurpleKneel,
        "purple_floor" => CharacterPose.PurpleFloor,
        _ => CharacterPose.Crossed
    };

    public static string GetTitle(this CharacterPose pose) => pose switch
    {
        CharacterPose.Crossed => "抱胸站姿",
        CharacterPose.Sitting => "高管坐姿",
        CharacterPose.PurpleSofa => "紫裙靠沙发",
        CharacterPose.PurpleKneel => "紫裙跪地",
        CharacterPose.PurpleFloor => "紫裙坐地",
        _ => "抱胸站姿"
    };

    /// <summary>
    /// Normalized head center in top-down window coordinates: X in [0..1] left-to-right,
    /// YFromTop in [0..1] top-to-bottom (exact mirror of macOS bottom-up headCenterRatio).
    /// </summary>
    public static (double X, double YFromTop) GetHeadCenterRatio(this CharacterPose pose) => pose switch
    {
        CharacterPose.Crossed => (0.50, 1.0 - 0.73),
        CharacterPose.Sitting => (0.677, 1.0 - 0.67),
        CharacterPose.PurpleSofa => (0.241, 1.0 - 0.59),
        CharacterPose.PurpleKneel => (0.514, 1.0 - 0.69),
        CharacterPose.PurpleFloor => (0.361, 1.0 - 0.69),
        _ => (0.50, 1.0 - 0.73)
    };

    public static CharacterPose NextPose(this CharacterPose pose)
    {
        var idx = Array.IndexOf(All, pose);
        if (idx < 0) return CharacterPose.Crossed;
        return All[(idx + 1) % All.Length];
    }
}

internal static class WindowSizePresetExtensions
{
    public static readonly WindowSizePreset[] All =
    [
        WindowSizePreset.Small,
        WindowSizePreset.Medium,
        WindowSizePreset.Large
    ];

    public static string ToWireValue(this WindowSizePreset preset) => preset switch
    {
        WindowSizePreset.Small => "small",
        WindowSizePreset.Medium => "medium",
        WindowSizePreset.Large => "large",
        _ => "medium"
    };

    public static WindowSizePreset ParseWireValue(string? raw) => raw switch
    {
        "small" => WindowSizePreset.Small,
        "medium" => WindowSizePreset.Medium,
        "large" => WindowSizePreset.Large,
        _ => WindowSizePreset.Medium
    };

    public static string GetTitle(this WindowSizePreset preset) => preset switch
    {
        WindowSizePreset.Small => "小号（260×528）",
        WindowSizePreset.Medium => "中号（340×682）",
        WindowSizePreset.Large => "大号（420×840）",
        _ => "中号（340×682）"
    };

    public static (double Width, double Height) GetLogicalSize(this WindowSizePreset preset) => preset switch
    {
        WindowSizePreset.Small => (260.0, 528.0),
        WindowSizePreset.Medium => (340.0, 682.0),
        WindowSizePreset.Large => (420.0, 840.0),
        _ => (340.0, 682.0)
    };
}

internal sealed class AppState
{
    private sealed class PersistedSettings
    {
        public string Pose { get; set; } = "crossed";
        public bool AutoPoseSwitch { get; set; } = true;
        public string SizePreset { get; set; } = "medium";
        public bool AlwaysOnTop { get; set; } = true;
        public bool ClickThroughLocked { get; set; }
        public bool FollowMouse { get; set; } = true;
        public bool AutoIdle { get; set; } = true;
        public bool Muted { get; set; }
        public bool HasSavedOrigin { get; set; }
        public int WindowX { get; set; }
        public int WindowY { get; set; }
    }

    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true };
    private readonly string _settingsPath;

    private CharacterPose _pose;
    private bool _autoPoseSwitch;
    private WindowSizePreset _sizePreset;
    private bool _alwaysOnTop;
    private bool _clickThroughLocked;
    private bool _followMouse;
    private bool _autoIdle;
    private bool _muted;
    private NativeMethods.POINT? _savedOrigin;

    public bool IsVisible { get; set; } = true;

    public CharacterPose Pose
    {
        get => _pose;
        set { _pose = value; Save(); }
    }

    public bool AutoPoseSwitch
    {
        get => _autoPoseSwitch;
        set { _autoPoseSwitch = value; Save(); }
    }

    public WindowSizePreset SizePreset
    {
        get => _sizePreset;
        set { _sizePreset = value; Save(); }
    }

    public bool AlwaysOnTop
    {
        get => _alwaysOnTop;
        set { _alwaysOnTop = value; Save(); }
    }

    public bool ClickThroughLocked
    {
        get => _clickThroughLocked;
        set { _clickThroughLocked = value; Save(); }
    }

    public bool FollowMouse
    {
        get => _followMouse;
        set { _followMouse = value; Save(); }
    }

    public bool AutoIdle
    {
        get => _autoIdle;
        set { _autoIdle = value; Save(); }
    }

    public bool Muted
    {
        get => _muted;
        set { _muted = value; Save(); }
    }

    public NativeMethods.POINT? SavedOrigin
    {
        get => _savedOrigin;
        set { _savedOrigin = value; Save(); }
    }

    public AppState()
    {
        var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "TouchMe");
        _settingsPath = Path.Combine(dir, "settings.json");

        var loaded = Load();
        _pose = CharacterPoseExtensions.ParseWireValue(loaded.Pose);
        _autoPoseSwitch = loaded.AutoPoseSwitch;
        _sizePreset = WindowSizePresetExtensions.ParseWireValue(loaded.SizePreset);
        _alwaysOnTop = loaded.AlwaysOnTop;
        _clickThroughLocked = loaded.ClickThroughLocked;
        _followMouse = loaded.FollowMouse;
        _autoIdle = loaded.AutoIdle;
        _muted = loaded.Muted;
        _savedOrigin = loaded.HasSavedOrigin
            ? new NativeMethods.POINT { X = loaded.WindowX, Y = loaded.WindowY }
            : null;
    }

    private PersistedSettings Load()
    {
        try
        {
            if (File.Exists(_settingsPath))
            {
                var json = File.ReadAllText(_settingsPath);
                var parsed = JsonSerializer.Deserialize<PersistedSettings>(json);
                if (parsed is not null)
                {
                    return parsed;
                }
            }
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"Failed to load settings, using defaults: {ex.Message}");
        }
        return new PersistedSettings();
    }

    private void Save()
    {
        try
        {
            var dir = Path.GetDirectoryName(_settingsPath);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            var payload = new PersistedSettings
            {
                Pose = _pose.ToWireValue(),
                AutoPoseSwitch = _autoPoseSwitch,
                SizePreset = _sizePreset.ToWireValue(),
                AlwaysOnTop = _alwaysOnTop,
                ClickThroughLocked = _clickThroughLocked,
                FollowMouse = _followMouse,
                AutoIdle = _autoIdle,
                Muted = _muted,
                HasSavedOrigin = _savedOrigin.HasValue,
                WindowX = _savedOrigin?.X ?? 0,
                WindowY = _savedOrigin?.Y ?? 0
            };

            var tmp = _settingsPath + ".tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(payload, JsonOptions));
            File.Move(tmp, _settingsPath, overwrite: true);
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"Failed to save settings: {ex.Message}");
        }
    }
}
