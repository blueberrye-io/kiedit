"""Tests for project save/load."""

import json
import tempfile
from pathlib import Path

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component, Rotation
from kiedit.core.model.wire import Wire
from kiedit.core.model.project import Project
from kiedit.core.library.components import get_component
from kiedit.persistence.project_io import save_project, load_project


class TestPersistence:
    def _make_project(self) -> Project:
        board = Board.generic(20, 20)
        project = Project(name="test_save", board=board)

        res = get_component("Resistor")
        r1 = Component(ref="R1", comp_def=res, row=5, col=5, value="10k")
        project.components.append(r1)
        project._ref_counters["R"] = 1

        led = get_component("LED")
        d1 = Component(ref="D1", comp_def=led, row=10, col=10, value="Red",
                        rotation=Rotation.R90)
        project.components.append(d1)
        project._ref_counters["D"] = 1

        project.wires.append(Wire(net="SIG", path=[(5, 9), (10, 10)]))
        return project

    def test_round_trip(self, tmp_path):
        project = self._make_project()
        save_path = tmp_path / "test.kiedit"

        save_project(project, save_path)
        loaded = load_project(save_path)

        assert loaded.name == "test_save"
        assert loaded.board.rows == 20
        assert loaded.board.cols == 20
        assert len(loaded.components) == 2
        assert len(loaded.wires) == 1

        # Check component details survive
        r1 = next(c for c in loaded.components if c.ref == "R1")
        assert r1.value == "10k"
        assert r1.comp_def.name == "Resistor"

        d1 = next(c for c in loaded.components if c.ref == "D1")
        assert d1.rotation == Rotation.R90

        # Check wire
        assert loaded.wires[0].net == "SIG"
        assert loaded.wires[0].path == [(5, 9), (10, 10)]

        # Check ref counters were restored
        assert loaded.next_ref("R") == "R2"
        assert loaded.next_ref("D") == "D2"

    def test_file_is_valid_json(self, tmp_path):
        project = self._make_project()
        save_path = tmp_path / "test.kiedit"
        save_project(project, save_path)

        with open(save_path) as f:
            data = json.load(f)

        assert data["kiedit_version"] == "0.1.0"
        assert data["name"] == "test_save"
        assert "board" in data
        assert "components" in data
        assert "wires" in data
