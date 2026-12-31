# KiEdit core in C

One implementation of the parts that compute, for every front end:

| Part | File | Python |
|---|---|---|
| Board, components, nets | `model.c` | `core/model/` |
| Perfboard autorouter | `copper.c` | `core/router.py` |
| Breadboard jumper wires | `bridges.c` | `core/bridges.py` |
| Netlist from geometry | `netlist.c` | `core/netlist.py` |
| Rule check | `rules.c` | `core/rules.py` |
| Placement | `placer.c` | `core/placer.py` |

- **C interface:** `Sources/CKiEdit/include/kiedit.h` (C11, no dependencies).
- **Python/Jupyter:** `kiedit/core/native.py` (ctypes). KiEdit uses it once `make -C ccore`
  has run, otherwise it computes in Python. `KIEDIT_CORE=python` switches it off.
- **macOS/iPad:** Swift package `KiEditCore`, with `.kiedit` files and the component library.

Still Python only: drawing, story video, KiCad export and import, 3D jig, the
notebook API, and the functions `find_path` / `route_net`, which `Router` does
not use.

## Commands

```bash
make            # build/libkiedit.dylib
make test       # Python comparison, then Swift with AddressSanitizer (needs Xcode)
make bench      # Python against C
make data       # after changes to the Python library or prototype: refresh library.json, golden.json
```

## How it is checked

`tests/test_core.py` runs random circuits through both implementations and
compares wires, events, messages and costs exactly. A change to a router, the
placer or the rules therefore belongs in both places.

KiEdit falls back to Python for what the C core refuses: parts outside the
board, unknown layers, and, in the rule check, parts with several pins of one
name (L293D).

## Long run with sanitizers

`tests/soak.py` repeats the comparisons of `test_core.py` on other random circuits, in parallel. Built with
AddressSanitizer and UndefinedBehaviorSanitizer, the core is checked for memory errors on the way:

```bash
make -C ccore clean
make -C ccore CFLAGS="-std=c11 -O1 -g -ffp-contract=off -fsanitize=address,undefined -fno-omit-frame-pointer"
ASAN=$(clang -print-file-name=libclang_rt.asan_osx_dynamic.dylib)
DYLD_INSERT_LIBRARIES=$ASAN PYTHONPATH=.:ccore/tests python ccore/tests/soak.py 100
make -C ccore clean && make -C ccore
```

On macOS the runtime only loads into the real interpreter binary, not through the `python` launcher of a
virtual environment: call `Python.app/Contents/MacOS/Python` of the framework build and add the environment's
`site-packages` to `PYTHONPATH`. Factor 100 compares about 850 000 circuits.

