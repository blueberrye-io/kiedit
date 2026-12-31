/// Swift face of the C core.  Value types in, value types out; the C objects
/// live only for the duration of a call, so nothing here needs locking.
import CKiEdit

public struct Hole: Hashable, Sendable {
    public var row, col: Int
    public init(_ row: Int, _ col: Int) { self.row = row; self.col = col }

    init(_ c: ki_hole) { self.init(Int(c.row), Int(c.col)) }
    var c: ki_hole { ki_hole(row: Int32(clamping: row), col: Int32(clamping: col)) }
}

public enum Layer: Int, Sendable { case back, front }

public struct Wire: Hashable, Sendable {
    public var net: String
    public var path: [Hole]
    public var layer: Layer
    public init(net: String, path: [Hole], layer: Layer = .back) {
        self.net = net; self.path = path; self.layer = layer
    }
}

public struct Component: Hashable, Sendable {
    public struct Pin: Hashable, Sendable {
        /// Offset from the origin, before rotation.
        public var offset: Hole
        public var name: String
        /// Open on purpose.  Cleared for good once the pin is wired.
        public var noConnect: Bool
        public init(_ offset: Hole, name: String = "", noConnect: Bool = true) {
            self.offset = offset; self.name = name; self.noConnect = noConnect
        }
    }
    public var ref: String
    public var pins: [Pin]
    public var origin: Hole
    public var quarterTurns: Int
    public var isIC: Bool
    public init(ref: String = "", pins: [Pin], origin: Hole, quarterTurns: Int = 0, isIC: Bool = false) {
        self.ref = ref; self.pins = pins; self.origin = origin
        self.quarterTurns = quarterTurns; self.isIC = isIC
    }
}

public struct Net: Hashable, Sendable {
    public struct Pin: Hashable, Sendable {
        public var component, pin: Int
        public init(component: Int, pin: Int) { self.component = component; self.pin = pin }
    }
    public var name: String
    public var pads: [Hole]
    /// Only for placement: pins that move with their component.
    public var pins: [Pin]
    public init(_ name: String, pads: [Hole] = [], pins: [Pin] = []) {
        self.name = name; self.pads = pads; self.pins = pins
    }
}

public enum CoreError: Error, Equatable {
    case invalid(String)
    case outsideBoard(String)
    case unroutable(String)

    static func check(_ code: Int32, _ what: @autoclosure () -> String) throws {
        if code == KI_ERR_BOUNDS.rawValue { throw CoreError.outsideBoard(what()) }
        if code < 0 { throw CoreError.invalid(what()) }
    }
}

public struct RouteEvent: Hashable, Sendable {
    public enum Kind: Int, Sendable {
        case iterationStarted, netStarted, wireAdded, wireRipped
        case wireRerouted, netRouted, netFailed, routeComplete
    }
    public var kind: Kind
    public var iteration: Int
    public var net: String?
    public var wire: Wire?
}

public struct Routing: Sendable {
    public var wires: [Wire]
    /// Everything the router did, for step-by-step display.
    public var events: [RouteEvent]
}

public struct Netlist: Sendable {
    /// Declared wire names of each physical net; two or more are a short.
    public let names: [[String]]
    let cols: Int
    let back, front: [Int]
    let pins: [[Int]]

    /// Net at a hole.  Without a layer: back side first, then front.
    public func net(at hole: Hole, layer: Layer? = nil) -> Int? {
        guard hole.col >= 0, hole.col < cols, hole.row >= 0, hole.row < back.count / cols else { return nil }
        let i = hole.row * cols + hole.col
        let net = layer == .front || (layer == nil && back[i] < 0) ? front[i] : back[i]
        return net < 0 ? nil : net
    }
    public func net(component: Int, pin: Int) -> Int? {
        guard pins.indices.contains(component), pins[component].indices.contains(pin) else { return nil }
        return pins[component][pin]
    }
    public var shorts: [Int] { names.indices.filter { names[$0].count > 1 } }
}

public struct Finding: Hashable, Sendable {
    public enum Severity: Int, Sendable { case error, warning }
    public var severity: Severity
    /// "short", "net_split", "dangling_pin", "single_pin_net",
    /// "wire_through_pin", "power_unconnected" or "decoupling_missing"
    public var rule: String
    public var message: String
    public var component, pin: Int?
    public var hole: Hole?
    public var nets: [String]
}

public enum Fit: Equatable, Sendable {
    case fits
    case outsideBoard(Hole)
    case fixedZone(Hole)
    case overlaps(component: Int, Hole)
}

public struct Placement: Sendable {
    public struct Step: Sendable {
        public var epoch: Int
        public var cost: Double
        public var components: [Component]
    }
    public var cost: Double
    public var components: [Component]
    public var steps: [Step]
}

public struct Project: Hashable, Sendable {
    public var board: Board
    public var components: [Component] = []
    public var wires: [Wire] = []
    public init(board: Board) { self.board = board }

    /// Routes the nets.  The project itself stays as it is.
    public func route(_ nets: [Net], baseLayer: Layer = .back) throws -> Routing {
        try withHandles(nets) { project, cNets in
            var options = ki_route_options()
            ki_route_options_init(&options)
            options.layer = Int32(baseLayer.rawValue)
            let r = ki_route(project, cNets, &options)!
            defer { ki_routing_free(r) }
            let message = String(cString: ki_routing_message(r))
            if ki_routing_status(r) == KI_ERR_UNROUTABLE.rawValue { throw CoreError.unroutable(message) }
            try CoreError.check(ki_routing_status(r), message)
            func wire(_ w: ki_wire) -> Wire {
                Wire(net: nets[Int(w.net)].name,
                     path: UnsafeBufferPointer(start: w.path, count: Int(w.n)).map(Hole.init),
                     layer: Layer(rawValue: Int(w.layer))!)
            }
            return Routing(
                wires: (0..<ki_routing_wire_count(r)).map { wire(ki_routing_wire(r, $0)) },
                events: (0..<ki_routing_event_count(r)).map {
                    let e = ki_routing_event(r, $0)
                    return RouteEvent(kind: .init(rawValue: Int(e.kind))!, iteration: Int(e.iteration),
                                      net: e.net < 0 ? nil : nets[Int(e.net)].name,
                                      wire: e.wire.n == 0 ? nil : wire(e.wire))
                })
        }
    }

    /// The electrically connected holes, found from geometry alone.
    public func netlist() throws -> Netlist {
        try withHandles([]) { project, _ in
            let l = ki_netlist_build(project)!
            defer { ki_netlist_free(l) }
            func grid(_ layer: Int32) -> [Int] {
                (0..<board.rows).flatMap { r in (0..<board.cols).map { Int(ki_netlist_at(l, Int32(r), Int32($0), layer)) } }
            }
            return Netlist(
                names: (0..<ki_netlist_count(l)).map { net in
                    (0..<ki_netlist_name_count(l, net)).map { String(cString: ki_netlist_name(l, net, $0)) }
                },
                cols: board.cols, back: grid(0), front: grid(1),
                pins: components.indices.map { c in
                    components[c].pins.indices.map { Int(ki_netlist_of_pin(l, Int32(c), Int32($0))) }
                })
        }
    }

    /// Mistakes to mend before soldering, errors first.
    public func check(power: Bool = true, decoupling: Bool = false) throws -> [Finding] {
        try withHandles([]) { project, _ in
            let r = ki_check(project, power, decoupling)!
            defer { ki_report_free(r) }
            return (0..<ki_report_count(r)).map {
                let f = ki_report_finding(r, $0)
                return Finding(
                    severity: .init(rawValue: Int(f.severity))!,
                    rule: String(cString: f.rule), message: String(cString: f.message),
                    component: f.comp < 0 ? nil : Int(f.comp), pin: f.pin < 0 ? nil : Int(f.pin),
                    hole: f.hole.row < 0 ? nil : Hole(f.hole),
                    nets: (0..<Int(f.n_nets)).map { String(cString: f.nets[$0]!) })
            }
        }
    }

    /// May the component sit where it says?  `ignoring`: its own index while
    /// it is being moved.
    public func fit(_ c: Component, ignoring: Int? = nil) throws -> Fit {
        try withHandles([]) { project, _ in
            var hole = ki_hole(), other: Int32 = -1
            let code = ki_project_fit(project, c.pins.map(\.offset.c), Int32(c.pins.count),
                                      c.origin.c.row, c.origin.c.col, Int32(clamping: c.quarterTurns),
                                      Int32(clamping: ignoring ?? -1), &hole, &other)
            try CoreError.check(code, "component \(c.ref)")
            switch UInt32(code) {
            case KI_OUTSIDE.rawValue: return .outsideBoard(Hole(hole))
            case KI_FIXED_ZONE.rawValue: return .fixedZone(Hole(hole))
            case KI_OVERLAPS.rawValue: return .overlaps(component: Int(other), Hole(hole))
            default: return .fits
            }
        }
    }

    /// Moves components so that the nets get short.  Same seed, same result.
    public func placed(for nets: [Net], fixed: Set<Int> = [], seed: UInt64 = 0,
                       epochs: Int = 80) throws -> Placement {
        try withHandles(nets) { project, cNets in
            let log = PlacementLog(components: components, project: project)
            var options = ki_place_options()
            ki_place_options_init(&options)
            options.seed = seed
            options.epochs = Int32(clamping: epochs)
            options.context = Unmanaged.passUnretained(log).toOpaque()
            options.callback = { context, epoch, cost in
                Unmanaged<PlacementLog>.fromOpaque(context!).takeUnretainedValue()
                    .record(epoch: Int(epoch), cost: cost)
            }
            let cost = components.indices.map(fixed.contains).withUnsafeBufferPointer {
                options.fixed = $0.baseAddress
                return withExtendedLifetime(log) { ki_place(project, cNets, &options) }
            }
            if cost < 0 { throw CoreError.invalid("nets or options") }
            return Placement(cost: cost, components: log.current(), steps: log.steps)
        }
    }

    private func withHandles<T>(_ nets: [Net], _ body: (OpaquePointer, OpaquePointer) throws -> T) throws -> T {
        guard let handle = ki_board_create(Int32(clamping: board.rows), Int32(clamping: board.cols), board.pitch)
        else { throw CoreError.invalid("board size") }
        defer { ki_board_free(handle) }
        if let c = board.channel {
            try CoreError.check(ki_board_set_channel(handle, Int32(clamping: c.afterRow), c.mm), "channel")
        }
        for g in board.extraGaps {
            try CoreError.check(ki_board_add_gap(handle, Int32(clamping: g.afterRow), g.mm), "gap")
        }
        for group in board.stripGroups {
            try CoreError.check(ki_board_add_strip_group(
                handle, group.map { Int32(clamping: $0) }, Int32(group.count)), "strip group")
        }
        for row in board.busRows {
            try CoreError.check(ki_board_add_bus_row(handle, Int32(clamping: row)), "bus row")
        }
        for z in board.zones {
            ki_board_add_zone(handle, z.kind == .fixed, z.origin.c.row, z.origin.c.col,
                              Int32(clamping: z.rows), Int32(clamping: z.cols))
        }
        let project = ki_project_create(handle)!
        defer { ki_project_free(project) }
        for (i, c) in components.enumerated() {
            let id = ki_project_add_component(
                project, c.pins.map(\.offset.c), Int32(c.pins.count), c.origin.c.row, c.origin.c.col,
                Int32(clamping: c.quarterTurns))
            try CoreError.check(id, "component \(c.ref.isEmpty ? String(i) : c.ref)")
            ki_project_describe(project, id, c.ref, c.isIC)
            for (k, pin) in c.pins.enumerated() {
                ki_project_describe_pin(project, id, Int32(k), pin.name, pin.noConnect)
            }
        }
        for w in wires {
            try CoreError.check(ki_project_add_wire(
                project, w.net, Int32(w.layer.rawValue), w.path.map(\.c), Int32(w.path.count)), "wire of \(w.net)")
        }
        let cNets = ki_nets_create()!
        defer { ki_nets_free(cNets) }
        for net in nets {
            let id = ki_nets_add(cNets, net.name)
            for p in net.pads { ki_nets_add_pad(cNets, id, p.c.row, p.c.col) }
            for p in net.pins {
                try CoreError.check(ki_nets_add_pin(cNets, id, Int32(clamping: p.component), Int32(clamping: p.pin)),
                                    "net \(net.name)")
            }
        }
        return try body(project, cNets)
    }
}

private final class PlacementLog {
    let components: [Component]
    let project: OpaquePointer
    var steps: [Placement.Step] = []

    init(components: [Component], project: OpaquePointer) {
        self.components = components
        self.project = project
    }
    func current() -> [Component] {
        components.indices.map { i in
            var origin = ki_hole(), turns: Int32 = 0, c = components[i]
            ki_project_component_position(project, Int32(i), &origin, &turns)
            c.origin = Hole(origin)
            c.quarterTurns = Int(turns)
            return c
        }
    }
    func record(epoch: Int, cost: Double) {
        steps.append(.init(epoch: epoch, cost: cost, components: current()))
    }
}
