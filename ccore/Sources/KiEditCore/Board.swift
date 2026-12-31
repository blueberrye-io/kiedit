import Foundation

/// A perfboard or breadboard, stored exactly as in a .kiedit file.
public struct Board: Hashable, Sendable {
    /// Extra millimetres below a row.
    public struct Gap: Hashable, Sendable {
        public var afterRow: Int
        public var mm: Double
        public init(afterRow: Int, mm: Double) { self.afterRow = afterRow; self.mm = mm }
    }

    public var name = ""
    public var rows, cols: Int
    public var pitch: Double
    public var sku: String?
    public var details = ""
    /// The DIP channel of a breadboard.
    public var channel: Gap?
    public var extraGaps: [Gap] = []
    public var rowLabels: [String] = []
    /// Rows joined per column (a–e, f–j) …
    public var stripGroups: [[Int]] = []
    /// … and rows joined along their whole length (power rails).
    public var busRows: [Int] = []
    public var zones: [Zone] = []

    public static func perfboard(rows: Int, cols: Int, pitch: Double = 2.54) -> Board {
        Board(name: "Generic \(rows)x\(cols) (\(pitch)mm)", rows: rows, cols: cols, pitch: pitch)
    }

    /// 63 columns full size, 30 half, 17 mini.  With rails the rows are
    /// t+ t- a…j b- b+, without them a…j.
    public static func breadboard(cols: Int, rails: Bool) -> Board {
        let top = rails ? 2 : 0
        var b = Board(name: "Breadboard \(cols)", rows: rails ? 14 : 10, cols: cols, pitch: 2.54)
        b.channel = Gap(afterRow: top + 4, mm: 5.08)
        if rails {
            b.extraGaps = [Gap(afterRow: 1, mm: 2.54), Gap(afterRow: 11, mm: 2.54)]
            b.rowLabels = ["t+", "t-"] + "abcdefghij".map(String.init) + ["b-", "b+"]
            b.stripGroups = [Array(2...6), Array(7...11)]
            b.busRows = [0, 1, 12, 13]
        }
        return b
    }

    public var hasStrips: Bool { channel != nil || !stripGroups.isEmpty || !busRows.isEmpty }

    /// Position in millimetres, gaps included.
    public func position(of hole: Hole) -> (x: Double, y: Double) {
        let gaps = ([channel].compactMap { $0 } + extraGaps).filter { hole.row > $0.afterRow }
        return (Double(hole.col) * pitch, Double(hole.row) * pitch + gaps.reduce(0) { $0 + $1.mm })
    }

    public func label(ofRow row: Int) -> String {
        if rowLabels.indices.contains(row) { return rowLabels[row] }
        return (0...25).contains(row) ? String(UnicodeScalar(UInt8(97 + row))) : String(row)
    }
}

public struct Zone: Hashable, Sendable {
    public enum Kind: String, Codable, Sendable { case free, fixed }
    public struct PreRoute: Hashable, Codable, Sendable {
        public var net: String
        public var pads: [Hole]
    }
    public var name = ""
    public var kind = Kind.fixed
    public var origin: Hole
    public var rows, cols: Int
    /// Kept as they are in the file.
    public var fixedComponents: [JSON] = []
    public var preRoutes: [PreRoute] = []

    public init(name: String = "", kind: Kind = .fixed, origin: Hole, rows: Int, cols: Int) {
        self.name = name; self.kind = kind; self.origin = origin; self.rows = rows; self.cols = cols
    }
}

/// Any JSON value, for parts of a file that are only passed through.
public enum JSON: Hashable, Sendable, Codable {
    case null, bool(Bool), int(Int), number(Double), string(String), array([JSON]), object([String: JSON])

    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let v = try? c.decode(Bool.self) { self = .bool(v) }
        else if let v = try? c.decode(Int.self) { self = .int(v) }
        else if let v = try? c.decode(Double.self) { self = .number(v) }
        else if let v = try? c.decode(String.self) { self = .string(v) }
        else if let v = try? c.decode([JSON].self) { self = .array(v) }
        else { self = .object(try c.decode([String: JSON].self)) }
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .null: try c.encodeNil()
        case .bool(let v): try c.encode(v)
        case .int(let v): try c.encode(v)
        case .number(let v): try c.encode(v)
        case .string(let v): try c.encode(v)
        case .array(let v): try c.encode(v)
        case .object(let v): try c.encode(v)
        }
    }
}

// MARK: - File format

extension Hole: Codable {                       // [row, col]
    public init(from decoder: Decoder) throws {
        var c = try decoder.unkeyedContainer()
        self.init(try c.decode(Int.self), try c.decode(Int.self))
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.unkeyedContainer()
        try c.encode(row)
        try c.encode(col)
    }
}

extension Zone: Codable {
    enum Key: String, CodingKey {
        case name, zone_type, row_start, col_start, rows, cols, fixed_components, pre_routes
    }
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        self.init(name: try c.decodeIfPresent(String.self, forKey: .name) ?? "",
                  kind: try c.decode(Kind.self, forKey: .zone_type),
                  origin: Hole(try c.decode(Int.self, forKey: .row_start), try c.decode(Int.self, forKey: .col_start)),
                  rows: try c.decode(Int.self, forKey: .rows), cols: try c.decode(Int.self, forKey: .cols))
        fixedComponents = try c.decodeIfPresent([JSON].self, forKey: .fixed_components) ?? []
        preRoutes = try c.decodeIfPresent([PreRoute].self, forKey: .pre_routes) ?? []
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        try c.encode(name, forKey: .name)
        try c.encode(kind, forKey: .zone_type)
        try c.encode(origin.row, forKey: .row_start)
        try c.encode(origin.col, forKey: .col_start)
        try c.encode(rows, forKey: .rows)
        try c.encode(cols, forKey: .cols)
        if !fixedComponents.isEmpty { try c.encode(fixedComponents, forKey: .fixed_components) }
        if !preRoutes.isEmpty { try c.encode(preRoutes, forKey: .pre_routes) }
    }
}

extension Board: Codable {
    enum Key: String, CodingKey {
        case name, rows, cols, pitch_mm, gap_after_row, gap_mm, extra_gaps, row_labels
        case strip_groups, bus_rows, sku, description, zones
    }
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Key.self)
        self.init(name: try c.decode(String.self, forKey: .name),
                  rows: try c.decode(Int.self, forKey: .rows), cols: try c.decode(Int.self, forKey: .cols),
                  pitch: try c.decodeIfPresent(Double.self, forKey: .pitch_mm) ?? 2.54)
        sku = try c.decodeIfPresent(String.self, forKey: .sku)
        details = try c.decodeIfPresent(String.self, forKey: .description) ?? ""
        if let row = try c.decodeIfPresent(Int.self, forKey: .gap_after_row) {
            channel = Gap(afterRow: row, mm: try c.decodeIfPresent(Double.self, forKey: .gap_mm) ?? 0)
        }
        extraGaps = try (c.decodeIfPresent([String: Double].self, forKey: .extra_gaps) ?? [:]).map {
            guard let row = Int($0.key) else {
                throw DecodingError.dataCorruptedError(forKey: .extra_gaps, in: c, debugDescription: "row \($0.key)")
            }
            return Gap(afterRow: row, mm: $0.value)
        }.sorted { $0.afterRow < $1.afterRow }
        rowLabels = try c.decodeIfPresent([String].self, forKey: .row_labels) ?? []
        stripGroups = try c.decodeIfPresent([[Int]].self, forKey: .strip_groups) ?? []
        busRows = try c.decodeIfPresent([Int].self, forKey: .bus_rows) ?? []
        zones = try c.decodeIfPresent([Zone].self, forKey: .zones) ?? []
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Key.self)
        try c.encode(name, forKey: .name)
        try c.encode(rows, forKey: .rows)
        try c.encode(cols, forKey: .cols)
        try c.encode(pitch, forKey: .pitch_mm)
        try c.encodeIfPresent(channel?.afterRow, forKey: .gap_after_row)
        try c.encodeIfPresent(channel?.mm, forKey: .gap_mm)
        if !extraGaps.isEmpty {
            try c.encode(Dictionary(extraGaps.map { (String($0.afterRow), $0.mm) }, uniquingKeysWith: +),
                         forKey: .extra_gaps)
        }
        if !rowLabels.isEmpty { try c.encode(rowLabels, forKey: .row_labels) }
        if !stripGroups.isEmpty { try c.encode(stripGroups, forKey: .strip_groups) }
        if !busRows.isEmpty { try c.encode(busRows, forKey: .bus_rows) }
        if let sku, !sku.isEmpty { try c.encode(sku, forKey: .sku) }
        if !details.isEmpty { try c.encode(details, forKey: .description) }
        if !zones.isEmpty { try c.encode(zones, forKey: .zones) }
    }
}
