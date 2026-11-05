# Minimal makefile for the KiEdit documentation.
#
#     make html      build once into _build/html
#     make serve     build and serve at http://localhost:8000
#     make clean     remove the build directory

PYTHON    ?= ../.venv/bin/python
SOURCEDIR  = .
BUILDDIR   = _build

.PHONY: html clean serve help

help:
	@echo "make html   — build the HTML documentation"
	@echo "make serve  — build, then serve it locally"
	@echo "make clean  — remove $(BUILDDIR)"

html:
	$(PYTHON) -m sphinx -b html "$(SOURCEDIR)" "$(BUILDDIR)/html"

clean:
	rm -rf "$(BUILDDIR)"

serve: html
	@echo "Serving on http://localhost:8000 — Ctrl-C to stop"
	$(PYTHON) -m http.server 8000 --directory "$(BUILDDIR)/html"
