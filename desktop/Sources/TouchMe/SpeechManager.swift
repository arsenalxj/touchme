import AVFoundation
import Foundation

@MainActor
final class SpeechManager: NSObject {
    var onStart: ((Int) -> Void)?
    var onProgress: ((Int, Int) -> Void)?
    var onFinish: ((Int) -> Void)?

    private let synthesizer = AVSpeechSynthesizer()
    private let preferredVoice: AVSpeechSynthesisVoice?
    private var current: (utterance: AVSpeechUtterance, id: Int)?

    override init() {
        self.preferredVoice = Self.selectBestChineseFemaleVoice()
        super.init()
        self.synthesizer.delegate = self
    }

    var selectedVoiceDescription: String {
        guard let v = preferredVoice else { return "system-default" }
        return "\(v.name) (\(v.language), q=\(v.quality.rawValue))"
    }

    func speak(_ text: String, id: Int) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }

        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }

        let utterance = AVSpeechUtterance(string: clean)
        utterance.voice = preferredVoice ?? AVSpeechSynthesisVoice(language: "zh-CN")
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate * 0.92
        utterance.pitchMultiplier = 0.94
        utterance.volume = 0.95
        utterance.preUtteranceDelay = 0.02
        utterance.postUtteranceDelay = 0.08
        current = (utterance, id)
        synthesizer.speak(utterance)
    }

    func stop() {
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
    }

    private static func selectBestChineseFemaleVoice() -> AVSpeechSynthesisVoice? {
        let zhVoices = AVSpeechSynthesisVoice.speechVoices().filter {
            $0.language.lowercased().hasPrefix("zh")
        }
        guard !zhVoices.isEmpty else {
            return AVSpeechSynthesisVoice(language: "zh-CN")
        }

        let femaleKeywords = ["tingting", "mei-jia", "meijia", "sinji", "lili", "yating", "xiaoxiao", "yu-shu", "yushu"]

        func score(_ v: AVSpeechSynthesisVoice) -> Int {
            var s = 0
            let lang = v.language.lowercased()
            let name = v.name.lowercased()
            if lang == "zh-cn" || lang == "zh_cn" { s += 50 }
            else if lang.hasPrefix("zh-hans") { s += 40 }
            else { s += 15 }

            if femaleKeywords.contains(where: { name.contains($0) }) { s += 35 }
            if v.gender == .female { s += 25 }
            if v.gender == .male { s -= 40 }

            switch v.quality {
            case .premium: s += 30
            case .enhanced: s += 20
            default: break
            }
            return s
        }

        return zhVoices.max(by: { score($0) < score($1) })
    }
}

extension SpeechManager: AVSpeechSynthesizerDelegate {
    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        whenCurrent(utterance) { manager, id in manager.onStart?(id) }
    }

    nonisolated func speechSynthesizer(
        _ synthesizer: AVSpeechSynthesizer,
        willSpeakRangeOfSpeechString characterRange: NSRange,
        utterance: AVSpeechUtterance
    ) {
        let loc = characterRange.location
        whenCurrent(utterance) { manager, id in manager.onProgress?(id, loc) }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        finish(utterance)
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        finish(utterance)
    }

    private nonisolated func finish(_ utterance: AVSpeechUtterance) {
        whenCurrent(utterance) { manager, id in
            manager.current = nil
            manager.onFinish?(id)
        }
    }

    private nonisolated func whenCurrent(_ utterance: AVSpeechUtterance, perform: @escaping @MainActor (SpeechManager, Int) -> Void) {
        // Retain across the actor hop for identity comparison only; never access its mutable properties.
        nonisolated(unsafe) let identity = utterance
        Task { @MainActor [weak self] in
            guard let self, let current, current.utterance === identity else { return }
            perform(self, current.id)
        }
    }
}
