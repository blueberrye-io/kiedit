"""High-level KiCad export: generates a complete KiCad project directory.

Outputs:
  project_name/
    project_name.kicad_pro    — project file
    project_name.kicad_pcb    — PCB layout (components + traces + outline)
    project_name.kicad_sch    — schematic (components + net labels)
"""

from __future__ import annotations

from pathlib import Path

from kiedit.core.model.project import Project
from kiedit.core.rules import RuleCheckError, Severity, check
from kiedit.export.kicad.pcb_export import export_pcb
from kiedit.export.kicad.project_export import export_project_file
from kiedit.export.kicad.sch_export import export_schematic


def export_kicad_project(
    project: Project, output_dir: str | Path, *, strict: bool = True
) -> Path:
    """Export a complete KiCad project.

    Runs the rule checker first as a gate: by default a design with errors
    (shorts, fragmented nets, dangling pins) is *not* exported.

    Args:
        strict: if True (default), raise :class:`RuleCheckError` when the
            design has rule-check errors.  Pass ``strict=False`` to export
            anyway (warnings never block).

    Returns the path to the created project directory.

    Raises:
        RuleCheckError: if *strict* and the design has rule-check errors.
    """
    if strict:
        errors = [f for f in check(project) if f.severity is Severity.ERROR]
        if errors:
            raise RuleCheckError(errors)

    output_dir = Path(output_dir)
    project_dir = output_dir / project.name
    project_dir.mkdir(parents=True, exist_ok=True)

    stem = project.name

    export_schematic(project, project_dir / f"{stem}.kicad_sch")
    export_pcb(project, project_dir / f"{stem}.kicad_pcb")
    export_project_file(project, project_dir / f"{stem}.kicad_pro")

    return project_dir
