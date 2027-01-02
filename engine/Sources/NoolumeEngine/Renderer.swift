import CNoolumeCore
import Foundation
import Metal
import simd

public struct EngineError: Error, CustomStringConvertible {
    public let description: String
    public init(_ description: String) { self.description = description }
}

/// What the player and the device ask of one frame.
public struct FrameInput {
    public var dt: Float = 0
    public var stick = SIMD2<Float>(0, 0)
    public var look = SIMD2<Float>(0, 0)
    public var thermal: UInt32 = 0
    public var touched = false
    public var jump = false
    public init() {}
}

/// What was drawn.
public struct FrameInfo {
    public var mode = DisplayMode.msaa
    public var tier: UInt32 = 0
    public var renderWidth = 0
    public var renderHeight = 0
    public var fps = 60
    public var triangles = 0
    public var built: UInt32 = 0
    /// Terrain nodes meshed, grass cells taken in, render targets remade.
    public var nodes = 0, sown = 0
    public var remade = false
    /// Targets or history were rebuilt: the frame time is not representative.
    public var reset = false
    public var jitter = SIMD2<Float>(0, 0)
    /// Where the CPU time of the frame went, milliseconds.
    public var planMs = 0.0, groundMs = 0.0, grassMs = 0.0
    /// Wait for the GPU, targets and pipelines, cast, MetalFX encoding.
    public var gpuWaitMs = 0.0, targetsMs = 0.0, castMs = 0.0, scalerMs = 0.0
}

/// Raised on the completion thread, read on the drawing one.
private final class Flag: @unchecked Sendable {
    private let lock = NSLock()
    private var raised = false
    func set() { lock.lock(); raised = true; lock.unlock() }
    func take() -> Bool {
        lock.lock()
        defer { raised = false; lock.unlock() }
        return raised
    }
}

private struct GrassParams {
    var width, segments, reach, count: Float
}

/// Bytes of `BladeState` in the shaders.
private let bladeStateStride = 56

/// Draws the world of `core/` into any colour texture: the screen in the app,
/// an off-screen texture in tests. Not thread safe: one thread drives it.
public final class Renderer {
    public static let targetFormat = MTLPixelFormat.bgra8Unorm_srgb
    static let sceneFormat = MTLPixelFormat.rgba16Float
    static let shadowSize = 2048
    /// Wider than it shows, at the texel size of `shadowSize`.
    static let nearShadowSize = 2560
    static let inFlight = 3

    public let device: MTLDevice
    /// The core. Used for settings, measurements and reports.
    public let game: OpaquePointer
    /// Waits for every missing piece of the world (tests and launch image).
    public var blocking = false
    /// Tests: draw the temporal passes (jitter, motion) even without MetalFX.
    var forceTemporalPath = false
    /// Tests: phase of the hand-over pattern where there is no temporal jitter.
    var ditherPhase: Float = 0

    private let library: MTLLibrary
    private let queue: MTLCommandQueue
    private struct Pipelines {
        let ground, grass, plant, plantSolid, water, sky: MTLRenderPipelineState
        let village, villageFade, villageLeaf, villageWater, smoke: MTLRenderPipelineState
        /// Nil with the shaders of older builds, compared with in the tests.
        let footprint, drop: MTLRenderPipelineState?
        let natureSolid, natureFade, natureLeaf, impostor, halo: MTLRenderPipelineState
    }
    private var pipelines: [Int: Pipelines] = [:]
    private let groundShadow, plantShadow, screen: MTLRenderPipelineState
    private let writeDepth, skyDepth, waterDepth, shadowDepth: MTLDepthStencilState
    private let shadowNear, shadowFar, noise, sky: MTLTexture
    private let skyCycle: SkyCycle
    /// Moving casters, redrawn every frame (docs/tech/ombres-mobiles.md).
    private let shadowMoving: MTLTexture
    private let nodeIndices: MTLBuffer
    private let nodeIndexCount: Int
    private let plants: Plants
    private let nodeCache: NodeCache
    private let grassCache: GrassCache
    /// Per-blade work of the frame (nil with the shaders of older builds).
    private var grassPrepare: MTLComputePipelineState?
    private var grassCulls = false
    /// Lists the blades in view in their own order (nil with older shaders).
    private var grassOrder: (offsets: MTLComputePipelineState, list: MTLComputePipelineState)?
    private var bladeWords = [MTLBuffer?](repeating: nil, count: inFlight)
    var orderedGrass = true   // temporary: proof
    private var lastGrassSlot = 0
    private var bladeStates = [MTLBuffer?](repeating: nil, count: inFlight)
    /// Triangles of the scene pass by family: ground, grass, village, plants, scanned.
    private var load = [Int](repeating: 0, count: 5)
    private var grassVertices = 0
    /// Per slot: the blades in view of each cell, and its indirect draw, whose
    /// instance count the culling pass fills.
    private var bladeLists = [MTLBuffer?](repeating: nil, count: inFlight)
    private var grassArgs = [MTLBuffer?](repeating: nil, count: inFlight)
    private var grassCells = [Int](repeating: 0, count: inFlight)
    private var instanceBuffers = [MTLBuffer?](repeating: nil, count: inFlight)
    /// Grass cells of the frame; the storage is kept from one frame to the next.
    private var grassList: [(buffer: MTLBuffer, params: GrassParams, states: Int)] = []
    private let semaphore = DispatchSemaphore(value: inFlight)
    private var targets: Targets?
    /// Size of the last image drawn into, for the memory report.
    private var outputBytes = 0
    /// The first targets, made beside the loading; read after `group`.
    private final class Early {
        let group = DispatchGroup()
        var targets: Targets?
        var ms = 0.0
    }
    private var early: Early?
    private let village: Village?
    private let contact: ContactMap
    private let characters: Characters?
    private let pompli: Pompli?
    private let villageShadow, villageLeafShadow: MTLRenderPipelineState
    private var villageBuffers = [MTLBuffer?](repeating: nil, count: inFlight)
    private let scanned: Nature?
    private let natureShadow, natureLeafShadow: MTLRenderPipelineState
    /// Dithered casters: plants, scanned meshes, scanned cut-outs.
    private let fadeShadows: (MTLRenderPipelineState, MTLRenderPipelineState, MTLRenderPipelineState)
    /// Photoscanned nature, or the procedural one it replaces.
    public var nature: Bool {
        didSet {
            noolume_set_nature(game, nature ? 1 : 0)
            resetPassTimes()
        }
    }
    public var hasNature: Bool { scanned != nil }
    /// Lamps and their glows; off only to measure what they cost.
    /// The pipeline without discard for whole plants; off to measure on the
    /// device what it saves (same picture). Non compilé.
    public var solidPlants = true {
        didSet { resetPassTimes() }
    }
    /// Plant triangles of the last frame drawn without discard.
    private var solidTriangles = 0
    /// Trial: MetalFX temporal with a fixed exposure instead of its automatic one.
    public var fixedExposure = false
    public var lamps = true {
        didSet { resetPassTimes() }
    }
    public var natureSummary: String {
        nature ? "nature nouvelle : \(noolume_nature_triangles(game) / 1000) k triangles à l'écran, \(noolume_green_vertices(game) / 1000) k sommets de végétation"
            : "nature ancienne, \(noolume_green_vertices(game) / 1000) k sommets de végétation"
    }
    /// Back faces of the closed scanned meshes are not rasterised (tests compare).
    var cullsBackFaces = true
    /// Scene pass: what never discards first, what may discard after, so that
    /// hidden surfaces go unshaded. Off only for the test that compares both.
    /// Per frame: one more pass over the plant draws, no allocation.
    var sortedByVisibility = true
    /// Set by a command buffer the GPU rejected.
    private let lost = Flag()
    private var temporalBroken = false
    private var frameNumber = 0
    private var timer: PassTimer?
    private var tables: [ToneCurve: MTLTexture] = [:]
    /// Curve of the final pass; its table is made the first time it is asked.
    public var tone = ToneCurve.neutral

    /// Mean GPU time of each pass since the last reset.
    public var passReport: String {
        (timer.map { $0.report } ?? "temps par passe : non mesurable sur ce GPU") + "\n" + loadReport
    }

    /// Metal memory by owner. Walks every resource: for the panel, not per frame.
    public var memoryReport: String {
        var tally = MemoryTally()
        if let scanned {
            var textures: [MTLResource?] = [scanned.impostorAlbedo, scanned.impostorNormal]
            for a in scanned.arrays + [scanned.ground] {
                textures += [a.albedo, a.normal, a.orm] as [MTLResource?]
            }
            tally.add("textures nature", textures)
            tally.add("géométrie nature", [scanned.vertices, scanned.indices])
        }
        if let village {
            tally.add("textures village", [village.albedo, village.normal, village.foliage, village.orm, village.light])
            tally.add("géométrie village", [village.vertices, village.indices, village.halos, village.smoke])
        }
        tally.add("personnages", (characters?.resources ?? []) + (pompli?.resources ?? []))
        tally.add("plantes et indices du sol", plants.resources + [nodeIndices])
        tally.add("ombres", [shadowNear, shadowFar, shadowMoving])
        tally.add("ciel, bruit, tons, contact", skyCycle.textures + [noise] + tables.values.map { $0 as MTLResource? } + contact.resources)
        tally.add("nœuds de sol", nodeCache.resources)
        tally.add("cache d'herbe", grassCache.resources)
        tally.add("herbe par image", (bladeStates + bladeLists + bladeWords + grassArgs).map { $0 as MTLResource? })
        tally.add("instances", (instanceBuffers + villageBuffers).map { $0 as MTLResource? })
        if let targets {
            tally.add("cibles 3D", [targets.color, targets.resolved, targets.motion, targets.depth])
            // Counted above when nothing upscales (same texture as `resolved`).
            tally.add("sortie MetalFX", [targets.image])
        }
        // The layer keeps three drawables (`maximumDrawableCount`).
        tally.add("images d'écran", bytes: outputBytes * 3)
        return tally.report(total: device.currentAllocatedSize)
    }

    /// What the vertex stage of the last frame was given.
    public var loadReport: String {
        let k = load.map { $0 / 1000 }
        return "scène, k triangles : sol \(k[0]) · herbe \(k[1]) · village \(k[2]) · plantes \(k[3]) (sans discard \(solidTriangles / 1000)) · nature \(k[4])"
            + " · sommets d'herbe \(grassVertices / 1000) k"
    }
    public func resetPassTimes() { timer?.reset() }
    /// Names and durations of the start-up steps (`init` and first frame), in milliseconds.
    public private(set) var setupPhases: [(String, Double)] = []
    public func note(_ name: String, ms: Double) { setupPhases.append((name, ms)) }

    public init(device: MTLDevice, library: MTLLibrary, settings: String = "", village url: URL? = nil,
                nature natureURL: URL? = nil, output: (width: Int, height: Int)? = nil) throws {
        self.device = device
        self.library = library
        var mark = Date()
        var phases: [(String, Double)] = []
        func lap(_ name: String) {
            phases.append((name, -mark.timeIntervalSinceNow * 1000))
            mark = Date()
        }
        guard let queue = device.makeCommandQueue() else { throw EngineError("no command queue") }
        self.queue = queue
        // The MetalFX scaler is slow to make: it starts first, on its own group
        // so that only the first frame waits for it.
        if let output {
            let early = Early()
            self.early = early
            var want = [UInt32](repeating: 0, count: 4)
            settings.withCString {
                noolume_first_targets($0, UInt32(output.width), UInt32(output.height),
                                      Targets.supportsTemporal(device) ? 1 : 0, Targets.supportsSpatial(device) ? 1 : 0, &want)
            }
            DispatchQueue.global(qos: .userInitiated).async(group: early.group) {
                guard let mode = DisplayMode(rawValue: want[0]) else { return }
                let start = Date()
                // A failure is met again, and handled, by the first frame.
                early.targets = try? Targets(device: device, mode: mode, width: Int(want[1]), height: Int(want[2]),
                                             outputWidth: output.width, outputHeight: output.height,
                                             samples: Renderer.samples(mode, asked: Int(want[3]), device))
                early.ms = -start.timeIntervalSinceNow * 1000
            }
        }
        // Shaders compile on another core while the village loads. MetalFX
        // temporal draws one sample, every other path four.
        let samples = Targets.supportsTemporal(device) || !device.supportsTextureSampleCount(4) ? 1 : 4
        var compiled: Result<Compiled, Error>?
        var compileMs = 0.0
        let compiling = DispatchGroup()
        DispatchQueue.global(qos: .userInitiated).async(group: compiling) {
            let start = Date()
            compiled = Result { try Renderer.compile(device, library, samples: samples) }
            compileMs = -start.timeIntervalSinceNow * 1000
        }
        var loaded: Result<Nature, Error>?
        var natureMs = 0.0
        if let natureURL {
            DispatchQueue.global(qos: .userInitiated).async(group: compiling) {
                let start = Date()
                loaded = Result { try Nature(device: device, url: natureURL) }
                natureMs = -start.timeIntervalSinceNow * 1000
            }
        }
        var toneTable: MTLTexture?
        let first = ToneCurve.neutral
        DispatchQueue.global(qos: .userInitiated).async(group: compiling) { toneTable = first.table(device) }
        // The inhabitants and the hero need neither the village nor the game:
        // they load beside it. Each file sits beside the village, when it was
        // cooked (scripts/cook_characters.py, scripts/cook_pompli.py).
        let sampleCounts = device.supportsTextureSampleCount(4) ? [1, 4] : [1]
        var cast: Result<Characters?, Error>?
        var castMs = 0.0
        DispatchQueue.global(qos: .userInitiated).async(group: compiling) {
            let start = Date()
            cast = Result { try url.flatMap {
                try Characters(device: device, library: library,
                               url: $0.deletingLastPathComponent().appendingPathComponent("characters.nchr"),
                               sampleCounts: sampleCounts, inFlight: Renderer.inFlight)
            } }
            castMs = -start.timeIntervalSinceNow * 1000
        }
        // The hero; without its file the stand-in of `characters` stays.
        var hero: Result<Pompli?, Error>?
        var heroMs = 0.0
        DispatchQueue.global(qos: .userInitiated).async(group: compiling) {
            let start = Date()
            hero = Result { try url.flatMap {
                try Pompli(device: device, library: library,
                           url: $0.deletingLastPathComponent().appendingPathComponent("pompli.npom"),
                           sampleCounts: sampleCounts)
            } }
            heroMs = -start.timeIntervalSinceNow * 1000
        }
        // The village goes into the world before the game looks at it.
        village = try url.map { try Village(device: device, url: $0, lap: lap) }
        contact = ContactMap(device: device)
        guard let game = settings.withCString({ noolume_new($0) }) else { throw EngineError("no core") }
        self.game = game
        // The water mirrors the nearest of the village lamps.
        village?.glows.withUnsafeBytes { raw in
            noolume_set_lamps(game, raw.baseAddress?.assumingMemoryBound(to: Float.self), UInt32(raw.count / 16))
        }
        lap("cœur")
        compiling.wait()
        lap("attente du parallèle")
        characters = try cast!.get()
        pompli = try hero!.get()
        phases.append(("personnages (en parallèle)", castMs))
        phases.append(("Pompli (en parallèle)", heroMs))
        phases.append(("pipelines (en parallèle)", compileMs))
        let made = try compiled!.get()
        scanned = try loaded?.get()
        if let scanned {
            phases.append(("nature (en parallèle)", natureMs))
            scanned.described.withUnsafeBufferPointer { noolume_set_kits(game, $0.baseAddress, UInt32($0.count)) }
        }
        nature = scanned != nil
        (natureShadow, natureLeafShadow) = (made.natureShadow, made.natureLeafShadow)
        fadeShadows = made.fadeShadows
        (groundShadow, plantShadow, screen) = (made.groundShadow, made.plantShadow, made.screen)
        (villageShadow, villageLeafShadow) = (made.villageShadow, made.villageLeafShadow)
        func depth(_ compare: MTLCompareFunction, _ write: Bool) throws -> MTLDepthStencilState {
            let d = MTLDepthStencilDescriptor()
            d.depthCompareFunction = compare
            d.isDepthWriteEnabled = write
            guard let s = device.makeDepthStencilState(descriptor: d) else { throw EngineError("no depth state") }
            return s
        }
        writeDepth = try depth(.greater, true)
        skyDepth = try depth(.greaterEqual, false)
        waterDepth = try depth(.greater, false)
        shadowDepth = try depth(.less, true)

        let s = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .depth32Float, width: Renderer.shadowSize,
                                                          height: Renderer.shadowSize, mipmapped: false)
        s.usage = [.renderTarget, .shaderRead]
        s.storageMode = .private
        let far = device.makeTexture(descriptor: s)
        (s.width, s.height) = (Renderer.nearShadowSize, Renderer.nearShadowSize)
        guard let near = device.makeTexture(descriptor: s), let far
        else { throw EngineError("no shadow map") }
        (shadowNear, shadowFar) = (near, far)
        let m = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .depth16Unorm, width: 1536, height: 1024,
                                                          mipmapped: false)
        m.usage = [.renderTarget, .shaderRead]
        m.storageMode = .private
        guard let moving = device.makeTexture(descriptor: m) else { throw EngineError("no moving shadow map") }
        shadowMoving = moving

        let size = 256
        let n = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: size, height: size, mipmapped: true)
        n.usage = .shaderRead
        n.storageMode = .shared
        guard let noise = device.makeTexture(descriptor: n) else { throw EngineError("no noise texture") }
        var texels = [UInt8](repeating: 0, count: size * size * 4)
        texels.withUnsafeMutableBufferPointer { noolume_noise(UInt32(size), 11, $0.baseAddress) }
        noise.replace(region: MTLRegionMake2D(0, 0, size, size), mipmapLevel: 0, withBytes: texels, bytesPerRow: size * 4)
        guard let commands = queue.makeCommandBuffer(), let mips = commands.makeBlitCommandEncoder()
        else { throw EngineError("no blit") }
        mips.generateMipmaps(for: noise)
        mips.endEncoding()
        commands.commit()
        self.noise = noise
        skyCycle = try SkyCycle(device, library, noise: noise)
        sky = skyCycle.shown   // baked by the first frame

        nodeIndexCount = Int(noolume_node_indices(nil))
        var indices = [UInt16](repeating: 0, count: nodeIndexCount)
        _ = indices.withUnsafeMutableBufferPointer { noolume_node_indices($0.baseAddress) }
        guard let ib = device.makeBuffer(bytes: indices, length: nodeIndexCount * 2) else { throw EngineError("no indices") }
        nodeIndices = ib
        lap("textures")
        plants = try Plants(device: device)
        lap("plantes")
        nodeCache = NodeCache(device: device)
        grassCache = GrassCache(device: device)
        grassPrepare = made.grassPrepare
        grassCulls = made.grassCulls
        grassOrder = made.grassOrder
        pipelines[samples] = made.scene
        timer = PassTimer(device: device, slots: Renderer.inFlight)
        tables[first] = toneTable
        setupPhases = phases
    }

    deinit { noolume_free(game) }

    public var settingsErrors: String { String(cString: noolume_errors(game)) }
    public func text(_ what: UInt32) -> String { String(cString: noolume_text(game, what)) }

    /// MSAA samples of the targets; one rule for the early and the late path.
    private static func samples(_ mode: DisplayMode, asked: Int, _ device: MTLDevice) -> Int {
        mode == .temporal ? 1 : min(asked, device.supportsTextureSampleCount(4) ? 4 : 1)
    }

    private var sampleCount: Int { device.supportsTextureSampleCount(4) ? 4 : 1 }

    private func pipelines(samples: Int) throws -> Pipelines {
        if let p = pipelines[samples] { return p }
        let made = try Renderer.scenePipelines(device, library, samples: samples)
        pipelines[samples] = made
        return made
    }

    private static func scenePipelines(_ device: MTLDevice, _ library: MTLLibrary, samples: Int) throws -> Pipelines {
        func make(_ vertex: String, _ fragment: String, blend: Bool = false, leaf: Bool = false,
                  add: Bool = false, premultiplied: Bool = false) throws -> MTLRenderPipelineState {
            let d = MTLRenderPipelineDescriptor()
            d.vertexFunction = library.makeFunction(name: vertex)
            if leaf {
                let constants = MTLFunctionConstantValues()
                var coverage = samples > 1
                constants.setConstantValue(&coverage, type: .bool, index: 0)
                d.fragmentFunction = try library.makeFunction(name: fragment, constantValues: constants)
                d.isAlphaToCoverageEnabled = coverage
            } else {
                d.fragmentFunction = library.makeFunction(name: fragment)
            }
            d.colorAttachments[0].pixelFormat = Renderer.sceneFormat
            d.colorAttachments[1].pixelFormat = .rg16Float
            d.depthAttachmentPixelFormat = .depth32Float
            d.rasterSampleCount = samples
            if blend {
                let c = d.colorAttachments[0]!
                c.isBlendingEnabled = true
                c.sourceRGBBlendFactor = .sourceAlpha
                c.destinationRGBBlendFactor = .oneMinusSourceAlpha
                c.sourceAlphaBlendFactor = .one
                c.destinationAlphaBlendFactor = .zero
                if add { (c.sourceRGBBlendFactor, c.destinationRGBBlendFactor) = (.one, .one) }
                if premultiplied { c.sourceRGBBlendFactor = .one }
                d.colorAttachments[1].writeMask = []
            }
            return try device.makeRenderPipelineState(descriptor: d)
        }
        let made = try Pipelines(ground: make("ground_vertex", "ground_fragment"),
                                 grass: make("grass_vertex", "grass_fragment"),
                                 plant: make("plant_vertex", "plant_fragment"),
                                 // A baseline library of the image test has no solid variant.
                                 plantSolid: make("plant_vertex", library.functionNames.contains("plant_solid_fragment")
                                                  ? "plant_solid_fragment" : "plant_fragment"),
                                 water: make("water_vertex", "water_fragment", blend: true, premultiplied: true),
                                 sky: make("sky_vertex", "sky_fragment"),
                                 village: make("village_vertex", "village_fragment"),
                                 villageFade: make("village_vertex", "village_fade_fragment"),
                                 villageLeaf: make("village_vertex", "village_leaf_fragment", leaf: true),
                                 villageWater: make("village_water_vertex", "water_fragment", blend: true,
                                                    premultiplied: true),
                                 smoke: make("smoke_vertex", "smoke_fragment", blend: true),
                                 footprint: library.makeFunction(name: "print_vertex") == nil ? nil
                                     : make("print_vertex", "print_fragment", blend: true, premultiplied: true),
                                 drop: library.makeFunction(name: "drop_vertex") == nil ? nil
                                     : make("drop_vertex", "drop_fragment", blend: true, premultiplied: true),
                                 natureSolid: make("nature_vertex", "nature_fragment"),
                                 natureFade: make("nature_vertex", "nature_fade_fragment"),
                                 natureLeaf: make("nature_vertex", "nature_leaf_fragment", leaf: true),
                                 impostor: make("impostor_vertex", "impostor_fragment", leaf: true),
                                 halo: make("halo_vertex", "halo_fragment", blend: true, add: true))
        return made
    }

    /// Everything the compiler has to build before the first frame.
    private struct Compiled {
        let groundShadow, plantShadow, villageShadow, villageLeafShadow, screen: MTLRenderPipelineState
        let grassPrepare: MTLComputePipelineState?
        let grassCulls: Bool
        let grassOrder: (offsets: MTLComputePipelineState, list: MTLComputePipelineState)?
        let natureShadow, natureLeafShadow: MTLRenderPipelineState
        let fadeShadows: (MTLRenderPipelineState, MTLRenderPipelineState, MTLRenderPipelineState)
        let scene: Pipelines
    }

    private static func compile(_ device: MTLDevice, _ library: MTLLibrary, samples: Int) throws -> Compiled {
        func function(_ name: String) throws -> MTLFunction {
            guard let f = library.makeFunction(name: name) else { throw EngineError("missing shader \(name)") }
            return f
        }
        let shadow = MTLRenderPipelineDescriptor()
        shadow.depthAttachmentPixelFormat = .depth32Float
        shadow.vertexFunction = try function("ground_shadow_vertex")
        let ground = try device.makeRenderPipelineState(descriptor: shadow)
        shadow.vertexFunction = try function("plant_shadow_vertex")
        let plant = try device.makeRenderPipelineState(descriptor: shadow)
        shadow.vertexFunction = try function("village_shadow_vertex")
        let village = try device.makeRenderPipelineState(descriptor: shadow)
        shadow.fragmentFunction = try function("village_shadow_fragment")
        let leaf = try device.makeRenderPipelineState(descriptor: shadow)
        shadow.vertexFunction = try function("nature_shadow_vertex")
        shadow.fragmentFunction = nil
        let scan = try device.makeRenderPipelineState(descriptor: shadow)
        shadow.fragmentFunction = try function("nature_shadow_fragment")
        let scanLeaf = try device.makeRenderPipelineState(descriptor: shadow)
        func fading(_ vertex: String, _ fragment: String) throws -> MTLRenderPipelineState {
            shadow.vertexFunction = try function(vertex)
            shadow.fragmentFunction = try function(fragment)
            return try device.makeRenderPipelineState(descriptor: shadow)
        }
        let fades = (try fading("plant_shadow_fade_vertex", "plant_shadow_fade_fragment"),
                     try fading("nature_shadow_vertex", "nature_shadow_fade_fragment"),
                     try fading("nature_shadow_vertex", "nature_leaf_shadow_fade_fragment"))
        let blit = MTLRenderPipelineDescriptor()
        blit.vertexFunction = try function("screen_vertex")
        blit.fragmentFunction = try function("screen_fragment")
        blit.colorAttachments[0].pixelFormat = Renderer.targetFormat
        // Absent from the shaders of older builds, compared with in the tests:
        // they prepare every blade, or none, and draw them all.
        let culls = library.makeFunction(name: "grass_cull")
        let grassPrepare = try (culls ?? library.makeFunction(name: "grass_prepare"))
            .map { try device.makeComputePipelineState(function: $0) }
        var grassOrder: (offsets: MTLComputePipelineState, list: MTLComputePipelineState)?
        if let offsets = library.makeFunction(name: "grass_offsets"), let list = library.makeFunction(name: "grass_list") {
            grassOrder = (try device.makeComputePipelineState(function: offsets),
                          try device.makeComputePipelineState(function: list))
        }
        return Compiled(groundShadow: ground, plantShadow: plant, villageShadow: village, villageLeafShadow: leaf,
                        screen: try device.makeRenderPipelineState(descriptor: blit),
                        grassPrepare: grassPrepare, grassCulls: culls != nil, grassOrder: grassOrder,
                        natureShadow: scan, natureLeafShadow: scanLeaf, fadeShadows: fades,
                        scene: try scenePipelines(device, library, samples: samples))
    }

    private lazy var noLight: MTLTexture? = {
        let d = MTLTextureDescriptor()
        d.textureType = .type3D
        d.pixelFormat = .rgba8Unorm
        return device.makeTexture(descriptor: d)
    }()

    public func makeCommandBuffer() -> MTLCommandBuffer? { queue.makeCommandBuffer() }

    /// Encodes one frame of `width` × `height` pixels. `target` is asked for as
    /// late as possible, so the drawable is not held while the world is built.
    /// The caller commits `commands`.
    @discardableResult
    public func encode(into commands: MTLCommandBuffer, width: Int, height: Int, input: FrameInput,
                       target: () -> MTLTexture?) throws -> FrameInfo {
        var began = DispatchTime.now().uptimeNanoseconds
        func step(_ name: String) {
            guard frameNumber == 1 else { return }
            let now = DispatchTime.now().uptimeNanoseconds
            setupPhases.append((name, Double(now - began) / 1e6))
            began = now
        }
        let waitStart = DispatchTime.now().uptimeNanoseconds
        semaphore.wait()
        let gpuWaitMs = Double(DispatchTime.now().uptimeNanoseconds - waitStart) / 1e6
        var submitted = false
        // A frame that is dropped never drew its shadow maps.
        defer {
            if !submitted {
                noolume_forget_shadows(game)
                skyCycle.forget()
                semaphore.signal()
            }
        }
        if lost.take() {
            noolume_forget_shadows(game)
            skyCycle.forget()
        }
        frameNumber += 1

        var i = NoolumeInput()
        i.dt = input.dt
        i.stick = (input.stick.x, input.stick.y)
        i.look = (input.look.x, input.look.y)
        i.width = UInt32(width)
        i.height = UInt32(height)
        i.thermal = input.thermal
        i.touched = input.touched ? 1 : 0
        i.jump = input.jump ? 1 : 0
        i.temporal_supported = (Targets.supportsTemporal(device) && !temporalBroken) || forceTemporalPath ? 1 : 0
        i.spatial_supported = Targets.supportsSpatial(device) ? 1 : 0
        var mark = DispatchTime.now().uptimeNanoseconds
        func lap() -> Double {
            let now = DispatchTime.now().uptimeNanoseconds
            defer { mark = now }
            return Double(now - mark) / 1e6
        }
        var f = noolume_frame(game, &i)
        let planMs = lap()
        step("image 1 : plan du monde")
        try skyCycle.encode(into: commands, f)

        var mode = DisplayMode(rawValue: f.mode) ?? .msaa
        if mode != .temporal { f.uniforms.screen.0 = ditherPhase }
        var samples = Renderer.samples(mode, asked: Int(f.msaa), device)
        let (rw, rh) = (Int(f.render_width), Int(f.render_height))
        var remade = false
        if let early {
            early.group.wait()
            step("image 1 : attente des cibles")
            // Kept only if the guess was right; a wrong one is freed here, before
            // the right targets are made.
            var outcome = "échec"
            if let made = early.targets {
                let fits = made.fixedExposure == fixedExposure && made.mode == mode && made.width == rw && made.height == rh && made.samples == samples
                    && made.outputWidth == width && made.outputHeight == height
                outcome = fits ? "reprises" : "refaites"
                if fits { targets = made }
                early.targets = nil
            }
            setupPhases.append(("cibles en parallèle (\(outcome))", early.ms))
            self.early = nil
        }
        if targets?.fixedExposure != fixedExposure || targets?.mode != mode || targets?.width != rw || targets?.height != rh || targets?.samples != samples
            || targets?.outputWidth != width || targets?.outputHeight != height {
            remade = true
            do {
                targets = try Targets(device: device, mode: mode, width: rw, height: rh,
                                      outputWidth: width, outputHeight: height, samples: samples,
                                      fixedExposure: fixedExposure)
            } catch where mode == .temporal {
                // The scaler was refused although the device claims it.
                temporalBroken = true
                (mode, samples) = (.msaa, min(Int(f.msaa), sampleCount))
                // Same flag, unused without a temporal scaler: no rebuild each frame.
                targets = try Targets(device: device, mode: mode, width: rw, height: rh,
                                      outputWidth: width, outputHeight: height, samples: samples,
                                      fixedExposure: fixedExposure)
            }
        }
        let targets = self.targets!
        step("image 1 : cibles")
        let set = try pipelines(samples: samples)
        step("image 1 : pipelines scène")

        let grassDraws = UnsafeBufferPointer(start: f.grass, count: Int(f.grass_count))
        let targetsMs = lap()
        let nodes = nodeCache.update(UnsafeBufferPointer(start: f.nodes, count: Int(f.node_count)), frame: frameNumber)
        let groundMs = lap()
        step("image 1 : sol")
        contact.update(x: f.uniforms.player.0, z: f.uniforms.player.2, blocking: blocking || f.reset_history != 0)
        step("image 1 : carte de contact")
        grassCache.update(grassDraws, game: game, frame: frameNumber, blocking: blocking || f.reset_history != 0)

        let slot = frameNumber % Renderer.inFlight
        let instanceBytes = Int(f.instance_count) * MemoryLayout<NoolumeProp>.stride
        if (instanceBuffers[slot]?.length ?? 0) < instanceBytes || instanceBuffers[slot] == nil {
            instanceBuffers[slot] = device.makeBuffer(length: max(instanceBytes * 5 / 4, 1 << 16), options: .storageModeShared)
        }
        guard let instances = instanceBuffers[slot] else { throw EngineError("no instance buffer") }
        if instanceBytes > 0, let source = f.instances { instances.contents().copyMemory(from: source, byteCount: instanceBytes) }

        let grassMs = lap()
        step("image 1 : herbe")

        let villageBytes = Int(f.village_instance_count) * MemoryLayout<NoolumeProp>.stride
        if villageBytes > 0 {
            if (villageBuffers[slot]?.length ?? 0) < villageBytes {
                villageBuffers[slot] = device.makeBuffer(length: max(villageBytes * 3 / 2, 1 << 16), options: .storageModeShared)
            }
            if let source = f.village_instances { villageBuffers[slot]?.contents().copyMemory(from: source, byteCount: villageBytes) }
        }
        _ = lap()
        pompli?.water = f.water
        pompli?.update(game: game, dt: input.dt, uniforms: f.uniforms)
        characters?.update(game: game, dt: input.dt, uniforms: f.uniforms, slot: slot)
        let castMs = lap()
        let villageDraws = UnsafeBufferPointer(start: f.village, count: Int(f.village_count))
        load = [0, 0, 0, 0, 0]
        solidTriangles = 0
        if !grassCulls { grassVertices = 0 }
        var inScene = false
        let villageCasters = UnsafeBufferPointer(start: f.village_shadow, count: Int(f.village_shadow_count))

        /// `bound`: an earlier draw of the same loop bound both buffers, so only
        /// their offsets move.
        func drawVillage(_ e: MTLRenderCommandEncoder, _ d: NoolumeVillageDraw, bound: inout Bool) {
            guard let village, let buffer = villageBuffers[slot] else { return }
            let mesh = village.meshes[Int(d.mesh)]
            let first = Int(d.first) * MemoryLayout<NoolumeProp>.stride
            if bound {
                e.setVertexBufferOffset(mesh.vertexOffset, index: 0)
                e.setVertexBufferOffset(first, index: 2)
            } else {
                e.setVertexBuffer(village.vertices, offset: mesh.vertexOffset, index: 0)
                e.setVertexBuffer(buffer, offset: first, index: 2)
                bound = true
            }
            e.setVertexBytes(mesh.box, length: 32, index: 4)
            if inScene { load[2] += Int(d.index_count) / 3 * Int(d.count) }
            // The whole mesh, or the runs of its parts in view.
            let start = mesh.indexOffset + Int(d.index_first) * (mesh.type == .uint16 ? 2 : 4)
            e.drawIndexedPrimitives(type: .triangle, indexCount: Int(d.index_count), indexType: mesh.type,
                                    indexBuffer: village.indices, indexBufferOffset: start, instanceCount: Int(d.count))
        }

        let props = UnsafeBufferPointer(start: f.props, count: Int(f.prop_count))
        let nearCasters = UnsafeBufferPointer(start: f.near_shadow, count: Int(f.near_shadow_count))
        let farCasters = UnsafeBufferPointer(start: f.far_shadow, count: Int(f.far_shadow_count))

        /// `scene`: the scene pipelines, to pick one per draw; nil for shadows.
        func drawPlants(_ e: MTLRenderCommandEncoder, _ draws: UnsafeBufferPointer<NoolumeDraw>,
                        scene: Pipelines? = nil, faded: Bool? = nil, opaqueOnly: Bool? = nil) {
            var solid: Bool?
            var bound = false
            for d in draws where d.species < UInt32(Plants.species) {
                // Bit 2 of the level: some instance needs the dither.
                if faded.map({ $0 != (d.lod & 4 != 0) }) ?? false { continue }
                guard let mesh = plants.mesh(d.species, d.lod & 3) else { continue }
                if let scene {
                    // No pixel of this draw can be discarded: hidden surfaces go unshaded.
                    // Bit 3: an open view or room may discard in these instances.
                    let opaque = solidPlants && d.lod & 4 == 0 && !mesh.holes && d.lod & 8 == 0
                    if let opaqueOnly, opaqueOnly != opaque { continue }
                    if opaque && inScene { solidTriangles += mesh.count / 3 * Int(d.count) }
                    if opaque != solid {
                        solid = opaque
                        e.setRenderPipelineState(opaque ? scene.plantSolid : scene.plant)
                    }
                }
                e.setVertexBuffer(mesh.vertices, offset: 0, index: 0)
                let first = Int(d.first) * MemoryLayout<NoolumeProp>.stride
                if bound { e.setVertexBufferOffset(first, index: 2) } else { e.setVertexBuffer(instances, offset: first, index: 2) }
                bound = true
                if inScene { load[3] += mesh.count / 3 * Int(d.count) }
                e.drawIndexedPrimitives(type: .triangle, indexCount: mesh.count, indexType: mesh.type,
                                        indexBuffer: mesh.indices, indexBufferOffset: 0, instanceCount: Int(d.count))
            }
        }

        let villageFar = UnsafeBufferPointer(start: f.village_far, count: Int(f.village_far_count))

        /// Closed scanned meshes: their inner side is never seen.
        func cull(_ e: MTLRenderCommandEncoder, _ on: Bool) {
            e.setFrontFacing(on ? .counterClockwise : .clockwise)
            e.setCullMode(on && cullsBackFaces ? .back : .none)
        }

        /// Scanned meshes of `draws`: the opaque or the cut-out part, whole or
        /// dithered ones (`faded` nil: both).
        func drawScanned(_ e: MTLRenderCommandEncoder, _ draws: UnsafeBufferPointer<NoolumeDraw>,
                         foliage: Bool, faded: Bool?, textured: Bool, cullClosed: Bool = false, cuts: Bool? = nil) {
            guard let scanned else { return }
            var bound = -1
            var buffersBound = false
            for d in draws where d.species >= UInt32(Plants.species) {
                let kit = scanned.kits[Int(d.species) - Plants.species]
                let level = Int(d.lod & 3)
                if cuts.map({ $0 != (d.lod & 8 != 0) }) ?? false { continue }
                if level >= kit.lods.count || faded.map({ $0 != (d.lod & 4 != 0) }) ?? false { continue }
                let index = foliage ? kit.lods[level].1 : kit.lods[level].0
                if index < 0 { continue }
                let mesh = scanned.meshes[index]
                if textured && bound != mesh.array {
                    bound = mesh.array
                    let a = scanned.arrays[bound]
                    e.setFragmentTexture(a.albedo, index: 10)
                    e.setFragmentTexture(a.normal, index: 11)
                    e.setFragmentTexture(a.orm, index: 12)
                    e.setFragmentBytes(a.ormLayers, length: a.ormLayers.count * 2, index: 6)
                }
                if cullClosed { cull(e, mesh.closed) }
                let first = Int(d.first) * MemoryLayout<NoolumeProp>.stride
                if buffersBound {
                    e.setVertexBufferOffset(mesh.vertexOffset, index: 0)
                    e.setVertexBufferOffset(first, index: 2)
                } else {
                    e.setVertexBuffer(scanned.vertices, offset: mesh.vertexOffset, index: 0)
                    e.setVertexBuffer(instances, offset: first, index: 2)
                    buffersBound = true
                }
                e.setVertexBytes(mesh.box, length: 32, index: 4)
                if inScene { load[4] += mesh.indexCount / 3 * Int(d.count) }
                e.drawIndexedPrimitives(type: .triangle, indexCount: mesh.indexCount, indexType: mesh.type,
                                        indexBuffer: scanned.indices, indexBufferOffset: mesh.indexOffset,
                                        instanceCount: Int(d.count))
            }
        }

        func drawImpostors(_ e: MTLRenderCommandEncoder) {
            guard let scanned else { return }
            e.setFragmentTexture(scanned.impostorAlbedo, index: 10)
            e.setFragmentTexture(scanned.impostorNormal, index: 11)
            var bound = false
            for d in props where d.species >= UInt32(Plants.species) {
                let kit = scanned.kits[Int(d.species) - Plants.species]
                guard Int(d.lod & 3) == kit.lods.count, let impostor = kit.impostor else { continue }
                e.setVertexBytes(impostor, length: 32, index: 4)
                let first = Int(d.first) * MemoryLayout<NoolumeProp>.stride
                if bound { e.setVertexBufferOffset(first, index: 2) } else { e.setVertexBuffer(instances, offset: first, index: 2) }
                bound = true
                e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: Int(d.count))
            }
        }

        func shadowPass(_ texture: MTLTexture, _ matrix: (inout NoolumeUniforms) -> Void,
                        _ casters: [UnsafeBufferPointer<NoolumeDraw>], _ built: UnsafeBufferPointer<NoolumeVillageDraw>) {
            let pass = MTLRenderPassDescriptor()
            timer?.attach(pass, texture === shadowNear ? .shadowNear : .shadowFar, slot: slot)
            pass.depthAttachment.texture = texture
            pass.depthAttachment.loadAction = .clear
            pass.depthAttachment.clearDepth = 1
            pass.depthAttachment.storeAction = .store
            guard let e = commands.makeRenderCommandEncoder(descriptor: pass) else { return }
            e.setDepthStencilState(shadowDepth)
            e.setDepthBias(1, slopeScale: 1.6, clamp: 0.002)
            var u = f.uniforms
            matrix(&u)
            // `matrix` leaves the wanted light matrix in `view_projection`.
            withUnsafeBytes(of: u.view_projection) { e.setVertexBytes($0.baseAddress!, length: $0.count, index: 1) }
            e.setRenderPipelineState(groundShadow)
            // The ground casts with the shape it is seen with.
            withUnsafeBytes(of: f.uniforms.eye) { e.setVertexBytes($0.baseAddress!, length: $0.count, index: 3) }
            // The near cascade is drawn every frame: only its own ground.
            // Each cascade draws the ground that reaches its box (bit 2 or 4).
            let reaches: UInt32 = texture === shadowFar ? 4 : 2
            for node in nodes where node.flags & reaches != 0 { drawNode(e, node) }
            // Every draw that never discards comes first. Depth only with a
            // strict test: the map does not depend on the order.
            var villageBound = false
            if village != nil {
                for d in built where d.flags & 3 == 0 {
                    if !villageBound { e.setRenderPipelineState(villageShadow) }
                    drawVillage(e, d, bound: &villageBound)
                }
            }
            e.setRenderPipelineState(plantShadow)
            for list in casters { drawPlants(e, list, faded: false) }
            e.setRenderPipelineState(fadeShadows.0)
            for list in casters { drawPlants(e, list, faded: true) }
            if let scanned {
                // Closed meshes only (cooked flag): their face towards the sun is
                // always the nearest. An open scan would lose some of its shadow.
                for (state, faded) in [(natureShadow, false), (fadeShadows.1, true)] {
                    e.setRenderPipelineState(state)
                    for list in casters {
                        drawScanned(e, list, foliage: false, faded: faded, textured: false, cullClosed: true)
                    }
                }
                cull(e, false)
                for (state, faded) in [(natureLeafShadow, false), (fadeShadows.2, true)] {
                    e.setRenderPipelineState(state)
                    for list in casters { drawScanned(e, list, foliage: true, faded: faded, textured: true) }
                }
            }
            if let village {
                e.setFragmentTexture(village.foliage, index: 6)
                var leaves = false
                // The plants and the scans rebound the vertex buffers.
                var bound = false
                for d in built where d.flags & 3 == 1 {
                    if !leaves { e.setRenderPipelineState(villageLeafShadow) }
                    leaves = true
                    drawVillage(e, d, bound: &bound)
                }
            }
            e.endEncoding()
        }

        timer?.begin(slot: slot)
        do {
            let pass = MTLRenderPassDescriptor()
            timer?.attach(pass, .shadowMoving, slot: slot)
            pass.depthAttachment.texture = shadowMoving
            pass.depthAttachment.loadAction = .clear
            pass.depthAttachment.clearDepth = 1
            pass.depthAttachment.storeAction = .store
            if let e = commands.makeRenderCommandEncoder(descriptor: pass) {
                e.setDepthStencilState(shadowDepth)
                e.setDepthBias(1, slopeScale: 1.6, clamp: 0.002)
                // `view_projection` holds the light matrix of the box; no allocation.
                func box(_ x: Double, _ side: Double, _ u: inout NoolumeUniforms, crowd: Bool) {
                    e.setViewport(MTLViewport(originX: x, originY: 0, width: side, height: side, znear: 0, zfar: 1))
                    e.setScissorRect(MTLScissorRect(x: Int(x), y: 0, width: Int(side), height: Int(side)))
                    pompli?.drawCasters(e, uniforms: u, crowdToo: crowd)
                    if crowd { characters?.drawCasters(e, slot: slot, uniforms: &u) }
                }
                var u = f.uniforms
                u.view_projection = u.shadow_crowd
                box(0, 1024, &u, crowd: true)
                u.view_projection = u.shadow_hero
                box(1024, 512, &u, crowd: false)
                e.endEncoding()
            }
        }
        if f.update_near_shadow != 0 {
            shadowPass(shadowNear, { $0.view_projection = $0.shadow_near }, [nearCasters], villageCasters)
        }
        if f.update_far_shadow != 0 {
            shadowPass(shadowFar, { $0.view_projection = $0.shadow_far }, [farCasters], villageFar)
        }

        // Timed one frame in seven, out of step with the far cascade.
        let measuring = frameNumber % 7 == 0 && timer != nil
        var area = village?.area ?? SIMD4<Float>(repeating: 0)
        if !lamps { area.z = -area.z }
        var rect = contact.rect
        let reach: Float = 88 * [0.75, 0.9, 1.0][Int(min(f.tier, 2))]
        grassList.removeAll(keepingCapacity: true)
        var blades = 0
        for draw in grassDraws where draw.segments > 0 {
            guard let (buffer, count) = grassCache.find(draw, frame: frameNumber) else { continue }
            grassList.append((buffer, GrassParams(width: draw.width, segments: Float(draw.segments), reach: reach,
                                              count: Float(count)), blades * bladeStateStride))
            blades += count
            if !grassCulls { grassVertices += count * (Int(draw.segments) * 2 + 1) }
            load[1] += count * (Int(draw.segments) * 2 - 1)
        }
        if blades == 0 { grassVertices = 0 }
        if let grassPrepare, blades > 0 {
            if (bladeStates[slot]?.length ?? 0) < blades * bladeStateStride {
                bladeStates[slot] = device.makeBuffer(length: blades * bladeStateStride * 5 / 4, options: .storageModePrivate)
            }
            let pass = MTLComputePassDescriptor()
            timer?.attach(pass, slot: slot)
            guard let states = bladeStates[slot], let c = commands.makeComputeCommandEncoder(descriptor: pass)
            else { throw EngineError("no grass pass") }
            c.setComputePipelineState(grassPrepare)
            if grassCulls {
                if (bladeLists[slot]?.length ?? 0) < blades * 4 {
                    bladeLists[slot] = device.makeBuffer(length: blades * 5, options: .storageModePrivate)
                }
                if (grassArgs[slot]?.length ?? 0) < grassList.count * 16 {
                    grassArgs[slot] = device.makeBuffer(length: max(grassList.count * 24, 4096), options: .storageModeShared)
                    grassCells[slot] = 0
                }
                // Two words (mask, offset) for 32 blades, each cell starting on its own.
                let listed = grassList.reduce(0) { $0 + (Int($1.params.count) + 31) / 32 } * 8
                if (bladeWords[slot]?.length ?? 0) < listed {
                    bladeWords[slot] = device.makeBuffer(length: listed * 5 / 4, options: .storageModePrivate)
                }
                lastGrassSlot = slot
                guard let args = grassArgs[slot], bladeLists[slot] != nil, bladeWords[slot] != nil else { throw EngineError("no grass list") }
                let words = args.contents().assumingMemoryBound(to: UInt32.self)
                // The frame that last used this slot is over: what it drew, for the panel.
                if grassCells[slot] > 0 {
                    grassVertices = (0..<grassCells[slot]).reduce(0) { $0 + Int(words[$1 * 4]) * Int(words[$1 * 4 + 1]) }
                }
                grassCells[slot] = grassList.count
                for (i, cell) in grassList.enumerated() {
                    (words[i * 4], words[i * 4 + 1]) = (UInt32(cell.params.segments) * 2 + 1, 0)
                    (words[i * 4 + 2], words[i * 4 + 3]) = (0, 0)
                }
            }
            var u = f.uniforms
            c.setBytes(&u, length: MemoryLayout<NoolumeUniforms>.stride, index: 1)
            c.setBytes(&rect, length: 16, index: 3)
            c.setBytes(&area, length: 16, index: 5)
            c.setTexture(noise, index: 2)
            c.setTexture(contact.texture, index: 3)
            c.setTexture(village?.light ?? noLight, index: 9)
            var word = 0
            for (i, cell) in grassList.enumerated() {
                var params = cell.params
                if grassCulls {
                    c.setBuffer(bladeWords[slot], offset: word, index: 8)
                    word += (Int(params.count) + 31) / 32 * 8
                    // A list entry is 4 bytes a blade, a state `bladeStateStride`.
                    let list = cell.states / bladeStateStride * 4
                    if i == 0 {
                        c.setBuffer(bladeLists[slot], offset: list, index: 6)
                        c.setBuffer(grassArgs[slot], offset: i * 16 + 4, index: 7)
                    } else {
                        c.setBufferOffset(list, index: 6)
                        c.setBufferOffset(i * 16 + 4, index: 7)
                    }
                }
                c.setBuffer(cell.buffer, offset: 0, index: 0)
                c.setBytes(&params, length: MemoryLayout<GrassParams>.stride, index: 2)
                if i == 0 { c.setBuffer(states, offset: cell.states, index: 4) } else { c.setBufferOffset(cell.states, index: 4) }
                c.dispatchThreadgroups(MTLSize(width: (Int(params.count) + 63) / 64, height: 1, depth: 1),
                                       threadsPerThreadgroup: MTLSize(width: 64, height: 1, depth: 1))
            }
            // Serial encoder: each dispatch sees what the one before wrote.
            if grassCulls, orderedGrass, let grassOrder {
                for (pipeline, isList) in [(grassOrder.offsets, false), (grassOrder.list, true)] {
                    c.setComputePipelineState(pipeline)
                    var word = 0
                    for (i, cell) in grassList.enumerated() {
                        var params = cell.params
                        let count = (Int(params.count) + 31) / 32
                        c.setBytes(&params, length: MemoryLayout<GrassParams>.stride, index: 2)
                        c.setBuffer(bladeLists[slot], offset: cell.states / bladeStateStride * 4, index: 6)
                        c.setBuffer(grassArgs[slot], offset: i * 16 + 4, index: 7)
                        c.setBuffer(bladeWords[slot], offset: word, index: 8)
                        word += count * 8
                        c.dispatchThreadgroups(MTLSize(width: isList ? (count + 63) / 64 : 1, height: 1, depth: 1),
                                               threadsPerThreadgroup: MTLSize(width: isList ? 64 : 1, height: 1, depth: 1))
                    }
                }
            }
            c.endEncoding()
        }

        let scene = targets.pass()
        timer?.attach(scene, .scene, slot: slot)
        guard let e = commands.makeRenderCommandEncoder(descriptor: scene) else { throw EngineError("no encoder") }
        var u = f.uniforms
        let length = MemoryLayout<NoolumeUniforms>.stride
        e.setVertexBytes(&u, length: length, index: 1)
        e.setFragmentBytes(&u, length: length, index: 1)
        e.setVertexTexture(noise, index: 2)
        e.setFragmentTexture(shadowNear, index: 0)
        e.setFragmentTexture(shadowFar, index: 1)
        e.setFragmentTexture(shadowMoving, index: 16)
        e.setFragmentTexture(noise, index: 2)
        e.setDepthStencilState(writeDepth)
        inScene = true
        e.setVertexTexture(contact.texture, index: 3)
        e.setFragmentTexture(contact.texture, index: 3)
        e.setVertexBytes(&rect, length: 16, index: 3)
        e.setFragmentBytes(&rect, length: 16, index: 2)

        e.setFragmentTexture(sky, index: 7)
        e.setFragmentBytes(&area, length: 16, index: 5)
        e.setVertexBytes(&area, length: 16, index: 5)
        if let village {
            e.setFragmentTexture(village.albedo, index: 4)
            e.setFragmentTexture(village.normal, index: 5)
            e.setFragmentTexture(village.foliage, index: 6)
            e.setFragmentTexture(village.orm, index: 8)
            e.setFragmentTexture(village.light, index: 9)
            e.setVertexTexture(village.light, index: 9)
        } else {
            e.setFragmentTexture(noLight, index: 9)
            e.setVertexTexture(noLight, index: 9)
        }
        if let scanned {
            e.setFragmentTexture(scanned.ground.albedo, index: 13)
            e.setFragmentTexture(scanned.ground.normal, index: 14)
            e.setFragmentTexture(scanned.ground.orm, index: 15)
        }
        // Opaque first, alpha tested after: the depth they leave spares the
        // shading of hidden leaves.
        var villageBound = false
        // Discarding only while the view is cut open: it costs the early depth test.
        // Non compilé (fusion fix/camera-3 + main).
        let cutOpen = f.uniforms.cut.3 > 0 || f.uniforms.room.2.2 > 0
        let housePipeline = f.uniforms.cut.3 > 0 || f.uniforms.room.2.2 > 0 ? set.villageFade : set.village
        func drawHouses() {
            for d in villageDraws where d.flags & 3 == 0 && d.flags & 4 == 0 {
                if !villageBound { e.setRenderPipelineState(housePipeline) }
                drawVillage(e, d, bound: &villageBound)
            }
        }
        // Cut open, the houses discard: they wait for the opaque surfaces.
        let lateHouses = sortedByVisibility && cutOpen
        if !lateHouses { drawHouses() }
        // Counted with the village in the triangle report.
        load[2] += characters?.draw(e, samples: samples, slot: slot) ?? 0
        load[2] += pompli?.draw(e, samples: samples) ?? 0

        if scanned != nil {
            // Before everything it hides, and without any test per pixel.
            cull(e, true)
            // Only what the cut may reach pays for its discard.
            e.setRenderPipelineState(set.natureSolid)
            drawScanned(e, props, foliage: false, faded: false, textured: true, cuts: false)
            e.setRenderPipelineState(cutOpen ? set.natureFade : set.natureSolid)
            drawScanned(e, props, foliage: false, faded: false, textured: true, cuts: true)
            cull(e, false)
        }

        e.setRenderPipelineState(set.grass)
        for (i, cell) in grassList.enumerated() {
            var params = cell.params
            e.setVertexBuffer(cell.buffer, offset: 0, index: 0)
            e.setVertexBytes(&params, length: MemoryLayout<GrassParams>.stride, index: 2)
            // No blade, no state buffer: an offset cannot move an unbound one.
            if grassPrepare != nil, bladeStates[slot] != nil {
                if i == 0 { e.setVertexBuffer(bladeStates[slot], offset: cell.states, index: 4) }
                else { e.setVertexBufferOffset(cell.states, index: 4) }
            }
            if grassCulls, blades > 0, let args = grassArgs[slot] {
                let list = cell.states / bladeStateStride * 4
                if i == 0 { e.setVertexBuffer(bladeLists[slot], offset: list, index: 5) }
                else { e.setVertexBufferOffset(list, index: 5) }
                e.drawPrimitives(type: .triangleStrip, indirectBuffer: args, indirectBufferOffset: i * 16)
            } else {
                e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: Int(params.segments) * 2 + 1,
                                 instanceCount: Int(params.count))
            }
        }

        e.setRenderPipelineState(set.ground)
        for node in nodes where node.flags & 1 != 0 {
            load[0] += nodeIndexCount / 3
            drawNode(e, node)
        }

        if sortedByVisibility {
            drawPlants(e, props, scene: set, opaqueOnly: true)
            if lateHouses { drawHouses() }
            drawPlants(e, props, scene: set, opaqueOnly: false)
        } else {
            drawPlants(e, props, scene: set)
        }
        var leaf: Bool?
        var fadeBound = false
        for d in villageDraws where d.flags & 3 != 2 && (d.flags & 3 == 1 || d.flags & 4 != 0) {
            if leaf != (d.flags & 3 == 1) {
                leaf = d.flags & 3 == 1
                e.setRenderPipelineState(d.flags & 3 == 1 ? set.villageLeaf : set.villageFade)
            }
            drawVillage(e, d, bound: &fadeBound)
        }

        if scanned != nil {
            cull(e, true)
            e.setRenderPipelineState(set.natureFade)
            drawScanned(e, props, foliage: false, faded: true, textured: true)
            cull(e, false)
            e.setRenderPipelineState(set.natureLeaf)
            drawScanned(e, props, foliage: true, faded: nil, textured: true)
            e.setRenderPipelineState(set.impostor)
            drawImpostors(e)
        }

        characters?.drawShadows(e, samples: samples, slot: slot, depth: waterDepth)

        e.setRenderPipelineState(set.sky)
        e.setDepthStencilState(skyDepth)
        e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)

        // Footprints lie on the opaque ground, under the water and the air. Both
        // arrays live in the core until the next frame and fit in 4 KB.
        e.setDepthStencilState(waterDepth)
        if f.print_count > 0, let prints = f.prints, let footprint = set.footprint {
            e.setRenderPipelineState(footprint)
            e.setDepthBias(8, slopeScale: 2, clamp: 0.001)   // reversed depth: towards the eye
            e.setVertexBytes(prints, length: Int(f.print_count) * MemoryLayout<NoolumePrint>.stride, index: 0)
            e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: Int(f.print_count))
            e.setDepthBias(0, slopeScale: 0, clamp: 0)
        }
        var water = f.water
        if !lamps {
            _ = withUnsafeMutableBytes(of: &water.lamps) { $0.initializeMemory(as: UInt8.self, repeating: 0) }
        }
        e.setFragmentBytes(&water, length: MemoryLayout<NoolumeWaterFx>.stride, index: 6)

        e.setRenderPipelineState(set.water)
        e.setDepthStencilState(waterDepth)
        // Only the quads that reach the water: elsewhere the ground hides it.
        for node in nodes where node.flags & 1 != 0 && node.low < 0.05 && node.water != 0 {
            guard node.water > 0 else { drawNode(e, node, skirt: false); continue }
            e.setVertexBuffer(node.buffer, offset: 0, index: 0)
            e.drawIndexedPrimitives(type: .triangle, indexCount: node.water, indexType: .uint16,
                                    indexBuffer: node.buffer, indexBufferOffset: NodeCache.vertexBytes)
        }
        if let village {
            e.setRenderPipelineState(set.villageWater)
            var waterBound = false
            for d in villageDraws where d.flags & 3 == 2 { drawVillage(e, d, bound: &waterBound) }
            if let smoke = village.smoke {
                e.setRenderPipelineState(set.smoke)
                e.setVertexBuffer(smoke, offset: 0, index: 0)
                e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: village.smokeCount * 7)
            }
            if lamps, let halos = village.halos {
                e.setRenderPipelineState(set.halo)
                e.setVertexBuffer(halos, offset: 0, index: 0)
                e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: village.haloCount)
            }
        }
        if f.drop_count > 0, let drops = f.drops, let drop = set.drop {
            e.setRenderPipelineState(drop)
            e.setDepthStencilState(waterDepth)
            e.setVertexBytes(drops, length: Int(f.drop_count) * MemoryLayout<NoolumeDrop>.stride, index: 0)
            e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: Int(f.drop_count))
        }
        // Blended, without depth writes, so after the sky and the water: drawn
        // before them it would be painted over.
        pompli?.drawGlow(e, samples: samples, depth: waterDepth)
        // MetalFX encodes its own passes: marks around it, ordered by fences,
        // tell its time from the waits before and after.
        let marks = measuring && targets.upscales ? timer : nil
        if let marks { e.updateFence(marks.afterScene, after: .fragment) }
        e.endEncoding()

        let jitter = SIMD2(u.screen.0, u.screen.1)
        marks?.mark(commands, .scalerIn, slot: slot)
        _ = lap()
        targets.upscale(commands, jitter: jitter, reset: f.reset_history != 0, fence: marks?.aroundScaler)
        let scalerMs = lap()
        marks?.mark(commands, .scalerOut, slot: slot)

        step("image 1 : encodage")
        guard let destination = target() else { throw EngineError("no drawable") }
        let last = MTLRenderPassDescriptor()
        last.colorAttachments[0].texture = destination
        outputBytes = destination.allocatedSize
        last.colorAttachments[0].loadAction = .dontCare
        last.colorAttachments[0].storeAction = .store
        timer?.attach(last, .final, slot: slot)
        if tables[tone] == nil { tables[tone] = tone.table(device) }
        if let e = commands.makeRenderCommandEncoder(descriptor: last) {
            e.setRenderPipelineState(screen)
            var sharpen: Float = targets.upscales ? 0.12 : (rw < width ? 0.18 : 0)
            e.setFragmentBytes(&sharpen, length: 4, index: 0)
            e.setFragmentTexture(targets.image, index: 0)
            e.setFragmentTexture(tables[tone], index: 1)
            e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
            e.endEncoding()
        }

        let done = semaphore
        // Enough for a mean, and nothing allocated on the other frames.
        let timed = measuring ? timer : nil
        let passes = timed?.slots[slot] ?? []
        let lost = lost
        let group = Int(min(f.tier, 2)) * 3 + Int(mode.rawValue)
        commands.addCompletedHandler { buffer in
            if buffer.status == .error { lost.set() }
            timed?.collect(slot: slot, passes: passes, group: group)
            done.signal()
        }
        submitted = true

        var info = FrameInfo()
        info.mode = mode
        info.tier = f.tier
        info.renderWidth = rw
        info.renderHeight = rh
        info.fps = Int(f.fps)
        info.triangles = Int(f.triangles + f.shadow_triangles)
        info.built = f.cells_built + UInt32(grassCache.created + nodeCache.created)
        (info.nodes, info.sown, info.remade) = (nodeCache.created, grassCache.created, remade)
        info.jitter = jitter
        (info.planMs, info.groundMs, info.grassMs) = (planMs, groundMs, grassMs)
        (info.gpuWaitMs, info.targetsMs, info.castMs, info.scalerMs) = (gpuWaitMs, targetsMs, castMs, scalerMs)
        info.reset = f.reset_history != 0
        return info
    }

    private func drawNode(_ e: MTLRenderCommandEncoder, _ node: NodeCache.Node, skirt: Bool = true) {
        e.setVertexBuffer(node.buffer, offset: 0, index: 0)
        // The skirt comes after the 32 × 32 grid in the shared indices.
        e.drawIndexedPrimitives(type: .triangle, indexCount: skirt ? nodeIndexCount : 32 * 32 * 6, indexType: .uint16,
                                indexBuffer: nodeIndices, indexBufferOffset: 0)
    }

    /// Motion target of the last frame (tests of the temporal path).
    var motionTexture: MTLTexture? { targets?.motion }

    /// Renders one frame off screen and reads it back.
    public func render(width: Int, height: Int, input: FrameInput = FrameInput()) throws -> (Image, FrameInfo, gpuMs: Double) {
        blocking = true
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: Renderer.targetFormat, width: width, height: height, mipmapped: false)
        t.usage = [.renderTarget, .shaderRead]
        t.storageMode = .private
        guard let target = device.makeTexture(descriptor: t), let commands = makeCommandBuffer()
        else { throw EngineError("no off-screen target") }
        let info = try encode(into: commands, width: width, height: height, input: input) { target }
        let image = try Image.readBack(target, device: device, after: commands)
        return (image, info, (commands.gpuEndTime - commands.gpuStartTime) * 1000)
    }

    /// A still picture from a given place. A first frame settles the sowing
    /// counts and the shadows, so that the result does not depend on history.
    /// Tests: levels of detail stay those of the last picture.
    func holdDetail(_ hold: Bool) { noolume_hold_detail(game, hold) }

    public func still(width: Int, height: Int, at view: (Float, Float, Float, Float)) throws -> (Image, FrameInfo, gpuMs: Double) {
        noolume_place(game, view.0, view.1, view.2, view.3)
        _ = try render(width: width, height: height)
        noolume_place(game, view.0, view.1, view.2, view.3)
        return try render(width: width, height: height)
    }

    /// Walks `frames` frames without waiting for the world, as the app does,
    /// and tells where the slow ones spent their CPU time.
    public func walk(frames: Int, width: Int, height: Int) throws -> String {
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: Renderer.targetFormat, width: width, height: height, mipmapped: false)
        t.usage = .renderTarget
        t.storageMode = .private
        guard let target = device.makeTexture(descriptor: t) else { throw EngineError("no off-screen target") }
        _ = try render(width: width, height: height)
        blocking = false
        var rows: [(total: Double, frame: Int, info: FrameInfo)] = []
        var input = FrameInput()
        input.dt = 1.0 / 60
        input.stick = SIMD2(0, 1)
        input.look = SIMD2(0.0022, 0)
        for i in 0..<frames {
            try autoreleasepool {
                guard let commands = makeCommandBuffer() else { throw EngineError("no commands") }
                let start = DispatchTime.now().uptimeNanoseconds
                let info = try encode(into: commands, width: width, height: height, input: input) { target }
                let total = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e6
                commands.commit()
                commands.waitUntilCompleted()
                rows.append((total, i, info))
            }
        }
        let sorted = rows.map(\.total).sorted()
        var out = String(format: "WALK %d frames: cpu median %.2f ms, p99 %.2f, max %.2f\n", frames,
                         sorted[frames / 2], sorted[frames * 99 / 100], sorted[frames - 1])
        // The semaphore wait is part of the total; the parts are what matters.
        for r in rows.sorted(by: { $0.total > $1.total }).prefix(12) {
            out += String(format: "WALK frame %d: total %.1f = plan %.1f + ground %.1f + grass %.1f (built %d)\n",
                          r.frame, r.total, r.info.planMs, r.info.groundMs, r.info.grassMs, r.info.built)
        }
        return out
    }

    /// Named places for pictures: x, z, heading, pitch.
    public static let views: [String: (Float, Float, Float, Float)] = [
        "start": (0, 0, -0.06, -0.11),
        "tree": (-12, -24, -0.50, 0.05),
        "lake": (6, -16, 0.75, -0.16),
        "grove": (-44, -22, -1.9, -0.02),
        "hills": (14, 30, 3.5, -0.06),
        "close": (-4, -6, -0.3, -0.45),
        "village": (-11.8, 49, 0.0, -0.08),
        "square": (-11, 33, 0.25, -0.10),
        "bridge": (-10.5, 42.5, -0.55, -0.22),
        "meadow": (-6, 62, 2.3, -0.16),
        "door": (-4.2, 24.35, 1.57, -0.3),
        "inn": (-1.6, 24.35, 1.75, -0.3),
        "bakery": (-15.4, 41.1, -1.57, -0.3),
        "mill": (-24.3, 40.9, 0.05, -0.3),
    ]
}

// Temporary: proof of the blade order.
extension Renderer {
    func visibleBlades() -> [[UInt32]] {
        let slot = lastGrassSlot
        guard let list = bladeLists[slot], let args = grassArgs[slot], let commands = makeCommandBuffer(),
              let copy = list.device.makeBuffer(length: list.length, options: .storageModeShared),
              let blit = commands.makeBlitCommandEncoder() else { return [] }
        blit.copy(from: list, sourceOffset: 0, to: copy, destinationOffset: 0, size: list.length)
        blit.endEncoding()
        commands.commit()
        commands.waitUntilCompleted()
        let words = args.contents().assumingMemoryBound(to: UInt32.self)
        let blades = copy.contents().assumingMemoryBound(to: UInt32.self)
        return grassList.enumerated().map { i, cell in
            Array(UnsafeBufferPointer(start: blades + cell.states / bladeStateStride, count: Int(words[i * 4 + 1])))
        }
    }
}
