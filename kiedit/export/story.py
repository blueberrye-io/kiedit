"""Step-by-step story exporters: HTML slides, PNG frames, video.

Thin exporters over the format-agnostic :class:`~kiedit.core.timeline.BuildTimeline`:

    timeline → export_story_html()    self-contained HTML slides (SVG native)
             → export_story_frames()  PNG frame per step (needs cairosvg)
             → export_story_video()   mp4 via ffmpeg, honouring step durations

Rendering is injected: every exporter takes ``render(project, wire_colors,
caption) -> svg_string`` and defaults to the notebook SVG renderer.  PNG and
video need optional tools (cairosvg / ffmpeg) and raise a clear error with
install hints when missing.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Callable

from kiedit.core.timeline import BuildTimeline

RenderFn = Callable[..., str]


def _default_render(project, wire_colors, caption) -> str:
    # NC markers off: mid-build snapshots share the final components, whose
    # no-connect state reflects the *end* of the build, not this step.
    from kiedit.ui.svg_render import render_board_svg
    return render_board_svg(project, wire_colors=wire_colors,
                            title=caption, show_nc=False)


# ── HTML slides ──────────────────────────────────────────────────────


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  body {{ margin: 0; background: #20232a; color: #eee;
         font-family: -apple-system, "Segoe UI", sans-serif;
         display: flex; flex-direction: column; min-height: 100vh; }}
  main {{ flex: 1; display: flex; align-items: center; justify-content: center; }}
  section {{ display: none; text-align: center; }}
  section.active {{ display: block; }}
  section svg {{ max-width: 92vw; max-height: 78vh; height: auto;
                background: #fafaf6; border-radius: 8px; }}
  footer {{ padding: 14px 24px; display: flex; align-items: baseline; gap: 16px; }}
  #caption {{ font-size: 1.25rem; font-weight: 600; }}
  #note {{ color: #aaa; max-width: 60ch; }}
  #pos {{ margin-left: auto; color: #777; font-variant-numeric: tabular-nums; }}
  #hint {{ color: #555; font-size: .8rem; }}
</style>
</head>
<body>
<main>
{sections}
</main>
<footer>
  <span id="caption"></span><span id="note"></span>
  <span id="pos"></span>
  <span id="hint">←/→ blättern</span>
</footer>
<script>
const slides = document.querySelectorAll("section");
let cur = 0;
function show(i) {{
  cur = Math.max(0, Math.min(slides.length - 1, i));
  slides.forEach((s, j) => s.classList.toggle("active", j === cur));
  document.getElementById("caption").textContent = slides[cur].dataset.caption;
  document.getElementById("note").textContent = slides[cur].dataset.note || "";
  document.getElementById("pos").textContent = (cur + 1) + " / " + slides.length;
}}
addEventListener("keydown", e => {{
  if (e.key === "ArrowRight" || e.key === " ") show(cur + 1);
  if (e.key === "ArrowLeft") show(cur - 1);
  if (e.key === "Home") show(0);
  if (e.key === "End") show(slides.length - 1);
}});
addEventListener("click", () => show(cur + 1));
show(0);
</script>
</body>
</html>
"""


def _esc_attr(text: str) -> str:
    return (text.replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def export_story_html(
    timeline: BuildTimeline,
    path: str | Path,
    *,
    title: str | None = None,
    render: RenderFn | None = None,
) -> Path:
    """Write the timeline as a self-contained HTML slide deck.

    No external assets — frames are inline SVG, navigation is arrow keys /
    click.  The cheapest export and the natural one for the web.
    """
    render = render or _default_render
    if not timeline.steps:
        raise ValueError("Timeline has no steps")
    title = title or timeline.steps[-1].project.name

    sections = []
    for step in timeline.steps:
        svg = render(step.project, step.wire_colors, step.caption)
        sections.append(
            f'<section data-caption="{_esc_attr(step.caption)}" '
            f'data-note="{_esc_attr(step.note)}">\n{svg}\n</section>'
        )

    path = Path(path)
    path.write_text(
        _HTML_TEMPLATE.format(title=_esc_attr(title),
                              sections="\n".join(sections)),
        encoding="utf-8",
    )
    return path


# ── PNG frames ───────────────────────────────────────────────────────


def export_story_frames(
    timeline: BuildTimeline,
    out_dir: str | Path,
    *,
    scale: float = 2.0,
    render: RenderFn | None = None,
) -> list[Path]:
    """Render every step to a PNG (``frame_00001.png``, …) in *out_dir*.

    Requires cairosvg (``pip install cairosvg``).
    """
    try:
        import cairosvg
    except ImportError as exc:                       # pragma: no cover
        raise RuntimeError(
            "PNG frames need cairosvg — install with: pip install cairosvg"
        ) from exc

    render = render or _default_render
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    for i, step in enumerate(timeline.steps, 1):
        svg = render(step.project, step.wire_colors, step.caption)
        frame = out_dir / f"frame_{i:05d}.png"
        cairosvg.svg2png(bytestring=svg.encode("utf-8"),
                         write_to=str(frame), scale=scale)
        paths.append(frame)
    return paths


# ── Video (ffmpeg) ───────────────────────────────────────────────────


def export_story_video(
    timeline: BuildTimeline,
    path: str | Path,
    *,
    fps: int = 30,
    scale: float = 2.0,
    audio: str | Path | None = None,
    render: RenderFn | None = None,
) -> Path:
    """Assemble the timeline into an mp4, honouring each step's duration.

    Frames are PNGs fed to ffmpeg through its concat demuxer (one entry per
    step with its duration), so pacing comes straight from the timeline:
    placements linger, growth frames tick, rip-ups flash by.

    Requires ffmpeg on PATH (and cairosvg for the frames); *audio* optionally
    muxes a music track, trimmed to the video length.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "Video export needs ffmpeg on PATH — install with: brew install ffmpeg"
        )

    path = Path(path)
    work = path.parent / f".{path.stem}_frames"
    frames = export_story_frames(timeline, work, scale=scale, render=render)

    # concat playlist: per-frame durations; the demuxer ignores the last
    # entry's duration, so the final frame is listed again.
    lines = ["ffconcat version 1.0"]
    for frame, step in zip(frames, timeline.steps):
        lines.append(f"file '{frame.name}'")
        lines.append(f"duration {max(step.duration, 1 / fps):.3f}")
    lines.append(f"file '{frames[-1].name}'")
    playlist = work / "playlist.txt"
    playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(playlist)]
    if audio is not None:
        cmd += ["-i", str(audio), "-shortest", "-c:a", "aac"]
    cmd += [
        # libx264 needs even dimensions; pad by at most one pixel.
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p",
        "-r", str(fps), "-c:v", "libx264", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:                       # pragma: no cover
        raise RuntimeError(f"ffmpeg failed:\n{result.stderr[-2000:]}")

    shutil.rmtree(work)
    return path
