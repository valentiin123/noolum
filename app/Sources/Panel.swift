import UIKit

/// The measurements, hidden until the small dot of the top right corner is
/// touched, and the report of a run, readable on one screenshot.
final class Panel: UIView {
    enum Action: Int { case mode, tier, trial, modes, tiers, close, village, rate, tone, nature, lamps, solidPlants, sound, exposure }

    var act: ((Action) -> Void)?
    private var soundButton = UIButton(type: .system)
    /// The sound button says whether the sound is on: it is remembered.
    func showSound(_ on: Bool) { soundButton.setTitle(on ? "Son : oui" : "Son : non", for: .normal) }
    private let dot = UIButton(type: .custom)
    private let text = UILabel()
    private let box = UIStackView()
    private let progress = UILabel()
    private let reportText = UILabel()
    private let report = UIView()

    var isOpen: Bool { !box.isHidden }

    override init(frame: CGRect) {
        super.init(frame: frame)

        func label(_ l: UILabel, _ size: CGFloat) {
            l.numberOfLines = 0
            l.font = .monospacedSystemFont(ofSize: size, weight: .medium)
            l.textColor = .white
            l.adjustsFontSizeToFitWidth = true
            l.minimumScaleFactor = 0.6
        }
        func button(_ title: String, _ action: Action) -> UIButton {
            let b = UIButton(type: .system)
            b.setTitle(title, for: .normal)
            b.setTitleColor(.white, for: .normal)
            b.titleLabel?.font = .systemFont(ofSize: 13, weight: .semibold)
            b.backgroundColor = UIColor(white: 1, alpha: 0.18)
            b.layer.cornerRadius = 8
            b.contentEdgeInsets = UIEdgeInsets(top: 8, left: 10, bottom: 8, right: 10)
            b.tag = action.rawValue
            b.addTarget(self, action: #selector(tapped(_:)), for: .touchUpInside)
            return b
        }

        /// The label in a view that scrolls once it is taller than its room.
        func scrolling(_ l: UILabel) -> UIScrollView {
            let s = UIScrollView()
            s.indicatorStyle = .white
            l.translatesAutoresizingMaskIntoConstraints = false
            s.addSubview(l)
            let content = s.contentLayoutGuide, shown = s.frameLayoutGuide
            // As tall as the text, unless the screen says otherwise.
            let tall = shown.heightAnchor.constraint(equalTo: content.heightAnchor)
            tall.priority = UILayoutPriority(UILayoutPriority.defaultHigh.rawValue - 1)
            NSLayoutConstraint.activate([
                l.topAnchor.constraint(equalTo: content.topAnchor),
                l.bottomAnchor.constraint(equalTo: content.bottomAnchor),
                l.leadingAnchor.constraint(equalTo: content.leadingAnchor),
                l.trailingAnchor.constraint(equalTo: content.trailingAnchor),
                shown.widthAnchor.constraint(equalTo: content.widthAnchor),
                tall,
            ])
            return s
        }
        let figures = scrolling(text), summary = scrolling(reportText)

        dot.backgroundColor = UIColor(white: 1, alpha: 0.35)
        dot.layer.cornerRadius = 6
        dot.addTarget(self, action: #selector(toggle), for: .touchUpInside)

        label(text, 11)
        label(progress, 12)
        label(reportText, 13)
        // Two rows: one did not fit across an iPhone 13.
        func row(_ views: [UIView]) -> UIStackView {
            let r = UIStackView(arrangedSubviews: views)
            r.spacing = 6
            return r
        }
        soundButton = button("Son : oui", .sound)
        let buttons = UIStackView(arrangedSubviews: [
            row([button("Mode", .mode), button("Palier", .tier), button("Village", .village), button("Courbe", .tone), soundButton,
                 button("Nature ancienne / nouvelle", .nature), button("Lampes", .lamps)]),
            row([button("Auto / 30 / 60", .rate), button("Essai 10 min", .trial),
                 button("Comparer modes", .modes), button("Comparer paliers", .tiers), button("Plantes pleines", .solidPlants),
                 button("Expo MetalFX", .exposure)]),
        ])
        buttons.axis = .vertical
        buttons.alignment = .leading
        buttons.spacing = 6
        box.axis = .vertical
        box.spacing = 8
        box.alignment = .leading
        // Buttons first: the figures can be taller than the screen.
        box.addArrangedSubview(buttons)
        box.addArrangedSubview(figures)
        box.backgroundColor = UIColor(white: 0, alpha: 0.6)
        box.layer.cornerRadius = 10
        box.isLayoutMarginsRelativeArrangement = true
        box.layoutMargins = UIEdgeInsets(top: 8, left: 8, bottom: 8, right: 8)
        box.isHidden = true

        report.backgroundColor = UIColor(white: 0, alpha: 0.82)
        report.layer.cornerRadius = 12
        report.isHidden = true
        let close = button("Fermer", .close)

        for v in [box, progress, report, dot] as [UIView] {
            v.translatesAutoresizingMaskIntoConstraints = false
            addSubview(v)
        }
        for v in [summary, close] as [UIView] {
            v.translatesAutoresizingMaskIntoConstraints = false
            report.addSubview(v)
        }
        let safe = safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            dot.topAnchor.constraint(equalTo: safe.topAnchor, constant: 10),
            dot.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),
            dot.widthAnchor.constraint(equalToConstant: 12),
            dot.heightAnchor.constraint(equalToConstant: 12),
            box.topAnchor.constraint(equalTo: safe.topAnchor, constant: 6),
            box.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 6),
            box.trailingAnchor.constraint(lessThanOrEqualTo: dot.leadingAnchor, constant: -10),
            box.bottomAnchor.constraint(lessThanOrEqualTo: safe.bottomAnchor, constant: -6),
            progress.bottomAnchor.constraint(equalTo: safe.bottomAnchor, constant: -6),
            progress.centerXAnchor.constraint(equalTo: centerXAnchor),
            report.centerXAnchor.constraint(equalTo: centerXAnchor),
            report.centerYAnchor.constraint(equalTo: centerYAnchor),
            report.widthAnchor.constraint(lessThanOrEqualTo: safe.widthAnchor, constant: -16),
            report.heightAnchor.constraint(lessThanOrEqualTo: safe.heightAnchor, constant: -8),
            summary.topAnchor.constraint(equalTo: report.topAnchor, constant: 10),
            summary.leadingAnchor.constraint(equalTo: report.leadingAnchor, constant: 12),
            summary.trailingAnchor.constraint(equalTo: report.trailingAnchor, constant: -12),
            close.topAnchor.constraint(equalTo: summary.bottomAnchor, constant: 6),
            close.centerXAnchor.constraint(equalTo: report.centerXAnchor),
            close.bottomAnchor.constraint(equalTo: report.bottomAnchor, constant: -8),
        ])
    }

    required init?(coder: NSCoder) { fatalError("no storyboard") }

    // Touches outside the controls belong to the game.
    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {
        // The dot is small: a generous area around it opens the panel.
        if dot.frame.insetBy(dx: -22, dy: -22).contains(point) { return dot }
        let hit = super.hitTest(point, with: event)
        return hit === self ? nil : hit
    }

    @objc private func toggle() { box.isHidden.toggle() }

    func open() { box.isHidden = false }

    @objc private func tapped(_ sender: UIButton) {
        guard let action = Action(rawValue: sender.tag) else { return }
        if action == .close { report.isHidden = true } else { act?(action) }
    }

    func show(_ string: String) { text.text = string }

    func showProgress(_ string: String) {
        progress.text = string
        if !string.isEmpty { box.isHidden = true }
    }

    func showReport(_ string: String) {
        reportText.text = string
        report.isHidden = false
        box.isHidden = true
    }
}
