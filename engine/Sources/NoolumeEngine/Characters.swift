import Foundation
import Metal
import CNoolumeCore

/// The characters' GPU side: poses come from core (`noolume_cast`), this
/// uploads the palette and draws. Without characters.nchr there is none.
final class Characters {
    private struct States {
        let solid, cut, blob: MTLRenderPipelineState
    }

    private let device: MTLDevice
    private let geometry: MTLBuffer
    private var textures: [MTLTexture] = []
    /// Bound for untextured parts: the shader declares the texture.
    private let white: MTLTexture
    private var states: [Int: States] = [:]
    private var palettes: [MTLBuffer?]
    private var shadows: [MTLBuffer?]
    private var frame = NoolumeCastFrame()
    /// Nil with a baseline library of the image test.
    private var cast: MTLRenderPipelineState?

    init?(device: MTLDevice, library: MTLLibrary, url: URL, sampleCounts: [Int], inFlight: Int) throws {
        // Shaders of older builds (tests) have no characters.
        guard FileManager.default.fileExists(atPath: url.path),
              library.makeFunction(name: "character_vertex") != nil else { return nil }
        // Header and models first, then the geometry and the textures, each
        // decoded straight to the GPU (packed or not, `Cooked`).
        let cooked = try Cooked(url)
        let top = try cooked.read(0, 24)
        let start = Int(top.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 16, as: UInt32.self) })
        let head = try cooked.read(0, start)
        var assets = NoolumeCastAssets()
        let read = head.withUnsafeBytes {
            noolume_load_characters($0.bindMemory(to: UInt8.self).baseAddress, $0.count, cooked.length, &assets)
        }
        guard read != 0 else { throw EngineError("personnages : fichier illisible") }
        self.device = device
        palettes = [MTLBuffer?](repeating: nil, count: inFlight)
        shadows = [MTLBuffer?](repeating: nil, count: inFlight)
        let (buffer, piece) = try cooked.buffer(device, at: Int(assets.geometry_offset), size: Int(assets.geometry_size))
        geometry = buffer
        var pieces = [piece]
        let offsets = withUnsafeBytes(of: assets.texture_offsets) {
            Array($0.bindMemory(to: UInt32.self).prefix(Int(assets.texture_count))).map(Int.init)
        }
        // Every texture header in one pass over the file.
        var headers = Data(count: 24 * offsets.count)
        try headers.withUnsafeMutableBytes { bytes in
            try cooked.decode(offsets.enumerated().map {
                Cooked.Piece(offset: $0.element, length: 24, into: bytes.baseAddress! + 24 * $0.offset)
            })
        }
        for (i, offset) in offsets.enumerated() {
            let (texture, parts) = try astcArray(device, header: headers.subdata(in: 24 * i..<24 * i + 24),
                                                 at: offset, name: "personnage \(i)")
            textures.append(texture)
            pieces += parts
        }
        try cooked.decode(pieces)
        let d = MTLTextureDescriptor()
        d.textureType = .type2DArray
        d.pixelFormat = .rgba8Unorm
        (d.width, d.height) = (1, 1)
        d.usage = .shaderRead
        d.storageMode = .shared
        guard let one = device.makeTexture(descriptor: d) else { throw EngineError("personnages : texture") }
        var texel: [UInt8] = [255, 255, 255, 255]
        one.replace(region: MTLRegionMake2D(0, 0, 1, 1), mipmapLevel: 0, slice: 0, withBytes: &texel,
                    bytesPerRow: 4, bytesPerImage: 0)
        white = one
        for samples in sampleCounts { states[samples] = try Characters.make(device, library, samples: samples) }
        if let body = library.makeFunction(name: "character_shadow_fragment") {
            let s = MTLRenderPipelineDescriptor()
            s.depthAttachmentPixelFormat = .depth16Unorm
            s.vertexFunction = library.makeFunction(name: "character_vertex")
            s.fragmentFunction = body
            cast = try device.makeRenderPipelineState(descriptor: s)
        }
    }

    private static func make(_ device: MTLDevice, _ library: MTLLibrary, samples: Int) throws -> States {
        func state(_ vertex: String, _ fragment: String, blend: Bool = false) throws -> MTLRenderPipelineState {
            let d = MTLRenderPipelineDescriptor()
            d.vertexFunction = library.makeFunction(name: vertex)
            d.fragmentFunction = library.makeFunction(name: fragment)
            d.colorAttachments[0].pixelFormat = Renderer.sceneFormat
            d.colorAttachments[1].pixelFormat = .rg16Float
            d.depthAttachmentPixelFormat = .depth32Float
            d.rasterSampleCount = samples
            if blend {
                let c = d.colorAttachments[0]!
                c.isBlendingEnabled = true
                c.sourceRGBBlendFactor = .zero
                c.destinationRGBBlendFactor = .oneMinusSourceAlpha
                c.sourceAlphaBlendFactor = .zero
                c.destinationAlphaBlendFactor = .one
                d.colorAttachments[1].writeMask = []
            }
            return try device.makeRenderPipelineState(descriptor: d)
        }
        return try States(solid: state("character_vertex", "character_fragment"),
                          cut: state("character_vertex", "character_cut_fragment"),
                          blob: state("blob_vertex", "blob_fragment", blend: true))
    }

    /// Once per frame, after `noolume_frame` and before the scene pass.
    func update(game: OpaquePointer, dt: Float, uniforms: NoolumeUniforms, slot: Int) {
        var matrix = uniforms.current
        var eye = uniforms.eye
        frame = withUnsafeBytes(of: &matrix) { m in
            withUnsafeBytes(of: &eye) { e in
                noolume_cast(game, dt, m.bindMemory(to: Float.self).baseAddress, e.bindMemory(to: Float.self).baseAddress)
            }
        }
        // The sizes never change once the cast exists.
        copy(frame.palette, Int(frame.palette_floats) * 4, into: &palettes[slot], capacity: Int(frame.palette_floats) * 4)
        copy(frame.blobs, Int(frame.blob_count) * 16, into: &shadows[slot], capacity: 32 * 16)
    }

    private func copy(_ source: UnsafePointer<Float>?, _ bytes: Int, into buffer: inout MTLBuffer?, capacity: Int) {
        guard let source, bytes > 0 else { return }
        if (buffer?.length ?? 0) < bytes {
            buffer = device.makeBuffer(length: max(bytes, capacity), options: .storageModeShared)
        }
        buffer?.contents().copyMemory(from: source, byteCount: bytes)
    }

    /// Opaque parts, with the scene's textures and uniforms already bound.
    /// Returns the triangles drawn.
    func draw(_ e: MTLRenderCommandEncoder, samples: Int, slot: Int) -> Int {
        guard let set = states[samples], let palette = palettes[slot], frame.draw_count > 0 else { return 0 }
        var triangles = 0
        e.setVertexBuffer(palette, offset: 0, index: 2)
        for var d in UnsafeBufferPointer(start: frame.draws, count: Int(frame.draw_count)) where d.flags & 8 == 0 {
            e.setRenderPipelineState(d.flags & 2 != 0 || d.fade != 1 ? set.cut : set.solid)
            e.setVertexBuffer(geometry, offset: Int(d.vertex_offset), index: 0)
            let length = MemoryLayout<NoolumeCastDraw>.stride
            e.setVertexBytes(&d, length: length, index: 4)
            e.setFragmentBytes(&d, length: length, index: 4)
            e.setFragmentTexture(d.texture >= 0 ? textures[Int(d.texture)] : white, index: 10)
            e.drawIndexedPrimitives(type: .triangle, indexCount: Int(d.index_count), indexType: .uint16,
                                    indexBuffer: geometry, indexBufferOffset: Int(d.index_offset))
            triangles += Int(d.index_count) / 3
        }
        return triangles
    }

    /// Every pose of this frame into the moving shadow map; `uniforms` holds
    /// the light matrix in `view_projection`.
    func drawCasters(_ e: MTLRenderCommandEncoder, slot: Int, uniforms: inout NoolumeUniforms) {
        guard let cast, let palette = palettes[slot], frame.draw_count > 0 else { return }
        e.setRenderPipelineState(cast)
        e.setVertexBytes(&uniforms, length: MemoryLayout<NoolumeUniforms>.stride, index: 1)
        e.setVertexBuffer(palette, offset: 0, index: 2)
        for var d in UnsafeBufferPointer(start: frame.draws, count: Int(frame.draw_count)) {
            e.setVertexBuffer(geometry, offset: Int(d.vertex_offset), index: 0)
            let length = MemoryLayout<NoolumeCastDraw>.stride
            e.setVertexBytes(&d, length: length, index: 4)
            e.setFragmentBytes(&d, length: length, index: 4)
            e.setFragmentTexture(d.texture >= 0 ? textures[Int(d.texture)] : white, index: 10)
            e.drawIndexedPrimitives(type: .triangle, indexCount: Int(d.index_count), indexType: .uint16,
                                    indexBuffer: geometry, indexBufferOffset: Int(d.index_offset))
        }
    }

    /// Soft shadows, after every opaque surface; `depth` tests without writing.
    func drawShadows(_ e: MTLRenderCommandEncoder, samples: Int, slot: Int, depth: MTLDepthStencilState) {
        guard let set = states[samples], let blobs = shadows[slot], frame.blob_count > 0 else { return }
        e.setRenderPipelineState(set.blob)
        e.setDepthStencilState(depth)
        e.setVertexBuffer(blobs, offset: 0, index: 0)
        e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: Int(frame.blob_count))
    }
}

extension Characters {
    /// Geometry, textures and per-frame buffers, for the memory report.
    var resources: [MTLResource?] {
        var all: [MTLResource?] = [geometry, white]
        all += textures.map { $0 as MTLResource? }
        all += (palettes + shadows).map { $0 as MTLResource? }
        return all
    }
}
