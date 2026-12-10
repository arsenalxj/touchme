import AppKit
import WebKit

@MainActor
final class StageWebView: WKWebView {
    var onTap: ((CGPoint) -> Void)?
    var onWindowMoved: ((CGPoint) -> Void)?
    var onPointerCaptureChanged: ((Bool) -> Void)?
    var contextMenuProvider: (() -> NSMenu)?

    private var pointerDownScreenPoint: CGPoint?
    private var pointerDownLocalPoint: CGPoint?
    private var windowOriginAtDown: CGPoint = .zero
    private var isDraggingWindow = false
    private let dragThreshold: CGFloat = 5.0

    override init(frame: CGRect, configuration: WKWebViewConfiguration) {
        super.init(frame: frame, configuration: configuration)
        setValue(false, forKey: "drawsBackground")
        allowsMagnification = false
        allowsBackForwardNavigationGestures = false
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isOpaque: Bool { false }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool {
        true
    }

    override func scrollWheel(with event: NSEvent) {
        // 透明看板娘窗口禁用页面滚动，防止出现白边或回弹
    }

    override func mouseDown(with event: NSEvent) {
        guard let win = window else { return }
        pointerDownScreenPoint = win.convertPoint(toScreen: event.locationInWindow)
        pointerDownLocalPoint = convert(event.locationInWindow, from: nil)
        windowOriginAtDown = win.frame.origin
        isDraggingWindow = false
        onPointerCaptureChanged?(true)
    }

    override func mouseDragged(with event: NSEvent) {
        guard let win = window, let startScreen = pointerDownScreenPoint else { return }
        let current = win.convertPoint(toScreen: event.locationInWindow)
        let dx = current.x - startScreen.x
        let dy = current.y - startScreen.y

        if !isDraggingWindow {
            guard hypot(dx, dy) >= dragThreshold else { return }
            isDraggingWindow = true
            NSCursor.closedHand.push()
        }

        let candidate = CGPoint(x: windowOriginAtDown.x + dx, y: windowOriginAtDown.y + dy)
        let clamped = OverlayPanel.clampedOrigin(candidate, for: win.frame.size)
        win.setFrameOrigin(clamped)
    }

    override func mouseUp(with event: NSEvent) {
        defer {
            pointerDownScreenPoint = nil
            pointerDownLocalPoint = nil
            onPointerCaptureChanged?(false)
        }

        if isDraggingWindow {
            isDraggingWindow = false
            NSCursor.pop()
            if let win = window {
                onWindowMoved?(win.frame.origin)
            }
            return
        }

        let localUp = convert(event.locationInWindow, from: nil)
        let point = pointerDownLocalPoint ?? localUp
        let cssY = isFlipped ? point.y : (bounds.height - point.y)
        onTap?(CGPoint(x: point.x, y: cssY))
    }

    override func rightMouseDown(with event: NSEvent) {
        guard let menu = contextMenuProvider?() else { return }
        NSMenu.popUpContextMenu(menu, with: event, for: self)
    }
}
