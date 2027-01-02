import Metal
import QuartzCore
import UIKit

/// The launch animation (group 07), drawn while the game loads. It draws from
/// its own thread: the main one is held by the first 3D frame.
/// `ready()` once the first frame of the game is done, `cancel()` on failure.
/// NOT COMPILED (no Swift/Metal toolchain where it was written).
final class DemarrageView: UIView {
    override class var layerClass: AnyClass { CAMetalLayer.self }
    private var metalLayer: CAMetalLayer { layer as! CAMetalLayer }

    /// Where the exit starts, in the animation of the reference. During the exit
    /// the night turns transparent: a load shorter than this uncovers the game
    /// from `exit` to `end`; a longer one holds this frame.
    private static let exit: Double = 2.05
    private static let end: Double = 2.4
    private static let night = UIColor(red: 16 / 255, green: 14 / 255, blue: 34 / 255, alpha: 1)

    /// Same layout as `DemarrageEntree` (DemarrageCommun.h).
    private struct Input {
        var width: Float = 0, height: Float = 0, radius: Float = 0, time: Float = 0
        var grain: Float = 1, pad0: Float = 0, pad1: Float = 0, pad2: Float = 0
    }

    // Shared between the two threads, under `lock`.
    private let lock = NSLock()
    private var input = Input()
    private var isReady = false
    private var stopped = false

    // Render thread only.
    private var pipeline: MTLRenderPipelineState?
    private var queue: MTLCommandQueue?
    private var textures: [MTLTexture] = []
    private var began: CFTimeInterval = 0
    private var exitBegan: CFTimeInterval = 0
    private var drawn = Input()
    private var revealed = false

    init(frame: CGRect, device: MTLDevice, library: MTLLibrary) {
        super.init(frame: frame)
        backgroundColor = Self.night
        isMultipleTouchEnabled = true
        metalLayer.device = device
        metalLayer.pixelFormat = .bgra8Unorm
        // Without it the sRGB values are shown as P3: wrong, oversaturated colours.
        metalLayer.colorspace = CGColorSpace(name: CGColorSpace.sRGB)
        metalLayer.framebufferOnly = true
        // Transparent only during the exit (dm_sortie).
        isOpaque = false
        metalLayer.isOpaque = false
        metalLayer.maximumDrawableCount = 2
        let thread = Thread { [self] in run(device: device, library: library) }
        thread.name = "demarrage"
        thread.qualityOfService = .userInteractive
        thread.start()
    }

    required init?(coder: NSCoder) { fatalError() }

    /// Called on the main thread when the game starts to show.
    var onReveal: (() -> Void)?
    /// Called on the main thread when the animation is gone.
    var onLeave: (() -> Void)?

    // Swallowed: a finger on the animation must not move the hidden game.
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {}
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {}
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {}
    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {}

    override func layoutSubviews() {
        super.layoutSubviews()
        let scale = window?.screen.nativeScale ?? UIScreen.main.nativeScale
        let size = CGSize(width: (bounds.width * scale).rounded(), height: (bounds.height * scale).rounded())
        metalLayer.contentsScale = scale
        metalLayer.drawableSize = size
        lock.lock()
        input.width = Float(size.width)
        input.height = Float(size.height)
        input.radius = Float(Self.cornerRadius() * scale)
        lock.unlock()
    }

    /// Display corner radius in points. There is no public API: values reported
    /// by github.com/kylebshr/ScreenCorners, by screen size.
    private static func cornerRadius() -> CGFloat {
        let screen = UIScreen.main
        let size = screen.bounds.size
        let long = Int(max(size.width, size.height)), short = Int(min(size.width, size.height))
        if UIDevice.current.userInterfaceIdiom == .pad {
            let window = UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.windows.first }.first
            let bottom = window?.safeAreaInsets.bottom ?? UIApplication.shared.windows.first?.safeAreaInsets.bottom ?? 0
            return bottom > 0 ? 18 : 0
        }
        switch (short, long) {
        case (375, 812): return screen.nativeBounds.height == 2340 ? 44 : 39   // mini : X, 11 Pro
        case (360, 780): return 44                                            // mini, zoomed display
        case (414, 896): return screen.scale == 2 ? 41.5 : 39                 // XR, 11 : Max
        case (390, 844): return 47.33
        case (428, 926): return 53.33
        case (393, 852), (430, 932): return 55
        case (402, 874), (420, 912), (440, 956): return 62
        default: return long >= 812 ? 55 : 0                                  // home button : square
        }
    }

    /// The first 3D frame is on screen behind this view.
    func ready() {
        lock.lock(); isReady = true; lock.unlock()
    }

    /// Loading failed: leave at once.
    func cancel() {
        lock.lock(); stopped = true; lock.unlock()
        removeFromSuperview()
    }

    // MARK: render thread

    private func run(device: MTLDevice, library: MTLLibrary) {
        do {
            try prepare(device: device, library: library)
        } catch {
            Journal.shared.log("démarrage : \(error)")
            // Nothing to show: the night colour stays until the game is ready.
            while true {
                lock.lock(); let done = isReady || stopped; lock.unlock()
                if done { break }
                Thread.sleep(forTimeInterval: 0.05)
            }
            DispatchQueue.main.async { self.fadeOut() }
            return
        }
        let link = CADisplayLink(target: self, selector: #selector(tick(_:)))
        link.preferredFramesPerSecond = 60
        link.add(to: .current, forMode: .default)
        var running = true
        while running {
            autoreleasepool {
                _ = RunLoop.current.run(mode: .default, before: Date(timeIntervalSinceNow: 0.1))
            }
            lock.lock(); running = !stopped; lock.unlock()
        }
        link.invalidate()
        textures = []
        pipeline = nil
        queue = nil
    }

    @objc private func tick(_ link: CADisplayLink) {
        autoreleasepool {
            let now = link.targetTimestamp
            lock.lock()
            var next = input
            let ready = isReady, over = stopped
            lock.unlock()
            guard !over, next.width > 0 else { return }
            if began == 0 { began = now }
            var time = min(now - began, Self.exit)
            if ready, time >= Self.exit {
                // Ready before the exit: no pause, the clock simply goes on.
                if exitBegan == 0 { exitBegan = min(now, max(began + Self.exit, now - 1.0 / 60)) }
                time = min(Self.exit + now - exitBegan, Self.end)
            }
            next.time = Float(time)
            // Held frame: nothing changed, nothing is sent to the GPU.
            if next.time == drawn.time, next.width == drawn.width, next.height == drawn.height { return }
            guard draw(next) else { return }
            drawn = next
            if time > Self.exit, !revealed {
                revealed = true
                // The background colour would hide the game behind the layer.
                DispatchQueue.main.async {
                    self.backgroundColor = nil
                    self.onReveal?()
                }
            }
            if time >= Self.end {
                lock.lock(); stopped = true; lock.unlock()
                DispatchQueue.main.async { self.leave() }
            }
        }
    }

    private func draw(_ value: Input) -> Bool {
        guard let pipeline, let drawable = metalLayer.nextDrawable(),
              let commands = queue?.makeCommandBuffer() else { return false }
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = drawable.texture
        pass.colorAttachments[0].loadAction = .dontCare
        pass.colorAttachments[0].storeAction = .store
        guard let encoder = commands.makeRenderCommandEncoder(descriptor: pass) else { return false }
        var input = value
        encoder.setRenderPipelineState(pipeline)
        encoder.setVertexBytes(&input, length: MemoryLayout<Input>.stride, index: 0)
        for (i, texture) in textures.enumerated() { encoder.setFragmentTexture(texture, index: i) }
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        encoder.endEncoding()
        commands.present(drawable)
        commands.commit()
        return true
    }

    private func leave() {
        guard superview != nil else { return }
        removeFromSuperview()
        onLeave?()
    }

    /// Nothing could be drawn: the night colour fades onto the game.
    private func fadeOut() {
        onReveal?()
        UIView.animate(withDuration: 0.25, delay: 0, options: .curveEaseInOut) {
            self.alpha = 0
        } completion: { _ in
            self.leave()
        }
    }

    // MARK: data (cooked by scripts/demarrage/cuire.py)

    private func prepare(device: MTLDevice, library: MTLLibrary) throws {
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name: "demarrageSommet")
        descriptor.fragmentFunction = library.makeFunction(name: "demarragePixel")
        descriptor.colorAttachments[0].pixelFormat = .bgra8Unorm
        pipeline = try device.makeRenderPipelineState(descriptor: descriptor)
        queue = device.makeCommandQueue()

        guard let url = Bundle.main.url(forResource: "demarrage", withExtension: "bin") else {
            throw CocoaError(.fileNoSuchFile)
        }
        let data = try Data(contentsOf: url, options: .mappedIfSafe)
        // Format, size, layers, bytes per texel, and the only rectangle (x, y, w, h)
        // that is not zero: the file holds that one alone (cuire.py).
        let shapes: [(MTLPixelFormat, Int, Int, Int?, Int, (Int, Int, Int, Int))] = [
            (.r8Unorm, 1425, 579, 12, 1, (142, 128, 1142, 292)), (.r8Unorm, 713, 290, 12, 1, (63, 56, 587, 162)),
            (.r8Unorm, 237, 96, nil, 1, (13, 11, 211, 69)), (.rgba16Unorm, 1241, 1, nil, 8, (0, 0, 1241, 1)),
        ]
        let expected = shapes.reduce(0) { $0 + $1.5.2 * $1.5.3 * ($1.3 ?? 1) * $1.4 }
        guard data.count == expected else { throw CocoaError(.fileReadCorruptFile) }
        var offset = 0
        textures = try data.withUnsafeBytes { raw in
            try shapes.map { format, width, height, layers, bytes, rect in
                let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: width, height: height, mipmapped: false)
                if let layers {
                    d.textureType = .type2DArray
                    d.arrayLength = layers
                }
                d.usage = .shaderRead
                guard let texture = device.makeTexture(descriptor: d) else { throw CocoaError(.fileReadUnknown) }
                let row = width * bytes, part = rect.2 * bytes
                var full = [UInt8](repeating: 0, count: row * height)
                for slice in 0..<(layers ?? 1) {
                    full.withUnsafeMutableBytes { out in
                        for y in 0..<rect.3 {
                            (out.baseAddress! + (rect.1 + y) * row + rect.0 * bytes)
                                .copyMemory(from: raw.baseAddress! + offset, byteCount: part)
                            offset += part
                        }
                    }
                    texture.replace(region: MTLRegionMake2D(0, 0, width, height), mipmapLevel: 0, slice: slice,
                                    withBytes: full, bytesPerRow: row, bytesPerImage: 0)
                }
                return texture
            }
        }
    }
}
