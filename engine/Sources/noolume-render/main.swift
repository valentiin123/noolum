import Foundation
import Metal
import NoolumeEngine

// noolume-render <shaders.metallib> <output directory> [village.nvil] [nature.nnat]
let arguments = CommandLine.arguments
guard arguments.count >= 3, let device = MTLCreateSystemDefaultDevice() else {
    print("usage: noolume-render <metallib> <out> [village]  (needs a Metal device)")
    exit(1)
}
let out = URL(fileURLWithPath: arguments[2], isDirectory: true)
try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
let library = try device.makeLibrary(URL: URL(fileURLWithPath: arguments[1]))

func renderer(_ settings: String) throws -> Renderer {
    try Renderer(device: device, library: library, settings: settings,
                 village: arguments.count > 3 ? URL(fileURLWithPath: arguments[3]) : nil,
                 nature: arguments.count > 4 ? URL(fileURLWithPath: arguments[4]) : nil)
}

func shot(_ r: Renderer, _ name: String, _ width: Int, _ height: Int, _ view: String) throws {
    let start = Date()
    let (image, info, gpu) = try r.still(width: width, height: height, at: Renderer.views[view]!)
    print(String(format: "%@ %dx%d render=%dx%d triangles=%d wall_ms=%.1f gpu_ms=%.2f", name, width, height,
                 info.renderWidth, info.renderHeight, info.triangles, -start.timeIntervalSinceNow * 1000, gpu))
    try image.writePNG(to: out.appendingPathComponent("\(name).png"))
}

// The launch image is wider than any screen: aspect fill then crops the sides,
// exactly as the camera (fixed vertical field of view) does. Full resolution.
let best = try renderer("mode = msaa\nrender_scale = 1")
for (name, value) in best.setupPhases { print(String(format: "setup %@ %.1f ms", name, value)) }
try shot(best, "launch", 2532, 1170, "village")
try shot(best, "icon", 1024, 1024, "tree")
for view in Renderer.views.keys.sorted() { try shot(best, "view-\(view)", 1688, 780, view) }
try shot(best, "view-ipad", 1180, 820, "village")
// The same two views at noon, at the dusk the game opens on, and at midnight.
for (name, hour) in [("jour", 12), ("crepuscule", -1), ("nuit", 0)] {
    let r = try renderer("mode = msaa\nrender_scale = 1\nstart_hour = \(hour)\nday_minutes = 0")
    for view in ["village", "square"] { try shot(r, "heure-\(name)-\(view)", 1688, 780, view) }
}
// Close looks for review: the villagers from both sides, each room, the west wood.
let looks: [(String, Float, Float, Float, Float)] = [
    ("habitant-facteur-a", -9.55, 35.05, 0.0, -0.2),
    ("habitant-facteur-b", -10.95, 31.85, 3.14, -0.2),
    ("habitant-boulangere-a", -12.95, 41.35, 0.0, -0.2),
    ("habitant-boulangere-b", -14.35, 38.15, 3.14, -0.2),
    ("habitant-jardinier-a", -4.75, 45.15, 0.0, -0.2),
    ("habitant-jardinier-b", -6.15, 41.95, 3.14, -0.2),
    ("habitant-meunier-a", -19.35, 44.15, 0.0, -0.2),
    ("habitant-meunier-b", -20.75, 40.95, 3.14, -0.2),
    ("habitant-pecheur-a", -19.85, 36.85, 0.0, -0.2),
    ("habitant-pecheur-b", -21.25, 33.65, 3.14, -0.2),
    ("habitant-lavandiere-a", -21.95, 40.35, 0.0, -0.2),
    ("habitant-lavandiere-b", -23.35, 37.15, 3.14, -0.2),
    ("habitant-allumeur-a", -16.65, 26.55, 0.0, -0.2),
    ("habitant-allumeur-b", -18.05, 23.35, 3.14, -0.2),
    ("habitant-balayeur-a", -10.75, 24.55, 0.0, -0.2),
    ("habitant-balayeur-b", -12.15, 21.35, 3.14, -0.2),
    ("habitant-horlogere-a", -11.15, 18.35, 0.0, -0.2),
    ("habitant-horlogere-b", -12.55, 15.15, 3.14, -0.2),
    ("piece-00", -15.7, 42.0, 0.0, -0.35),
    ("piece-01", -8.4, 42.4, 1.57, -0.35),
    ("piece-02", -15.5, 47.6, 0.0, -0.35),
    ("piece-03", -7.7, 47.4, 1.57, -0.35),
    ("piece-04", -16, 32.7, 0.0, -0.35),
    ("piece-05", -8.5, 33.2, 1.57, -0.35),
    ("piece-06", -1.4, 24.8, 0.0, -0.35),
    ("piece-07", -2.4, 31.6, 1.57, -0.35),
    ("piece-08", -20, 30.7, 0.0, -0.35),
    ("piece-09", -24.9, 30.9, 1.57, -0.35),
    ("piece-10", -20.3, 22.1, 0.0, -0.35),
    ("piece-11", -25.4, 21.8, 1.57, -0.35),
    ("piece-12", -31, 26.6, 0.0, -0.35),
    ("piece-13", -18.9, 14.6, 1.57, -0.35),
    ("piece-14", -13.9, 13.2, 0.0, -0.35),
    ("piece-15", -5.4, 15, 1.57, -0.35),
    ("piece-16", -25.2, 40.7, 0.0, -0.35),
    ("piece-17", 0.4, 43.6, 1.57, -0.35),
    ("piece-18", -9.6, 14.6, 0.0, -0.35),
    ("foret-lisiere", -48, 16, -1.55, -0.12),
    ("foret-sentier", -60, 12, -1.0, -0.12),
    ("foret-sentier2", -70, 6, -1.15, -0.12),
    ("foret-clairiere", -82, -1, -1.6, -0.12),
    ("foret-fond", -100, -9, -1.0, -0.12),
    ("foret-lapins", -66, 36.5, 0.0, -0.12),
    ("foret-chevreuil", -82, -1, -1.57, -0.12),
    ("foret-chevreuil2", -102, 22, -1.57, -0.12),
]
for (name, x, z, yaw, pitch) in looks {
    let (image, _, _) = try best.still(width: 1266, height: 585, at: (x, z, yaw, pitch))
    try image.writePNG(to: out.appendingPathComponent("look-\(name).png"))
}
// The curves side by side, on the same frames.
for curve in ToneCurve.allCases {
    best.tone = curve
    for view in ["square", "tree", "village", "inn"] {
        try shot(best, "tone-\(curve.rawValue)-\(view)", 844, 390, view)
    }
}
best.tone = .neutral
// Old and new nature on the same frames.
for view in ["square", "tree", "start", "grove", "close", "village"] {
    best.nature = false
    try shot(best, "old-\(view)", 844, 390, view)
    best.nature = true
    try shot(best, "new-\(view)", 844, 390, view)
}
print("passes: \(best.passReport)")
// Pompli up close, to hold against the validated renders: the camera turns
// round him, then he jumps, walks and runs. Narrow field of view as a zoom.
do {
    let r = try renderer("mode = msaa\nrender_scale = 1\nfov = 30")
    let folder = out.appendingPathComponent("pompli")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    _ = try r.still(width: 422, height: 196, at: (-11, 33, 0.25, -0.42))
    func play(_ frames: Int, stick: SIMD2<Float> = .zero, look: Float = 0, jump: Int = 0,
              shots: [Int: String] = [:]) throws {
        for i in 1...frames {
            try autoreleasepool {
                var input = FrameInput()
                input.dt = 1.0 / 60
                input.stick = stick
                input.look = SIMD2(look, 0)
                input.jump = i <= jump
                let name = shots[i]
                let (image, _, _) = try r.render(width: name == nil ? 422 : 1688, height: name == nil ? 196 : 780, input: input)
                if let name { try image.writePNG(to: folder.appendingPathComponent("\(name).png")) }
            }
        }
    }
    let eighth = Float.pi / 4 / 30
    try play(90, shots: [90: "dos"])
    for name in ["trois-quarts-dos", "profil", "trois-quarts", "face"] {
        try play(30, look: eighth)
        try play(20, shots: [20: name])
    }
    try play(70, jump: 14, shots: [3: "saut-1", 10: "saut-2", 18: "saut-3", 28: "saut-4", 36: "saut-5", 44: "saut-6"])
    try play(60, stick: SIMD2(0.45, 0), shots: [36: "marche-1", 43: "marche-2", 50: "marche-3"])
    try play(60)
    try play(60, stick: SIMD2(-1, 0), shots: [36: "course-1", 41: "course-2", 46: "course-3"])
}
// Same picture as the phone would compute it, by mode and tier.
for (mode, name) in [("msaa", "msaa"), ("spatial", "spatial")] {
    try shot(try renderer("mode = \(mode)"), "mode-\(name)", 2532, 1170, "village")
}
for (tier, name) in [("0.5", "05"), ("1.5", "15")] {
    try shot(try renderer("triangles = \(tier)"), "tier-\(name)", 1688, 780, "village")
}

// Swimming: from the west shore into the lake, then under and back up.
do {
    let r = try renderer("mode = msaa\nrender_scale = 1")
    let folder = out.appendingPathComponent("nage")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    _ = try r.still(width: 422, height: 196, at: (0, -48, Float.pi / 2, -0.2))
    func play(_ frames: Int, forward: Float, dive: Float = 0, name: String) throws {
        for i in 1...frames {
            try autoreleasepool {
                var input = FrameInput()
                input.dt = 1.0 / 60
                input.stick = SIMD2(0, forward)
                input.dive = dive
                let last = i == frames
                let (image, info, _) = try r.render(width: last ? 1688 : 422, height: last ? 780 : 196, input: input)
                if last {
                    try image.writePNG(to: folder.appendingPathComponent("\(name).png"))
                    print("nage \(name): swim \(info.swim)")
                }
            }
        }
    }
    try play(360, forward: 1, name: "1-bord")
    try play(420, forward: 1, name: "2-surface")
    try play(100, forward: 0.4, dive: -1, name: "3-plongee")
    try play(140, forward: 0, dive: 1, name: "4-remontee")
}

print(try renderer("mode = msaa\nrender_scale = 0.7").walk(frames: 900, width: 844, height: 390))
