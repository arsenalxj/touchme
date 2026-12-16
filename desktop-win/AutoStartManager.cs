using System;
using System.IO;
using Microsoft.Win32;

namespace TouchMe;

internal static class AutoStartManager
{
    private const string RunKeyPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
    private const string ValueName = "TouchMe";

    public static bool IsEnabled()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKeyPath, writable: false);
            var raw = key?.GetValue(ValueName) as string;
            return MatchesExecutable(raw, Environment.ProcessPath);
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"AutoStart read failed: {ex.Message}");
            return false;
        }
    }

    internal static bool MatchesExecutable(string? command, string? exePath)
    {
        if (string.IsNullOrWhiteSpace(command) || string.IsNullOrWhiteSpace(exePath))
        {
            return false;
        }

        var registered = command.Trim();
        if (registered.Length >= 2 && registered[0] == '"' && registered[^1] == '"')
        {
            registered = registered[1..^1];
        }
        return Path.IsPathFullyQualified(registered) &&
               string.Equals(Path.GetFullPath(registered), Path.GetFullPath(exePath), StringComparison.OrdinalIgnoreCase);
    }

    public static bool SetEnabled(bool enabled)
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKeyPath, writable: true)
                            ?? Registry.CurrentUser.CreateSubKey(RunKeyPath, writable: true);
            if (key is null)
            {
                return false;
            }

            if (enabled)
            {
                var exePath = Environment.ProcessPath;
                if (string.IsNullOrWhiteSpace(exePath))
                {
                    return false;
                }
                key.SetValue(ValueName, $"\"{exePath}\"", RegistryValueKind.String);
                RuntimeLogger.Log($"AutoStart enabled: {exePath}");
            }
            else
            {
                key.DeleteValue(ValueName, throwOnMissingValue: false);
                RuntimeLogger.Log("AutoStart disabled");
            }
            return true;
        }
        catch (Exception ex)
        {
            RuntimeLogger.Log($"AutoStart write failed: {ex.Message}");
            return false;
        }
    }
}
