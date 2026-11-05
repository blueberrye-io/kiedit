# Nets and connectivity

This is the idea the rest of KiEdit is built on, so it is worth a page.

## There is no netlist file

Most EDA tools keep a netlist as a separate document: a list saying *these
pins belong together*, maintained alongside the layout, and kept in sync by
discipline. KiEdit does not have one. **What is connected is whatever the
copper says is connected.**

`project.netlist()` reconstructs that from the geometry: it runs union-find
over every `(row, col, layer)` hole touched by a wire, a component pin, or
a board strip, and hands back the physical nets that emerge. It is
layer-aware, so a component-side jumper crossing over a base-side trace is
correctly *not* a connection.

Everything downstream reads from that one source of truth — the rule
checker, the KiCad export's net assignment, the schematic's pin labels.
Nothing can drift out of sync with the layout, because nothing is stored
separately from it.

```python
nl = pb.project.netlist()

nl.net_at(4, 6)                 # which net is this hole on?
nl.net_of_pin("U1", "VCC")      # which net is this pin on?
nl.is_pin_connected("U1", "7")
nl.shorts()                     # one physical net, several declared names
nl.fragments()                  # one name, several disconnected islands
```

## Three ways to say "connect these"

They differ in *when* the copper appears and *what* the statement sticks to.

### `connect()` — declare, then route

The usual one. It records an intent; `autoroute()` turns it into wire.

```python
pb.connect("U1.VCC", "R1.1", "J1.1", net="VCC", color="red")
pb.autoroute()
```

The pending list is consumed by `autoroute()` — a `connect()` is
**one-shot**. Declare, route, done.

### `net()` — a schematic-style label

Says a pin belongs to a named net, without saying anything about position.

```python
pb.net("GND", "U1.8", "R2.2", "C1.2")
pb.net("VCC", "U1.16", (0, 0))       # a raw hole acts as a fixed anchor
```

Labels **persist** and calls with the same name accumulate. Because a label
sticks to the *pin* rather than to a hole, it survives the component being
moved — which is exactly what the placement optimiser needs. If you intend
to use {doc}`autoplace <placement>`, declare connectivity this way.

### `wire()` — draw it yourself

Places copper along an explicit path, right now. No router involved.

```python
pb.wire("a3", "b3", "b7", color="red")
```

For when you know exactly what you want, or want to pin down one critical
run and let the router handle the rest.

## Logical versus physical

Two netlists coexist, and the difference is the point:

| | Comes from | Answers |
|---|---|---|
| **Logical** | `net()` labels, `connect()` calls | What *should* be connected |
| **Physical** | `project.netlist()` over the geometry | What *is* connected |

The router's job is to make the second match the first. The rule checker's
job is to tell you where it does not — a `VCC` and a `GND` that ended up on
the same physical net is a short; a `SIG` that ended up as two separate
islands is a fragmented net.

## No-connect

Every pin of a freshly placed component starts life marked *no-connect* —
intentionally open. The flag clears when the pin is wired, and once cleared
it stays cleared.

That small asymmetry carries real meaning:

- A pin **never touched** is an intentional open. Silence.
- A pin that **was wired and now is not** is a mistake. Flagged as
  `dangling_pin`.

So deleting a wire tells you about it, while an unused IC leg does not
nag. To silence a pin deliberately — an unused gate, an NC leg:

```python
pb.no_connect("U1.7", "U1.NC")
```

This drives the SVG markers too: unconnected pins get a ring, grey for
intentionally open and red for dangling. Render with `show_nc=True` to see
them as a live checklist.
