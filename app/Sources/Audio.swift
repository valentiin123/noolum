import AVFoundation
import AudioToolbox
import CNoolumeCore

/// Plays what the core says should be heard (core/src/sound.rs). Built off the
/// main thread after the first picture.
///
/// Threads: everything that may take long (engine start and stop, session,
/// starting loops) runs on `control`; `update` runs on the main thread. Both
/// hold `lock`; `update` only tries it, so a frame never waits for the audio
/// hardware (it skips the sound of that frame instead).
///
/// Cost: 4 zone themes and 4 ambiences streamed from AAC (never decoded whole:
/// that would be 107 MB), the themes always running together, only their levels
/// following the place; the effects held as PCM, 8 voices. Per frame: one call
/// to the core and a few volume ramps; nothing is allocated unless a sound
/// starts or the music starts and stops; while another app plays, the four music
/// streams are stopped. Session `.ambient`: the silent switch mutes the game and
/// the player's own music keeps playing (ours then steps aside).
///
/// Mix: music in front, ambience and effects far under it (about 20 dB for the
/// steps). One bus each into the main mixer, then a peak limiter.
///
/// Files missing from the bundle are skipped: the game runs without them.
final class Audio: NSObject {
    /// Loop lengths and margin, see scripts/audio/compose.py and process.py.
    private static let musicFrames: AVAudioFrameCount = 6_144_000
    /// wind, stream, fire, crickets, leaves: each loop has its own length.
    private static let ambiences: [(name: String, frames: AVAudioFrameCount)] = [
        ("wind", 896_000), ("stream", 832_000), ("fire", 736_000), ("crickets", 864_000), ("leaves", 800_000),
    ]
    private static let pad: AVAudioFramePosition = 8192

    private let engine = AVAudioEngine()
    private let space = AVAudioEnvironmentNode()
    private let ambienceSpace = AVAudioEnvironmentNode()
    private let musicBus = AVAudioMixerNode()
    private let ambienceBus = AVAudioMixerNode()
    private let effectsBus = AVAudioMixerNode()
    private let limiter = AVAudioUnitEffect(audioComponentDescription: AudioComponentDescription(
        componentType: kAudioUnitType_Effect, componentSubType: kAudioUnitSubType_PeakLimiter,
        componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0))
    /// Levels: the mix is tuned here, for the v2 banks (05-son/v2).
    private static let musicGain: Float = 0.9
    private static let ambienceGain: Float = 0.8
    private static let effectsGain: Float = 1.0
    // Main thread only, under `lock`.
    private var pollAge: Float = 0
    private var reportAge: Float = 8
    /// RMS of the last music buffer, for the journal. Guarded by `meter`.
    private let meter = NSLock()
    private var musicRMS: Float = 0
    private var music: [(node: AVAudioPlayerNode, file: AVAudioFile, stem: Int)] = []
    private var ambience: [(node: AVAudioPlayerNode, file: AVAudioFile, kind: Int)] = []
    private var voices: [AVAudioPlayerNode] = []
    private var nextVoice = 0
    private var effects: [[AVAudioPCMBuffer]] = []
    private var lastTake: [Int] = []
    private var musicLevel: [Float] = [0, 0, 0, 0]
    private var ambienceLevel: [Float] = [0, 0, 0, 0, 0]
    private let lock = NSLock()
    private let control = DispatchQueue(label: "noolume.audio", qos: .userInitiated)
    // All guarded by `lock`.
    private var generation = 0
    private var ambienceGeneration = 0
    private var enabled = false
    private var active = false
    private var otherAudio = false
    /// Ambiences and voices scheduled; false after anything that lost them.
    private var ready = false
    private var musicOn = false
    private var musicWanted = false
    private var musicAsked = false

    /// Effect banks, in the order of `bank(for:)`.
    private static let banks = ["step_grass", "step_stone", "step_wood", "step_sand", "step_water",
                                "splash", "door_open", "door_close", "owl", "frog", "bird", "jump",
                                "land_grass", "land_stone", "land_wood", "land_sand", "land_water",
                                "vox_surprise", "vox_content", "vox_laugh", "vox_effort", "vox_ouch",
                                "vox_fear", "vox_curious", "vox_sleep"]

    private static func url(_ name: String, in bundle: Bundle) -> URL? {
        bundle.url(forResource: name, withExtension: "m4a", subdirectory: "audio")
    }

    private static func read(_ url: URL, from: AVAudioFramePosition, count: AVAudioFrameCount?) -> AVAudioPCMBuffer? {
        guard let file = try? AVAudioFile(forReading: url) else { return nil }
        let frames = count ?? AVAudioFrameCount(file.length)
        guard file.length >= from + AVAudioFramePosition(frames),
              let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: frames) else { return nil }
        file.framePosition = from
        do { try file.read(into: buffer, frameCount: frames) } catch { return nil }
        return buffer
    }

    /// Nil when no file is in the bundle. Silent until `setEnabled(true)` and `resume()`.
    init?(files: Bundle) {
        super.init()
        let session = AVAudioSession.sharedInstance()
        do { try session.setCategory(.ambient) }
        catch { Journal.shared.log("son : catégorie refusée, \(error)") }
        guard let mono = AVAudioFormat(standardFormatWithSampleRate: 32000, channels: 1) else { return nil }

        for bus in [musicBus, ambienceBus, effectsBus] {
            engine.attach(bus)
            engine.connect(bus, to: engine.mainMixerNode, format: nil)
        }
        engine.attach(limiter)
        engine.connect(engine.mainMixerNode, to: limiter, format: nil)
        engine.connect(limiter, to: engine.outputNode, format: nil)
        ambienceBus.outputVolume = Self.ambienceGain
        effectsBus.outputVolume = Self.effectsGain
        for (node, bus) in [(space, effectsBus), (ambienceSpace, ambienceBus)] {
            engine.attach(node)
            engine.connect(node, to: bus, format: nil)
            let fade = node.distanceAttenuationParameters
            fade.distanceAttenuationModel = .inverse
            fade.referenceDistance = 2.5
            fade.maximumDistance = 30
            fade.rolloffFactor = 1
        }

        for (stem, name) in ["village", "forest", "water", "night"].enumerated() {
            guard let url = Self.url("mus_" + name, in: files), let file = try? AVAudioFile(forReading: url),
                  file.length >= Self.pad + AVAudioFramePosition(Self.musicFrames) else { continue }
            let node = AVAudioPlayerNode()
            engine.attach(node)
            engine.connect(node, to: musicBus, format: file.processingFormat)
            node.volume = 0
            music.append((node, file, stem))
        }
        // Wind and crickets surround; the stream and the fire have a place.
        for (kind, loop) in Self.ambiences.enumerated() {
            guard let url = Self.url("amb_" + loop.name, in: files),
                  let file = try? AVAudioFile(forReading: url), file.processingFormat.sampleRate == 32000,
                  file.length >= Self.pad + AVAudioFramePosition(loop.frames) else { continue }
            let node = AVAudioPlayerNode()
            engine.attach(node)
            let placed = kind == 1 || kind == 2
            engine.connect(node, to: placed ? ambienceSpace : ambienceBus, format: file.processingFormat)
            if placed { node.renderingAlgorithm = .equalPowerPanning }
            node.volume = 0
            ambience.append((node, file, kind))
        }
        for name in Self.banks {
            var takes: [AVAudioPCMBuffer] = []
            while let url = Self.url("\(name)_\(takes.count)", in: files), let buffer = Self.read(url, from: 0, count: nil) {
                // A voice is wired in mono: another layout would raise.
                guard buffer.format.channelCount == 1, buffer.format.sampleRate == 32000 else { break }
                takes.append(buffer)
            }
            effects.append(takes)
        }
        lastTake = Array(repeating: 0, count: effects.count)
        for _ in 0..<8 {
            let node = AVAudioPlayerNode()
            engine.attach(node)
            engine.connect(node, to: space, format: mono)
            node.renderingAlgorithm = .equalPowerPanning
            voices.append(node)
        }
        if music.isEmpty && ambience.isEmpty && effects.allSatisfy({ $0.isEmpty }) { return nil }
        Journal.shared.log("son : \(music.count)/4 musiques, \(ambience.count)/5 ambiances, "
            + "\(effects.reduce(0) { $0 + $1.count }) bruitages chargés")
        musicBus.installTap(onBus: 0, bufferSize: 4096, format: nil) { [weak self] buffer, _ in
            guard let self, let data = buffer.floatChannelData, buffer.frameLength > 0 else { return }
            var sum: Float = 0
            for i in 0..<Int(buffer.frameLength) { sum += data[0][i] * data[0][i] }
            self.meter.lock()
            self.musicRMS = (sum / Float(buffer.frameLength)).squareRoot()
            self.meter.unlock()
        }

        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(interruption), name: AVAudioSession.interruptionNotification, object: nil)
        center.addObserver(self, selector: #selector(changed), name: .AVAudioEngineConfigurationChange, object: engine)
        center.addObserver(self, selector: #selector(hint), name: AVAudioSession.silenceSecondaryAudioHintNotification, object: nil)
    }

    func setEnabled(_ on: Bool) { change { $0.enabled = on; $0.apply() } }
    func pause() { change { $0.active = false; $0.apply() } }
    func resume() { change { $0.active = true; $0.apply() } }

    private func change(_ body: @escaping (Audio) -> Void) {
        control.async { [weak self] in
            guard let self else { return }
            self.lock.lock()
            defer { self.lock.unlock() }
            body(self)
        }
    }

    /// Brings the engine to what `enabled` and `active` ask. On `control`.
    private func apply() {
        guard enabled, active else { engine.pause(); return }
        let session = AVAudioSession.sharedInstance()
        do { try session.setActive(true) } catch { Journal.shared.log("son : session refusée, \(error)") }
        // No hint is sent for music started while we were away: ask.
        otherAudio = session.secondaryAudioShouldBeSilencedHint
        if otherAudio { stopMusic() }
        guard ready else { restart(); return }
        guard !engine.isRunning else { return }
        do { try engine.start() } catch {
            Journal.shared.log("son : moteur arrêté, \(error)")
            ready = false
            return
        }
        // Resumed one by one, the stems would drift apart: start them together again.
        stopMusic()
        ambience.forEach { $0.node.play() }
        voices.forEach { $0.play() }
    }

    /// Everything from the top: at start, after an interruption or a route
    /// change. The music comes back with the next `update`.
    private func restart() {
        ready = false
        stopMusic()
        ambienceGeneration += 1
        ambience.forEach { $0.node.stop() }
        voices.forEach { $0.stop() }
        do { try engine.start() } catch {
            Journal.shared.log("son : moteur arrêté, \(error)")
            return
        }
        for i in ambience.indices {
            queueAmbience(i, ambienceGeneration)
            queueAmbience(i, ambienceGeneration)
            ambience[i].node.play()
        }
        voices.forEach { $0.play() }
        ready = true
    }

    private func startMusic() {
        guard ready, !musicOn, engine.isRunning else { return }
        // One common start, so that the stems stay sample aligned.
        let start = AVAudioTime(hostTime: mach_absolute_time() + AVAudioTime.hostTime(forSeconds: 0.1))
        for i in music.indices {
            queue(i, generation)
            queue(i, generation)
            music[i].node.play(at: start)
        }
        musicOn = true
    }

    private func stopMusic() {
        generation += 1
        for m in music {
            m.node.stop()
            m.node.volume = 0
            musicLevel[m.stem] = 0
        }
        musicOn = false
    }

    /// One more turn of a stem behind the ones already waiting (two are kept).
    private func queue(_ i: Int, _ wanted: Int) {
        let m = music[i]
        m.node.scheduleSegment(m.file, startingFrame: Self.pad, frameCount: Self.musicFrames, at: nil,
                               completionCallbackType: .dataConsumed) { [weak self] _ in
            self?.change {
                guard $0.generation == wanted else { return }
                $0.queue(i, wanted)
            }
        }
    }

    /// The same for an ambience loop.
    private func queueAmbience(_ i: Int, _ wanted: Int) {
        let a = ambience[i]
        a.node.scheduleSegment(a.file, startingFrame: Self.pad, frameCount: Self.ambiences[a.kind].frames, at: nil,
                               completionCallbackType: .dataConsumed) { [weak self] _ in
            self?.change {
                guard $0.ambienceGeneration == wanted else { return }
                $0.queueAmbience(i, wanted)
            }
        }
    }

    @objc private func interruption(_ note: Notification) {
        let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt
        switch raw.flatMap({ AVAudioSession.InterruptionType(rawValue: $0) }) {
        // If `ended` never comes, the next `resume` starts again from the top.
        case .began?: change { $0.ready = false }
        case .ended?: change { $0.apply() }
        default: break
        }
    }

    @objc private func changed() {
        change { $0.ready = false; $0.apply() }
    }

    @objc private func hint() {
        change { $0.otherAudio = AVAudioSession.sharedInstance().secondaryAudioShouldBeSilencedHint }
    }

    private static func ramp(_ level: inout Float, to target: Float, _ step: Float, _ node: AVAudioPlayerNode, _ gain: Float) {
        guard level != target else { return }
        level = target > level ? min(level + step, target) : max(level - step, target)
        node.volume = level * gain
    }

    /// One journal line: what is needed to tell why nothing is heard. On `control`.
    private func report(_ wantedLevels: [Float]) {
        let session = AVAudioSession.sharedInstance()
        meter.lock()
        let rms = musicRMS
        meter.unlock()
        let format: String = "son : %@ volume %.2f, sortie %@, autre app %d/%d, actif %d/%d/%d, moteur %d, "
            + "musique %d (%d pistes), voulu %.2f %.2f %.2f %.2f, niveaux %.2f %.2f %.2f %.2f, bus %.1f dB"
        Journal.shared.log(String(
            format: format,
            session.category.rawValue, session.outputVolume,
            session.currentRoute.outputs.map { $0.portType.rawValue }.joined(separator: "+"),
            otherAudio ? 1 : 0, session.isOtherAudioPlaying ? 1 : 0,
            enabled ? 1 : 0, active ? 1 : 0, ready ? 1 : 0, engine.isRunning ? 1 : 0,
            musicOn ? 1 : 0, music.filter { $0.node.isPlaying }.count,
            wantedLevels[0], wantedLevels[1], wantedLevels[2], wantedLevels[3],
            musicLevel[0], musicLevel[1], musicLevel[2], musicLevel[3],
            20 * log10(max(rms, 1e-6))))
    }

    func update(_ sound: NoolumeSound, dt: Float) {
        guard lock.try() else { return }
        defer { lock.unlock() }
        reportAge += dt
        if reportAge >= 10 {
            reportAge = 0
            let levels = [sound.music.0, sound.music.1, sound.music.2, sound.music.3]
            change { $0.report(levels) }
        }
        guard enabled, active, ready, engine.isRunning else { return }
        // The hint notification can be missed: ask again once a second.
        pollAge += dt
        if pollAge >= 1 {
            pollAge = 0
            hint()
        }
        let listener = AVAudio3DPoint(x: sound.listener.0, y: sound.listener.1, z: sound.listener.2)
        let orientation = AVAudio3DVectorOrientation(
            forward: AVAudio3DVector(x: sin(sound.listener_yaw), y: 0, z: -cos(sound.listener_yaw)),
            up: AVAudio3DVector(x: 0, y: 1, z: 0))
        for node in [space, ambienceSpace] {
            node.listenerPosition = listener
            node.listenerVectorOrientation = orientation
        }

        // Under the player's own music, the ambience steps back by 6 dB.
        ambienceBus.outputVolume = Self.ambienceGain * (otherAudio ? 0.5 : 1)

        // Ramps of about 3 s: no clicks, no sudden entries.
        let step = dt / 3
        var wanted = false
        for m in music {
            let target = otherAudio ? 0 : withUnsafeBytes(of: sound.music) { $0.load(fromByteOffset: m.stem * 4, as: Float.self) }
            if musicOn { Self.ramp(&musicLevel[m.stem], to: target, step, m.node, Self.musicGain) }
            wanted = wanted || target > 0 || musicLevel[m.stem] > 0
        }
        // Stopped streams decode nothing. Starting them may take a while: not here.
        musicWanted = wanted
        if wanted != musicOn && !musicAsked {
            musicAsked = true
            change {
                $0.musicAsked = false
                if $0.musicWanted { $0.startMusic() } else { $0.stopMusic() }
            }
        }
        for a in ambience {
            let target = withUnsafeBytes(of: sound.ambience) { $0.load(fromByteOffset: a.kind * 4, as: Float.self) }
            Self.ramp(&ambienceLevel[a.kind], to: target, step * 2, a.node, 0.8)
            if a.kind == 1 { a.node.position = AVAudio3DPoint(x: sound.stream_at.0, y: sound.stream_at.1, z: sound.stream_at.2) }
            if a.kind == 2 { a.node.position = AVAudio3DPoint(x: sound.fire_at.0, y: sound.fire_at.1, z: sound.fire_at.2) }
        }

        withUnsafeBytes(of: sound.events) { raw in
            let events = raw.bindMemory(to: NoolumeSoundEvent.self)
            for i in 0..<min(Int(sound.event_count), events.count) { play(events[i]) }
        }
    }

    private func play(_ event: NoolumeSoundEvent) {
        let variant = Int(event.variant)
        let bank: Int
        switch event.kind {
        case 1: bank = min(variant, 4)
        case 2: bank = 5
        case 3: bank = 6
        case 4: bank = 7
        case 5: bank = 17 + min(variant, 7)
        case 6: bank = 8 + min(variant, 2)
        case 7: bank = 11
        case 8: bank = 12 + min(variant, 4)
        default: return
        }
        let takes = effects[bank]
        guard !takes.isEmpty else { return }
        // Never the same take twice in a row.
        let take = takes.count < 2 ? 0 : (lastTake[bank] + Int.random(in: 1..<takes.count)) % takes.count
        lastTake[bank] = take
        let node = voices[nextVoice]
        nextVoice = (nextVoice + 1) % voices.count
        node.position = AVAudio3DPoint(x: event.at.0, y: event.at.1, z: event.at.2)
        node.volume = event.gain * Float.random(in: 0.85...1)
        node.rate = event.kind == 1 ? Float.random(in: 0.94...1.06) : 1
        node.scheduleBuffer(takes[take], at: nil, options: .interrupts)
    }
}
