// swift-tools-version: 5.9
// Local copy of the official LiteRT-LM Swift package (github.com/google-ai-edge/LiteRT-LM, tag v0.20.1).
// Why local: SPM clones the whole upstream repo (multi-GB, Git LFS) and the clone times out. Here the Swift
// wrapper sources are copied verbatim from swift/ at v0.20.1 (Apache 2.0, see LICENSE) and the prebuilt
// xcframeworks are fetched straight from the v0.20.1 GitHub release by URL and checksum, as upstream does.
import PackageDescription

let package = Package(
  name: "LiteRTLM",
  platforms: [.iOS(.v15), .macOS(.v12)],
  products: [.library(name: "LiteRTLM", targets: ["LiteRTLM"])],
  targets: [
    .binaryTarget(
      name: "CLiteRTLM",
      url: "https://github.com/google-ai-edge/LiteRT-LM/releases/download/v0.20.1/CLiteRTLM.xcframework.zip",
      checksum: "f7f688d9e76d3648a947f1fa750b4435798fedb6aa15d02df617ead4ef5c9d28"
    ),
    .binaryTarget(
      name: "CLiteRTLM_mac",
      url: "https://github.com/google-ai-edge/LiteRT-LM/releases/download/v0.20.1/CLiteRTLM_mac.xcframework.zip",
      checksum: "218b155de9ec297c208033d53644250f535daba7f2338e7830eac4f7c8315095"
    ),
    .target(
      name: "LiteRTLM",
      dependencies: [
        .target(name: "CLiteRTLM", condition: .when(platforms: [.iOS])),
        .target(name: "CLiteRTLM_mac", condition: .when(platforms: [.macOS])),
      ]
    ),
  ]
)
