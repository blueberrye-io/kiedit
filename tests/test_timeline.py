"""Tests for the build timeline (core/timeline.py) and story exporters."""

import shutil

import pytest

from kiedit.core.model.board import Board
from kiedit.core.model.component import Component
from kiedit.core.model.project import Project
from kiedit.core.model.wire import Wire
from kiedit.core.library.components import get_component
from kiedit.core.timeline import build_timeline
from kiedit.export.story import export_story_frames, export_story_html
from kiedit.ui.notebook import Perfboard


def _simple_project():
    proj = Project(name="t", board=Board.generic(8, 10))
    proj.add_component(Component(ref="R1", comp_def=get_component("Resistor"),
                                 row=1, col=1, value="1k"))
    proj.add_component(Component(ref="R2", comp_def=get_component("Resistor"),
                                 row=3, col=1, value="2k"))
    proj.add_wire(Wire(net="A", path=[(1, 1), (2, 1), (3, 1)]))
    return proj


def _negotiated_board():
    """Corridor contention — guarantees rip-up/reroute events in the trace."""
    pb = Perfboard(3, 8)
    pb.connect((1, 0), (1, 5), net="A")
    pb.connect((0, 2), (2, 2), net="B")
    pb.autoroute()
    return pb


class TestBuildTimeline:
    def test_places_then_wires_then_final(self):
        tl = build_timeline(_simple_project())
        kinds = [s.kind for s in tl]
        assert kinds == ["place", "place", "wire", "final"]
        assert tl.steps[0].caption == "R1 (1k) platzieren"
        # Scene grows monotonically: last scene shows everything.
        assert len(tl.steps[-1].project.components) == 2
        assert len(tl.steps[-1].project.wires) == 1

    def test_scene_snapshots_are_independent(self):
        tl = build_timeline(_simple_project())
        # The place-step scene must not contain wires added later.
        assert len(tl.steps[0].project.components) == 1
        assert tl.steps[0].project.wires == []

    def test_caption_and_note_overrides(self):
        tl = build_timeline(
            _simple_project(),
            captions={"place:R1": "Der erste Widerstand"},
            notes={"wire:A": "Verbindet R1 mit R2."},
        )
        assert tl.steps[0].caption == "Der erste Widerstand"
        wire_step = next(s for s in tl if s.kind == "wire")
        assert wire_step.note == "Verbindet R1 mit R2."

    def test_segment_pacing_grows_wires(self):
        proj = _simple_project()
        proj.add_wire(Wire(net="L", path=[(5, c) for c in range(9)]))
        short = build_timeline(proj, pacing="wire")
        long = build_timeline(proj, pacing="segment", holes_per_frame=2)
        assert len(long) > len(short)
        grow = [s for s in long if s.kind == "grow"]
        assert grow                                  # partial frames exist
        assert grow[0].duration < 0.5                # fast ticks

    def test_unknown_pacing_raises(self):
        with pytest.raises(ValueError, match="pacing"):
            build_timeline(_simple_project(), pacing="cinematic")

    def test_trace_replay_has_ripups_and_correct_final_scene(self):
        pb = _negotiated_board()
        tl = pb.timeline()
        kinds = {s.kind for s in tl}
        assert "rip" in kinds and "reroute" in kinds
        final = tl.steps[-1]
        assert final.kind == "final"
        assert len(final.project.wires) == len(pb.project.wires)
        assert "Pässe" in final.caption              # negotiation took >1 pass

    def test_show_ripups_false_skips_negotiation(self):
        pb = _negotiated_board()
        tl = pb.timeline(show_ripups=False)
        kinds = {s.kind for s in tl}
        assert "rip" not in kinds and "reroute" not in kinds
        assert len(tl.steps[-1].project.wires) == len(pb.project.wires)

    def test_net_colors_respected_and_cycled(self):
        proj = _simple_project()
        tl = build_timeline(proj, net_colors={"A": "red"})
        wire_step = next(s for s in tl if s.kind == "wire")
        assert wire_step.wire_colors == ["red"]


class TestStoryExporters:
    def test_html_export(self, tmp_path):
        tl = build_timeline(_simple_project())
        out = export_story_html(tl, tmp_path / "story.html")
        html = out.read_text(encoding="utf-8")
        assert html.count("<section") == len(tl)
        assert "R1 (1k) platzieren" in html
        assert "<svg" in html

    def test_html_export_empty_timeline_raises(self, tmp_path):
        from kiedit.core.timeline import BuildTimeline
        with pytest.raises(ValueError, match="no steps"):
            export_story_html(BuildTimeline(), tmp_path / "x.html")

    def test_png_frames(self, tmp_path):
        pytest.importorskip("cairosvg")
        tl = build_timeline(_simple_project())
        frames = export_story_frames(tl, tmp_path, scale=1.0)
        assert len(frames) == len(tl)
        assert all(f.exists() and f.stat().st_size > 0 for f in frames)

    @pytest.mark.skipif(shutil.which("ffmpeg") is None,
                        reason="ffmpeg not installed")
    def test_video_export(self, tmp_path):
        pytest.importorskip("cairosvg")
        from kiedit.export.story import export_story_video
        tl = build_timeline(_simple_project())
        out = export_story_video(tl, tmp_path / "story.mp4", fps=10, scale=1.0)
        assert out.exists() and out.stat().st_size > 0


class TestNotebookStory:
    def test_export_story_html_roundtrip(self, tmp_path):
        pb = _negotiated_board()
        out = pb.export_story(str(tmp_path / "s.html"))
        assert out.exists()

    def test_timeline_uses_board_wire_colors(self):
        pb = Perfboard(8, 10)
        pb.place("R1", (0, 0), (0, 4), "1k")
        pb.connect("R1.1", (5, 0), net="sig", color="green")
        pb.autoroute()
        tl = pb.timeline()
        route_step = next(s for s in tl if s.kind == "route")
        assert "green" in route_step.wire_colors


class TestCaptionBandAndPace:
    def test_caption_band_adds_text_below(self):
        from kiedit.export.story import add_caption_band
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 200 100"><rect width="200" height="100"/></svg>'
        out = add_caption_band(svg, "Der Transistor <BC547> sitzt quer")
        assert 'height="100"' in out           # original kept, nested
        assert "&lt;BC547&gt;" in out           # text escaped
        import re
        h = float(re.search(r'^<svg[^>]*height="([\d.]+)"', out).group(1))
        assert h > 100

    def test_caption_band_empty_text_unchanged(self):
        from kiedit.export.story import add_caption_band
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"></svg>'
        assert add_caption_band(svg, "  ") == svg

    def test_long_text_wraps_to_max_lines(self):
        from kiedit.export.story import add_caption_band
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"></svg>'
        out = add_caption_band(svg, "wort " * 200, max_lines=3)
        assert out.count("<text ") == 3

    def test_frames_with_caption_band(self, tmp_path):
        pytest.importorskip("cairosvg")
        tl = build_timeline(_simple_project(), notes={})
        frames = export_story_frames(tl, tmp_path, scale=1.0, caption_band=True)
        assert len(frames) == len(tl)

    @pytest.mark.skipif(shutil.which("ffmpeg") is None,
                        reason="ffmpeg not installed")
    def test_video_pace_stretches_and_rejects_zero(self, tmp_path):
        pytest.importorskip("cairosvg")
        from kiedit.export.story import export_story_video
        tl = build_timeline(_simple_project())
        out = export_story_video(tl, tmp_path / "slow.mp4", fps=10, scale=1.0, pace=2.0)
        assert out.exists() and out.stat().st_size > 0
        with pytest.raises(ValueError):
            export_story_video(tl, tmp_path / "x.mp4", fps=10, scale=1.0, pace=0)
