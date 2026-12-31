"""Sphinx configuration for the KiEdit documentation.

Build with::

    .venv/bin/python -m sphinx -b html docs docs/_build/html
"""

import sys
from datetime import date
from pathlib import Path

# The package lives one level up; autodoc imports it directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kiedit import __version__  # noqa: E402

project = "KiEdit"
author = "blueberrye.io"
copyright = f"{date.today().year}, {author}"
release = __version__
version = release

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "sphinx_autodoc_typehints",
    "myst_parser",
]

templates_path = ["_templates"]
exclude_patterns = [
    "_build",
    "Thumbs.db",
    ".DS_Store",
    # Internal project notes (personal profile, roadmap) — kept in the repo
    # for context, deliberately NOT part of the published documentation.
    "memory",
]

# ── Autodoc ──────────────────────────────────────────────────────────

autodoc_default_options = {
    "members": True,
    "undoc-members": True,
    "show-inheritance": True,
    "member-order": "bysource",
}
autodoc_typehints = "description"
autodoc_class_signature = "separated"
autosummary_generate = True

# cadquery is a heavy optional dependency (3D jig export only) and pulls in
# an OCCT binary; stub it so the API docs build without it.
autodoc_mock_imports = ["cadquery"]

napoleon_google_docstring = True
napoleon_numpy_docstring = False

# ── MyST (the docs are written in Markdown) ─────────────────────────

myst_enable_extensions = [
    "colon_fence",
    "deflist",
    "substitution",
    "tasklist",
]
myst_heading_anchors = 3

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}

# ── HTML output ──────────────────────────────────────────────────────

html_theme = "furo"
html_title = f"KiEdit {release}"
html_static_path = ["_static"]
html_theme_options = {
    "source_repository": "https://github.com/blueberrye-io/kiedit",
    "source_branch": "main",
    "source_directory": "docs/",
}

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}
