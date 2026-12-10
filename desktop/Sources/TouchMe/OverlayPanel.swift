import AppKit

@MainActor
final class OverlayPanel: NSPanel {
    init(contentRect: NSRect) {
        super.init(
            contentRect: contentRect,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        isFloatingPanel = true
        hidesOnDeactivate = false
        worksWhenModal = true
        isMovable = false
        isMovableByWindowBackground = false
        animationBehavior = .none
        applyAlwaysOnTop(true)
    }

    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }

    func applyAlwaysOnTop(_ enabled: Bool) {
        if enabled {
            level = .floating
            collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        } else {
            level = .normal
            collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        }
    }

    static func defaultBottomRightOrigin(for size: CGSize, on screen: NSScreen? = NSScreen.main) -> CGPoint {
        let visible = (screen ?? NSScreen.screens.first)?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let rightMargin: CGFloat = 14
        let x = visible.maxX - size.width - rightMargin
        let y = visible.minY
        return CGPoint(x: round(x), y: round(y))
    }

    static func clampedOrigin(_ origin: CGPoint, for size: CGSize) -> CGPoint {
        let center = CGPoint(x: origin.x + size.width * 0.5, y: origin.y + size.height * 0.5)
        let targetScreen = NSScreen.screens.first { $0.frame.contains(center) } ?? NSScreen.main ?? NSScreen.screens.first
        guard let visible = targetScreen?.visibleFrame else { return origin }

        let keepVisibleX: CGFloat = min(90, size.width * 0.35)
        let keepVisibleY: CGFloat = min(120, size.height * 0.3)

        let minX = visible.minX - size.width + keepVisibleX
        let maxX = visible.maxX - keepVisibleX
        let minY = visible.minY - size.height + keepVisibleY
        let maxY = visible.maxY - keepVisibleY

        return CGPoint(
            x: round(min(max(origin.x, minX), maxX)),
            y: round(min(max(origin.y, minY), maxY))
        )
    }

    func resizeKeepingBottomAnchor(to newSize: CGSize) {
        let oldFrame = frame
        let newOrigin = CGPoint(
            x: oldFrame.midX - newSize.width * 0.5,
            y: oldFrame.minY
        )
        let clamped = OverlayPanel.clampedOrigin(newOrigin, for: newSize)
        setFrame(NSRect(origin: clamped, size: newSize), display: true, animate: false)
    }

    func moveToDefaultBottomRight() {
        let origin = OverlayPanel.defaultBottomRightOrigin(for: frame.size, on: screen ?? NSScreen.main)
        setFrameOrigin(origin)
    }
}
