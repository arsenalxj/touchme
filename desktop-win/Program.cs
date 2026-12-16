using System;
using System.Threading;

namespace TouchMe;

internal static class Program
{
    private const string SingleInstanceMutexName = @"Local\top.arsenalxj.touchme.singleinstance";

    [STAThread]
    public static void Main()
    {
        using var mutex = new Mutex(initiallyOwned: true, SingleInstanceMutexName, out var createdNew);
        if (!createdNew)
        {
            return;
        }

        // Prevent opaque white flash before WebView2 finishes initializing its composition surface.
        Environment.SetEnvironmentVariable("WEBVIEW2_DEFAULT_BACKGROUND_COLOR", "0");

        var app = new TouchMeApplication();
        app.Run();
    }
}
