using System;
using System.IO;
using System.Text;

namespace TouchMe;

internal static class RuntimeLogger
{
    private static readonly object Sync = new();
    public static string LogPath { get; } = Path.Combine(Path.GetTempPath(), "touchme_runtime.log");

    public static void Reset()
    {
        lock (Sync)
        {
            try
            {
                File.WriteAllText(LogPath, string.Empty, Encoding.UTF8);
            }
            catch
            {
                // Ignore logging failures.
            }
        }
    }

    public static void Log(string message)
    {
        var line = $"[{DateTimeOffset.Now:O}] {message}{Environment.NewLine}";
        lock (Sync)
        {
            try
            {
                File.AppendAllText(LogPath, line, Encoding.UTF8);
            }
            catch
            {
                // Ignore logging failures.
            }
        }
    }
}
