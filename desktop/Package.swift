// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "TouchMe",
    platforms: [
        .macOS(.v13)
    ],
    products: [
        .executable(name: "TouchMe", targets: ["TouchMe"])
    ],
    targets: [
        .executableTarget(
            name: "TouchMe",
            path: "Sources/TouchMe",
            linkerSettings: [
                .linkedFramework("AppKit"),
                .linkedFramework("WebKit"),
                .linkedFramework("AVFoundation")
            ]
        )
    ]
)
