import CNoolumeCore
import Metal

// The sky follows the hour without a jump (core/src/daytime.rs). Three
// panoramas: the shown one, the next one, and the one being baked, one tile of
// 256 x 64 at a time. The shown one is blended towards the next by small steps,
// so the shaders keep reading a single texture: nothing more per pixel.
// Per slot (8 s): 64 tiles of 1/64 of a bake, up to 32 full-screen blends of
// 2048 x 512 with their mips. Memory: two panoramas, 22 MB.
final class SkyCycle {
    static let tiles = 64
    private static let blends: Float = 32

    let shown: MTLTexture
    private var next, baking: MTLTexture
    private let bakePipeline: MTLRenderPipelineState
    // Absent from the pinned shaders of the image test: then no fade.
    private let blendPipeline: MTLRenderPipelineState?
    private let noise: MTLTexture
    private var slot: UInt32?
    private var baked = 0
    private var faded: Float = 0

    init(_ device: MTLDevice, _ library: MTLLibrary, noise: MTLTexture) throws {
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba16Float, width: 2048, height: 512, mipmapped: true)
        d.usage = [.renderTarget, .shaderRead]
        d.storageMode = .private
        guard let a = device.makeTexture(descriptor: d), let b = device.makeTexture(descriptor: d),
              let c = device.makeTexture(descriptor: d) else { throw EngineError("no sky") }
        (shown, next, baking, self.noise) = (a, b, c, noise)
        let p = MTLRenderPipelineDescriptor()
        p.vertexFunction = library.makeFunction(name: "screen_vertex")
        p.fragmentFunction = library.makeFunction(name: "sky_bake_fragment")
        p.colorAttachments[0].pixelFormat = .rgba16Float
        bakePipeline = try device.makeRenderPipelineState(descriptor: p)
        if let blend = library.makeFunction(name: "sky_blend_fragment") {
            p.fragmentFunction = blend
            let c = p.colorAttachments[0]!
            c.isBlendingEnabled = true
            (c.sourceRGBBlendFactor, c.sourceAlphaBlendFactor) = (.blendAlpha, .blendAlpha)
            (c.destinationRGBBlendFactor, c.destinationAlphaBlendFactor) = (.oneMinusBlendAlpha, .oneMinusBlendAlpha)
            blendPipeline = try device.makeRenderPipelineState(descriptor: p)
        } else {
            blendPipeline = nil
        }
    }

    var textures: [MTLTexture] { [shown, next, baking] }

    /// A frame was dropped: what it encoded never ran.
    func forget() { slot = nil }

    func encode(into commands: MTLCommandBuffer, _ frame: NoolumeFrame) throws {
        let (a, b, c) = frame.sky
        // 180: the slots of 8 game minutes in 24 h.
        if let old = slot, frame.sky_slot != old, frame.sky_slot == (old + 1) % 180 {
            // Finish what is left, then the next sky is the shown one.
            if baked < SkyCycle.tiles { try bake(commands, into: baking, b, tiles: baked..<SkyCycle.tiles) }
            if faded < 1 { try blend(commands, alpha: 1) }
            (next, baking) = (baking, next)
            (baked, faded, slot) = (0, 0, frame.sky_slot)
        } else if slot != frame.sky_slot {
            // First frame, or the hour was changed: both at once.
            try bake(commands, into: shown, a, tiles: 0..<SkyCycle.tiles)
            try bake(commands, into: next, b, tiles: 0..<SkyCycle.tiles)
            (baked, faded, slot) = (0, 0, frame.sky_slot)
        }
        // The shader reads the fade of the core: 0 at the start of a slot.
        let phase = frame.sky_phase
        // One tile at a time, done at 80 % of the slot at any frame rate.
        let due = min(SkyCycle.tiles, Int((phase * 1.25 * Float(SkyCycle.tiles)).rounded(.up)))
        if due > baked {
            try bake(commands, into: baking, c, tiles: baked..<due)
            baked = due
        }
        let step = (phase * SkyCycle.blends).rounded(.down) / SkyCycle.blends
        if step > faded {
            // Blending by this much leaves exactly `step` of the way done.
            try blend(commands, alpha: (step - faded) / (1 - faded))
            faded = step
        }
    }

    private func pass(_ commands: MTLCommandBuffer, _ target: MTLTexture, load: MTLLoadAction) throws -> MTLRenderCommandEncoder {
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = target
        pass.colorAttachments[0].loadAction = load
        pass.colorAttachments[0].storeAction = .store
        guard let e = commands.makeRenderCommandEncoder(descriptor: pass) else { throw EngineError("no sky pass") }
        return e
    }

    private func mips(_ commands: MTLCommandBuffer, _ texture: MTLTexture) throws {
        guard let blit = commands.makeBlitCommandEncoder() else { throw EngineError("no blit") }
        blit.generateMipmaps(for: texture)
        blit.endEncoding()
    }

    private func bake(_ commands: MTLCommandBuffer, into target: MTLTexture, _ sky: NoolumeSkyParams,
                      tiles: Range<Int>) throws {
        var sky = sky
        let e = try pass(commands, target, load: tiles.count == SkyCycle.tiles ? .dontCare : .load)
        e.setRenderPipelineState(bakePipeline)
        e.setFragmentBytes(&sky, length: MemoryLayout<NoolumeSkyParams>.stride, index: 0)
        e.setFragmentTexture(noise, index: 2)
        for t in tiles {
            e.setScissorRect(MTLScissorRect(x: t % 8 * 256, y: t / 8 * 64, width: 256, height: 64))
            e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        }
        e.endEncoding()
        if tiles.upperBound == SkyCycle.tiles { try mips(commands, target) }
    }

    private func blend(_ commands: MTLCommandBuffer, alpha: Float) throws {
        guard let blendPipeline else { return }
        let e = try pass(commands, shown, load: .load)
        e.setRenderPipelineState(blendPipeline)
        e.setBlendColor(red: 0, green: 0, blue: 0, alpha: alpha)
        e.setFragmentTexture(next, index: 0)
        e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        e.endEncoding()
        try mips(commands, shown)
    }
}
