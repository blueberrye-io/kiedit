import Foundation
import Testing
@testable import KiEditCore

/// golden.json holds circuits with the results of the Python prototype
/// (ccore/tests/make_golden.py).  Swift must arrive at the same holes.
struct GoldenTests {
    struct Golden: Decodable {
        struct RawWire: Decodable { let net: String, layer: Int, path: [[Int]] }
        struct RawPart: Decodable { let pins: [[Int]], row: Int, col: Int, turns: Int }
        struct RawProject: Decodable {
            let rows, cols: Int, pitch: Double, breadboard, rails: Bool
            let fixedZones: [[Int]], components: [RawPart], wires: [RawWire]
        }
        struct RawNet: Decodable { let name: String, pads: [[Int]], pins: [[Int]]? }
        struct RoutingCase: Decodable {
            let name: String, project: RawProject, nets: [RawNet], routed: [RawWire], error: String
        }
        struct NetlistCase: Decodable { let name: String, project: RawProject, count: Int, shorts: [[String]] }
        struct PlacementCase: Decodable {
            let name: String, seed: UInt64, epochs: Int, project: RawProject, nets: [RawNet]
            let cost: Double, positions: [[Int]]
        }
        struct FileCase: Decodable { let file: Design, findings: [[String]] }
        let files: [FileCase], routing: [RoutingCase], netlist: [NetlistCase], placement: [PlacementCase]
    }

    static let golden: Golden = {
        let url = Bundle.module.url(forResource: "golden", withExtension: "json")!
        return try! JSONDecoder().decode(Golden.self, from: Data(contentsOf: url))
    }()

    func hole(_ v: [Int]) -> Hole { Hole(v[0], v[1]) }
    func wire(_ w: Golden.RawWire) -> Wire {
        Wire(net: w.net, path: w.path.map(hole), layer: Layer(rawValue: w.layer)!)
    }
    func net(_ n: Golden.RawNet) -> Net {
        Net(n.name, pads: n.pads.map(hole), pins: (n.pins ?? []).map { .init(component: $0[0], pin: $0[1]) })
    }
    func project(_ p: Golden.RawProject) -> Project {
        var board = p.breadboard ? Board.breadboard(cols: p.cols, rails: p.rails)
                                 : Board.perfboard(rows: p.rows, cols: p.cols, pitch: p.pitch)
        board.zones = p.fixedZones.map { Zone(origin: hole($0), rows: $0[2], cols: $0[3]) }
        var out = Project(board: board)
        out.components = p.components.map {
            Component(pins: $0.pins.map { .init(hole($0)) }, origin: Hole($0.row, $0.col), quarterTurns: $0.turns)
        }
        out.wires = p.wires.map(wire)
        #expect(out.board.rows == p.rows)
        return out
    }

    @Test func routing() throws {
        #expect(Self.golden.routing.count > 30)
        for c in Self.golden.routing {
            do {
                let result = try project(c.project).route(c.nets.map(net))
                #expect(c.error == "", "\(c.name)")
                #expect(result.wires == c.routed.map(wire), "\(c.name)")
                #expect(result.events.last?.kind == .routeComplete)
            } catch CoreError.unroutable(let message) {
                #expect(message == c.error, "\(c.name)")
            }
        }
    }

    @Test func netlists() throws {
        for c in Self.golden.netlist {
            let p = project(c.project), list = try p.netlist()
            #expect(list.names.count == c.count, "\(c.name)")
            #expect(Set(list.shorts.map { list.names[$0] }) == Set(c.shorts), "\(c.name)")
            for w in p.wires { #expect(list.names[list.net(at: w.path[0], layer: w.layer)!].contains(w.net)) }
        }
    }

    @Test func placements() throws {
        for c in Self.golden.placement {
            let result = try project(c.project).placed(for: c.nets.map(net), seed: c.seed, epochs: c.epochs)
            #expect(result.cost == c.cost, "\(c.name)")
            #expect(result.components.map { [$0.origin.row, $0.origin.col, $0.quarterTurns] } == c.positions, "\(c.name)")
            #expect(result.steps.last?.components == result.components)
        }
    }

    @Test func badInput() {
        var p = Project(board: .perfboard(rows: 5, cols: 5))
        #expect(throws: CoreError.self) { try p.route([Net("a", pads: [Hole(0, 0), Hole(9, 9)])]) }
        p.components = [Component(pins: [.init(Hole(0, 0)), .init(Hole(0, 9))], origin: Hole(0, 0))]
        #expect(throws: CoreError.outsideBoard("component 0")) { try p.netlist() }
        #expect(throws: CoreError.self) { try Project(board: .perfboard(rows: 0, cols: 5)).netlist() }
    }

    @Test func filesSurviveARoundTrip() throws {
        let url = Bundle.module.url(forResource: "golden", withExtension: "json")!
        let raw = try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as! [String: Any]
        let cases = raw["files"] as! [[String: Any]]
        #expect(cases.count == Self.golden.files.count && cases.count > 3)
        for (c, want) in zip(Self.golden.files, cases) {
            let written = try JSONSerialization.jsonObject(with: c.file.fileData()) as! NSDictionary
            #expect(written == want["file"] as! NSDictionary, "\(c.file.name)")
        }
    }

    @Test func ruleChecks() throws {
        for c in Self.golden.files {
            let found = try c.file.project.check(decoupling: true).map { f -> [String] in
                let part = f.component.map { c.file.parts[$0] }
                return [f.severity == .error ? "error" : "warning", f.rule, part?.ref ?? "",
                        f.pin.map { part!.pins[$0].name } ?? "",
                        f.hole.map { "(\($0.row), \($0.col))" } ?? "None", f.message] + f.nets
            }
            #expect(found == c.findings, "\(c.file.name)")
        }
        #expect(Self.golden.files.contains { !$0.findings.isEmpty })
    }

    @Test func editing() throws {
        var d = Design(name: "Blinker", board: .perfboard(rows: 12, cols: 12))
        try d.add(Design.Part("R1", "Resistor", at: Hole(2, 2), value: "330")!)
        #expect(Design.Part("X", "gibt es nicht", at: Hole(0, 0)) == nil)
        #expect(throws: Design.EditError.duplicateRef("R1")) { try d.add(d.parts[0]) }
        let led = Design.Part("D1", "LED", at: Hole(2, 5))!
        #expect(throws: Design.EditError.doesNotFit(.overlaps(component: 0, Hole(2, 5)))) { try d.add(led) }
        try d.add(Design.Part("D1", "LED", at: Hole(6, 5))!)
        try d.move("R1", to: Hole(3, 2))                    // over its own old place
        #expect(throws: Design.EditError.doesNotFit(.outsideBoard(Hole(3, 12)))) { try d.move("R1", to: Hole(3, 8)) }

        try d.autoroute([Net("a", pads: [d.parts[0].hole(ofPin: 1), d.parts[1].hole(ofPin: 0)])])
        #expect(d.parts[0].noConnect == ["1"])
        #expect(try d.project.check().isEmpty)
        while !d.wires.isEmpty { d.removeWire(at: 0) }
        #expect(try d.project.check().map(\.rule) == ["dangling_pin", "dangling_pin"])
        #expect(try JSONDecoder().decode(Design.self, from: d.fileData()) == d)
    }

    @Test func boardGeometry() {
        let b = Board.breadboard(cols: 30, rails: true)
        let p = b.position(of: Hole(13, 1))
        #expect(p.x == 2.54 && abs(p.y - (13 * 2.54 + 5.08 + 2.54 + 2.54)) < 1e-9)
        #expect((0..<14).map(b.label) == ["t+", "t-", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "b-", "b+"])
    }
}
