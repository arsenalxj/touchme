import Foundation
import WebKit

final class ResourceSchemeHandler: NSObject, WKURLSchemeHandler, @unchecked Sendable {
    static let scheme = "touchme"

    let stageHTMLURL: URL
    let partsDirectoryURL: URL

    init(stageHTMLURL: URL, partsDirectoryURL: URL) {
        self.stageHTMLURL = stageHTMLURL
        self.partsDirectoryURL = partsDirectoryURL
        super.init()
    }

    static func resolveResourceURLs() -> (stageHTML: URL, partsDir: URL)? {
        func resources(htmlDirectory: URL, partsParent: URL) -> (URL, URL)? {
            let html = htmlDirectory.appendingPathComponent("stage.html")
            let parts = partsParent.appendingPathComponent("parts", isDirectory: true)
            var isDirectory: ObjCBool = false
            let fm = FileManager.default
            guard fm.fileExists(atPath: html.path, isDirectory: &isDirectory), !isDirectory.boolValue,
                  fm.fileExists(atPath: parts.path, isDirectory: &isDirectory), isDirectory.boolValue else { return nil }
            return (html, parts)
        }

        if Bundle.main.bundleURL.pathExtension == "app" {
            return Bundle.main.resourceURL.flatMap { resources(htmlDirectory: $0, partsParent: $0) }
        }

        func developmentResources(in package: URL) -> (URL, URL)? {
            resources(htmlDirectory: package.appendingPathComponent("Resources"), partsParent: package.deletingLastPathComponent())
        }

        // SwiftPM puts the executable under <package>/.build/<platform>/<configuration>.
        if var directory = Bundle.main.executableURL?.resolvingSymlinksInPath().deletingLastPathComponent() {
            while directory.pathComponents.count > 1 {
                if directory.lastPathComponent == ".build",
                   let found = developmentResources(in: directory.deletingLastPathComponent()) { return found }
                directory.deleteLastPathComponent()
            }
        }
        let cwd = URL(fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true)
        return developmentResources(in: cwd) ?? developmentResources(in: cwd.appendingPathComponent("desktop"))
    }

    func webView(_ webView: WKWebView, start urlSchemeTask: any WKURLSchemeTask) {
        guard let url = urlSchemeTask.request.url else {
            urlSchemeTask.didFailWithError(URLError(.badURL))
            return
        }

        let path = url.path

        let targetURL: URL
        let mimeType: String

        if path == "/" || path == "/stage.html" {
            targetURL = stageHTMLURL
            mimeType = "text/html; charset=utf-8"
        } else if path.hasPrefix("/parts/") {
            let relPath = String(path.dropFirst("/parts/".count))
            let components = relPath.split(separator: "/")
            guard !relPath.isEmpty,
                  !relPath.contains(".."),
                  !relPath.contains("\\"),
                  !components.isEmpty,
                  components.allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." }) else {
                urlSchemeTask.didFailWithError(URLError(.fileDoesNotExist))
                return
            }
            targetURL = partsDirectoryURL.appendingPathComponent(relPath)
            switch targetURL.pathExtension.lowercased() {
            case "mp3":
                mimeType = "audio/mpeg"
            case "m4a":
                mimeType = "audio/mp4"
            case "wav":
                mimeType = "audio/wav"
            case "json":
                mimeType = "application/json; charset=utf-8"
            default:
                mimeType = "image/png"
            }
        } else {
            urlSchemeTask.didFailWithError(URLError(.fileDoesNotExist))
            return
        }

        do {
            let data = try Data(contentsOf: targetURL)
            let headers: [String: String] = [
                "Content-Type": mimeType,
                "Content-Length": "\(data.count)",
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "no-cache"
            ]
            let response = HTTPURLResponse(
                url: url,
                statusCode: 200,
                httpVersion: "HTTP/1.1",
                headerFields: headers
            ) ?? URLResponse(
                url: url,
                mimeType: mimeType,
                expectedContentLength: data.count,
                textEncodingName: mimeType.contains("html") ? "utf-8" : nil
            )
            urlSchemeTask.didReceive(response)
            urlSchemeTask.didReceive(data)
            urlSchemeTask.didFinish()
        } catch {
            urlSchemeTask.didFailWithError(error)
        }
    }

    func webView(_ webView: WKWebView, stop urlSchemeTask: any WKURLSchemeTask) {}
}
