import Foundation
import Metal

/// GPU time of each pass, from timestamps at the pass boundaries. Apple GPUs of
/// iPhone support it; the virtual GPU of the CI runner does not, so nothing
/// here is proven before a device runs it.
final class PassTimer {
    enum Pass: Int, CaseIterable { case shadowNear, shadowFar, scene, final, grass, scalerIn, scalerOut, shadowMoving }
    private static let names = ["ombre proche", "ombre lointaine", "scène", "finale"]
    /// Scene done, then MetalFX done (see `Renderer.encode`).
    let afterScene, aroundScaler: MTLFence
    private let scratch: MTLBuffer
    /// Start of vertex, end of vertex, start of fragment, end of fragment.
    private static let stride = 4

    private let buffers: [MTLCounterSampleBuffer]
    private var used: [Set<Int>]
    private let lock = NSLock()
    /// One set of figures per tier and mode, so that a comparison run does not
    /// average its variants together. Warm-up frames are in them. Non compilé.
    private struct Group {
        var sums: [String: (Double, Int)] = [:]
        /// Frames read: a shadow pass that was skipped costs them nothing.
        var frames = 0
    }
    private var groups: [Int: Group] = [:]

    init?(device: MTLDevice, slots: Int) {
        guard device.supportsCounterSampling(.atStageBoundary),
              let set = device.counterSets?.first(where: { $0.name == MTLCommonCounterSet.timestamp.rawValue })
        else { return nil }
        guard let first = device.makeFence(), let second = device.makeFence(),
              let scratch = device.makeBuffer(length: 16, options: .storageModePrivate) else { return nil }
        (afterScene, aroundScaler, self.scratch) = (first, second, scratch)
        let d = MTLCounterSampleBufferDescriptor()
        d.counterSet = set
        d.storageMode = .shared
        d.sampleCount = Pass.allCases.count * PassTimer.stride
        let made = (0..<slots).compactMap { _ in try? device.makeCounterSampleBuffer(descriptor: d) }
        guard made.count == slots else { return nil }
        buffers = made
        used = Array(repeating: [], count: slots)
    }

    func begin(slot: Int) { used[slot] = [] }

    func attach(_ descriptor: MTLRenderPassDescriptor, _ pass: Pass, slot: Int) {
        guard let a = descriptor.sampleBufferAttachments[0] else { return }
        let first = pass.rawValue * PassTimer.stride
        a.sampleBuffer = buffers[slot]
        a.startOfVertexSampleIndex = first
        a.endOfVertexSampleIndex = first + 1
        a.startOfFragmentSampleIndex = first + 2
        a.endOfFragmentSampleIndex = first + 3
        used[slot].insert(pass.rawValue)
    }

    func attach(_ descriptor: MTLComputePassDescriptor, slot: Int) {
        guard let a = descriptor.sampleBufferAttachments[0] else { return }
        let first = Pass.grass.rawValue * PassTimer.stride
        a.sampleBuffer = buffers[slot]
        a.startOfEncoderSampleIndex = first
        a.endOfEncoderSampleIndex = first + 1
        used[slot].insert(Pass.grass.rawValue)
    }

    /// A tiny blit whose two timestamps frame the scaler: before it (`scalerIn`)
    /// or after it (`scalerOut`).
    func mark(_ commands: MTLCommandBuffer, _ pass: Pass, slot: Int) {
        let descriptor = MTLBlitPassDescriptor()
        guard let a = descriptor.sampleBufferAttachments[0] else { return }
        let first = pass.rawValue * PassTimer.stride
        a.sampleBuffer = buffers[slot]
        a.startOfEncoderSampleIndex = first
        a.endOfEncoderSampleIndex = first + 1
        guard let blit = commands.makeBlitCommandEncoder(descriptor: descriptor) else { return }
        blit.waitForFence(pass == .scalerIn ? afterScene : aroundScaler)
        blit.fill(buffer: scratch, range: 0..<16, value: 0)
        if pass == .scalerIn { blit.updateFence(aroundScaler) }
        blit.endEncoding()
        used[slot].insert(pass.rawValue)
    }

    /// Call from the completion handler of the frame, before its slot is reused.
    func collect(slot: Int, passes: Set<Int>, group: Int) {
        let count = Pass.allCases.count * PassTimer.stride
        guard let data = try? buffers[slot].resolveCounterRange(0..<count) else { return }
        data.withUnsafeBytes { raw in
            let t = raw.bindMemory(to: MTLCounterResultTimestamp.self)
            func at(_ pass: Pass, _ k: Int) -> UInt64? {
                guard passes.contains(pass.rawValue) else { return nil }
                let v = t[pass.rawValue * PassTimer.stride + k].timestamp
                return v == 0 || v == MTLCounterErrorValue ? nil : v
            }
            lock.lock()
            // Taken out while it is filled: a second reference would copy the dictionary.
            var current = groups.removeValue(forKey: group) ?? Group()
            current.frames += 1
            // Timestamps of Apple GPUs are in nanoseconds.
            func add(_ name: String, _ from: UInt64?, _ to: UInt64?) {
                guard let from, let to, to >= from, to - from < 1_000_000_000 else { return }
                let old = current.sums[name] ?? (0, 0)
                current.sums[name] = (old.0 + Double(to - from) / 1e6, old.1 + 1)
            }
            for pass in Pass.allCases where pass.rawValue < PassTimer.names.count || pass == .shadowMoving {
                let name = pass == .shadowMoving ? "ombres mobiles" : PassTimer.names[pass.rawValue]
                add(name + " (sommets)", at(pass, 0), at(pass, 1))
                add(name + " (pixels)", at(pass, 2), at(pass, 3))
            }
            add("herbe (calcul)", at(.grass, 0), at(.grass, 1))
            if passes.contains(Pass.scalerIn.rawValue) {
                add("attente avant MetalFX", at(.scene, 3), at(.scalerIn, 1))
                add("MetalFX", at(.scalerIn, 1), at(.scalerOut, 0))
                add("attente avant finale", at(.scalerOut, 1), at(.final, 2))
            } else {
                add("attente avant finale", at(.scene, 3), at(.final, 2))
            }
            groups[group] = current
            lock.unlock()
        }
    }

    var slots: [Set<Int>] { used }

    func reset() {
        lock.lock()
        groups = [:]
        lock.unlock()
    }

    /// `group` is `tier * 3 + mode`.
    var report: String {
        lock.lock()
        defer { lock.unlock() }
        let tiers = ["sobre", "moyen", "riche"], modes = ["temporel", "MSAA", "spatial"]
        return groups.keys.sorted().map { key in
            let g = groups[key]!
            // Time of the pass when it runs, then how often it ran.
            let passes = g.sums.keys.sorted().map { k in
                let (total, count) = g.sums[k]!
                return String(format: "%@ %.2f ms (%d/%d, moyenne %.2f)", k, total / Double(count), count, g.frames,
                              total / Double(max(g.frames, 1)))
            }.joined(separator: " · ")
            return "[\(tiers[min(key / 3, 2)]), \(modes[key % 3])] " + passes
        }.joined(separator: "\n")
    }
}
