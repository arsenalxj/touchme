import AppKit

@MainActor
final class RenderedHitTester {
    private var point: CGPoint?
    private var revision = 0

    func update(panel: NSPanel, mouse: CGPoint, enabled: Bool, dragging: Bool) -> String? {
        let frame = panel.frame
        guard enabled, !dragging, frame.contains(mouse) else {
            if panel.ignoresMouseEvents == dragging { panel.ignoresMouseEvents = !dragging }
            guard point != nil else { return nil }
            point = nil
            revision += 1
            return "window.touchMeBridge.setHitPoint(\(revision));"
        }

        let next = CGPoint(x: mouse.x - frame.minX, y: frame.maxY - mouse.y)
        guard next != point else { return nil }
        point = next
        revision += 1
        return "window.touchMeBridge.setHitPoint(\(revision),\(next.x),\(next.y),\(!panel.ignoresMouseEvents));"
    }

    func receive(panel: NSPanel, revision: Int, opaque: Bool) {
        guard point != nil, self.revision == revision else { return }
        if panel.ignoresMouseEvents == opaque { panel.ignoresMouseEvents = !opaque }
    }
}
