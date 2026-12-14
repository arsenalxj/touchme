import AppKit
import Foundation

enum CharacterPose: String, CaseIterable {
    case crossed
    case sitting
    case purpleSofa = "purple_sofa"
    case purpleKneel = "purple_kneel"
    case purpleFloor = "purple_floor"

    var title: String {
        switch self {
        case .crossed: return "抱胸站姿"
        case .sitting: return "高管坐姿"
        case .purpleSofa: return "紫裙靠沙发"
        case .purpleKneel: return "紫裙跪地"
        case .purpleFloor: return "紫裙坐地"
        }
    }

    var headCenterRatio: (x: CGFloat, y: CGFloat) {
        switch self {
        case .crossed: return (0.50, 0.83)
        case .sitting: return (0.677, 0.76)
        case .purpleSofa: return (0.241, 0.67)
        case .purpleKneel: return (0.514, 0.783)
        case .purpleFloor: return (0.361, 0.783)
        }
    }

    func nextPose() -> CharacterPose {
        let all = CharacterPose.allCases
        guard let idx = all.firstIndex(of: self) else { return .crossed }
        return all[(idx + 1) % all.count]
    }
}

enum WindowSizePreset: String, CaseIterable {
    case small
    case medium
    case large

    var title: String {
        switch self {
        case .small: return "小号（260×460）"
        case .medium: return "中号（340×600）"
        case .large: return "大号（420×740）"
        }
    }

    var size: CGSize {
        switch self {
        case .small: return CGSize(width: 260, height: 460)
        case .medium: return CGSize(width: 340, height: 600)
        case .large: return CGSize(width: 420, height: 740)
        }
    }
}

@MainActor
final class AppState {
    private enum Keys {
        static let pose = "touchme.pose"
        static let autoPoseSwitch = "touchme.autoPoseSwitch"
        static let sizePreset = "touchme.sizePreset"
        static let alwaysOnTop = "touchme.alwaysOnTop"
        static let clickThroughLocked = "touchme.clickThroughLocked"
        static let followMouse = "touchme.followMouse"
        static let autoIdle = "touchme.autoIdle"
        static let muted = "touchme.muted"
        static let windowX = "touchme.windowX"
        static let windowY = "touchme.windowY"
        static let hasSavedOrigin = "touchme.hasSavedOrigin"
    }

    private let defaults = UserDefaults.standard

    var isVisible: Bool = true

    var pose: CharacterPose {
        didSet { defaults.set(pose.rawValue, forKey: Keys.pose) }
    }

    var autoPoseSwitch: Bool {
        didSet { defaults.set(autoPoseSwitch, forKey: Keys.autoPoseSwitch) }
    }

    var sizePreset: WindowSizePreset {
        didSet { defaults.set(sizePreset.rawValue, forKey: Keys.sizePreset) }
    }

    var alwaysOnTop: Bool {
        didSet { defaults.set(alwaysOnTop, forKey: Keys.alwaysOnTop) }
    }

    var clickThroughLocked: Bool {
        didSet { defaults.set(clickThroughLocked, forKey: Keys.clickThroughLocked) }
    }

    var followMouse: Bool {
        didSet { defaults.set(followMouse, forKey: Keys.followMouse) }
    }

    var autoIdle: Bool {
        didSet { defaults.set(autoIdle, forKey: Keys.autoIdle) }
    }

    var muted: Bool {
        didSet { defaults.set(muted, forKey: Keys.muted) }
    }

    var savedOrigin: CGPoint? {
        get {
            guard defaults.bool(forKey: Keys.hasSavedOrigin) else { return nil }
            return CGPoint(
                x: defaults.double(forKey: Keys.windowX),
                y: defaults.double(forKey: Keys.windowY)
            )
        }
        set {
            if let pt = newValue {
                defaults.set(true, forKey: Keys.hasSavedOrigin)
                defaults.set(Double(pt.x), forKey: Keys.windowX)
                defaults.set(Double(pt.y), forKey: Keys.windowY)
            } else {
                defaults.set(false, forKey: Keys.hasSavedOrigin)
            }
        }
    }

    init() {
        self.pose = CharacterPose(rawValue: defaults.string(forKey: Keys.pose) ?? "") ?? .crossed
        self.autoPoseSwitch = defaults.object(forKey: Keys.autoPoseSwitch) as? Bool ?? true
        self.sizePreset = WindowSizePreset(rawValue: defaults.string(forKey: Keys.sizePreset) ?? "") ?? .medium
        self.alwaysOnTop = defaults.object(forKey: Keys.alwaysOnTop) as? Bool ?? true
        self.clickThroughLocked = defaults.object(forKey: Keys.clickThroughLocked) as? Bool ?? false
        self.followMouse = defaults.object(forKey: Keys.followMouse) as? Bool ?? true
        self.autoIdle = defaults.object(forKey: Keys.autoIdle) as? Bool ?? true
        self.muted = defaults.object(forKey: Keys.muted) as? Bool ?? false
    }
}
