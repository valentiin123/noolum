import CNoolumeCore
import MetalKit
import UIKit

/// The world on the whole screen. Left part of the screen: walk; right part:
/// look around. Launch arguments (simulator checks): `-stats` opens the panel,
/// `-report` shows an example report, `-probe` prints the GPU capabilities.
final class GameViewController: UIViewController, MTKViewDelegate {
    private var renderer: Renderer?
    private let panel = Panel()
    /// Dive and climb, shown in the water; they take their own fingers.
    private let down = UIButton(type: .system), up = UIButton(type: .system)
    private let dip = UIImpactFeedbackGenerator(style: .light)
    private var swimming = false
    private var demarrage: DemarrageView?
    private var failure: String?

    private var firstDraw: CFTimeInterval = 0
    private var lastDraw: CFTimeInterval = 0
    private var lastRefresh: CFTimeInterval = 0
    private var gpuMs: Float = 0
    private var probe = CpuProbe()
    private var audio: Audio?
    private var soundOn = UserDefaults.standard.object(forKey: "sound") as? Bool ?? true
    /// For the next interval of the probe.
    private var events = CpuProbe.Events()
    private var panelMs = 0.0
    private var slowCommands = 0, lostFrames = 0
    private var frames = 0
    /// The last frames as the GPU and the screen saw them, for a slow frame.
    private var history = FrameHistory()
    private var logged = false
    private var thermal: ProcessInfo.ThermalState = .nominal
    private var info = FrameInfo()
    /// The launch animation is leaving: slow frames are now visible to the player.
    private var onScreen = false
    private var afterReset = false
    /// MetalFX temporal has never run on the CI GPU. A marker file survives a
    /// crash, and the next launch then stays on MSAA.
    private var armed = false
    private let marker = Journal.shared.folder.appendingPathComponent("image-en-cours.txt")
    private let fallback = Journal.shared.folder.appendingPathComponent("temporel-echec.txt")


    private var metalView: MTKView { view as! MTKView }

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }
    override var preferredScreenEdgesDeferringSystemGestures: UIRectEdge { .all }

    override func loadView() {
        let view = MTKView(frame: UIScreen.main.bounds, device: MTLCreateSystemDefaultDevice())
        view.colorPixelFormat = Renderer.targetFormat
        view.preferredFramesPerSecond = 60
        view.isMultipleTouchEnabled = true
        view.delegate = self
        self.view = view
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        panel.frame = view.bounds
        panel.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.addSubview(panel)
        panel.act = { [weak self] in self?.act($0) }
        view.isMultipleTouchEnabled = true
        for (button, symbol, name, above) in [(down, "chevron.down", "Plonger", 16.0), (up, "chevron.up", "Monter", 88.0)] {
            button.setImage(UIImage(systemName: symbol), for: .normal)
            button.tintColor = .white
            button.backgroundColor = UIColor.black.withAlphaComponent(0.3)
            button.layer.cornerRadius = 28
            button.accessibilityLabel = name
            button.alpha = 0
            button.translatesAutoresizingMaskIntoConstraints = false
            view.insertSubview(button, belowSubview: panel) // the report covers them
            NSLayoutConstraint.activate([
                button.widthAnchor.constraint(equalToConstant: 56), button.heightAnchor.constraint(equalToConstant: 56),
                button.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -16),
                button.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -above),
            ])
        }
        panel.showSound(soundOn)
        Journal.shared.phase("vue")

        let settingsURL = Journal.shared.folder.appendingPathComponent("reglages.txt")
        if !FileManager.default.fileExists(atPath: settingsURL.path) {
            Journal.shared.write(String(cString: noolume_settings_template()), to: "reglages.txt")
        }
        do {
            guard let device = metalView.device, let library = device.makeDefaultLibrary()
            else { throw EngineError("Metal indisponible") }
            // Covers the game until its first 3D frame is on screen.
            let intro = DemarrageView(frame: view.bounds, device: device, library: library)
            intro.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            intro.onReveal = { [weak self] in self?.onScreen = true }
            intro.onLeave = { [weak self] in
                self?.demarrage = nil
                self?.startAudio()
            }
            view.insertSubview(intro, belowSubview: panel)
            demarrage = intro
            var settings = (try? String(contentsOf: settingsURL, encoding: .utf8)) ?? ""
            if FileManager.default.fileExists(atPath: marker.path) {
                Journal.shared.write("Le dernier lancement s'est arrêté avant la première image. "
                    + "Effacer ce fichier pour réessayer MetalFX temporel.", to: fallback.lastPathComponent)
            }
            if FileManager.default.fileExists(atPath: fallback.path) {
                settings += "\nmode = msaa"
                Journal.shared.log("repli : MSAA (temporel-echec.txt)")
            }
            Journal.shared.phase("bibliothèque")
            arm()
            guard let village = Bundle.main.url(forResource: "village", withExtension: "nvil")
            else { throw EngineError("village absent de l'application") }
            guard let nature = Bundle.main.url(forResource: "nature", withExtension: "nnat")
            else { throw EngineError("nature absente de l'application") }
            // Drawable size of a landscape-only app; a wrong guess only means
            // the first frame makes its own targets.
            let bounds = UIScreen.main.bounds.size, scale = UIScreen.main.scale
            let output = (width: Int(max(bounds.width, bounds.height) * scale),
                          height: Int(min(bounds.width, bounds.height) * scale))
            // Loaded off the main thread: the launch picture stays up and the
            // app keeps answering while the world is read and compiled.
            DispatchQueue.global(qos: .userInteractive).async { [weak self] in
                let made = Result { try Renderer(device: device, library: library, settings: settings, village: village, nature: nature, output: output) }
                DispatchQueue.main.async { self?.ready(made) }
            }
        } catch {
            fail(error)
        }

        let arguments = ProcessInfo.processInfo.arguments
        if arguments.contains("-stats") { panel.open() }
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(interrupted), name: UIApplication.willResignActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(resumed), name: UIApplication.didBecomeActiveNotification, object: nil)
        center.addObserver(self, selector: #selector(lowMemory), name: UIApplication.didReceiveMemoryWarningNotification, object: nil)
        center.addObserver(self, selector: #selector(screenshot), name: UIApplication.userDidTakeScreenshotNotification, object: nil)

        if arguments.contains("-probe"), let device = metalView.device {
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
                for (name, _) in Probe.tests {
                    print("PROBE \(name) start")
                    print(Probe.run(name, on: device))
                    fflush(stdout)
                }
            }
        }
    }

    private func ready(_ made: Result<Renderer, Error>) {
        do {
            let renderer = try made.get()
            self.renderer = renderer
            if let saved = UserDefaults.standard.object(forKey: "tone") as? Int, let curve = ToneCurve(rawValue: saved) {
                renderer.tone = curve
            }
            if !renderer.settingsErrors.isEmpty { Journal.shared.log(renderer.settingsErrors) }
            Journal.shared.phase("moteur")
            if ProcessInfo.processInfo.arguments.contains("-report") {
                noolume_demo_report(renderer.game)
                panel.showReport(reportText(renderer))
            }
        } catch {
            fail(error)
        }
    }

    private func fail(_ error: Error) {
        failure = "\(error)"
        Journal.shared.log("erreur : \(error)")
        demarrage?.cancel()
        demarrage = nil
        panel.showReport("noolum ne peut pas démarrer :\n\(error)")
    }

    private func arm() {
        armed = true
        try? "1".write(to: marker, atomically: true, encoding: .utf8)
    }

    private func disarm() {
        guard armed else { return }
        armed = false
        try? FileManager.default.removeItem(at: marker)
    }

    @objc private func interrupted() {
        // Leaving the app is not a crash.
        disarm()
        // Nothing is drawn nor measured in the background.
        metalView.isPaused = true
        audio?.pause()
        // A pause is not a slow frame, and a run that was left is not valid.
        lastDraw = 0
        releaseTouches()
        if let renderer, !renderer.text(1).isEmpty {
            noolume_run(renderer.game, 99)
            Journal.shared.log("mesure annulée : application quittée")
            UIApplication.shared.isIdleTimerDisabled = false
            panel.showProgress("")
            panel.showReport("Mesure annulée : l'application a été quittée.\nLa relancer sans toucher à l'écran.")
        }
        Journal.shared.flush()
    }

    @objc private func resumed() {
        lastDraw = 0
        metalView.isPaused = false
        audio?.resume()
    }

    @objc private func screenshot() {
        events.insert(.screenshot)
    }

    @objc private func lowMemory() {
        events.insert(.memory)
        Journal.shared.log("alerte mémoire : \(Journal.footprintMB) Mo utilisés")
    }

    private func act(_ action: Panel.Action) {
        guard let renderer else { return }
        events.insert(.button)
        if action != .close {
            renderer.resetPassTimes()
            probe.reset()
        }
        switch action {
        case .mode:
            arm()
            noolume_cycle(renderer.game, 0)
        case .tier: noolume_cycle(renderer.game, 1)
        case .village: noolume_cycle(renderer.game, 2)
        case .rate: noolume_cycle(renderer.game, 3)
        case .nature: renderer.nature.toggle()
        case .lamps: renderer.lamps.toggle()
        case .exposure: renderer.fixedExposure.toggle()
        case .solidPlants: renderer.solidPlants.toggle()
        case .tone:
            renderer.tone = ToneCurve(rawValue: (renderer.tone.rawValue + 1) % ToneCurve.allCases.count) ?? .neutral
            UserDefaults.standard.set(renderer.tone.rawValue, forKey: "tone")
        case .trial, .modes, .tiers:
            noolume_run(renderer.game, action == .trial ? 0 : action == .modes ? 1 : 2)
            UIApplication.shared.isIdleTimerDisabled = true
            panel.showProgress(renderer.text(1))
        case .sound:
            soundOn.toggle()
            audio?.setEnabled(soundOn)
            UserDefaults.standard.set(soundOn, forKey: "sound")
            panel.showSound(soundOn)
        case .close: break
        }
        refresh(force: true)
    }

    // MARK: touches

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) { send(touches, 0) }
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) { send(touches, 1) }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) { send(touches, 2) }
    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) { send(touches, 3) }

    /// The rules (stick, camera, jump) are in the core, where they are tested.
    private func send(_ touches: Set<UITouch>, _ phase: UInt32) {
        guard let renderer else { return }
        for touch in touches {
            let point = touch.location(in: view)
            noolume_touch(renderer.game, UInt64(UInt(bitPattern: ObjectIdentifier(touch).hashValue)), phase,
                          Float(point.x), Float(point.y), Float(view.bounds.width), touch.timestamp)
        }
    }

    private func releaseTouches() {
        if let renderer { noolume_touch_clear(renderer.game) }
    }

    // MARK: frames

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        let entered = CACurrentMediaTime()
        let threadStart = CpuProbe.threadMs()
        let size = view.drawableSize
        guard let renderer, size.width >= 64, size.height >= 64, let commands = renderer.makeCommandBuffer() else { return }
        let now = CACurrentMediaTime()
        let first = firstDraw == 0
        if first { firstDraw = now }
        // An interval of a second or more is a pause, not a frame.
        let system = CpuProbe.System.now()
        // Backgrounding clears `lastDraw`, so such a gap is a real stall.
        let stall = lastDraw > 0 && now - lastDraw >= 1 ? (now - lastDraw) * 1000 : 0
        let elapsed = lastDraw > 0 && now - lastDraw < 1 ? Float(now - lastDraw) : 0
        lastDraw = now

        var input = FrameInput()
        input.dt = elapsed
        // Same clock as `UITouch.timestamp`.
        let fingers = noolume_touch_read(renderer.game, ProcessInfo.processInfo.systemUptime)
        input.stick = SIMD2(fingers.stick.0, fingers.stick.1)
        input.look = SIMD2(fingers.drag.0, fingers.drag.1) * 0.0055 * noolume_look_speed(renderer.game)
        input.jump = fingers.jump != 0
        input.dive = (up.isHighlighted ? 1 : 0) - (down.isHighlighted ? 1 : 0)
        let wet = info.swim > 0.5
        if wet != swimming {
            swimming = wet
            dip.impactOccurred()
            UIView.animate(withDuration: 0.25) { [down, up] in (down.alpha, up.alpha) = wet ? (1, 1) : (0, 0) }
        }
        let state = ProcessInfo.processInfo.thermalState
        if state != thermal {
            thermal = state
            events.insert(.heat)
            Journal.shared.log("chaleur : \(state.rawValue) à \(Int(now - firstDraw)) s")
        }
        input.thermal = UInt32(state.rawValue)
        input.touched = fingers.touched != 0
        // The very first frame waits for the whole world around the player.
        renderer.blocking = first

        var drawable: CAMetalDrawable?
        var waited: CFTimeInterval = 0
        let started = CACurrentMediaTime()
        do {
            info = try renderer.encode(into: commands, width: Int(size.width), height: Int(size.height), input: input) {
                let before = CACurrentMediaTime()
                drawable = view.currentDrawable
                waited = CACurrentMediaTime() - before
                return drawable?.texture
            }
        } catch {
            if failure == nil {
                failure = "\(error)"
                Journal.shared.log("erreur d'image : \(error)")
            }
            return
        }
        guard let drawable else {
            // `currentDrawable` gave up: a stall that no frame will report.
            if waited > 0.05, lostFrames < 100 {
                lostFrames += 1
                Journal.shared.log(String(format: "image perdue : écran attendu %.0f ms à %.1f s",
                                          waited * 1000, now - firstDraw))
            }
            return
        }
        if first { Journal.shared.phase("monde") }
        frames += 1
        let sent = CACurrentMediaTime()
        let sentAt = now - firstDraw
        let number = frames
        history.sent(number)
        #if !targetEnvironment(simulator)
        drawable.addPresentedHandler { [weak self] shownDrawable in
            let shown = shownDrawable.presentedTime
            DispatchQueue.main.async { self?.history.shown(number, after: shown > 0 ? (shown - sent) * 1000 : -1) }
        }
        #endif
        commands.addCompletedHandler { [weak self] done in
            // Same time base as CACurrentMediaTime.
            let late = (done.gpuEndTime - sent) * 1000
            let gpu = Float((done.gpuEndTime - done.gpuStartTime) * 1000)
            let error = done.error?.localizedDescription
            DispatchQueue.main.async {
                self?.gpuMs = gpu
                self?.history.done(number, after: late, gpu: Double(gpu))
                if gpu > 50 || late > 100, let self, self.slowCommands < 100 {
                    self.slowCommands += 1
                    Journal.shared.log(String(format: "GPU lent : exécution %.1f ms, fin %.1f ms après l'envoi, à %.1f s",
                                              gpu, late, sentAt))
                }
                if let error { Journal.shared.log("erreur GPU : \(error)") } else { self?.disarm() }
                if first {
                    self?.renderer?.note("image 1 : GPU", ms: Double(gpu))
                    self?.shown()
                }
            }
        }
        commands.present(drawable)
        commands.commit()
        if let audio { audio.update(noolume_sound(renderer.game, elapsed), dt: elapsed) }
        // Both waits are left out: the GPU one (in `encode`) and the screen one.
        let busy = (CACurrentMediaTime() - started - waited) * 1000 - info.gpuWaitMs
        let cpu = Float(busy)

        let rateChanged = view.preferredFramesPerSecond != info.fps
        if rateChanged { view.preferredFramesPerSecond = info.fps }
        var finished = false
        if elapsed > 0 {
            let ms = elapsed * 1000
            let sample = NoolumeSample(frame_ms: ms, gpu_ms: gpuMs, cpu_ms: cpu,
                                       thermal: UInt32(state.rawValue), triangles: UInt32(info.triangles))
            // At a lowered rate (long pause) a long interval is not a hitch.
            // Not hitches: frames hidden by the launch animation, the one that
            // rebuilds targets after a button, and the lowered idle rate.
            let hidden = !onScreen || afterReset || (info.fps < 60 && ms < 40)
            afterReset = info.reset
            if let line = probe.interval(Double(ms), at: now - firstDraw, hidden: hidden, system: system, events: events,
                                         context: { context(renderer, fps: info.fps) }) {
                Journal.shared.log(line)
            }
            let hitch = NoolumeHitch(at_s: Float(now - firstDraw), frame_ms: hidden ? 0 : ms,
                                     gpu_ms: gpuMs, cpu_ms: cpu, built: info.built)
            finished = noolume_sample(renderer.game, sample, hitch) != 0
        } else if let line = probe.gap(stall, at: now - firstDraw, system: system, events: events,
                                       context: { context(renderer, fps: info.fps) }) {
            Journal.shared.log(line)
        }
        // What happens from here on belongs to the next interval.
        events = []
        if rateChanged { events.insert(.rate) }
        if info.reset { events.insert(.reset) }
        if info.remade { events.insert(.targets) }
        if finished {
            events.insert(.runEnd)
            finishRun(renderer)
        }
        panelMs = 0
        if now - lastRefresh > 0.5 {
            lastRefresh = now
            let before = CACurrentMediaTime()
            refresh(force: false)
            panelMs = (CACurrentMediaTime() - before) * 1000
        }
        var parts = CpuProbe.Parts()
        parts.gpuWait = info.gpuWaitMs
        parts.screenWait = waited * 1000
        parts.core = info.planMs + info.castMs
        parts.targets = info.targetsMs
        parts.ground = info.groundMs
        parts.grass = info.grassMs
        parts.scaler = info.scalerMs
        parts.panel = panelMs
        (parts.nodes, parts.sown) = (info.nodes, info.sown)
        parts.encode = max(busy - parts.core - parts.targets - parts.ground - parts.grass - parts.scaler, 0)
        parts.total = (CACurrentMediaTime() - entered) * 1000
        parts.thread = CpuProbe.threadMs() - threadStart
        probe.keep(parts)
    }

    /// What was going on around a slow frame. Built for kept frames only.
    private func context(_ renderer: Renderer, fps: Int) -> String {
        let run = renderer.text(1)
        return (run.isEmpty ? "hors essai" : run) + " · \(fps) i/s demandés"
            + (ProcessInfo.processInfo.isLowPowerModeEnabled ? " · économie d'énergie" : "")
            + history.text
    }

    /// The first 3D frame is done: the launch animation may leave.
    private func shown() {
        Journal.shared.phase("image")
        for (name, ms) in renderer?.setupPhases ?? [] {
            let line = String(format: "préparation %@ : %.0f ms", name, ms)
            Journal.shared.log(line)
            print(line)
        }
        fflush(stdout)
        demarrage?.ready()
    }

    /// After the first picture and off the main thread: the start is not held up.
    private func startAudio() {
        let began = CACurrentMediaTime()
        Journal.shared.log("son : chargement")
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let made = Audio(files: .main)
            let ms = (CACurrentMediaTime() - began) * 1000
            DispatchQueue.main.async {
                guard let self else { return }
                self.audio = made
                made?.setEnabled(self.soundOn)
                if UIApplication.shared.applicationState == .active { made?.resume() }
                Journal.shared.log(made == nil ? "son : aucun fichier dans l'application" : String(format: "son prêt en %.0f ms", ms))
            }
        }
    }

    private func finishRun(_ renderer: Renderer) {
        UIApplication.shared.isIdleTimerDisabled = false
        panel.showProgress("")
        let text = reportText(renderer)
        Journal.shared.log(text)
        let stamp = Int(Date().timeIntervalSince1970)
        Journal.shared.writeLater(renderer.text(3), to: "mesure-\(stamp).csv")
        Journal.shared.writeLater(text, to: "bilan-\(stamp).txt")
        panel.showReport(text)
    }

    private func reportText(_ renderer: Renderer) -> String {
        "noolum \(version) · \(UIDevice.current.model) · iOS \(UIDevice.current.systemVersion)\n"
            + renderer.text(2)
            + renderer.text(4) + "\n"
            + probe.report + "\n"
            + "courbe \(renderer.tone.name) · \(renderer.natureSummary) · lampes \(renderer.lamps ? "oui" : "non") · plantes pleines \(renderer.solidPlants ? "oui" : "non") · expo MetalFX \(renderer.fixedExposure ? "fixe" : "auto")\nGPU par passe (moyenne de l'essai) : \(renderer.passReport)\n"
            + "3D \(info.renderWidth)×\(info.renderHeight) · mémoire \(Journal.footprintMB) Mo, pic \(Journal.peakMB) (dont Metal \(renderer.device.currentAllocatedSize / 1_048_576))\n"
            + renderer.memoryReport + "\n"
            + "démarrage (ms) : " + Journal.shared.startupText + "\n" + startupDetail(renderer) + "\n" + Self.unmeasured
    }

    private func startupDetail(_ renderer: Renderer) -> String {
        "préparation (ms) : " + renderer.setupPhases.map { String(format: "%@ %.0f", $0.0, $0.1) }.joined(separator: " · ")
    }

    /// Changes whose effect was never measured on an iPhone (docs/tech/integration-013.md).
    private static let unmeasured = """
        NON MESURÉ sur iPhone : « scène (pixels) » avec « Plantes pleines » oui puis non, même vue ; \
        lectures sautées du sol, de l'eau et du village (pas d'interrupteur : comparer à la 0.12.0) ; \
        mémoire et pic au chargement, démarrage à froid (à comparer à la 0.12.0) ; couches orm partagées ; chauffe ; animation de démarrage (temps GPU, effet sur « monde », \
        couleurs à l'écran, pendant la sortie en HDR).
        """

    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "?"
    }

    private func refresh(force: Bool) {
        guard let renderer else { return }
        let slow = renderer.text(5)
        if !slow.isEmpty { Journal.shared.log(slow) }
        panel.showProgress(renderer.text(1))
        if panel.isOpen || force {
            let temporal = info.mode == .temporal ? "" : " (affiché : \(info.mode == .spatial ? "spatial" : "MSAA"))"
            panel.show("""
            noolum \(version) · \(renderer.text(6))\(temporal)
            \(renderer.text(0))
            3D \(info.renderWidth)×\(info.renderHeight) · chaleur \(thermalName) · \(Journal.footprintMB) Mo, Metal \(renderer.device.currentAllocatedSize / 1_048_576) (pic \(Journal.peakMB), libre \(Journal.availableMB))
            \(renderer.memoryReport)
            \(renderer.text(4))
            \(probe.live)
            \(probe.report)
            courbe des couleurs : \(renderer.tone.name)
            \(renderer.natureSummary) · lampes \(renderer.lamps ? "oui" : "non") · plantes pleines \(renderer.solidPlants ? "oui" : "non") · expo MetalFX \(renderer.fixedExposure ? "fixe" : "auto")
            GPU par passe : \(renderer.passReport)
            démarrage (ms) : \(Journal.shared.startupText)
            \(startupDetail(renderer))
            \(Self.unmeasured)
            \(renderer.settingsErrors)
            """)
        }
        if !logged, frames >= 30, Journal.shared.phases.contains(where: { $0.0 == "image" }) {
            logged = true
            print("noolum \(renderer.text(0)) | \(Journal.shared.startupText)")
            fflush(stdout)
        }
    }

    private var thermalName: String {
        ["nominal", "modéré", "élevé", "critique"][min(max(thermal.rawValue, 0), 3)]
    }
}
