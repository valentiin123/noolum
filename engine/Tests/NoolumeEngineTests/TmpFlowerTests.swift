import Foundation
import Metal
import XCTest
@testable import NoolumeEngine

final class TmpFlowerTests: XCTestCase {
    func testTmpPictures() throws {
        let env = ProcessInfo.processInfo.environment
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let out = URL(fileURLWithPath: env["NOOLUME_OUT"]!)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        for (name, view) in Renderer.views.sorted(by: { $0.key < $1.key }) {
            var pictures: [Image] = []
            for path in [env["TMP_WAS"]!, env["NOOLUME_METALLIB"]!, env["TMP_NONE"]!] {
                let r = try Renderer(device: device, library: device.makeLibrary(URL: URL(fileURLWithPath: path)),
                                     settings: "mode = msaa\nrender_scale = 1", village: URL(fileURLWithPath: env["NOOLUME_VILLAGE"]!),
                                     nature: URL(fileURLWithPath: env["NOOLUME_NATURE"]!), output: nil)
                pictures.append(try r.still(width: 1688, height: 780, at: view).0)
            }
            func count(_ a: Image, _ b: Image) -> Int {
                (0..<(1688 * 780)).filter { i in (0..<3).contains { abs(Int(a.bgra[i * 4 + $0]) - Int(b.bgra[i * 4 + $0])) > 6 } }.count
            }
            print("FLOWERS \(name) foliage=\(count(pictures[0], pictures[1])) flowers=\(count(pictures[1], pictures[2]))")
            for (label, p) in zip(["was", "new"], pictures) { try p.writePNG(to: out.appendingPathComponent("f-\(name)-\(label).png")) }
        }
    }
}
