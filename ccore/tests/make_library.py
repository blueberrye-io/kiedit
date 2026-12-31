"""Export the component library for the Swift package.

    PYTHONPATH=. python ccore/tests/make_library.py
"""

import json
from pathlib import Path

from kiedit.core.library.components import COMPONENT_LIBRARY


def library():
    return {name: {
        "name": d.name, "category": d.category, "description": d.description, "body": d.body,
        "kicad_symbol": d.kicad_symbol, "kicad_footprint": d.kicad_footprint,
        "pins": [[p.name, p.pin_number, p.row_offset, p.col_offset] for p in d.pins],
    } for name, d in sorted(COMPONENT_LIBRARY.items())}


TARGET = Path(__file__).resolve().parent.parent / "Sources/KiEditCore/Resources/library.json"

if __name__ == "__main__":
    lines = ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
                       for k, v in library().items())
    TARGET.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    print(TARGET, len(library()), "parts")
