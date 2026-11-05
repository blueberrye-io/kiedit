# KiEdit — TODO

## Besserer Autorouter ✅ (weitgehend erledigt)

Der Router (`kiedit/core/router.py`) nutzt jetzt **Negotiated Congestion**
(PathFinder): jedes Netz wird pro Pass aufgerissen und neu gelegt,
Überlappungen sind erlaubt aber per Congestion-Kosten bestraft, die über die
Pässe steigen (Present- + History-Kosten), bis die Verdrahtung kollisionsfrei
ist. Dazu eine **zweite Lage** (F.Cu-Jumper, 3D-Grid mit Via-Kosten), sodass
Kreuzungen auf die Bauteilseite ausweichen.

**Erledigt:**
1. ✅ **Rip-up & retry** — als Negotiated-Congestion-Schleife (`_route_negotiated`).
2. ✅ **Bessere Netz-Reihenfolge** — `_constraint()`: eingeengte Pins zuerst.
3. ✅ **Bend-Penalty** — Richtungswechsel-Strafe in `find_path` / `_find_path_layered`.
4. ✅ **Zweite Lage (F.Cu Jumper)** — `_find_path_layered`, Via-Kosten, Segment-Split pro Lage.
5. ✅ **Observable Event-Trace** (`route_trace.py`) — `wire_added`/`ripped`/
   `rerouted` etc., Grundlage für den Video-Export unten.

**Akzeptanzkriterium erfüllt:** `demo/JL/11_led_chaser.py` (CD4017-Lauflicht)
wird vollständig per `autoroute()` verdrahtet (Regressionstest
`TestCD4017Chaser`). Breadboards laufen weiterhin über den strip-bewussten
Single-Pass (`_route_legacy`).

**Theorie-Hintergrund:** `docs/routing_theorie.md` (A*, MST vs. Steiner,
Negotiated Congestion/PathFinder, Lagen/Vias — mit Quellen).

**Weiter erledigt:**
6. ✅ **Jumper im Rendering gekennzeichnet** — `svg_render.py` zeichnet die
   Basis-Lage zuerst, F.Cu-Jumper darüber mit Hintergrund-Casing (sichtbare
   Brücke über gekreuzte Traces) + hohlen Via-Ringen an den Enden. Greift nur
   bei ≥2 Lagen; einlagige/manuelle/Breadboard-Wires bleiben schlicht.
7. ✅ **Tuning-Framework** — `bench/route_bench.py`: Benchmark-Szenarien
   (crossing/corridor/swap/comb/cd4017), Metriken (Länge, Jumper, Bends,
   Pässe, Zeit) und Grid-Sweep, der Parametersätze über alle Szenarien rankt.
   Dafür wurden `pfac0`/`pfac_mult`/`history_inc`/`max_iterations` von
   Modul-Konstanten zu `Router`-Konstruktor-Args (injizierbar).
   `PYTHONPATH=. python bench/route_bench.py [--sweep]`.
8. ✅ **Steiner-Bäume statt MST** — `_route_net_soft` baut Multi-Point-Netze
   jetzt per Shortest-Path-Heuristik (RSMT): der Baum wächst Terminal für
   Terminal, jedes neue dockt an den *ganzen* bisherigen Baum an → Zweige
   verzweigen an beliebigen Löchern (Steiner-Punkten), nicht nur an Pads.
   Beispiel/Test: T-Netz 8 statt 10 Schritte (`test_steiner_tree_branches_off_pads`).
   (Der strip-bewusste Legacy-/Breadboard-Pfad nutzt weiter `_mst_edges_groups`.)

9. ✅ **Parameter-Tuning festgezogen** — Bench um `tnet`/`star`/`power`
   erweitert (8 Szenarien), Sweep bestätigt `pfac_mult=2.0` + `via_penalty=4.0`
   robust: ~30 % weniger Pässe bei gleicher/besserer Länge/Jumper-Zahl, keine
   Regression. Als neue Defaults übernommen (`_PFAC_MULT`, `_VIA_PENALTY`).

10. ✅ **Tuning über alle sechs Knöpfe** — `pfac0`/`history_inc`/`max_iterations`
    sind jetzt im `DEFAULT_GRID` (voller Lauf = 729 Kombos, ~3 min; `--knobs`
    für gezielte Teil-Sweeps). Dazu Szenario `shiftchain`: ATmega328P + zwei
    kaskadierte 74HC595 auf 24×30 — das erste Multi-IC-Szenario, Power-Rails
    über drei Gehäuse plus 3-Terminal-Clock-Bus.
    Ergebnis: Congestion von Anfang an härter bepreisen (`pfac0` 0.5→1.0,
    `history_inc` 1.0→2.0, `via_penalty` 4.0→6.0) — `shiftchain` braucht
    **4 statt 10 Pässe** und wird 11 % kürzer, alle anderen Szenarien halten
    oder verbessern sich. Als Defaults übernommen.
    Nebenbefund: `max_iterations` ist wirkungslos (Top-3 identisch über
    20/40/60) — es ist ein Deckel, keine Kosten. Bleibt bei 40 als Reserve.

**Noch offen / Ideen:**
- Den Bench an noch größeren Schaltungen weiterfüttern — `shiftchain` ist mit
  3 ICs jetzt das Maximum. Ein 5–6-IC-Szenario würde zeigen, ob die Defaults
  auch dort tragen (und ob `max_iterations` je beißt).


## Placement Optimizer ✅ (v1 erledigt)

Bauteile automatisch so platzieren, dass die Drähte kurz werden — *vor* dem
Routen. Eingabe ist die **logische** Netzliste (was *soll* verbunden sein),
deklariert schematic-style über **Netzlabels** `pb.net("GND", "U1.8", "R2.2")`
— positionsunabhängig, klebt am Pin, überlebt das Verschieben.

**Umgesetzt:**
- `kiedit/core/placer.py` — **Simulated Annealing** auf dem Raster: Zustand =
  `(row,col,rotation)` je Bauteil, Kosten = **HPWL** (Bounding-Box-Halbumfang
  pro Netz), Züge shift/rotate/jump, Metropolis-Akzeptanz mit Cooling. Feste
  Bauteile (`fixed=`) und Fixed-Zones bleiben; **körper-bewusste** Belegung
  (Footprint-Bounding-Box, nicht nur Pins) → keine Teile *unter* dem IC.
  Deterministisch (`seed`), observierbar (`PlacementTrace`, Snapshot pro Epoche).
- `pb.net(name, *pins)` — logische Netzlabels; `autoroute()` verdrahtet sie
  (Labels persistieren, `connect()`-Pads bleiben One-Shot daneben).
- `pb.autoplace(fixed=[...])` — **ein Rutsch**: SA platziert neu → altes Wiring
  weg → neu verdrahtet. Kombinierte Story (Teile rütteln sich ein → Drähte
  wachsen), `BuildTimeline` um `move`-Step erweitert.
- Demo `demo/JL/13_autoplace.py` (HPWL 163→48, Settle+Route-Video).

- ✅ **`add_component`-Overlap körper-bewusst** — die Footprint-Geometrie liegt
  jetzt im Modell (`Component.body_holes()` / `body_covers()`), `placer._footprint`
  ist nur noch ein Alias darauf. Vorher ließ sich ein Bauteil zwischen die zwei
  Pin-Reihen eines DIP setzen: dort sitzt kein Pin, aber das Gehäuse.
  `occupies()` bleibt pin-basiert (elektrisch), `body_covers()` ist mechanisch.

**Noch offen / Ideen:** Kreuzungs-/Routability-Term zusätzlich zu HPWL;
Swap-Move für volle Boards; from-scratch-Placement (Teile ohne Startpos).
Auch die Fixed-Zone-Prüfung in `add_component` ist noch pin-basiert — ein
Gehäuse kann derzeit über eine Fixed-Zone ragen, solange kein Pin darin liegt.


## Rule Checker (ERC/DRC) ✅ (v1 erledigt)

Geometrischer Checker auf Basis der Netzliste + No-Connect-Zustand.
`project.netlist()` (Union-Find, lagen-bewusst) und `Component.no_connect`
bilden das Fundament; `kiedit/core/rules.py` `check()` setzt darauf auf,
`pb.check()` im Notebook. Läuft auf dem CD4017-Lauflicht ohne Fehlalarm.

**Implementierte Regeln (`Severity` error/warning/info, Finding mit Pin/Pad/Netz-Bezug):**
1. ✅ **Kurzschluss** — `netlist.shorts()`: ein physisches Netz, mehrere
   deklarierte Namen. Lagen-bewusst (Jumper-Kreuzung ist kein Short).
2. ✅ **Netz fragmentiert** — `netlist.fragments()`: ein Name, mehrere
   physische Inseln (der Audio-Amp-C5-Fall).
3. ✅ **Dangling Pin** — unverbunden **und** nicht im `no_connect` (= war mal
   verbunden / per `connect()` deklariert, jetzt offen). Nie berührter Pin
   bleibt still.
4. ✅ **Single-Pin-Netz** — benanntes Netz erreicht < 2 Pins (Warnung).
5. ✅ **Wire-durch-Pin** — Draht läuft über einen fremden Pin als Mittelpunkt
   (Warnung).

**Weiter erledigt:**
- ✅ **Export-Gate** — `export_kicad_project(..., strict=True)` ruft `check()`
  und wirft `RuleCheckError` bei Errors (`strict=False` umgeht). PCB-Export
  nutzt jetzt `project.netlist()` für die Netz-Zuweisung (physische Netze,
  ersetzt das naive `_pad_nets` „last wire wins"). Verifiziert am CD4017:
  exportiert sauber GND/CLK/VCC/q0–q2/led0–2/autoreset.

- ✅ **Schematic-Export** auf `project.netlist()` umgestellt (Pin-Labels aus
  physischen Netzen) — `_pad_nets`-Provisorium ist jetzt komplett weg.
- ✅ **SVG-NC-Marker** — `render_board_svg(show_nc=True)` ringt jeden
  unverbundenen Pin (grau = gewollt offen, rot = dangling); verschwindet beim
  Verbinden. Live-Checkliste, spiegelt den Checker. Über dem Körper gezeichnet.

- ✅ **Explizites `pb.no_connect("U1.7")`** — legt einen Pin (per Name oder
  Nummer) bewusst als offen still; entfernt den Dangling-Befund und färbt den
  SVG-Ring grau. Persistiert; Re-Wiring hebt es wieder auf.

- ✅ **Power-Sanity** — `check(power=True, decoupling=False)`:
  `power_unconnected` (Warnung) für nie verdrahtete IC-Power-Pins (VCC/VDD/
  VSS/GND/VEE/… per Name; nur der von `dangling_pin` ausgelassene
  no_connect-Fall, kein Overlap). `decoupling_missing` (Warnung, **default
  aus**, opt-in) für ICs ohne Abblock-Cap in der Nähe — bewusst nur ein
  abschaltbares Warning, weil heuristisch. `pb.check(power=…, decoupling=…)`.

Damit ist der Rule-Checker-Komplex (inkl. v2-Ideen) vollständig abgearbeitet.


## Step-by-Step Export (Slides / Video) ✅ (v1 erledigt)

Add-on, das den Aufbau einer Schaltung Schritt für Schritt exportiert —
für die Website, Tutorials, Social. Das Projekt wird ohnehin inkrementell
gebaut (`place`/`wire`/`connect`), also ist die Wiedergabe ein Replay:
leeres Board → +U1 → +R1 → … → Draht für Draht, je ein Frame mit Caption.

**Umgesetzt:**
- `kiedit/core/timeline.py` — `BuildTimeline`/`BuildStep` (format-agnostische
  Mitte, pure data): Replay aus Platzierung + manuellen Drähten + RouteTrace
  (grow/rip/reroute, gebatcht pro Netz+Pass). Pacing `"wire"` (Slides) vs.
  `"segment"` (Video, `holes_per_frame`); Dauer-Hints pro Step-Art
  (Platzieren langsam, Rip-ups blitzen); `captions=`/`notes=` Overrides pro
  Step-Key (`place:R1`, `route:VCC`, `rip:q1:2`); `show_ripups=False` zeigt
  nur das Endergebnis wachsend.
- `kiedit/export/story.py` — dünne Exporter, Renderer injizierbar:
  `export_story_html` (selbstständige Slides, SVG inline, Pfeiltasten),
  `export_story_frames` (PNG via cairosvg), `export_story_video`
  (ffmpeg-concat mit per-Step-Dauer, optional `audio=`).
- Notebook: `pb.timeline()`, `pb.export_story("x.html")`,
  `pb.export_story_video("x.mp4")` (Default Segment-Pacing); `autoroute()`
  akkumuliert den Trace jetzt in `pb._trace`.
- Demo: `demo/JL/12_chaser_story.py` (Slides immer, Video wenn ffmpeg da).

**Noch offen / Ideen:** mehrseitiges PDF / Beamer/PPTX-Exporter auf derselben
Timeline; LLM-generierte Erklärtexte pro Step; Musik-Presets.

**Architektur — format-agnostische Mitte, dünne Exporter:**

```
Router → EventTrace ─┐
Build-Steps ─────────┼→ Frame-Renderer (SVG→PNG) → ffmpeg → mp4
Manuelle Captions ───┤                                  ↑
Musik ───────────────┘──────────────────────────────────┘
```

Eine `BuildTimeline` (Steps = Frame-SVG + Caption + optionaler Erklärtext)
in der Mitte; darüber Exporter: reveal.js/HTML-Slides (billigster Einstieg,
SVG nativ), mehrseitiges PDF, später Beamer/PPTX, und Video/Short.

**Das Video ist der Kern der Idee — und es hängt am Rip-up-Autorouter:**
- Reines A* poppt jede Leitung einmal hin → langweilig. Das Meditative
  ("Linie hin, wieder weg, neu") entsteht *nur* durch Rip-up & retry.
- **Konsequenz für den Autorouter:** observierbar bauen. Statt nur das
  Endergebnis zurückzugeben, einen **Event-Stream** emittieren
  (`wire_added` / `wire_ripped` / `wire_rerouted`, je mit Pfad + Zeit).
  Das Video spielt diesen Trace ab. Von Anfang an so designen.
- **Pacing-Kontrolle nötig:** 40× umlegen wirkt hektisch statt ruhig.
  Erfolgreiche Routen langsam (segmentweise) wachsen lassen, Fehlversuche
  schneller wegblitzen, ggf. nur "interessante" Rip-ups zeigen.
- Offene Frage: Leitungen **segmentweise** wachsen (meditativ, feinere
  Frames) vs. **pro Draht** auf einmal (einfacher, ruckeliger).
- Erklärungen vorerst **manuell** pro Step (LLM-Generierung später).

**Reihenfolge (abhängige Tasks):**
1. ✅ Rip-up-Autorouter mit **Event-Trace-API** — erledigt: `route_trace.py`
   liefert `RouteTrace`/`RouteEvent` (`wire_added`/`ripped`/`rerouted`,
   `iteration_started`, …), `autoroute(..., trace=...)` füllt ihn. Pacing
   (segmentweise vs. pro Draht) ist noch offen.
2. `BuildTimeline` + Frame-Renderer (SVG→PNG).
3. Erster Exporter: reveal.js-Slides oder mehrseitiges PDF.
4. Video-Pipeline (Frames + ffmpeg + Audio-Track) auf derselben Timeline.


## Steckbrett ✅ (v1, 12.10.2026)

Für Aufbauanleitungen (OPV-Serie auf electronobotics.de, Adventskalender):
Versorgungsschienen (`rails=True`), ICs quer über dem Mittelgraben
(`place_ic`, LM324 in der Bibliothek, Pin-1-Kerbe), Notizen an Löchern
(`note`). Speichern/Laden behält jetzt Graben, Streifen, Schienen und die
Pinlage von `place()`/`place_ic()`-Bauteilen (vorher gingen sie verloren:
ein geladenes Steckbrett war ein Lochraster).

**Offen:**
- **Drahtbrücken-Router fürs Steckbrett.** Der strip-bewusste Router
  (`_route_legacy`) kennt nur Pfade von Loch zu Loch, die jeden berührten
  Streifen belegen. Echte Drahtbrücken springen über das Brett und berühren nur
  ihre zwei Enden. Folge: Sobald ein IC die Nachbarstreifen belegt, sind dessen
  Pins vom Router aus nicht erreichbar („no path between pad groups“). Für
  Schienen gibt es schon gerade Brücken (`_rail_jumpers`); allgemein wäre ein
  Modell „Brücke = zwei freie Löcher, Kosten = Länge + Kreuzungen“ richtig.
  Ändert die Semantik von `TestBreadboardRouting` (Pfadlängen) — bewusst
  entscheiden.
- Weitere Steckbrett-Bauteile: 9-V-Clip, Poti mit Drehknopf-Symbol,
  LED-Polarität (langes Bein), Transistor mit E/B/C-Beschriftung.
- Rail-Lücke in der Mitte bei manchen Full-Size-Brettern (geteilte Schienen).
