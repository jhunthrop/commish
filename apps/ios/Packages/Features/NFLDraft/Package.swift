// swift-tools-version: 6.3
// The NFL mock draft (the web's /nfl-draft, Lane 314, at 390): the setup with the teams the member runs,
// the rounds and the computer's speed; the current order with its fallbacks; the room with the pick on
// the clock, the team's needs and cap room, the computer's offers, the picks so far and the board; the
// trade sheet, two columns with the preview's legality and neutral balance and the answer only on send;
// and the grades. Its snapshots, both themes at two phone sizes, are the mock.
import PackageDescription

let package = Package(
    name: "NFLDraft",
    platforms: [.iOS("17.4"), .macOS(.v14)],
    products: [.library(name: "NFLDraft", targets: ["NFLDraft"])],
    dependencies: [
        .package(path: "../../CommishCore"),
        .package(path: "../../CommishDesign"),
        .package(path: "../../CommishAPI"),
    ],
    targets: [
        .target(
            name: "NFLDraft",
            dependencies: [
                .product(name: "CommishAPI", package: "CommishAPI"),
                .product(name: "CommishCore", package: "CommishCore"),
                .product(name: "CommishDesign", package: "CommishDesign"),
            ]
        ),
        .testTarget(
            name: "NFLDraftTests",
            dependencies: [
                "NFLDraft",
                .product(name: "CommishAPI", package: "CommishAPI"),
                .product(name: "RunFixtures", package: "CommishAPI"),
                .product(name: "CommishSnapshotSupport", package: "CommishDesign"),
            ],
            exclude: ["__Snapshots__"]
        ),
    ],
    swiftLanguageModes: [.v6]
)
