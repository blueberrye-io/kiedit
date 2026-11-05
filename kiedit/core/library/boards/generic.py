"""Factory for generic perfboards."""

from kiedit.core.model.board import Board


# Common off-the-shelf perfboard sizes (rows x cols at 2.54mm pitch)
COMMON_SIZES = {
    "small":  (18, 24),   # ~46x61mm — typical small perfboard
    "medium": (24, 32),   # ~61x81mm
    "large":  (30, 40),   # ~76x102mm
    "half_eurocard": (32, 39),  # 80x100mm — half Eurocard
    "eurocard": (39, 64),       # 100x160mm — full Eurocard
}


def make_generic(rows: int, cols: int, pitch_mm: float = 2.54,
                 name: str = "") -> Board:
    """Create a generic (all-free) perfboard."""
    return Board.generic(rows, cols, pitch_mm, name)


def make_common(size_name: str, pitch_mm: float = 2.54) -> Board:
    """Create a common off-the-shelf perfboard by name."""
    if size_name not in COMMON_SIZES:
        available = ", ".join(COMMON_SIZES.keys())
        raise ValueError(f"Unknown size '{size_name}'. Available: {available}")
    rows, cols = COMMON_SIZES[size_name]
    return Board.generic(rows, cols, pitch_mm, name=f"Perfboard {size_name}")
