using System;
using System.Globalization;

namespace TouchMe;

internal sealed class RenderedHitTester
{
    private (double X, double Y)? _point;
    private int _revision;

    public string? Update(OverlayWindow window, NativeMethods.POINT mousePhys, bool enabled, bool dragging)
    {
        var rect = window.GetPhysicalRect();
        if (!enabled || dragging || !rect.Contains(mousePhys))
        {
            window.SetClickThrough(!dragging);
            if (_point is null)
            {
                return null;
            }
            _point = null;
            _revision += 1;
            return $"window.touchMeBridge && window.touchMeBridge.setHitPoint({_revision});";
        }

        var next = window.PhysicalPointToCss(mousePhys, rect);
        if (_point is { } prev && Math.Abs(next.X - prev.X) < 0.25 && Math.Abs(next.Y - prev.Y) < 0.25)
        {
            return null;
        }

        _point = next;
        _revision += 1;
        var interactive = !window.IsClickThrough ? "true" : "false";
        return string.Format(
            CultureInfo.InvariantCulture,
            "window.touchMeBridge && window.touchMeBridge.setHitPoint({0},{1:F2},{2:F2},{3});",
            _revision,
            next.X,
            next.Y,
            interactive);
    }

    public void Receive(OverlayWindow window, int revision, bool opaque)
    {
        if (_point is null || _revision != revision)
        {
            return;
        }
        window.SetClickThrough(!opaque);
    }
}
