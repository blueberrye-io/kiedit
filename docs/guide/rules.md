# Rule checking

```python
for finding in pb.check():
    print(finding)
```

The checker reads the **physical** netlist — the actual copper — so it
tells you about the board you built, not the one you meant to build.

```text
✗ error/short: @(4, 6) nets GND, VCC are electrically connected
⚠ warning/dangling_pin: [U1.OUT] pin is unconnected
```

An empty list means nothing to report.

## The rules

| Rule | Severity | Fires when |
|---|---|---|
| `short` | error | One physical net carries two or more declared names |
| `net_split` | error | One declared name ended up as several disconnected islands |
| `dangling_pin` | error | A pin is unconnected **and** not marked no-connect |
| `single_pin_net` | warning | A named net reaches fewer than two pins |
| `wire_through_pin` | warning | A wire runs across a foreign pin as an intermediate point |
| `power_unconnected` | warning | An IC power pin (VCC/VDD/VSS/GND/VEE…) was never wired |
| `decoupling_missing` | warning | An IC has no decoupling capacitor nearby (**opt-in**) |

Two of these deserve a note.

**`short` is layer-aware.** A component-side jumper passing over a
base-side trace is not a connection, and is not reported as one.

**`decoupling_missing` is off by default.** It is a proximity heuristic —
it guesses from distance whether a capacitor is "near" an IC's power pins —
and heuristics that cry wolf get ignored wholesale. Opt in when you want
it:

```python
pb.check(decoupling=True)
pb.check(power=False)            # or turn the power checks off
```

## Findings

Each result is a {class}`~kiedit.core.rules.Finding` pointing at what and
where:

```python
finding.severity     # Severity.ERROR / WARNING / INFO
finding.rule         # machine-readable id, e.g. "short"
finding.message      # human-readable text
finding.component    # "U1", if it is about a component
finding.pin          # "VCC", if it is about a pin
finding.pad          # (row, col), if it is about a hole
finding.nets         # net names involved
```

The `rule` field is the stable one — filter and act on that rather than on
message text:

```python
errors = [f for f in pb.check() if f.severity is Severity.ERROR]
shorts = [f for f in pb.check() if f.rule == "short"]
```

## The no-connect asymmetry

`dangling_pin` deserves explaining, because its behaviour is deliberate and
looks odd at first.

Every pin starts marked no-connect. Wiring it clears the flag — and the
flag **stays** cleared if the wire is later removed. So:

- Never-touched pin → intentional open → silence.
- Once-wired, now-floating pin → probably an accident → error.

Deleting a wire therefore tells you about it, while an unused IC leg does
not nag forever. To silence a pin on purpose, say so:

```python
pb.no_connect("U1.7")
```

## Gating the export

The KiCad export runs the checker and refuses on errors:

```python
from kiedit.export.kicad import export_kicad_project

export_kicad_project(project, "out/")                 # raises RuleCheckError
export_kicad_project(project, "out/", strict=False)   # exports anyway
```

Warnings never block. `strict=False` is the escape hatch for exporting a
work in progress.

## Using it directly

```python
from kiedit.core.rules import check, Severity

findings = check(project, power=True, decoupling=False)
```
