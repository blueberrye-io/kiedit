// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "KiEditCore",
    platforms: [.macOS(.v13), .iOS(.v16)],
    products: [.library(name: "KiEditCore", targets: ["KiEditCore"])],
    targets: [
        .target(name: "CKiEdit"),
        .target(name: "KiEditCore", dependencies: ["CKiEdit"],
                resources: [.copy("Resources/library.json")]),
        .testTarget(name: "KiEditCoreTests", dependencies: ["KiEditCore"],
                    path: "SwiftTests", resources: [.copy("golden.json")]),
    ]
)
