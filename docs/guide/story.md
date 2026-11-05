# Story export

A KiEdit design is built incrementally — place a part, place another,
declare connections, route. So the build can be *replayed*: empty board →
`+U1` → `+R1` → … → wire by wire. That replay is the story export.

```python
pb.export_story("build.html")           # self-contained slides
pb.export_story_video("build.mp4")      # video
```

It exists for tutorials, documentation and social posts — showing how a
circuit comes together, rather than only what it ended up as.

## Why the router matters here

A plain A\* router pops each wire into place once and is done. Watchable,
but dull.

The interesting part is the **negotiation**: a wire appears, the board gets
crowded, it is ripped up, it comes back along a different path. That
back-and-forth is what makes the video meditative rather than mechanical —
and it only exists because the router uses rip-up and reroute, and because
it emits an event stream instead of just returning an answer.

This is why the router was built observable from the start. The video is
not a feature bolted onto the router; the router's design was shaped by
wanting it.

## The timeline in the middle

Both exporters are thin shells over one format-agnostic structure:

```text
Router → RouteTrace ─┐
Build steps ─────────┼→ BuildTimeline → renderer (SVG→PNG) → ffmpeg → mp4
Manual captions ─────┘                → HTML slides
```

{class}`~kiedit.core.timeline.BuildTimeline` is pure data — a list of
{class}`~kiedit.core.timeline.BuildStep` scenes, each with a caption, a
duration hint and a renderable project snapshot. New exporters (PDF, PPTX)
plug in at that seam without touching the router.

```python
timeline = pb.timeline()
for step in timeline:
    print(step.key, step.kind, step.caption)
```

## Pacing

The choice that most changes the feel:

| Pacing | Behaviour | Use for |
|---|---|---|
| `"wire"` | One step per completed wire | Slides — one meaningful picture per click |
| `"segment"` | Wires grow `holes_per_frame` holes per step | Video — the copper creeps across the board |

`export_story()` defaults to `"wire"`, `export_story_video()` to
`"segment"`.

```python
pb.timeline(pacing="segment", holes_per_frame=2)     # slower growth
```

Step kinds carry different duration hints, so the rhythm varies on its own:
placements sit for over a second, rip-ups flash past in a third of one, and
the finished board holds for two and a half seconds at the end.

If forty rip-ups feel frantic rather than calm, drop them:

```python
pb.timeline(show_ripups=False)      # only the surviving wiring, growing
```

## Captions and notes

Steps have stable keys, so you can annotate individual moments:

```python
pb.timeline(
    captions={"place:U1": "The CD4017 — a decade counter",
              "route:VCC": "Power first, always"},
    notes={"rip:q1:2": "Q1 gave way here: Q2 had no other route."},
)
```

Keys look like `place:R1`, `route:VCC`, `rip:q1:2` (net, then router pass).
Anything you do not override gets a generated caption.

## Video

```python
pb.export_story_video("build.mp4", fps=30)
pb.export_story_video("build.mp4", audio="music.mp3")
```

Needs **cairosvg** (SVG → PNG frames) and **ffmpeg** on the `PATH`. Frames
are concatenated with per-step durations, so the pacing above survives into
the finished file.

For frames alone:

```python
from kiedit.export.story import export_story_frames

export_story_frames(timeline, "frames/")
```

## With placement

If you called {doc}`autoplace() <placement>`, the story opens with the
components *settling* — one frame per annealing epoch — before the wires
start growing. Parts shuffle into position, then the copper follows. One
call produces the whole combined sequence:

```python
pb.net("GND", "U1.8", "R1.2")
pb.autoplace()
pb.export_story_video("settle_and_route.mp4")
```

See `demo/JL/12_chaser_story.py` and `demo/JL/13_autoplace.py` for complete
working examples.
