import AppKit
import Foundation
import WebKit

private final class ScriptBridgeProxy: NSObject, WKScriptMessageHandler {
    private let handler: @MainActor ([String: Any]) -> Void

    init(handler: @escaping @MainActor ([String: Any]) -> Void) {
        self.handler = handler
        super.init()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        MainActor.assumeIsolated {
            handler(body)
        }
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private let state = AppState()
    private let speech = SpeechManager()
    private var statusItem: NSStatusItem?
    private var panel: OverlayPanel?
    private var webView: StageWebView?
    private let hitTester = RenderedHitTester()
    private var pointerTimer: Timer?
    private var poseSwitchTimer: Timer?
    private let poseSwitchInterval: TimeInterval = 180.0

    private var webReady = false
    private var isPointerCaptured = false
    private var isSpeaking = false
    private var lastPointerSent: CGPoint = CGPoint(x: -99999, y: -99999)
    private var lastPointerFrame: CGRect?

    private let logURL = URL(fileURLWithPath: "/tmp/touchme_runtime.log")

    func applicationDidFinishLaunching(_ notification: Notification) {
        resetLog()
        guard let resources = ResourceSchemeHandler.resolveResourceURLs() else {
            log("Cannot locate stage.html and parts. Rebuild the app bundle or run from the source checkout.")
            NSApp.terminate(nil)
            return
        }
        speech.configureVoiceDirectory(resources.partsDir.appendingPathComponent("voice", isDirectory: true))
        log("TouchMe launched. Voice: \(speech.selectedVoiceDescription)")
        log("Resources HTML=\(resources.stageHTML.path) Parts=\(resources.partsDir.path)")

        setupSpeechCallbacks()
        setupPanelAndWebView(stageHTMLURL: resources.stageHTML, partsDirURL: resources.partsDir)
        setupStatusBar()
        startPointerLoop()
        scheduleNextPoseSwitch(after: poseSwitchInterval)
    }

    func applicationWillTerminate(_ notification: Notification) {
        pointerTimer?.invalidate()
        poseSwitchTimer?.invalidate()
        speech.stop()
    }

    private func setupSpeechCallbacks() {
        speech.onStart = { [weak self] id in
            self?.isSpeaking = true
            self?.evalJS("window.touchMeBridge && window.touchMeBridge.onNativeSpeechStart(\(id));")
        }
        speech.onProgress = { [weak self] id, charIndex in
            self?.evalJS("window.touchMeBridge && window.touchMeBridge.onNativeSpeechProgress(\(id), \(charIndex));")
        }
        speech.onFinish = { [weak self] id in
            self?.isSpeaking = false
            self?.evalJS("window.touchMeBridge && window.touchMeBridge.onNativeSpeechEnd(\(id));")
        }
    }

    private func setupPanelAndWebView(stageHTMLURL: URL, partsDirURL: URL) {
        let initialSize = state.sizePreset.size
        let initialOrigin: CGPoint
        if let saved = state.savedOrigin {
            initialOrigin = OverlayPanel.clampedOrigin(saved, for: initialSize)
        } else {
            initialOrigin = OverlayPanel.defaultBottomRightOrigin(for: initialSize)
        }

        let panel = OverlayPanel(contentRect: NSRect(origin: initialOrigin, size: initialSize))
        panel.applyAlwaysOnTop(state.alwaysOnTop)

        let config = WKWebViewConfiguration()
        let schemeHandler = ResourceSchemeHandler(stageHTMLURL: stageHTMLURL, partsDirectoryURL: partsDirURL)
        config.setURLSchemeHandler(schemeHandler, forURLScheme: ResourceSchemeHandler.scheme)

        let proxy = ScriptBridgeProxy { [weak self] payload in
            self?.handleBridgeMessage(payload)
        }
        config.userContentController.add(proxy, name: "touchMe")

        let wv = StageWebView(frame: NSRect(origin: .zero, size: initialSize), configuration: config)
        wv.navigationDelegate = self
        wv.autoresizingMask = [.width, .height]
        log("StageWebView isFlipped=\(wv.isFlipped)")
        wv.onTap = { [weak self] cssPoint in
            self?.evalJS(String(format: "window.touchMeBridge && window.touchMeBridge.handleTap(%.2f, %.2f);", cssPoint.x, cssPoint.y))
        }
        wv.onWindowMoved = { [weak self] origin in
            self?.state.savedOrigin = origin
            self?.log("Window moved to (\(Int(origin.x)), \(Int(origin.y)))")
        }
        wv.onPointerCaptureChanged = { [weak self] dragging in
            self?.isPointerCaptured = dragging
            self?.updateHitTestAndPointer(forcePointerPush: false)
        }
        wv.contextMenuProvider = { [weak self] in
            self?.buildMenu() ?? NSMenu()
        }

        panel.contentView = wv
        panel.ignoresMouseEvents = true
        panel.orderFrontRegardless()

        self.panel = panel
        self.webView = wv

        if let url = URL(string: "\(ResourceSchemeHandler.scheme)://app/stage.html") {
            wv.load(URLRequest(url: url))
        }
    }

    private func setupStatusBar() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        if let button = item.button {
            let img = NSImage(systemSymbolName: "sparkles", accessibilityDescription: "TouchMe")
            img?.isTemplate = true
            button.image = img
            button.toolTip = "TouchMe · 金美庭"
        }
        self.statusItem = item
        refreshStatusMenu()
    }

    private func refreshStatusMenu() {
        statusItem?.menu = buildMenu()
    }

    private func buildMenu() -> NSMenu {
        let menu = NSMenu()
        menu.autoenablesItems = false

        let toggleVis = NSMenuItem(
            title: state.isVisible ? "隐藏看板娘" : "显示看板娘",
            action: #selector(toggleVisibility),
            keyEquivalent: ""
        )
        toggleVis.target = self
        menu.addItem(toggleVis)

        let lockThrough = NSMenuItem(
            title: "锁定穿透（防误触）",
            action: #selector(toggleClickThroughLock),
            keyEquivalent: ""
        )
        lockThrough.target = self
        lockThrough.state = state.clickThroughLocked ? .on : .off
        menu.addItem(lockThrough)

        menu.addItem(.separator())

        // 姿态子菜单（OL 抱胸/坐姿 + 深紫礼服三姿 + 定时自动轮换）
        let poseMenuItem = NSMenuItem(title: "姿态", action: nil, keyEquivalent: "")
        let poseSub = NSMenu()
        for pose in CharacterPose.allCases {
            let item = NSMenuItem(title: pose.title, action: #selector(selectPose(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = pose.rawValue
            item.state = (state.pose == pose) ? .on : .off
            poseSub.addItem(item)
        }
        poseSub.addItem(.separator())
        let autoSwitchItem = NSMenuItem(
            title: "自动定时切换（每 3 分钟）",
            action: #selector(toggleAutoPoseSwitch),
            keyEquivalent: ""
        )
        autoSwitchItem.target = self
        autoSwitchItem.state = state.autoPoseSwitch ? .on : .off
        poseSub.addItem(autoSwitchItem)
        poseMenuItem.submenu = poseSub
        menu.addItem(poseMenuItem)

        // 尺寸与归位子菜单
        let sizeMenuItem = NSMenuItem(title: "尺寸与位置", action: nil, keyEquivalent: "")
        let sizeSub = NSMenu()
        for preset in WindowSizePreset.allCases {
            let item = NSMenuItem(title: preset.title, action: #selector(selectSizePreset(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = preset.rawValue
            item.state = (state.sizePreset == preset) ? .on : .off
            sizeSub.addItem(item)
        }
        sizeSub.addItem(.separator())
        let resetPos = NSMenuItem(title: "归位到右下角", action: #selector(resetToBottomRight), keyEquivalent: "")
        resetPos.target = self
        sizeSub.addItem(resetPos)
        sizeMenuItem.submenu = sizeSub
        menu.addItem(sizeMenuItem)

        menu.addItem(.separator())

        let onTopItem = NSMenuItem(title: "始终置顶（全屏可见）", action: #selector(toggleAlwaysOnTop), keyEquivalent: "")
        onTopItem.target = self
        onTopItem.state = state.alwaysOnTop ? .on : .off
        menu.addItem(onTopItem)

        let followItem = NSMenuItem(title: "视线跟随鼠标", action: #selector(toggleFollowMouse), keyEquivalent: "")
        followItem.target = self
        followItem.state = state.followMouse ? .on : .off
        menu.addItem(followItem)

        let idleItem = NSMenuItem(title: "自动待机动作", action: #selector(toggleAutoIdle), keyEquivalent: "")
        idleItem.target = self
        idleItem.state = state.autoIdle ? .on : .off
        menu.addItem(idleItem)

        let muteItem = NSMenuItem(title: "静音", action: #selector(toggleMute), keyEquivalent: "")
        muteItem.target = self
        muteItem.state = state.muted ? .on : .off
        menu.addItem(muteItem)

        menu.addItem(.separator())

        let quitItem = NSMenuItem(title: "退出 TouchMe", action: #selector(quitApp), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)

        return menu
    }

    // MARK: - Menu Actions

    @objc private func toggleVisibility() {
        state.isVisible.toggle()
        if state.isVisible {
            panel?.orderFrontRegardless()
        } else {
            speech.stop()
            panel?.orderOut(nil)
        }
        updateHitTestAndPointer(forcePointerPush: false)
        refreshStatusMenu()
    }

    @objc private func toggleClickThroughLock() {
        state.clickThroughLocked.toggle()
        updateHitTestAndPointer(forcePointerPush: false)
        refreshStatusMenu()
    }

    @objc private func selectPose(_ sender: NSMenuItem) {
        guard let raw = sender.representedObject as? String, let pose = CharacterPose(rawValue: raw) else { return }
        state.pose = pose
        syncAllSettingsToWeb()
        updateHitTestAndPointer(forcePointerPush: true)
        refreshStatusMenu()
        scheduleNextPoseSwitch(after: poseSwitchInterval)
        log("Manually switched pose to \(pose.rawValue)")
    }

    @objc private func toggleAutoPoseSwitch() {
        state.autoPoseSwitch.toggle()
        if state.autoPoseSwitch {
            scheduleNextPoseSwitch(after: poseSwitchInterval)
        } else {
            poseSwitchTimer?.invalidate()
            poseSwitchTimer = nil
        }
        refreshStatusMenu()
        log("Auto pose switch \(state.autoPoseSwitch ? "enabled (every \(Int(poseSwitchInterval))s)" : "disabled")")
    }

    private func scheduleNextPoseSwitch(after delay: TimeInterval) {
        poseSwitchTimer?.invalidate()
        poseSwitchTimer = nil
        guard state.autoPoseSwitch else { return }
        let timer = Timer(timeInterval: delay, repeats: false) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.performScheduledPoseSwitch()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        poseSwitchTimer = timer
    }

    private func performScheduledPoseSwitch() {
        guard state.autoPoseSwitch else { return }
        if !state.isVisible || !webReady || isPointerCaptured || isSpeaking {
            scheduleNextPoseSwitch(after: 10.0)
            return
        }
        state.pose = state.pose.nextPose()
        syncAllSettingsToWeb()
        updateHitTestAndPointer(forcePointerPush: true)
        refreshStatusMenu()
        log("Auto-switched pose to \(state.pose.rawValue)")
        scheduleNextPoseSwitch(after: poseSwitchInterval)
    }

    @objc private func selectSizePreset(_ sender: NSMenuItem) {
        guard let raw = sender.representedObject as? String, let preset = WindowSizePreset(rawValue: raw) else { return }
        state.sizePreset = preset
        if let panel = panel {
            panel.resizeKeepingBottomAnchor(to: preset.size)
            state.savedOrigin = panel.frame.origin
        }
        refreshStatusMenu()
    }

    @objc private func resetToBottomRight() {
        guard let panel = panel else { return }
        panel.moveToDefaultBottomRight()
        state.savedOrigin = panel.frame.origin
        if !state.isVisible {
            state.isVisible = true
            panel.orderFrontRegardless()
            refreshStatusMenu()
        }
    }

    @objc private func toggleAlwaysOnTop() {
        state.alwaysOnTop.toggle()
        panel?.applyAlwaysOnTop(state.alwaysOnTop)
        refreshStatusMenu()
    }

    @objc private func toggleFollowMouse() {
        state.followMouse.toggle()
        syncAllSettingsToWeb()
        if state.followMouse {
            updateHitTestAndPointer(forcePointerPush: true)
        }
        refreshStatusMenu()
    }

    @objc private func toggleAutoIdle() {
        state.autoIdle.toggle()
        syncAllSettingsToWeb()
        refreshStatusMenu()
    }

    @objc private func toggleMute() {
        state.muted.toggle()
        if state.muted {
            speech.stop()
        }
        syncAllSettingsToWeb()
        refreshStatusMenu()
    }

    @objc private func quitApp() {
        NSApp.terminate(nil)
    }

    // MARK: - Pointer Tracking & Pixel-Level Click-Through (30Hz, Zero Permissions Required)

    private func startPointerLoop() {
        pointerTimer?.invalidate()
        let timer = Timer(timeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            Task { @MainActor [weak self] in
                self?.updateHitTestAndPointer(forcePointerPush: false)
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        pointerTimer = timer
    }

    private func updateHitTestAndPointer(forcePointerPush: Bool) {
        guard let panel else { return }

        let mouse = NSEvent.mouseLocation
        let frame = panel.frame

        var pointerJS = hitTester.update(panel: panel, mouse: mouse,
                                         enabled: state.isVisible && webReady && !state.clickThroughLocked,
                                         dragging: isPointerCaptured) ?? ""
        defer { if webReady && !pointerJS.isEmpty { evalJS(pointerJS) } }

        guard state.isVisible, webReady, state.followMouse else { return }
        let movedDist = hypot(mouse.x - lastPointerSent.x, mouse.y - lastPointerSent.y)
        guard forcePointerPush || frame != lastPointerFrame || movedDist >= 1.5 else { return }
        lastPointerSent = mouse
        lastPointerFrame = frame

        let headRatio = state.pose.headCenterRatio
        let headCenterX = frame.minX + frame.width * headRatio.x
        let headCenterY = frame.minY + frame.height * headRatio.y
        let scaleX = max(frame.width * 1.15, 420.0)
        let scaleY = max(frame.height * 0.75, 420.0)

        let nx = tanh((mouse.x - headCenterX) / scaleX) * 1.15
        let ny = -tanh((mouse.y - headCenterY) / scaleY) * 1.15
        pointerJS += String(format: "window.touchMeBridge.setGlobalPointer(%.4f, %.4f);", nx, ny)
    }

    // MARK: - JS Bridge

    private func handleBridgeMessage(_ payload: [String: Any]) {
        guard let type = payload["type"] as? String else { return }
        switch type {
        case "contextLost":
            webReady = false
            updateHitTestAndPointer(forcePointerPush: true)
            log("WebGL context lost")
        case "ready":
            webReady = true
            let texCount = payload["textureCount"] as? Int ?? 27
            log("WebGL stage ready (\(texCount) textures loaded, pose=\(state.pose.rawValue), autoPoseSwitch=\(state.autoPoseSwitch))")
            syncAllSettingsToWeb()
            updateHitTestAndPointer(forcePointerPush: true)
        case "hit":
            if let panel, let revision = payload["revision"] as? Int, let opaque = payload["opaque"] as? Bool {
                hitTester.receive(panel: panel, revision: revision, opaque: opaque)
            }
        case "speak":
            if let text = payload["text"] as? String, let id = payload["id"] as? Int, !state.muted {
                let voiceKey = payload["voiceKey"] as? String
                log("Speak[\(voiceKey ?? "tts")]: \(text)")
                speech.speak(text, id: id, voiceKey: voiceKey)
            }
        case "stopSpeak":
            isSpeaking = false
            speech.stop()
        case "tap":
            let zone = payload["zone"] as? String ?? "unknown"
            log("Tap hit zone=\(zone) u=\(payload["u"] ?? "?") v=\(payload["v"] ?? "?")")
        case "error":
            let msg = payload["message"] as? String ?? "unknown"
            log("JS ERROR: \(msg)")
        default:
            break
        }
    }

    private func syncAllSettingsToWeb() {
        guard webReady else { return }
        let js = """
        if (window.touchMeBridge) {
          window.touchMeBridge.setPose("\(state.pose.rawValue)");
          window.touchMeBridge.setFollowMouse(\(state.followMouse ? "true" : "false"));
          window.touchMeBridge.setAutoIdle(\(state.autoIdle ? "true" : "false"));
          window.touchMeBridge.setMuted(\(state.muted ? "true" : "false"));
        }
        """
        evalJS(js)
    }

    private func evalJS(_ script: String) {
        webView?.evaluateJavaScript(script, completionHandler: nil)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        log("WebView didFinish navigation: \(webView.url?.absoluteString ?? "nil")")
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        log("WebView didFail: \(error.localizedDescription)")
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        log("WebView didFailProvisionalNavigation: \(error.localizedDescription)")
    }

    // MARK: - Lightweight Runtime Log

    private func resetLog() {
        try? "".write(to: logURL, atomically: true, encoding: .utf8)
    }

    private func log(_ line: String) {
        let entry = "[\(ISO8601DateFormatter().string(from: Date()))] \(line)\n"
        if let data = entry.data(using: .utf8) {
            if FileManager.default.fileExists(atPath: logURL.path),
               let handle = try? FileHandle(forWritingTo: logURL) {
                _ = try? handle.seekToEnd()
                try? handle.write(contentsOf: data)
                try? handle.close()
            } else {
                try? data.write(to: logURL)
            }
        }
    }
}
