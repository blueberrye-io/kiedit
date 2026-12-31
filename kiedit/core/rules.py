"""Rule checker (ERC/DRC) — find design errors before soldering or export.

Builds on the geometric netlist (:meth:`Project.netlist`) and the per-pin
no-connect state (:attr:`Component.no_connect`).  Because nets in KiEdit are
emergent from geometry, the checker is essentially a connectivity audit — the
inverse of the router.

``check(project)`` returns a list of :class:`Finding` objects (error / warning
/ info), each pointing at the component, pin, pad and nets involved.  It is
usable interactively (``pb.check()``) and as a gate before the KiCad export.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


_RANK = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
_GLYPH = {Severity.ERROR: "✗", Severity.WARNING: "⚠", Severity.INFO: "ℹ"}

# Power-supply pin names (from the component library).
_POWER_POS = {"VCC", "VDD", "VS", "VCC1", "VCC2", "AVCC", "V+"}
_POWER_NEG = {"GND", "GND2", "VSS", "VEE", "V-", "AGND"}
_POWER_PINS = _POWER_POS | _POWER_NEG
_DECOUPLE_NEAR = 5      # grid units a decoupling cap may sit from a power pin


def _ref_prefix(ref: str) -> str:
    return "".join(ch for ch in ref if ch.isalpha()).upper()


@dataclass
class Finding:
    """One rule-check result, pointing at what and where."""

    severity: Severity
    rule: str                                   # machine id, e.g. "short"
    message: str
    component: str | None = None
    pin: str | None = None
    pad: tuple[int, int] | None = None
    nets: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        where = ""
        if self.component:
            where = f" [{self.component}{('.' + self.pin) if self.pin else ''}]"
        elif self.pad:
            where = f" @{self.pad}"
        return f"{_GLYPH[self.severity]} {self.severity.value}/{self.rule}:{where} {self.message}"

    __repr__ = __str__


def check(project, *, power: bool = True, decoupling: bool = False) -> list[Finding]:
    """Run the rules over *project* and return findings, errors first.

    Args:
        power: check that IC power pins (VCC/GND-family) are connected
            (warning).  On by default.
        decoupling: check that each IC has a decoupling capacitor near its
            power pins (warning).  Off by default — it is a fuzzy proximity
            heuristic, so opt in with ``decoupling=True``.
    """
    from kiedit.core import native      # native needs Finding from here
    if native.enabled():
        try:
            return native.check(project, power=power, decoupling=decoupling)
        except native.Unsupported:
            pass
    return check_python(project, power=power, decoupling=decoupling)


def check_python(project, *, power: bool = True, decoupling: bool = False) -> list[Finding]:
    """The rules in Python; :func:`check` prefers the C core."""
    nl = project.netlist()
    findings: list[Finding] = []

    # 1. Shorts — one physical net carrying two or more declared names.
    for net in nl.shorts():
        names = sorted(net.declared)
        findings.append(Finding(
            Severity.ERROR, "short",
            f"nets {', '.join(names)} are electrically connected",
            pad=min(net.holes), nets=names,
        ))

    # 2. Fragmented nets — one declared name split into disconnected pieces.
    for name, parts in sorted(nl.fragments().items()):
        findings.append(Finding(
            Severity.ERROR, "net_split",
            f"net '{name}' is split into {len(parts)} disconnected pieces",
            nets=[name],
        ))

    # 3. Dangling pins — unconnected and *not* an intentional open.  A pin
    #    leaves no_connect only once it has been wired (or declared via
    #    connect()), so this catches "was connected, now floating" and
    #    "declared but never actually routed".
    for comp in project.components:
        for pin_name, r, c in comp.pin_positions():
            if nl.is_pin_connected(comp.ref, pin_name):
                continue
            if pin_name in comp.no_connect:
                continue                        # intentional open — fine
            findings.append(Finding(
                Severity.ERROR, "dangling_pin",
                "expected to be connected but is floating",
                component=comp.ref, pin=pin_name, pad=(r, c),
            ))

    # 4. Single-pin nets — a named net that reaches fewer than two pins has
    #    nothing (or not enough) to connect.
    for net in nl.nets:
        if net.declared and len(net.pins) < 2:
            findings.append(Finding(
                Severity.WARNING, "single_pin_net",
                f"net '{net.name}' connects only {len(net.pins)} pin(s)",
                pad=min(net.holes), nets=sorted(net.declared),
            ))

    # 5. Wire through a pin — a wire whose *interior* (not an endpoint) runs
    #    over a component pin, likely an unintended connection.  A pin the
    #    user has intentionally connected (cleared from no_connect, e.g. as a
    #    named mid-point of a daisy-chain wire) is trusted and not flagged.
    pin_at = {
        (r, c): (comp, name)
        for comp in project.components
        for name, r, c in comp.pin_positions()
    }
    for wire in project.wires:
        for (r, c) in wire.path[1:-1]:
            owner = pin_at.get((r, c))
            if owner is None:
                continue
            comp, name = owner
            if name not in comp.no_connect:
                continue                    # intentionally connected — trusted
            findings.append(Finding(
                Severity.WARNING, "wire_through_pin",
                f"wire '{wire.net}' routes through this pin",
                component=comp.ref, pin=name, pad=(r, c), nets=[wire.net],
            ))

    # 6. Power sanity — a power pin (VCC/GND-family) left unconnected.  Only
    #    the *never-wired* case (still in no_connect) is flagged here; a wired-
    #    then-unwired power pin is already a dangling_pin error.
    if power:
        for comp in project.components:
            for pin_name, r, c in comp.pin_positions():
                if pin_name not in _POWER_PINS:
                    continue
                if nl.is_pin_connected(comp.ref, pin_name):
                    continue
                if pin_name not in comp.no_connect:
                    continue                    # already a dangling_pin error
                findings.append(Finding(
                    Severity.WARNING, "power_unconnected",
                    f"power pin {pin_name} is not connected",
                    component=comp.ref, pin=pin_name, pad=(r, c),
                ))

    # 7. Decoupling capacitor near each IC's power pins (fuzzy, opt-in).
    if decoupling:
        cap_holes = [
            (r, c)
            for comp in project.components if _ref_prefix(comp.ref) == "C"
            for _name, r, c in comp.pin_positions()
        ]
        for comp in project.components:
            if comp.comp_def.category not in ("ic", "mcu"):
                continue
            power_holes = [
                (r, c) for name, r, c in comp.pin_positions()
                if name in _POWER_PINS
            ]
            if not power_holes:
                continue
            near = any(
                abs(pr - cr) + abs(pc - cc) <= _DECOUPLE_NEAR
                for (pr, pc) in power_holes for (cr, cc) in cap_holes
            )
            if not near:
                findings.append(Finding(
                    Severity.WARNING, "decoupling_missing",
                    "no decoupling capacitor near its power pins",
                    component=comp.ref,
                ))

    findings.sort(key=lambda f: (_RANK[f.severity], f.rule,
                                 f.component or "", f.pad or (0, 0)))
    return findings


def format_findings(findings: list[Finding]) -> str:
    """A human-readable report with a summary count line."""
    if not findings:
        return "✓ No issues found."
    n_err = sum(1 for f in findings if f.severity is Severity.ERROR)
    n_warn = sum(1 for f in findings if f.severity is Severity.WARNING)
    n_info = sum(1 for f in findings if f.severity is Severity.INFO)
    head = f"{n_err} error(s), {n_warn} warning(s), {n_info} info"
    return "\n".join([head, *(str(f) for f in findings)])


class RuleCheckError(Exception):
    """Raised when a strict export is blocked by rule-check errors."""

    def __init__(self, findings: list[Finding]):
        self.findings = findings
        super().__init__(
            "Design has rule-check errors (pass strict=False to override):\n"
            + format_findings(findings)
        )
