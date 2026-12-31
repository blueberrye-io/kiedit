import Foundation

/// Library entry: the shape of a part and its names elsewhere.
public struct PartType: Hashable, Sendable, Decodable {
    public struct Pin: Hashable, Sendable, Codable {        // [name, number, row, col]
        public var name, number: String
        public var offset: Hole
        public init(name: String, number: String, offset: Hole) {
            self.name = name; self.number = number; self.offset = offset
        }
        public init(from decoder: Decoder) throws {
            var c = try decoder.unkeyedContainer()
            name = try c.decode(String.self)
            if let n = try? c.decode(Int.self) { number = String(n) } else { number = try c.decode(String.self) }
            offset = Hole(try c.decode(Int.self), try c.decode(Int.self))
        }
        public func encode(to encoder: Encoder) throws {
            var c = encoder.unkeyedContainer()
            try c.encode(name)
            try c.encode(number)
            try c.encode(offset.row)
            try c.encode(offset.col)
        }
    }
    public var name, category, description, body, kicadSymbol, kicadFootprint: String
    public var pins: [Pin]

    enum CodingKeys: String, CodingKey {
        case name, category, description, body, pins
        case kicadSymbol = "kicad_symbol", kicadFootprint = "kicad_footprint"
    }

    /// Exported from the Python library by ccore/tests/make_library.py.
    public static let library: [String: PartType] = {
        let url = Bundle.module.url(forResource: "library", withExtension: "json")!
        return try! JSONDecoder().decode([String: PartType].self, from: Data(contentsOf: url))
    }()
}

/// A complete design: what a .kiedit file holds.
public struct Design: Hashable, Sendable {
    public struct Part: Hashable, Sendable {
        public var ref: String
        /// Name in the library.  Parts placed by span bring their own pins.
        public var type: String
        public var pins: [PartType.Pin]
        public var body: String
        public var origin: Hole
        public var quarterTurns: Int
        public var value: String
        /// Pin names left open on purpose; all of them until first wired.
        public var noConnect: Set<String>

        public init(_ ref: String, type: String, pins: [PartType.Pin], body: String = "",
                    at origin: Hole, quarterTurns: Int = 0, value: String = "") {
            self.ref = ref; self.type = type; self.pins = pins; self.body = body
            self.origin = origin; self.quarterTurns = quarterTurns; self.value = value
            noConnect = Set(pins.map(\.name))
        }
        /// A part from the library, or nil if there is none of that name.
        public init?(_ ref: String, _ type: String, at origin: Hole, quarterTurns: Int = 0, value: String = "") {
            guard let t = PartType.library[type] else { return nil }
            self.init(ref, type: type, pins: t.pins, body: t.body, at: origin, quarterTurns: quarterTurns, value: value)
        }

        var component: Component {
            Component(ref: ref,
                      pins: pins.map { .init($0.offset, name: $0.name, noConnect: noConnect.contains($0.name)) },
                      origin: origin, quarterTurns: quarterTurns,
                      isIC: ["ic", "mcu"].contains(PartType.library[type]?.category))
        }
        public func hole(ofPin i: Int) -> Hole {
            let o = pins[i].offset
            let turned = switch quarterTurns {
            case 1: Hole(-o.col, o.row)
            case 2: Hole(-o.row, -o.col)
            case 3: Hole(o.col, -o.row)
            default: o
            }
            return Hole(origin.row + turned.row, origin.col + turned.col)
        }
    }

    public enum EditError: Error, Equatable {
        case duplicateRef(String)
        case unknownRef(String)
        case doesNotFit(Fit)
    }

    public var name: String
    public var board: Board
    public private(set) var parts: [Part] = []
    public private(set) var wires: [Wire] = []

    public init(name: String, board: Board) { self.name = name; self.board = board }

    /// The same design for routing, placement and rule check.  Component
    /// indices are those of `parts`.
    public var project: Project {
        var p = Project(board: board)
        p.components = parts.map(\.component)
        p.wires = wires
        return p
    }

    public mutating func add(_ part: Part) throws {
        if parts.contains(where: { $0.ref == part.ref }) { throw EditError.duplicateRef(part.ref) }
        let fit = try project.fit(part.component)
        guard fit == .fits else { throw EditError.doesNotFit(fit) }
        parts.append(part)
    }

    public mutating func move(_ ref: String, to origin: Hole, quarterTurns: Int? = nil) throws {
        guard let i = parts.firstIndex(where: { $0.ref == ref }) else { throw EditError.unknownRef(ref) }
        var part = parts[i]
        part.origin = origin
        part.quarterTurns = quarterTurns ?? part.quarterTurns
        let fit = try project.fit(part.component, ignoring: i)
        guard fit == .fits else { throw EditError.doesNotFit(fit) }
        parts[i] = part
    }

    public mutating func remove(_ ref: String) throws {
        guard let i = parts.firstIndex(where: { $0.ref == ref }) else { throw EditError.unknownRef(ref) }
        parts.remove(at: i)
    }

    /// Adds a wire.  Pins at its two ends now count as meant to be connected.
    public mutating func add(_ wire: Wire) throws {
        guard let first = wire.path.first, let last = wire.path.last else { throw CoreError.invalid("empty wire") }
        for h in wire.path where !(0..<board.rows ~= h.row && 0..<board.cols ~= h.col) {
            throw CoreError.outsideBoard("wire of \(wire.net)")
        }
        wires.append(wire)
        for i in parts.indices {
            for k in parts[i].pins.indices where [first, last].contains(parts[i].hole(ofPin: k)) {
                parts[i].noConnect.remove(parts[i].pins[k].name)
            }
        }
    }

    public mutating func removeWire(at index: Int) { wires.remove(at: index) }

    /// Routes the nets and adds the wires; nothing changes if that fails.
    @discardableResult
    public mutating func autoroute(_ nets: [Net]) throws -> Routing {
        let result = try project.route(nets)
        for w in result.wires { try add(w) }
        return result
    }
}

// MARK: - .kiedit files

extension Design: Codable {
    enum Key: String, CodingKey { case kiedit_version, name, board, components, wires }

    public init(contentsOf url: URL) throws {
        self = try JSONDecoder().decode(Design.self, from: Data(contentsOf: url))
    }
    public func write(to url: URL) throws { try fileData().write(to: url, options: .atomic) }
    public func fileData() throws -> Data {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        return try e.encode(self)
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        name = try c.decode(String.self, forKey: .name)
        board = try c.decode(Board.self, forKey: .board)
        parts = try c.decodeIfPresent([Part].self, forKey: .components) ?? []
        wires = try c.decodeIfPresent([Wire].self, forKey: .wires) ?? []
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        try c.encode("0.1.0", forKey: .kiedit_version)
        try c.encode(name, forKey: .name)
        try c.encode(board, forKey: .board)
        try c.encode(parts, forKey: .components)
        try c.encode(wires, forKey: .wires)
    }
}

extension Design.Part: Codable {
    enum Key: String, CodingKey { case ref, component, row, col, rotation, pins, body, value, no_connect }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        let type = try c.decode(String.self, forKey: .component)
        let stored = try c.decodeIfPresent([PartType.Pin].self, forKey: .pins)
        guard let pins = stored ?? PartType.library[type]?.pins else {
            throw DecodingError.dataCorruptedError(forKey: .component, in: c, debugDescription: "unknown part \(type)")
        }
        let degrees = try c.decodeIfPresent(Int.self, forKey: .rotation) ?? 0
        guard [0, 90, 180, 270].contains(degrees) else {
            throw DecodingError.dataCorruptedError(forKey: .rotation, in: c, debugDescription: "\(degrees) degrees")
        }
        let body = stored == nil ? PartType.library[type]!.body : try c.decodeIfPresent(String.self, forKey: .body) ?? ""
        self.init(try c.decode(String.self, forKey: .ref), type: type, pins: pins, body: body,
                  at: Hole(try c.decode(Int.self, forKey: .row), try c.decode(Int.self, forKey: .col)),
                  quarterTurns: degrees / 90, value: try c.decodeIfPresent(String.self, forKey: .value) ?? "")
        if let open = try c.decodeIfPresent(Set<String>.self, forKey: .no_connect) { noConnect = open }
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        try c.encode(ref, forKey: .ref)
        try c.encode(type, forKey: .component)
        try c.encode(origin.row, forKey: .row)
        try c.encode(origin.col, forKey: .col)
        if quarterTurns != 0 { try c.encode(quarterTurns * 90, forKey: .rotation) }
        let library = PartType.library[type]
        if library?.pins != pins || library?.body != body {
            try c.encode(pins, forKey: .pins)
            if !body.isEmpty { try c.encode(body, forKey: .body) }
        }
        if !value.isEmpty { try c.encode(value, forKey: .value) }
        try c.encode(noConnect.sorted(), forKey: .no_connect)
    }
}

extension Wire: Codable {
    enum Key: String, CodingKey { case net, path, layer }
    static let layerNames = ["B.Cu", "F.Cu"]

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        let name = try c.decodeIfPresent(String.self, forKey: .layer) ?? "F.Cu"     // as Python reads it
        guard let layer = Self.layerNames.firstIndex(of: name) else {
            throw DecodingError.dataCorruptedError(forKey: .layer, in: c, debugDescription: "layer \(name)")
        }
        self.init(net: try c.decode(String.self, forKey: .net), path: try c.decode([Hole].self, forKey: .path),
                  layer: Layer(rawValue: layer)!)
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        try c.encode(net, forKey: .net)
        try c.encode(path, forKey: .path)
        if layer == .back { try c.encode("B.Cu", forKey: .layer) }
    }
}
