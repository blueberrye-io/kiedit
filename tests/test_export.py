"""Tests for KiCad export."""

import pytest
from pathlib import Path

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, ComponentDef, Pin
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.boards import make_generic
from kiedit.core.library.components import get_component
from kiedit.export.kicad.footprint_gen import pad_name
from kiedit.export.kicad.sch_export import KiCadSchExporter
from kiedit.export.kicad.pcb_export import KiCadPcbExporter
from kiedit.export.kicad.symbol_gen import generate_used_pads_symbol
from kiedit.export.kicad.exporter import export_kicad_project


def _make_demo_project():
    """Create a small test project."""
    board = make_generic(10, 10, pitch_mm=2.54, name="TestBoard")
    project = Project(name="test", board=board)
    comp_def = ComponentDef(
        name="Resistor",
        pins=[
            Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
            Pin(name="2", row_offset=0, col_offset=4, pin_number="2"),
        ],
        kicad_symbol="Device:R",
        kicad_footprint="Resistor_THT:R_Axial",
    )
    r1 = Component(ref="R1", comp_def=comp_def, row=2, col=1, value="1k")
    project.add_component(r1)
    project.add_wire(Wire(net="VCC", path=[(2, 1), (2, 3)]))
    return project


class TestUsedPads:
    def test_collects_component_pins(self):
        project = _make_demo_project()
        pads = project.used_pads()
        # R1 pins at (2,1) and (2,5)
        assert (2, 1) in pads
        assert (2, 5) in pads

    def test_collects_wire_pads(self):
        project = _make_demo_project()
        pads = project.used_pads()
        # Wire path includes (2,3)
        assert (2, 3) in pads

    def test_no_unused_pads(self):
        project = _make_demo_project()
        pads = project.used_pads()
        # (0,0) is not used by any component or wire
        assert (0, 0) not in pads

    def test_empty_project(self):
        board = make_generic(5, 5)
        project = Project(name="empty", board=board)
        assert project.used_pads() == set()


class TestWholeBoardGenerators:
    """The 'perfboard as one big connector' footprint/symbol generators."""

    def test_footprint_has_one_pad_per_hole(self):
        from kiedit.export.kicad.footprint_gen import generate_perfboard_footprint
        board = make_generic(4, 5)
        fp = generate_perfboard_footprint(board)
        assert fp.startswith("(footprint")
        assert fp.count("(pad ") == 4 * 5
        assert '(pad "R1C1"' in fp and '(pad "R4C5"' in fp

    def test_symbol_has_one_pin_per_hole(self):
        from kiedit.export.kicad.symbol_gen import generate_perfboard_symbol
        board = make_generic(3, 3)
        sym = generate_perfboard_symbol(board)
        assert sym.startswith("(kicad_symbol_lib")
        assert sym.count("(pin passive line") == 9

    def test_export_symbol_file(self, tmp_path):
        from kiedit.export.kicad.symbol_gen import export_perfboard_symbol
        board = make_generic(3, 3)
        out = tmp_path / "b.kicad_sym"
        export_perfboard_symbol(board, out)
        assert out.read_text().startswith("(kicad_symbol_lib")
        # used-pads variant
        export_perfboard_symbol(board, out, used_pads={(0, 0), (1, 1)})
        assert out.read_text().count("(pin passive line") == 2


class TestPerfboardSymbol:
    def test_pin_count_matches_used_pads(self):
        project = _make_demo_project()
        used = project.used_pads()
        sym = generate_used_pads_symbol(project.board, used)
        pin_count = sym.count("(pin passive line")
        assert pin_count == len(used)

    def test_pin_names_match_pad_names(self):
        project = _make_demo_project()
        used = project.used_pads()
        sym = generate_used_pads_symbol(project.board, used)
        for r, c in used:
            name = pad_name(r, c)
            assert f'(name "{name}"' in sym
            assert f'(number "{name}"' in sym


class TestSchematicExport:
    def test_no_perfboard_symbol(self):
        project = _make_demo_project()
        exporter = KiCadSchExporter(project)
        content = exporter._generate()
        assert '(reference "B1")' not in content
        assert "KiEdit:TestBoard" not in content

    def test_has_component_symbols(self):
        project = _make_demo_project()
        exporter = KiCadSchExporter(project)
        content = exporter._generate()
        assert '(reference "R1")' in content

    def test_has_symbol_instances(self):
        project = _make_demo_project()
        exporter = KiCadSchExporter(project)
        content = exporter._generate()
        assert "(symbol_instances" in content
        assert '(reference "R1")' in content

    def test_has_net_labels(self):
        project = _make_demo_project()
        exporter = KiCadSchExporter(project)
        content = exporter._generate()
        assert '(label "VCC"' in content

    def test_kicad9_format(self):
        project = _make_demo_project()
        exporter = KiCadSchExporter(project)
        content = exporter._generate()
        assert "(version 20250114)" in content


class TestPcbExport:
    def test_no_perfboard_grid(self):
        project = _make_demo_project()
        exporter = KiCadPcbExporter(project)
        content = exporter._generate()
        # No perfboard footprint with grid pads
        assert 'R1C1' not in content
        assert 'R1C2' not in content
        assert "exclude_from_pos_files" not in content

    def test_has_components(self):
        project = _make_demo_project()
        exporter = KiCadPcbExporter(project)
        content = exporter._generate()
        assert '(property "Reference" "R1"' in content
        assert "Resistor_THT:R_Axial" in content

    def test_has_traces(self):
        project = _make_demo_project()
        exporter = KiCadPcbExporter(project)
        content = exporter._generate()
        assert "(segment" in content
        assert '"VCC"' in content

    def test_has_board_outline(self):
        project = _make_demo_project()
        exporter = KiCadPcbExporter(project)
        content = exporter._generate()
        assert "Edge.Cuts" in content

    def test_kicad9_format(self):
        project = _make_demo_project()
        exporter = KiCadPcbExporter(project)
        content = exporter._generate()
        assert "(version 20241229)" in content


class TestRotatedExport:
    def test_rotated_component_pads_stay_local_nets_follow_rotation(self):
        """KiCad rotates pad locals by the footprint angle itself.

        So the exported pad coordinates must be the UNROTATED local offsets
        (rotating them too would double-rotate), while the net lookup must
        use the true (rotated) board position.  Regression for the exact
        confusion a reviewer is likely to introduce as a "fix".
        """
        from kiedit.core.model.component import Rotation

        board = make_generic(12, 12)
        project = Project(name="rot", board=board)
        comp_def = ComponentDef(
            name="R", kicad_footprint="Resistor_THT:R_Axial",
            pins=[
                Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
                Pin(name="2", row_offset=0, col_offset=4, pin_number="2"),
            ],
        )
        project.add_component(Component(
            ref="R1", comp_def=comp_def, row=5, col=5, rotation=Rotation.R90,
        ))
        # R90: pin 2 grid offset (0,4) -> (-4,0), so it sits at board (1,5).
        project.add_wire(Wire(net="X", path=[(1, 5), (0, 5)]))

        content = KiCadPcbExporter(project)._generate()
        pad2 = next(l for l in content.splitlines() if '(pad "2"' in l)
        assert '(at 10.1600 0.0000)' in pad2     # unrotated local offset
        assert '"X"' in pad2                     # net found at rotated position
        assert '(at 12.7000 12.7000 90)' in content   # footprint carries angle


class TestFullExport:
    def test_export_creates_three_files(self, tmp_path):
        project = _make_demo_project()
        project_dir = export_kicad_project(project, tmp_path)
        assert (project_dir / "test.kicad_pro").exists()
        assert (project_dir / "test.kicad_pcb").exists()
        assert (project_dir / "test.kicad_sch").exists()

    def test_export_no_perfboard_libs(self, tmp_path):
        project = _make_demo_project()
        project_dir = export_kicad_project(project, tmp_path)
        assert not (project_dir / "KiEdit.pretty").exists()
        assert not (project_dir / "KiEdit.kicad_sym").exists()
