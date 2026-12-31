CFLAGS ?= -std=c11 -O2 -ffp-contract=off -Wall -Wextra -Wpedantic -Wshadow -Werror
SRC = $(wildcard Sources/CKiEdit/*.c)
LIB = build/libkiedit.dylib
XCODE ?= /Applications/Xcode.app/Contents/Developer
PY ?= ../.venv/bin/python

$(LIB): $(SRC) $(wildcard Sources/CKiEdit/*.h Sources/CKiEdit/include/*.h)
	mkdir -p build
	$(CC) $(CFLAGS) -fPIC -shared -ISources/CKiEdit/include -o $@ $(SRC) -lm

.PHONY: test test-python test-swift bench data clean
test: test-python test-swift
test-python: $(LIB)
	cd .. && PYTHONPATH=. $(abspath $(PY)) -m pytest -q ccore/tests
test-swift:
	DEVELOPER_DIR=$(XCODE) swift test --sanitize=address
bench: $(LIB)
	cd .. && PYTHONPATH=. $(abspath $(PY)) ccore/tests/speed.py
# Regenerate what the Swift package takes over from Python.
data: $(LIB)
	cd .. && PYTHONPATH=.:ccore/tests $(abspath $(PY)) ccore/tests/make_library.py
	cd .. && PYTHONPATH=.:ccore/tests $(abspath $(PY)) ccore/tests/make_golden.py
clean:
	rm -rf build .build
