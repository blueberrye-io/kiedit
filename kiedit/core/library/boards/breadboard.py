"""Factory for standard breadboards (Steckbretter).

A breadboard has two terminal strips (rows a-e and f-j) separated by
a DIP channel.  Each strip has 5 rows of holes at 2.54 mm pitch; the
centre-to-centre distance from row e to row f is 7.62 mm (= 2.54 + 5.08 mm
gap), matching standard DIP IC pin spacing.

Common sizes:
    full  — 830 tie points, 63 columns  (MB-102 style)
    half  — 400 tie points, 30 columns  (BB-400 style)
    mini  — 170 tie points, 17 columns  (SYB-170 style)
"""

from __future__ import annotations

from kiedit.core.model.board import Board


# (cols, description)
BREADBOARD_SIZES: dict[str, tuple[int, str]] = {
    "full": (63, "830-point breadboard (MB-102)"),
    "half": (30, "400-point breadboard (BB-400)"),
    "mini": (17, "170-point breadboard (SYB-170)"),
}

# Breadboard row labels (a-j) — top half a-e, bottom half f-j
ROW_LABELS = list("abcdefghij")

# Physical gap between row e (index 4) and row f (index 5).
# e-to-f centre distance = 7.62 mm; normal pitch = 2.54 mm → extra = 5.08 mm
DIP_GAP_MM = 5.08


# Rails sit one extra pitch away from the terminal strips.
RAIL_GAP_MM = 2.54
RAIL_LABELS_TOP = ["t+", "t-"]
RAIL_LABELS_BOTTOM = ["b-", "b+"]


def make_breadboard(size: str = "full", rails: bool = False) -> Board:
    """Create a standard breadboard.

    Args:
        size:  "full" (63 cols), "half" (30 cols), or "mini" (17 cols)
        rails: Add the two power rails above and below the terminal strips
               (rows "t+", "t-" on top, "b-", "b+" at the bottom).  Each rail
               is connected along its whole length.  Off by default, so the
               classic a–j grid (row 0 = a) stays unchanged.

    Returns:
        Board with 10 rows (a-j) — 14 with rails —, the requested column
        count, and a DIP gap between rows e and f.
    """
    if size not in BREADBOARD_SIZES:
        available = ", ".join(BREADBOARD_SIZES.keys())
        raise ValueError(f"Unknown breadboard size '{size}'. Available: {available}")

    cols, desc = BREADBOARD_SIZES[size]
    if not rails:
        return Board(
            name=f"Breadboard {size} ({desc})",
            rows=10,          # a-j
            cols=cols,
            pitch_mm=2.54,
            gap_after_row=4,  # gap between row e (4) and row f (5)
            gap_mm=DIP_GAP_MM,
            description=desc,
        )
    labels = RAIL_LABELS_TOP + ROW_LABELS + RAIL_LABELS_BOTTOM   # 14 rows
    top = len(RAIL_LABELS_TOP)                                     # a = row 2
    return Board(
        name=f"Breadboard {size} ({desc})",
        rows=len(labels),
        cols=cols,
        pitch_mm=2.54,
        gap_after_row=top + 4,            # DIP channel between e and f
        gap_mm=DIP_GAP_MM,
        extra_gaps={top - 1: RAIL_GAP_MM, top + 9: RAIL_GAP_MM},
        row_labels=labels,
        strip_groups=[tuple(range(top, top + 5)), tuple(range(top + 5, top + 10))],
        bus_rows=(0, 1, top + 10, top + 11),
        description=desc + " with power rails",
    )


def row_label(row: int) -> str:
    """Convert a grid row index (0-9) to a breadboard row label (a-j)."""
    if 0 <= row < len(ROW_LABELS):
        return ROW_LABELS[row]
    return str(row)


def label_to_row(label: str) -> int:
    """Convert a breadboard row label (a-j) to a grid row index."""
    label = label.lower()
    if label in ROW_LABELS:
        return ROW_LABELS.index(label)
    raise ValueError(f"Unknown row label '{label}'. Expected a-j.")
