# RAVIO — the sky road that reads the work

**Status: spec, rev 1, 2026-08-04. Nothing here is built yet.** Every claim about
existing code is a path and a line number, so it can be checked.

RAVIO turns the amp harness's real work into a drivable, watchable, broadcastable
world. The car drives a sky road. The signs it passes are the changes that actually
happened. The exits lead to lanes. The dashboard is the lane's real scores. The
drive-in plays what the lane built.

The one-line thesis:

> **The road may never move for a reason the viewer cannot read off a sign.**

That sentence is not new. It is already enforced in the existing RAVIO renderer, and
recovering *why* is the reason this spec exists rather than a rewrite.

---

## 0. The claim, and the honest risk

### What this has that the prior art didn't

Code-as-world is a graveyard. code_swarm died in 2014. GitHub Skyline was **shut down
by GitHub** — the site now reads "The lights are out for now." Primitive.io burned
real funding on walk-through-your-codebase VR and is abandonware. CodeCity has
produced papers for eighteen years — SecCityVR at EASE 2025 found *higher usability,
lower frustration, and **longer** task completion times* — with zero sustained
industrial adoption. Gource is the one healthy survivor (v0.56, March 2026) and it
teaches the real lesson: it is beautiful for ninety seconds and then it is the same
beautiful thing forever.

AI-narrated 24/7 streams fail differently. Nothing, Forever peaked near 20,000
concurrent viewers in 2023. It is **still running in 2026, averaging 8–9 concurrent
viewers.** A thousandfold collapse while the technology kept working perfectly. The
Oxford *Adaptation* paper's finding: season 1 worked because viewers read incoherent
output *against Seinfeld*. Season 2 dropped the frame and viewership "bottomed out."

> **Human meaning-making remains essential; AI output alone cannot sustain engagement.**

**The asset none of the prior art had: amp emits real events with stakes.** A rung
claimed and then retracted. A contradictions gate that refuses to clear. A merge
blocked because `statusCheckRollup` said no. A billboard reading
`graphonomous — contradictions gate held 3 findings` is more watchable than any
procedural highway, because **it might be wrong and someone can go check.**

The two genres fail in complementary ways. Code-as-world has nothing to say; a
narrator gives it something. AI narration has nothing true to talk about; a real
harness doing real work gives it a frame that renews itself for free — which is
exactly what Nothing, Forever lost and never got back.

### The frame

Every watchable version of this genre has a legible win condition. TPP had a game
everyone played as a child. Claude/Gemini Plays Pokémon inherit nostalgia plus a
finish line.

**RAVIO's frame is the evidence ladder**, and it already exists:

```
spec  →  in_tree  →  live_local  →  live_deployed  →  external
```

`LADDER_RUNGS`, [`code/amp.py:11467`](../../../code/amp.py). Five rungs. Every lane
is trying to climb. Rungs can be *retracted* (`retract_rung` exists). That is a
scoreboard with stakes, a win condition, and the possibility of visible failure —
and failure is content in a way that silence is not.

### The risk I am not going to argue away

This project's most likely failure is **not** technical and not a platform ban. It is
that it becomes wallpaper. Guard rails, in the spec because they are cheap now and
expensive later:

- **The stream runs when the harness runs.** Not 24/7. See §13.
- **Uptime is never the product.** Lofi Girl ran ~20,000 hours and was killed by a
  *bogus* DMCA claim from a label that didn't own the music — for the third time. If
  your stream's value is "it has been running for N days," anyone can zero N.
- **Surface the machinery.** Token counters, diffs, the gate firing, the filter
  firing. Audiences for this genre want the seams.

---

## 1. What already exists

This is an integration, not a greenfield build. Roughly 60% of the renderer is
written.

### The renderer — `~/Projects/Travelmonstr/tools/road/road-radio.html` (586 lines)

**Note the tree boundary:** RAVIO's renderer lives in `~/Projects/Travelmonstr/`,
which is a *separate git tree* from `~/ProjectAmp2/`. This spec lives in ProjectAmp2
because the data source does. See §14 for the resolution.

three.js r160 ES module, `WebGLRenderer({alpha:true})` at fixed 1920×1080, composited
onto a 2D canvas. No custom GLSL anywhere — stock `MeshBasicMaterial` + `CanvasTexture`
plus heavy 2D canvas painting.

Already built and working:

| Piece | Where | Notes |
|---|---|---|
| Curved ribbon road | `makeRibbon`/`updateRibbons` L49–73 | 3 ribbons × 96 segments, displaced per-frame in X |
| 20 billboards | `mkBoard` L92 | pole + arm + 512×340 `CanvasTexture` panel |
| Recycling centreline | L75–81 | 40 dashes, yawed to road tangent |
| Cosmic sky | `drawSky` L472 | 2D canvas *under* the WebGL output |
| Sky off-ramps | `drawRamps` L438 | **6 bezier strokes — painted, not drivable** |
| Checkered horizon sphere | `checkerSphere` L447 | at the vanishing point |
| Cockpit dashboard | `drawDash` L303 | BASS/DRIVE gauges, KM/H, 30-bar EQ, banking wheel |
| **Monitor hole** | L555–570 | `destination-out` punch — **the drive-in screen already exists** |
| DVD-bounce logo | `drawLogo` L504 | recolours on wall hit |
| Live loop | L574–583 | `requestAnimationFrame`, ~15 u/s, screen-recordable |
| Headless render | `render-radio.mjs` | CDP → ffmpeg → muxed hour video |

Constants that govern everything (L39, L175):

```js
const S = 30, PER = 10, L = S * PER, SIDE_X = 8.2;   // 30 units/milepost, 10 boards/side
const SPEED_U = 15;                                   // world units/sec
```

**⇒ one sign every 2 seconds.** Remember this number; §8 depends on it.

### The two other implementations

- `~/Projects/Travelmonstr/site/ravio/index.html` (455 lines) — the **live interactive
  browser port**. Click-to-open-modal, mouse-tracking saucer, `prefers-reduced-motion`
  static fallback. Runs as plain static HTML, no build.
- `~/Projects/Travelmonstr/tools/road/road.html` (256 lines) — older flat-road
  music-video variant with poster billboards.

### The recorded design lesson — read this before touching `steer()`

```js
// steer in [-1,1]: DIRECTION + magnitude come STRICTLY from how fast the years
// are moving (gaining -> right/+, losing -> left/-), tanh-saturated ... NO idle
// sway: the curve is a pure readout of the year rate ... (An earlier idle-sway
// term made the road bend right during the flat record holds while the signs
// stayed put -> "curves right but stuck on the same number".)
function steer(d) { const r = yearRate(tOf(d)); return 0.66 * Math.tanh(r / 3); }
```

That comment is the doctrine of this project, discovered the hard way. It is why
`site/ravio/index.html` — which *did* re-add an idle sway (L165) because it has no
data to read — is the *less* correct implementation despite being the interactive one.

### The milepost invention

```js
// year read on a sign = a pure function of that sign's OWN milepost (m) ... so
// quantizing to its milepost m makes the number STATIC: it never changes while
// the sign is on screen -- no per-frame flicker.
function yearAt(drive, depthAhead) {
  const m = Math.round((drive + (depthAhead || 0)) / S);
  return Math.round(dialYear(tOf(m * S)));
}
```

**This is the load-bearing idea of the whole system.** A sign's content is a pure
function of its own integer index, not of wall-clock time. It is why the signs don't
flicker. §3 shows that amp's change feed has exactly this shape already.

### The data source — `~/ProjectAmp2/code/`

| File | Lines | What |
|---|---|---|
| `amp.py` | 20,042 | core library — state, workers, transcripts, ladder |
| `server.py` | 3,927 | the HTTP console (**not** `amp.py`) |
| `store.py` | 726 | SQLite mirror + **the change feed** |
| `preview.py` | 379 | child preview servers |
| `index.html` / `app.js` / `app.css` | — | vanilla ES, no framework, no build step |

State root `.amp/`, files dot-prefixed (`.board.json`, not `board.json`).

---

## 2. The mapping

This is the spec's core. Each row is a claim that two independently built systems
have the same shape.

| RAVIO | amp | Why it is the same thing |
|---|---|---|
| **milepost `m`** | **`revisions.seq`** | Both are a never-reset monotonic integer. A sign's content must be a pure function of its own milepost; a revision is immutable once written. |
| **`drive` accumulator** | the bridge's journal cursor | Never resets. Odometer. |
| **road curvature** | d(evidence)/dt | Right = evidence accruing, left = retraction, straight = nothing being proved |
| **altitude** | `LADDER_RUNGS` index | It is a *sky* road. Spec-only flies low; `live_deployed` flies high. |
| **billboards** | change-feed rows | The change that happened, at the milepost it happened |
| **exits / off-ramps** | lanes | An exit opens when a lane goes active |
| **the district you're in** | workspace | `core`, `substrate`, `products`, `compose`, `academy`, `research`, `showcase` |
| **cockpit gauges** | `lane_ratings()` | Seven ratings per lane, each `{value, n, why, bar}` — **`bar` is the redline** — already computed every poll, no model calls |
| **speedometer** | event backlog | Speed = how fast work is actually landing |
| **what the car is doing** | `_PHASES` | `running/editing/reading/searching/fetching/delegating/planning/waiting` |
| **drive-in screen** | `preview.py` child server | Already a real origin on `127.0.0.1:88xx` |
| **advertisement signs** | lane `direction` | The 8 authored fields — what the lane is *for* |

### The mappings that are load-bearing, in detail

**Mileposts.** Every state write in amp funnels through one function — `save_text` →
`store.record`, [`amp.py:611`](../../../code/amp.py) — into:

```sql
CREATE TABLE revisions(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,     -- store.py:178
  path, workspace, body BLOB, sha, bytes, written_at, device, zip)
```

Identical writes are deduped by sha (`store.py:367`), so **a row is a genuine change.**
`GET /api/db/changes?since=<seq>&limit=<n>` (`server.py:3412`, `store.py:649`) returns
a bodyless cursor feed. **Nothing in the dashboard consumes it** — it was built as a
sync feed and left unused. It is exactly the right hook and it is free.

**Altitude.** `LADDER_RUNGS` (`amp.py:11467`), derived per lane by `lane_rungs()`
(`amp.py:11581`) from review verdicts. Proposed altitudes:

| Rung | y | Reading |
|---|---:|---|
| *(unrecorded)* | 0 | ground — 22 of 27 lanes were here at rev 5 |
| `spec` | 40 | |
| `in_tree` | 90 | |
| `live_local` | 150 | |
| `live_deployed` | 220 | |
| `external` | 300 | someone outside used it |

Altitude is the most legible thing in the frame and it costs nothing to render.
It also makes retraction *visible as a descent*.

**The dial.** The year dial is replaced by the current lane's `evidence` rating from
`lane_ratings()` (`amp.py:11638`) — a 0–1 float that carries `rung`, recomputed on
every poll, entirely off disk with **no model calls**. So:

```js
function steer(d) { return 0.66 * Math.tanh(evidenceRate(d) / K); }
```

Same shape, same saturation, same doctrine. Signs show the score and the rung, so the
curve is readable off the signs. **Do not add an idle sway.** If nothing is being
proved, the correct render is a straight road, and that is information.

---

## 3. Invariants

Violating any of these produces a thing that looks like RAVIO and lies.

1. **Readability.** The road may never move for a reason the viewer cannot read off a
   sign. No idle sway, no decorative curvature, no ambient drift.
2. **Milepost purity.** A sign's content is a pure function of its milepost. Never of
   wall-clock time, never of camera position, never of a value that can change while
   the sign is on screen.
3. **No invented events.** A sign renders a change that happened. Quiet is rendered as
   quiet (§8), never as fabricated activity.
4. **Monotonicity.** `drive` and the journal cursor never decrease and never reset. A
   process restart resumes the odometer; it does not rewind it.
5. **The renderer never writes to amp** — except through the explicit dashboard
   control path (§10), which is a user action, gated, and logged.
6. **Nothing is claimed at a rung it did not earn.** The world renders `lane_rungs()`
   verbatim. If a lane is `unrecorded`, it flies at ground level and the sign says
   `unrecorded`. This is the same discipline `WORKSPACE_DIRECTION.md` rule 2 already
   applies to written directions.
7. **Narration is gated before synthesis.** Text → moderation → TTS. Never the other
   order. §11.

---

## 4. Architecture

Five planes. Each is separately testable and separately killable.

```
  amp console (127.0.0.1:8787, X-Amp-Token, no CORS)
        │  poll: /api/db/changes?since=  ·  /api/state  ·  tail *.jsonl
        ▼
┌───────────────────────────────────────────────────────────┐
│ 1. BRIDGE   ravio/bridge.py                                │
│    owns the journal (its own append-only copy)             │
│    assigns mileposts · derives world state · serves :8890  │
└───────────────────────────────────────────────────────────┘
        │  GET /world.json  (same-origin with the renderer)
        ▼
┌───────────────────────────────────────────────────────────┐
│ 2. RENDERER  three.js — road-radio.html descendant         │
│    road · signs · exits · altitude · drive-in · dash       │
└───────────────────────────────────────────────────────────┘
        │  headless Chrome under Xvfb (real GPU)
        ▼
┌────────────────────┐   ┌──────────────────────────────────┐
│ 4. AUDIO           │   │ 3. NARRATOR                      │
│  music bed         │◄──┤  local LLM → moderation → Kokoro │
│  PipeWire sinks    │   │  60s prebuffer · gen-id queue    │
└────────────────────┘   └──────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────┐
│ 5. BROADCAST  x11grab + NVENC → MediaMTX → tee → YouTube   │
└───────────────────────────────────────────────────────────┘
```

**Why a bridge process and not fetch-from-the-page:** amp refuses cross-origin
(`server.py:3283`) and requires `X-Amp-Token` on every `/api/` path
(`server.py:3292`). A browser page on another port cannot talk to it. The bridge holds
the token, and serves the renderer from its own origin so the renderer needs no auth
at all.

**Three more reasons the bridge must exist**, all of which are gaps in amp rather than
preferences:

- **amp has no event bus, no SSE, no WebSocket, no long-poll, no webhooks.** The
  console learns everything by re-fetching a full snapshot every 3s (`app.js:206`).
- **amp's change feed is pruned** to 20 revisions per document (`store.py:227`). It is
  a live tail, not an archive. Mileposts you drive past are *gone* unless the bridge
  keeps its own copy. Invariant 4 requires that copy.
- **Worker transcripts live outside the state root** (`~/.claude/projects/*/`), so
  they are not in the feed at all, and tailing them is the only sub-second signal.

---

## 5. The bridge — `ravio/bridge.py`

Pure stdlib, no dependencies, matching the house style of `preview.py` and
`store.py`.

### The journal

An append-only SQLite table the bridge owns:

```sql
CREATE TABLE milepost(
  m         INTEGER PRIMARY KEY AUTOINCREMENT,  -- THE milepost
  kind      TEXT,     -- change | worker | rung | gate | quiet | exit
  amp_seq   INTEGER,  -- source revisions.seq, NULL for derived rows
  lane      TEXT, workspace TEXT,
  headline  TEXT,     -- what the sign says. <= 40 chars. see §9
  detail    TEXT,     -- JSON. the narrator's fact source
  evidence  REAL,     -- the dial at this milepost
  rung      TEXT,     -- altitude at this milepost
  at        TEXT);
```

**`m` is assigned by the bridge, not copied from `amp_seq`.** Necessary because the
bridge also emits rows amp has no seq for (worker phase transitions from transcript
tails, quiet markers), and because amp's seq is sparse and bursty while mileposts must
be dense and ordered. `amp_seq` is retained for provenance so any sign can be traced
back to the exact revision that caused it.

### Loops

| Loop | Period | Source | Emits |
|---|---|---|---|
| `changes` | 2 s | `GET /api/db/changes?since=<cursor>` | one `change` row per revision |
| `state` | 3 s | `GET /api/state` | lane ratings, rungs, stages, live `workers` block |
| `transcripts` | 500 ms | tail `~/.claude/projects/*/<sid>.jsonl` | `worker` rows: tool calls, edits, bash |
| `quiet` | 4 s | — | a `quiet` row iff no real row in the interval (§8) |

Session ids resolve from `.board.json` task rows (`session_id` → `resume_of` →
`task_id`, the same order `do_log` uses at `server.py:2843`).

**Transcript parsing must be its own implementation, not `/api/log`.** `record_events`
(`amp.py:4783`) is the shape to mirror, but `_tool_headline` (`amp.py:4767`) throws
away the full tool input and clips to 200 chars. A sign that wants the actual file
edited is fine; one that wants the diff is not. Parse the jsonl directly. Files reach
hundreds of megabytes — seek to end, never re-read from the start.

### Output — `GET /world.json`

```jsonc
{
  "cursor": 48211,
  "car":   { "drive": 91824.5, "lane": "graphonomous", "workspace": "core",
             "phase": "editing", "speed_u": 18.2, "altitude": 90 },
  "dial":  { "evidence": 0.42, "rate": 0.11, "rung": "in_tree" },
  "gauges": { "direction": 0.8, "spec": 0.5, "goals": 0.3, "workers": 0.9,
              "evidence": 0.42, "standing": 0.7 },
  "mileposts": [ { "m": 48200, "headline": "graphonomous · edit engine.ex",
                   "kind": "change", "amp_seq": 121889, "rung": "in_tree" } ],
  "exits":  [ { "m": 48260, "lane": "PULSE", "rung": "live_local",
                "direction": { "for": "…", "thesis": "…" } } ],
  "screen": { "kind": "preview", "url": "http://127.0.0.1:8804/" },
  "backlog": 3
}
```

Served with the renderer from one origin on `:8890`. The renderer polls at 1 Hz and
interpolates; **it never blocks on the network** — a failed poll reuses the last
world and the car keeps driving. A stall in the bridge must never stall the road.

---

## 6. Renderer changes

### 6.1 The conveyor — do this first, it is not optional

Float32 has 24 mantissa bits. Past ~10⁵–10⁶ metres, world positions snap to
representable values and the snapping *changes between frames* → visible jitter.
**At 15 u/s you reach 10⁶ units in about 18 hours.**

The current code already computes positions from `drive` per frame, so the fix is
small and must be made explicit: **the camera stays at the origin forever, chunks move
toward it, and `drive` is a pure float64 JS `Number` odometer with no rendering
consequence.** This eliminates the entire bug class rather than mitigating it.

Two related traps, both silent:

- **Never feed accumulated seconds into a float32 shader uniform.** After 24h,
  `t = 86400` quantizes to ~0.008 s steps and every `sin(t*f)` visibly stutters. Wrap:
  `uTime = t % 3600`. Presents as "the shaders started stuttering overnight."
- **Clamp delta and use a monotonic clock.** `dt = Math.min(rawDt, 0.1)`; a GC pause
  otherwise flings the car 300 m in one frame. `performance.now()`, never
  `Date.now()` — NTP *will* step the clock over days and a negative dt NaNs everything.

### 6.2 Signs read the journal

Replace `dialYear`/`yearAt` with a journal lookup, preserving milepost purity exactly:

```js
function signAt(drive, depthAhead) {
  const m = Math.round((drive + (depthAhead || 0)) / S);
  return journal.get(m);            // immutable once written — invariant 2 holds
}
```

`paintYear` becomes `paintSign` — same "only repaint when it changes" guard
(`if (b.m === m) return;`), which matters more now because the content is text rather
than a number.

### 6.3 Text — the constraint that will be underestimated

The existing signs use 512×340 `CanvasTexture` with `900 150px Arial Black`. That works
for a 4-digit year and **will not** work for `graphonomous · contradictions gate held 3`.

Two independent problems:

**Distance.** A 1024×512 canvas billboard is fine close up, shimmers at 100 m, goes
soft under 10 m. **troika-three-text 0.52.5** (actively maintained, peerDep
`three >=0.125.0`) gives resolution-independent SDF text from one atlas. Use it for
sign body text; keep `CanvasTexture` for the fixed-layout chrome.

**H.264 4:2:0 chroma subsampling** stores colour at *quarter* resolution. Any edge whose
contrast lives in colour rather than brightness is smeared, and ringing appears at
saturated high-contrast edges. Worse here than in most scenes because billboards
approach continuously — every frame is a new scale, so the encoder can't reuse blocks
and spends its bits on motion instead of on the sign.

| Rule | Why |
|---|---|
| Contrast in **luma**, not chroma — white on dark navy | luma is full-res in 4:2:0 |
| **Thick strokes**, ≥ ~4 device px stem | thin stems fall below post-compression resolution |
| Cap-height ≥ ~24 px when it must be readable | below ~16 px at 1080p is a coin flip |
| **Flat plates.** No gradient, dither or grain behind text | noise eats the bitrate edges need |
| No thin glyph outlines — solid plate instead | a 1px stroke is a chroma-boundary generator |
| Slab-serif or grotesque, never didone | high stroke-contrast faces are hairlines by definition |

**Test against decoded frames, not the canvas.** Render a sign, encode at the real
target bitrate, look at the output, iterate.

#### MEASURED 2026-08-04 — the typography rules work

`tools/legibility.sh`, `tools/legibility_motion.sh`, `tools/motion_report.py`. The sign
comes from `world/sign.js`, the same module the road uses — a legibility test that draws
its own sign is testing the copy, and keeps passing after the road's type changes.

**Static frame, luma SSIM per sign region:** 0.9975–0.9984 across every apparent width
from 640 px down to 80 px, at 10000 / 4500 / 2000 kbps alike.

**But a static frame is the easy case** — after the first GOP a still is nearly free.
The real workload is a billboard *approaching*: every frame is a new scale, the encoder
cannot reuse blocks, and the rate controller spends bits on motion instead of type.
Synthesised approach, 90→900 px over 6 s at 30 fps, CBR with a 2 s GOP, compared against
a `qp 0` encode of the identical animation, **cropped to the sign's computed rectangle
at each sampled frame**:

| frame | sign px | 10000k | 4500k | 2000k |
|---:|---:|---:|---:|---:|
| 6 | 116×68 | 0.9990 | 0.9976 | **0.9927** |
| 24 | 198×116 | 0.9997 | 0.9992 | 0.9979 |
| 54 | 332×194 | 1.0000 | 1.0000 | 0.9998 |
| 90+ | ≥494×290 | 1.0000 | 1.0000 | 1.0000 |

Damage concentrates exactly where theory says it should — the far end, where the sign is
smallest and its spatial frequency highest relative to the macroblock grid — and worsens
as bitrate falls. Worst case **0.9927 at 2000 kbps**, comfortably above the 0.95 readable
threshold. **The luma-contrast rules are doing their job; §6.3 is not a blocker at any
rate under consideration.**

#### What this does NOT establish

The measured scene is a sign on a **flat background**. The real scene has
`backdrop.jpg` behind it — a photographic starfield, high-frequency noise, and the
single worst thing to put behind text in a bitrate-limited encode. **It will steal bits
from the signs, and that has not been measured.** Nor has the full scene with road,
moving centreline dashes and HUD in frame. The honest claim is *the typography survives
H.264 in isolation*, not *the stream will be legible*.

**Answered later the same day, by removal rather than by measurement.** `world/space.js`
replaced `backdrop.jpg` with a procedural star field: small bright points on near-black,
seeded by a fixed `mulberry` PRNG so it is the same sky every run. Most of the frame is
now flat, which costs the rate controller almost nothing, and the points are stable in
world space so the encoder can track them. This does not mean the hazard above was
measured — it means the specific thing that would have caused it is gone. **The
full-scene test is still unrun**, and the deterministic seed exists for §6.5's soft
restart: a sky that reshuffles on rebuild makes the restart visible in the output.

**Two false results were produced and discarded on the way here**, both worth recording
because both looked authoritative:

1. The first static run reported **LOST on all six sizes**. `-loglevel error` suppresses
   ffmpeg's own SSIM line (it logs at info), the parse returned `None`, and the caller
   treated `None` as `0.0`. A metric that cannot be *read* must never read as a *bad
   score*; it now reports `metric unavailable`.
2. The first motion run reported **avg luma SSIM 0.999999 — better than the static
   test**, which is backwards. It measured whole 1920×1080 frames, mostly flat
   background that encodes perfectly and drowns the region under test. That is the exact
   error already identified for the static case and then reintroduced one script later.
   Fixed by cropping to the sign's computed rect per frame.

### 6.4 Off-ramps must become geometry

Today `drawRamps` (L438) paints 6 beziers into the **2D sky canvas**. They are
background art. And the road model —

```js
function curveX(depthAhead, drive) { return steer(drive) * depthAhead * depthAhead * 0.010; }
```

— evaluates `steer` at the *camera's* `drive`, so the entire visible road has exactly
**one curvature at a time**. A diverging path is structurally inexpressible. This is
the largest piece of genuinely new engine work.

Generalize to a path-indexed centreline:

```js
function pathX(depthAhead, drive, path) {
  const base = steer(drive) * depthAhead * depthAhead * 0.010;
  if (path.kind === 'main') return base;
  const t = clamp((depthAhead - path.d0) / path.len, 0, 1);
  return base + path.offset * smoothstep(t);
}
function pathY(depthAhead, drive, path) {
  if (path.kind === 'main') return 0;
  const t = clamp((depthAhead - path.d0) / path.len, 0, 1);
  return (path.altitude - path.altitude0) * smoothstep(t);
}
```

`makeRibbon`/`updateRibbons` take a `path`; the ramp is a fourth ribbon set. The
camera transitions by blending its path parameter over ~2 s. Because the mainline
formula is untouched when `kind === 'main'`, **nothing that works today changes.**

### 6.5 Memory, over days

- **Pool geometry, never allocate.** Pre-allocate N segments and rewrite attribute
  buffers in place. Every discarded `BufferGeometry` is a GC event plus a GPU buffer
  needing `.dispose()`. Chunk churn is the #1 leak vector.
- **Log `renderer.info` every 5 minutes** — `memory.geometries`, `memory.textures`,
  `render.calls`. Flat is healthy; a slow ramp on `geometries` is the pool leaking and
  you see it at hour 2 instead of hour 40.
- **Soft restart every 6–24 h regardless** — fade out, rebuild, fade in. Persist the
  odometer so a restart is invisible in the output.
- **WebGL context loss is the most likely thing to end a long run**, and three.js's
  recovery story is weak (`webglcontextrestored` frequently never fires;
  `forceContextRestore` often unsupported). **Do not call `preventDefault()`** on
  context-lost — that promises a restore you may not be able to deliver, trading auto
  recovery for a permanent black screen. Log it, watchdog 5 s, tear down, rebuild.

#### IMPLEMENTED 2026-08-05, after it happened for real

This was specced and unimplemented until the page stopped loading in a live browser:

```
THREE.WebGLRenderer: A WebGL context could not be created.
Reason: Web page caused context loss and was blocked
Uncaught Error: Error creating WebGL context.  at (index):303
```

**Not a GPU fault.** Chrome caps live WebGL contexts (~16 per process) and blocks new
ones from an origin that keeps losing them. Reloading a WebGL page in a loop, or leaving
several tabs of it open — which is exactly what verifying this project looks like —
reaches that on a perfectly healthy machine.

**The damage was in the failure mode, not the failure.** `new WebGLRenderer` *throws*, a
throw at the top level of a module aborts the whole module, and every listener, poll and
control defined below line 303 silently never existed. The page then looked *half-loaded*
rather than broken: HTML and CSS arrive, the cockpit paints, nothing in it does anything,
and the obvious first suspicion is the server. Renderer construction is now wrapped and
failure paints a full-screen explanation naming the real cause.

Loss and restore are handled per the rule above — no `preventDefault()`, the frame loop
stops drawing into a dead context rather than throwing once per frame, and sign textures
are invalidated on restore because they died with the context. Verified by forcing it
through `WEBGL_lose_context`: frames froze at 74 with *"the GPU context was lost"* on
screen, resumed 74 → 84 on restore, and `__read`/`__voice` were still alive throughout.

`renderer.dispose()` + `forceContextLoss()` now run on `pagehide`. Without that a reload
leaks its context until the GC gets to it, which is how a page talks itself into the block
above: reload often enough and the contexts outlive the pages that made them.

#### The instrument, built 2026-08-04 — `POST /soak` + `tools/soak_report.py`

"Flat over 24 hours" was an assertion with nothing behind it. It now has a measurement
path, which is not the same as having the result.

The page samples `renderer.info` (geometries, textures, programs, calls, triangles),
frame-time percentiles for the interval, and `performance.memory` when Chrome offers it,
once a minute, and posts them. The bridge stamps **arrival** time and appends a line to
`.ravio/soak.jsonl` — the page's own `uptime_s` is recorded but never trusted for order,
so a tab that suspends and resumes cannot reorder the log by lying about its clock. A
`KEEP` allowlist bounds what a sample can write.

`tools/soak_report.py` is written to refuse rather than to flatter:

- A span shorter than `--hours` is reported short and **never extrapolated.** Eight good
  hours are eight hours, not "on track for 24".
- Growth is measured **within one page load.** `uptime_s` going backwards is a reload,
  and a reload that resets the heap is not evidence the heap is stable.
- Frame timing comes from **foreground intervals only** (`hidden_frac < 0.05`).

- Samples are grouped by **`sid`**, minted per page load, before anything else.
- A per-hour slope fitted over *minutes* is withheld rather than printed.

**Two findings from the first fifteen samples, both about the instrument.**

*The log had two writers.* A second viewer had the page open, and the two `uptime_s`
clocks interleaving in one file read as a single page reloading every minute — the
report duly averaged a 7 MB heap against a 33 MB one and called the difference growth.
Hence `sid`. Two viewers is not a bug; **a measurement that cannot tell them apart is.**

*Then it cried wolf.* With that fixed, three samples over two minutes produced
`heap_mb GROWING +31.22/h` — arithmetic, not evidence, from a metric that sawtooths with
GC. Refusing to extrapolate a short span has to work in **both** directions, so slopes
are now withheld below 10 samples / 0.5 h and the row reads `moved, span too short`.

That first rule earned itself immediately too. The opening sample came back
`visibility: hidden`, `hidden_frac: 1`, `ms_p50: 999.9` — **a pane that is not displayed
runs at 1 fps**, because rAF is suspended and even the 100 ms watchdog is throttled to a
second. Averaging those intervals in would have flattered the result in exactly the
direction the claim wants. It also means the frame-time half of this section **cannot be
earned headless**; the memory half can, at 1 fps, but a leak driven by per-frame
allocation will surface ~60× slower than it would on a displayed pane.

---

## 7. Navigation

### Exits

An exit opens when a lane **goes active** — a worker dispatched, a gate fired, a rung
moved. Event-driven, not a fixed carousel, so the road offers you a turn toward
whatever just started mattering.

The advance-warning sequence is what makes an exit legible, and it is free given the
milepost model — signs at `m − 24`, `m − 12`, `m − 4`:

```
        EXIT 3 · PULSE                    ¾ MILE
        live_local ↑ 150
```

**Spacing.** At `SPEED_U = 15` and `S = 30` you pass a sign every 2 s. With 8 lanes,
exits at sign cadence would run the whole portfolio in 16 seconds. Exits use a
**coarser scale: minimum 64 mileposts (~2 min) between them**, which also makes the
warning sequence meaningful rather than decorative.

**Taking an exit is auto-navigated** (§13 — nobody is at the wheel). Policy, in order:

1. A lane whose rung just **changed** always wins — including a retraction.
2. Otherwise the lane with the largest `evidence` rate magnitude.
3. Otherwise the lane with a live worker and the oldest last-visit.
4. Otherwise stay on the mainline.

Rule 1 exists so that **descents are never skipped.** A world that only shows lanes
climbing is a lie by omission, and invariant 6 forbids it.

### Districts — and the constraint discovered in M1

Workspaces (`core`, `substrate`, `products`, `compose`, `academy`, `research`,
`showcase`) are stretches of highway with their own palette and sky treatment. The
existing `palette()` (L245) already switches on `SEG` for `travelmonstr`/`telefoldal`
— seven-way instead of two-way, same mechanism.

**But a lane row carries no workspace of its own.** Verified against the live console
on 2026-08-04: `state_payload()` returns a lane's `name, repo, path, branch, backend,
env_id, bound, running, stage, mode, dispatch_count, last_dispatch, ratings, tasks` —
and no district. The console shows **exactly one workspace at a time** and names it at
the top level (`state["workspace"]`, `"substrate"` when M1 ran, exposing 4 lanes:
TRAAVIIS, TRVM, WRL, WRLM).

**⇒ The road is in one district at a time, and it is whichever district the console
is in.** Crossing a district border would mean `POST /api/workspace/use` — a *write*,
which invariant 5 forbids the renderer from doing on its own initiative.

This is a better design than the one it replaces, and it should stay: **the world shows
you where you actually are.** Driving into `core` is an act, taken at the dashboard
(§10), not a scenic transition the renderer decides to perform. The seven-district
highway is a §16 question, not a v1 feature.

### Advertisement signs = lane direction

The `direction` field is 8 authored fields (`DIRECTION_FIELDS`, `amp.py:2655`):
`for · thesis · claim · bar · unknown · not_for · after_bar · represents`.

These are **the perfect billboard ad copy** — they are literally the lane's pitch for
its own existence, written by hand. `thesis` on the approach, `bar` on the exit ramp
(the test it must pass), `unknown` on the way out (what it still doesn't know).

There is a sharp irony worth preserving in the design: `GET/POST /api/lane/directions`
existed with **zero frontend callers** — the one record shown to every proposer and
scorer was the one nobody could see. Putting it on a 40-foot billboard is the strongest
possible correction.

---

## 8. Quiet — **measured 2026-08-04, and it is the primary mode**

`tools/dial_check.py` measured the real tempo off disk. The numbers are the most
consequential in this spec:

| Measurement | Value |
|---|---:|
| Change-feed rows, busiest day (2026-07-30) | 593 → **24.7 mileposts/hour** |
| Change-feed rows, median day | 372 → **15.5 mileposts/hour** |
| Reviews carrying a `ladder` entry, all time | **40** |
| Rung movements per day | **~7, and most reviews hold the rung rather than move it** |
| Days idle at time of measurement (2026-07-31 → 08-04) | **4** |
| Road capacity at `S=30`, `SPEED_U=15` | **1800 mileposts/hour** |

**The road was specced to run at about 1% of its capacity.** At the original constants
a sign passes every 2 seconds while a real change arrives every 2.4–4 minutes — so
roughly 98 of every 100 signs would be a quiet marker.

### The two things this does *not* license

It does not license adding curvature to compensate. That is precisely the deleted idle
sway, re-introduced with better manners. **A mostly-straight road is the truth about
this repository's tempo**, and invariant 1 exists to make that visible rather than
hidden.

It does not license slowing the car down. Crawling at 1.5 u/s to make signs feel
frequent would trade the one thing the existing renderer does beautifully — the sense
of motion — for nothing.

### The fix: change `S`, not the speed

Sign *spacing* is a free parameter; sign *cadence* is what the content rate constrains.

```js
const S = 300;    // was 30. 10x, derived from measurement, not taste.
```

At `SPEED_U = 15` this gives **a sign every 20 seconds** — a watchable cadence that
matches the measured content rate, while the car still moves at full speed. The car
feels fast. The signs are rare **because the work is rare.** Both statements are true
and the viewer can see both.

Consequences to carry through: `L = S * PER` grows with it, so the visible road is
3000 units deep instead of 300 — `curveX`'s `depthAhead²` term and the fog/far-plane
need re-tuning together, and billboard panel scale must grow or distant signs become
unreadable (§6.3). `RIB_SEG = 96` over 10× the length is a coarser ribbon; expect to
raise it.

### Quiet is the default path, not the fallback

Most of the time nothing is happening — including, at time of writing, **four
consecutive days**. This is the case that kills ambient streams, and invariant 3 forbids
inventing activity to fill it.

It also sharpens §13's cadence decision, which is now ratified: **the stream runs when
the harness runs.** A 24/7 stream of this repository would have been four days of quiet
markers. That is not a stream, and no amount of rendering fixes it.

**Speed is the backlog readout.** Not constant:

```js
speed_u = 15 * (0.35 + 0.65 * Math.tanh(backlog / 8));
```

Idle ≈ 5 u/s — a slow cruise. Busy saturates at 15. **The speedometer becomes an
honest instrument: how fast the work is actually landing.** And it satisfies
invariant 1, because backlog is on the dash.

What signs show during quiet, in preference order — all true, none fabricated:

1. **Standing state.** `PULSE · live_local · 42 goals closed` — a fact about now.
2. **Open unknowns.** The `unknown` direction field. A lane that doesn't know something
   is *interesting*, and this is where the eight-field change earns itself.
3. **Blockers.** `observations()` (`amp.py:17078`) and per-lane `lane_flow` blockers.
4. **Mileposts.** `— 48,200 —`, plain. Distance travelled is a fact.

Never: fake commits, fake progress, decorative "activity."

---

## 9. The drive-in

**What is deliverable, and what is not.** This needs stating plainly because the
obvious version does not work.

| Source | Verdict |
|---|---|
| **Local video file** (Travelmonstr `.film.mp4`, RAVIO hour cuts) | ✅ `THREE.VideoTexture`. Solved, cheap, correct. |
| **amp preview child server** (`127.0.0.1:88xx`) | ✅ via Electron offscreen rendering (§9.2) |
| **Our own DOM** (dashboards, diffs, logs) | ✅ `HTMLTexture` if available, else Electron OSR, else 2D overlay |
| **YouTube, or any third-party site** | ❌ **Not deliverable as an in-world texture.** See below. |

**Why YouTube can't go on the screen.** Every path fails for a different reason:
`HTMLTexture` (three.js r184+, Google I/O 2026) **explicitly excludes cross-origin
iframe content** for security — it draws *your own* DOM. `CSS3DRenderer` *can* show a
real cross-origin iframe, but it renders real DOM in a separate layer with **no depth
compositing against WebGL** — your road, sign posts and car cannot occlude it, and fog
and post-processing are out. That is disqualifying for a drive-in screen that the road
passes in front of. The entire `html2canvas`/foreignObject family cannot render an
iframe, external CSS, external fonts, video frames, or execute JS, and taints the
canvas on any cross-origin image, which breaks the WebGL upload outright.

So: **v1 plays your own films.** You have 28 music videos and a 1.09 GB finished RAVIO
hour sitting in `~/Projects/Travelmonstr/site/assets/`. That is the right content
anyway — it is on-brand, it is yours, and it carries no licensing question.

### 9.1 VideoTexture hazards

- `texture.colorSpace = THREE.SRGBColorSpace` or video renders washed out.
- **A `VideoTexture`'s dimensions/format cannot change once used.** An HLS bitrate
  switch at 3 a.m. breaks the screen and leaks a texture per switch. Watch
  `videoWidth/videoHeight`, dispose and rebuild on change.
- Poll `currentTime`. The silent failure is `readyState` staying healthy while time
  stops advancing.
- Always `await video.play()` **and handle rejection** — a silently rejected `play()`
  is a black screen for three days. Launch with
  `--autoplay-policy=no-user-gesture-required`.
- Don't feed 1080p to a screen occupying 200 px. 480p is plenty and the output stream
  smears it anyway.

### 9.2 The preview screen

`preview.py` already gives a lane's build a real origin — a child server on its own
port, framed by origin rather than proxied under a path (the docstring explains why:
absolute asset paths only resolve at an origin root, and dev-server live-reload sockets
connect back to the origin they were served from).

`GET /api/preview?lane=` returns `{url}`; `GET /api/preview/stamp?lane=` returns a
cheap `"<filecount>:<newest_mtime>"` fingerprint designed to be polled — reload the
texture when it changes.

Render it with **Electron `offscreen: true`** at 15–30 fps via the `paint` event.
Do **not** enable `useSharedTexture` initially: it requires a native node module, and
**CVE-2026-34764 is a use-after-free in its `release()` callback** that dereferences
freed memory in the main process. A drive-in screen does not need 60 fps.

---

## 10. The dashboard

The request is for the dashboard to expand to fill the screen, be lookable-around, and
have controls that are really the editor's controls.

**The honest v1: expanding leaves 3D.** The cockpit dash stays a 2D canvas painting in
world (as it is today, `drawDash` L303, already reading real gauges). "Expand" fades
the 3D scene back and brings up **real DOM** on top of the canvas — actual amp console
panels, in a browser, with working buttons. No texture, no raycast, no hit-test
translation, no origin trial. It works today, in every browser, forever.

`HTMLTexture` with the `InteractionManager` addon (which computes a CSS `matrix3d`
each frame so the browser does hit-testing, hover, focus and input natively) is the
seductive version — DOM on a curved dash surface you can look around. It is genuinely
first-party in three.js (PR #31233). **But** it is origin-trial-gated (M148–M150 or
M151; **Chrome stable is already 151**, so the trial may have expired) and it is
**unavailable in OBS Browser Source entirely**, which still ships Chromium 127. Treat
it as an upgrade to attempt after v1 works, never as the foundation.

**Writes back to amp** go through the bridge (invariant 5), which holds the token.

**Do not hand-pick the control list — amp already enumerates it.** Verified in M1:
`GET /api/flow?lane=` returns, per stage, a `state` (`clear` / blocked), a `blockers`
list, and an `actions` array where each entry is:

```jsonc
{ "id": "explore", "label": "Look for somewhere to go",
  "post": "/api/direction/explore", "body": { "lane": "TRAAVIIS" },
  "why": "one architect call across this lane, proposing what is worth doing",
  "primary": true }
```

A route, a body, a human label and a justification — everything a button needs, written
by amp, kept in sync by amp. The dashboard renders `flow[].actions[]` and posts the
`post`/`body` verbatim. A hand-maintained list in RAVIO would drift the first time a
stage gained an action; this cannot.

The `why` string is also the narration line for that control, free.

Every write emits its own milepost row, so **an adjustment made from the dashboard
appears on the next sign.** The world records that you touched it. That is the correct
behaviour and it is also the best demo of the whole concept.

Every write emits its own milepost row, so **an adjustment made from the dashboard
appears on the next sign.** The world records that you touched it. That is the correct
behaviour and it is also the best demo of the whole concept.

---

## 11. Narration

### The order of operations is non-negotiable

```
facts → LLM → moderation → TTS → prebuffer → play
```

**Never synthesize unreviewed text.** Every AI stream ban in the 2023 cohort was text
that reached audio: Neuro-sama (2 weeks), Nothing Forever (14 days), Unlimited Steam
(**permanent**), AI Family Guy (**banned 7 days after channel creation** — Peter Griffin
gave detailed bomb-making instructions and named a venue).

### The Nothing, Forever lesson is not "add moderation"

The proximate cause was an OpenAI Davinci outage → failover to Curie → a transphobic
standup bit. But the real finding is in Hartle's own statement: *"We mistakenly believed
that we were leveraging OpenAI's content moderation system for their text generation
models."* **There was no filter in the loop at all.** They were relying on *model-level*
safety behaviour — an implicit, undocumented property of one specific model — and it
silently evaporated on failover.

> **A fallback path is a different system and it inherits none of your assumptions.
> For an unattended stream, the fallback is the one that will be running while you're asleep.**

So: gate the fallback path identically, and test it by *forcing* a failover.

- **OpenAI's Moderation API is still free in 2026** (`omni-moderation-latest`). There
  is no cost argument against using it.
- **Add a second independent gate** — a local deny-list at minimum. Mismatch Media's own
  conclusion was that they needed "secondary content moderation systems as redundancies."
- **Show the filter firing.** Neuro-sama displays the word `filtered` on screen rather
  than silently suppressing. Silent suppression is indistinguishable from a broken
  pipeline, it denies the audience the information that the gate works, and it turns
  safety into a bit. Copy this exactly.
- **The 60 s prebuffer is your moderation window** (§11.3) — free, since you want it
  for TTS anyway.

### 11.1 Feed it facts, not pixels

The single most transferable finding from Gemini Plays Pokémon: the model *"struggled
to utilize the raw pixels"*, and the fix was structured text plus ground truth injected
from RAM.

**Do not ask a model to read the visualization.** The narrator's input is the bridge's
`detail` JSON — lane, rung, diff stat, gate name, verdict. The visualization is for
humans. This also means narration keeps working when the renderer is broken, which is a
good property for the thing that talks.

### 11.2 Long context causes sameness

Also from that harness, and it is counter-intuitive enough to be worth stating as a
rule: past **~100k tokens** the model *"would fall into repetitive loops of behavior
instead of coming up with new strategies."* **The fix was not a bigger window** — 1M was
available and deliberately unused. The fix was aggressively throwing context away and
re-seeding from a compact summary plus fixed goals.

For a stream that runs for days this is the central architectural constraint. Reset
every N beats; re-inject persistent framing (the ladder, the lane roster, the current
district) and a rolling summary. **Never let the context just grow.**

### 11.3 The queue

- **Local model.** Qwen3 8B/14B via Ollama. Commentary is a low-difficulty generation
  task. Marginal cost is electricity, and it removes the API-outage failure mode that
  is *precisely* what killed Nothing, Forever. It is also what Neuro-sama — the only
  breakout success in the category — actually does.
- **TTS: Kokoro-82M via Kokoro-FastAPI.** **Apache-2.0, unambiguous.** 82M params,
  <2 GB VRAM, **35–100× realtime on a 4060 Ti**, and 1.5–2× realtime on **CPU alone**
  via ONNX — so it stays off the GPU that is rendering, and there is a zero-GPU
  fallback. UTMOS 4.44, specifically credited with holding up under sustained
  listening. OpenAI-compatible `/v1/audio/speech`, chunked streaming, per-word
  timestamps (→ free captions). Only real loss: no voice cloning.
- **Prebuffer 30–120 s.** This is the unfair advantage: **narration is not
  interactive**, so the synthesizer can run ahead of the playhead. At 35× realtime, two
  minutes of lookahead costs ~3.4 s of GPU. **Latency is removed from the problem list
  entirely** — every voice-agent latency article is solving a problem this project
  does not have. The buffer is simultaneously the moderation window.
- **Priority queue with TTL.** `(priority, deadline, text, ttl)`. Drop items past TTL
  rather than speaking them late. Stale narration is worse than none.
- **Generation counter, or it will talk over itself.** Single-writer playback thread;
  every request carries a monotonic id; on preempt, bump the id, flush the queue,
  cancel the server, **and drop arriving chunks whose id is stale, including ones
  already in flight.** Without that last step: you cancel, three chunks are already on
  the wire, they play over the new utterance.
- **Never let the queue empty.** Music is the always-on base layer, narration is added
  on top, so "nothing to say" is silence over music, not dead air.

Library: **RealtimeTTS 0.7.3 (MIT)** — `feed()` takes an iterator so text arrives while
audio plays, plus engine fallback chaining and word-timing callbacks.

### 11.4 What it must not talk about

YouTube's **inauthentic content** policy (renamed from "repetitious" 2025-07-15,
clarified 2026-07-16) is **channel-level, not per-video**, and one bucket is a flat
disqualification: **AI personas delivering information on sensitive topics** — health,
legal, finance, politics. The narrator has a hard deny-list on all four. It talks about
this repository and nothing else.

**Do not build a plan that assumes ad revenue.** The policy also targets content
"easily replicable at scale," which an auto-generated stream self-evidently is.

### 11.5 The voice server — BUILT 2026-08-05, and it did not exist before

`narrator.py` was written against jamiepine/voicebox's HTTP surface on 2026-08-04.
**The server was never installed.** Nothing had ever listened on 17493 and `/voice.json`
had reported `available: false` since the route was added — the client was talking to a
port with nothing behind it, fail-soft, exactly as designed, and therefore silently.

`tools/voicebox_server.py` + `tools/voicebox.sh` are the missing half, deliberately on
the **same contract** so a real Voicebox install can replace it by listening on the same
port with nothing in RAVIO changing.

**The voice is Kokoro, as this section always wanted.** For one day it was not: Kokoro
needs a phonemiser, the phonemiser is espeak-ng, and espeak-ng needs a package manager.
`sudo pacman -S espeak-ng` closed that, and the compromise engine stayed on as a
fallback rather than being deleted.

| | |
|---|---|
| speak | **hexgrad Kokoro-82M** via `kokoro-onnx` — 54 voices, 24 kHz, Apache-2.0, ~2.8 s of audio in well under a second of CPU once loaded |
| speak · fallback | `facebook/mms-tts-eng` — kept so a missing 325 MB model file or a broken espeak-ng degrades to a *worse voice*, never to *no voice* |
| hear | `openai/whisper-base.en` — ~145 MB, the smallest model that reliably takes a spoken sentence |

**The pip package is `kokoro-onnx`, not `kokoro`.** The torch build caps at Python
`<3.13` and both interpreters on this box are past it — system 3.14.2 and asdf 3.13.14.
The ONNX build has no such cap, needs no second torch, and reuses the `onnxruntime`
already installed.

Installed into a venv created with `--system-site-packages`, so it *sees* the system
torch rather than downloading a second multi-gigabyte copy. That venv, not
`/usr/bin/python`, is what `tools/voicebox.sh` launches — and neither is the asdf 3.13
that runs `bridge.py`, where none of this is importable at all.

**`kokoro_possible()` is checked, never assumed**, and `/healthz` reports `engine` and
`fallback` so a silent downgrade to the worse voice is impossible to miss.

#### The measured difference, on the same sentence

| engine | *"Ask the orchestrator what is blocking the substrate lane."* → STT |
|---|---|
| `mms-tts-eng` | *"At the **Orchistrader** what is blocking the substrate lane?"* |
| **Kokoro-82M** | *"Ask the orchestrator what is blocking the substrate lane."* — **verbatim** |

Same whisper model on both sides, so this is the synthesiser's articulation and nothing
else. It does **not** mean transcription is now reliable — this is synthetic speech into
the recogniser, which is the easy case, and the read-back below stays mandatory.

`POST /listen` is an **addition** to the Voicebox contract, not part of it. A real
Voicebox will 404 there and the cockpit treats that as *no ear*, not as an error — the
same fail-soft rule as *no voice*.

#### The read-back is a safety property, not a flourish

The mic **speaks the transcript back and stops**; sending stays a separate deliberate
click. A transcription that becomes an instruction without a human hearing what it
became is a way to dispatch work nobody asked for.

**This does not relax now that Kokoro round-trips verbatim.** That measurement is
synthetic speech into the recogniser — clean, level, no room, no accent, no crosstalk —
which is the easy case and not the one a microphone presents. `whisper-base.en` is still
the smallest useful model, and the failure mode being guarded against is not a garbled
sentence but a *plausible* one: the read-back exists for the mishearing that reads as a
perfectly sensible different instruction.

#### ONE VOICE AT A TIME — the rule, and the two bugs that produced it

Reported from a live run: several voices talking over each other. Two independent
causes, either sufficient on its own.

**Across tabs.** Every open page ran its own `narrate()` timer, and `/narration.json`
**pops** a line rather than peeking. Three pages therefore spoke three *different*
sentences simultaneously, and each was draining lines the others would now never say.
Three live pages were confirmed in the soak log at the moment it was reported — §6.5's
`sid` is what made that countable, which is the second time that field has paid for
itself.

**Within a tab.** `speak()` started an `<audio>` per call with no queue, the
`speechSynthesis` fallback *queues* rather than replaces and could add a third, and the
old code resolved when playback **started** rather than when it finished.

The rule now:

- **The lowest live `sid` narrates.** Deterministic, no negotiation to get wrong, and a
  page that closes falls out of the peer set within six seconds.
- **Only the narrator may FETCH**, not merely may speak. Muting the extra tabs without
  this would have hidden the overlap and kept the data loss.
- **Captions go everywhere**, relayed over the same channel. The caption is the
  narration; only the voice is exclusive.
- **One serial queue per page**, resolving on `ended`, with a 90 s guard — a promise that
  never settles would wedge the stream into permanent silence.
- **Ambient lines are dropped, not queued.** Reading five stale lines back to back is
  worse than silence, which is the judgement §8 already made.
- **Operator-facing speech outranks narration**, takes the floor, and hushes other pages.

### 11.6 Talk to the BRIEFER, not to the board

The cockpit's reply field pointed at `/api/chat` first and that was the wrong end of amp,
for two reasons.

It is the wrong *content*: `/api/chat` is everything the board did — every dispatch,
ruling, note and question sorted by time. That is a feed, and reading a feed is not a
conversation. The **briefing** is the conversation; the briefer has already read that
feed and says what it means.

It is also the wrong *consequence*: `do_chat_send` with no lane starts the
**orchestrator**, which runs git and dispatches to lanes. Combined with a microphone,
that is a spoken sentence one mishearing away from starting a worker. `/api/brief` is the
route amp itself describes as the one where *"nothing here reaches the board, no lane
hears it, and no work starts. The briefer reads and talks, and that is the whole of what
this can do."* That is the correct correspondent for a voice interface.

---

## 12. Music

**Use the Travelmonstr catalogue.** Two albums, 28 tracks, plus 22 RAVIO segue/bumper
MP3s, all in `~/Projects/Travelmonstr/`. You own them outright.

This is not a compromise, it is strictly the best option available:

- **$0**, no caps, no attribution, no third-party claim surface.
- **You are the human author** — which matters, because under the US Copyright Office's
  Part 2 report (29 Jan 2025) *"copyright does not extend to purely AI-generated
  material"*, so AI music gives you **no Content ID shield** and can't be registered.
- It is on-brand. RAVIO *is* a c u l8er radio broadcast. The music is the point.

**On Suno specifically, since it was the starting assumption:** Suno is a **music
generator, not a TTS engine** — its output unit is a song; there is no narration mode,
no voice list, no SSML. (The likely source of the confusion is Bark, the open
text-to-audio model Suno released in April 2023 — obsolete, don't build on it.) There is
also **no official public Suno API** as of August 2026; every "Suno API" for sale today
is an unofficial wrapper driving accounts, i.e. a ToS violation with ban risk. And its
free tier is explicitly non-commercial while **paid-tier download caps are unpublished**
— an undisclosed hard ceiling on exactly the thing a long stream needs.

Optional later: procedural ambient via **Tone.js** in the same page, which gets you
sample-accurate sync with the visuals for nearly free, and is also unambiguously yours.

**Twitch caveat if you ever stream there:** the Music Guidelines prohibit
*"radio station-style broadcasts of recorded music without a live visual performance"*
— and note the conjunction, owning the rights is **not sufficient** on its own. RAVIO is
safe because the music is background to a visual. Keep it that way, and keep VOD storage
**off** (Audible Magic scans VODs and clips, not live audio).

---

## 13. Broadcast

### Cadence — the recommendation

**Run the stream when the harness runs.** Not 24/7.

This is a design decision, not a limitation. The stream's content is real work; when no
work is happening there is nothing true to show, and §8's quiet mode is a graceful
degradation, not a business model. AI Village — the closest existing thing to "watch
agents work as entertainment" — is deliberately **not** 24/7: weekdays 11am–3pm PT with
archived replays. Appointment viewing. It works.

It also sidesteps most of §13's operational pain: no 48-hour Twitch cycling, far less
memory-leak exposure, no undisclosed-daily-quota risk.

### The pipeline

```
three.js r185 (pin 0.185.1 exactly) · WebGLRenderer · WebGL2
      ↓
Chrome (pinned build) --headless=new + real GPU, under Xvfb
      ↓
x11grab + PipeWire null sinks → ffmpeg → NVENC, 1080p30 CBR, 2 s GOP
      ↓
MediaMTX v1.19.3 on localhost      ← the encoder never sees the internet
      ↓
ffmpeg tee → YouTube (H.264 + AAC)
```

### The landmines, each of which costs a day if rediscovered

0. **This is a HYBRID-graphics laptop, and which GPU you land on decides everything
   below. Corrected 2026-08-04** — an earlier revision of this section said "this box is
   AMD, not NVIDIA", which was wrong about the machine and right only about what the
   browser happened to pick.

   - `lspci`: **NVIDIA AD107M [GeForce RTX 4060 Max-Q / Mobile]**
   - Chrome, unprompted, reported `ANGLE (AMD, AMD Radeon 890M Graphics (radeonsi
     gfx1150 LLVM 21.1.6), OpenGL ES 3.2)` — the Strix Point **integrated** GPU.

   So both are present, and **by default the renderer runs on the iGPU while the RTX
   4060 sits idle.** Three consequences:

   - **NVENC is available** — on the 4060, not the iGPU. This reverses the earlier
     "encoding must be VAAPI" conclusion. NVENC is a separate fixed-function block with
     its own memory path, which is strictly better than asking one integrated GPU to
     render *and* encode out of shared system RAM.
   - **The `obs-browser` NVIDIA blacklist CAN fire here** — if the browser is offloaded
     onto the 4060, `glVersion` contains `NVIDIA` and OBS silently drops to software
     WebGL. Earlier text said the blacklist "cannot fire"; that was only true of the
     default iGPU path. Landmine 1 is live again, and it is a reason to keep Chrome +
     x11grab rather than OBS.
   - **The good configuration has to be chosen, not inherited**: render on the 4060 via
     `__NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia` (or `DRI_PRIME`),
     encode with NVENC, and confirm with `chrome://gpu` that WebGL is hardware and on
     the device you meant. **Unverified — nothing has been run on the 4060 yet.**

   Also measured: **30 GiB RAM with only ~8.6 GiB available** at the time of checking.
   That is a real constraint on running a local model alongside a browser, an encoder
   and the harness, and it argues for the small end of §11.3's model range.

1. **OBS Browser Source renders WebGL in software on Linux + NVIDIA, unconditionally.**
   `obs-browser` has a hardcoded driver blacklist: if `glVersion` contains `NVIDIA`,
   `hwaccel = false`. **No setting overrides it.** Check your OBS log for
   `"Blacklisted driver detected"` before blaming a shader. Not applicable on this
   machine (see 0), but it is the main reason the pipeline uses Chrome + x11grab.
2. **OBS Browser Source is Chromium 127** (~2 years stale) — no `HTMLTexture`, no
   WebGPU. The CEF bump is still awaiting review, targeted at OBS 33.
3. **`-reconnect_at_eof 1` on an RTMP output does nothing.** Those flags are documented
   only for HTTP. RTMP has no reconnect options at all.
4. **OBS's own reconnect has an undocumented 15-minute cliff** (1.5× backoff, capped at
   `15*60*1000`). A rough network patch walks you into 15-minute dead-air windows and
   stays there. **The local relay is the fix** — the encoder pushes to localhost, a
   separate process pushes relay → YouTube, and upstream can die and reconnect without
   touching the encoder or the browser.
5. **`enableAutoStop: false`.** The "YouTube ends your broadcast 60 seconds after video
   stops" rule everyone quotes is **an opt-in flag, not a platform cutoff**. Left true,
   any one-minute blip silently kills the broadcast. This is the single most important
   knob on the whole list.
6. **Use PipeWire, not PulseAudio.** Not a preference — under this workload PulseAudio's
   timestamps are *not monotonically increasing*, giving audio drift and speech
   distortion. (Mux hit this in production; PipeWire fixed it.) One null sink per source
   (`tts`, `browser`, `music`), mixed in the filtergraph so you get per-source gain.
7. **ffmpeg cannot capture Wayland.** `kmsgrab` needs root and breaks on 10-bit/HDR.
   Run under Xvfb/X11.
8. **A/V sync is a hand-tuned constant.** The reference implementation hardcodes
   1250 ms of `itsoffset` to match x11grab latency. Yours will differ, and it will drift.
9. **YouTube has an undisclosed daily stream quota.** Restart the *encoder*, never the
   broadcast — a crash-loop can burn the allowance and lock you out.
10. **NVENC is a separate fixed-function block**, so encoding does not steal shader time
    from the render; it shares VRAM bandwidth. Requires NVIDIA driver ≥ 570.
11. **Check your upload link.** 12 Mbps sustained is the real gate on a home connection.
    Target **1080p30** as the safe default.
12. **CDP screencast is a screenshot API wearing a video costume** — ~25–31 fps ceiling,
    out-of-order frames, and **no frames emitted when the page doesn't change**. Never
    use it for this.
13. **SwiftShader is being deleted from Chromium** and already needs
    `--enable-unsafe-swiftshader`. Any plan whose fallback is software WebGL has no
    fallback.

### Long-uptime browser flags

```
--disable-background-timer-throttling --disable-backgrounding-occluded-windows
--disable-renderer-backgrounding --autoplay-policy=no-user-gesture-required
--disable-features=CalculateNativeWinOcclusion,BackForwardCache,PaintHolding
```

**Leave GPU process isolation on** (skip `--in-process-gpu`) so a GPU fault is a
recoverable context loss rather than a total crash. Belt and braces: render from a
`setInterval` fallback if rAF hasn't fired in > N ms, to catch a Chrome update silently
changing throttling at 4 a.m. `systemd Restart=always` plus a heartbeat.

---

## 14. Where the code lives

The renderer is in `~/Projects/Travelmonstr/`; the data is in `~/ProjectAmp2/`. These
are separate git trees and the repo tracks none of its sub-repos — commits go **inside**
the sub-repo, never as a parent gitlink.

**Resolution:** `RAVIO/` is a new lane in ProjectAmp2, in the **`showcase`** workspace,
whose stated job in `WORKSPACE_DIRECTION.md` is:

> *Turn earned evidence into inspectable form without changing the claim.*

That is this project's mission sentence, already written, before this project existed.
Invariant 6 is the "without changing the claim" clause made executable.

```
RAVIO/
  docs/spec/README.md     ← this file
  bridge.py               ← §5. stdlib only, house style of preview.py
  world/                  ← renderer, forked from road-radio.html
    index.html
    journal.js  road.js  signs.js  exits.js  dash.js
  narrator/               ← §11. facts → LLM → moderation → Kokoro
  broadcast/              ← §13. xvfb + ffmpeg + mediamtx units
```

Art assets (`backdrop.jpg`, `ravio_logo_*.svg`, `three.module.js`) are **copied, not
symlinked**, across the tree boundary, with their source path recorded — a symlink
across trees breaks the static-serve model and confuses both git repos.

Upstream fixes that belong to RAVIO-the-visual rather than RAVIO-the-game (a
`drawDash` bug, a nicer planet) go back to Travelmonstr. New work stays here.

---

## 15. Build order

Each milestone is independently demoable. **The point of M0 is to fail cheaply.**

### M0 — the hypothesis test (a weekend, no three.js)

Pipe real board events into a local Qwen3-8B for commentary over a **Gource render of
these repos**, moderated and buffered, unlisted, for a week.

**If you don't want to leave it on, no one else will.** Everything after this costs
real weeks; this costs a weekend and it tests the only assumption that matters.

### M0 — STATUS 2026-08-04: harness BUILT and RUN; the week-long test has not happened

`/tmp` was freed, so this became reachable. Gource, ollama, xvfb and every TTS backend
are still **not installed** and need sudo — but M0 no longer needs any of them:

- **The visual is RAVIO's own road**, which M2 already built. Gource was only ever a
  way to avoid investing in a renderer first; that argument expired when M2 shipped.
- **The commentary needs no model.** `narrator.py`'s default backend calls nothing.
  amp already writes the prose — every rating carries a `why`, every review an
  `assessment` — and quoting what the harness wrote is *more* truthful than
  paraphrasing it, cannot hallucinate, and costs no GPU. A local LLM becomes an
  enhancement for connective tissue, never the source of fact.
- **Voice is deferred, not faked.** `speechSynthesis` exists in the browser but reports
  **zero voices** (no speech-dispatcher/espeak on this box), so the on-screen caption
  *is* the narration for now. That ordering is also the safe one: nothing can be spoken
  that was not first moderated bridge-side and displayed.

#### THE FINDING — an idle repository has eight sentences in it, and then nothing

Run live against the `substrate` workspace, this is **everything** the narrator had to
say before going permanently quiet — 201 lines offered, 8 spoken, **193 suppressed as
verbatim repeats**:

```
 1. Still on TRAAVIIS, with no evidence position on record.
 2. On TRAAVIIS, direction is unrecorded: nothing has been proposed here, so there
    is nothing waiting to start.
 3. On TRAAVIIS, spec is unrecorded: 1 document(s), none of them rated against the
    text that is there now.
 4. On TRAAVIIS, workers is unrecorded: no worker has settled in this lane yet.
 5. On TRAAVIIS, evidence is unrecorded: no claim from this lane has ever been
    judged past `spec`.
 6. On TRAAVIIS, standing is unrecorded: nothing has been registered here as having
    to keep being true.
 7. On TRAAVIIS, settled is unrecorded: the work has reported nothing about the
    doctrine from this lane.
 8. On TRAAVIIS, goals reads 1.00 against a bar of 0.60 — 8 of 8 stopped goal(s)
    finished; 0 stopped short.
```

Every sentence is true and none was invented. **The content of this stream is bounded
by the work, and when the work stops there is genuinely nothing to say.** That is the
strongest possible confirmation of §13's cadence ruling, and it is a result no amount
of rendering effort could have changed.

It also shows the narrator only ever talks about `current_lane`. With four lanes in the
district it would have ~32 sentences rather than 8 — **rotating the subject lane during
quiet is the obvious next move**, and it is still bounded, just less tightly.

#### Two defects the run exposed

1. **Quiet mileposts were emitted every 4 seconds — ~900/hour against a measured real
   rate of 15–25/hour.** `last_real_at()` filtered to non-quiet rows; with no real
   change ever recorded it returned `None`, the caller read that as "nothing recent",
   and appended on every tick. The road burned mileposts faster than the work could
   ever fill them, defeating the entire §8 calibration. Now paced against the last row
   of **any** kind: measured **1 milepost/minute**, which at idle speed matches the
   sign cadence. An unparseable timestamp now also stays quiet rather than falling
   through to the same bug by another route.
2. **The moderation log leaked secrets.** The filter records *why* it fired, because a
   filter you cannot explain is one nobody trusts — but it stored the matched fragment,
   which for the credential gate meant writing the first 32 characters of a live token
   into a field displayed on screen. The secret gate now reports only shape:
   `matched a credential pattern (35 chars, not recorded)`. Other gates still quote.

#### The repetition fix, and why it had to be silence

The first run produced *"Still on TRAAVIIS, with no evidence position on record."* six
times consecutively. Truthful, and unwatchable — the exact sameness that took Nothing,
Forever from ~20k concurrent viewers to single digits.

Invariant 3 forbids inventing variety to fill quiet, so the only honest remedy is
**silence**. Verbatim repeats are suppressed and the queue is allowed to reach empty.
`gauge_lines()` was also changed from returning one "best" gauge to returning all seven
— picking a favourite meant one sentence forever, which under repeat suppression
degrades to permanent silence instead. Neither is right; there are seven genuinely
different true statements per lane and the narrator works through them.

#### What has NOT been done

**The actual M0 test — leave it running for a week and see whether you open it — has
not happened, and it cannot be run against an idle harness.** The eight-sentence result
is a floor, not the experiment. M0 needs a week with the harness *working*.

**M2 existing still does not discharge M0.** M2 proves the road *reads* the work; M0
tests whether anyone wants to *watch* it. Run M0 before M3.

### M1 — the bridge — **DONE, 2026-08-04**

`RAVIO/bridge.py`, 480 lines, pure stdlib. Reads the change feed **directly from
`.amp/amp.db` in read-only mode** rather than through `/api/db/changes`, so it works
whether or not a console is running; `/api/state` supplies the derived ratings and
rungs that are computed per-poll and never stored, and its absence degrades the world
without stopping the road.

**Proof, run live against the `substrate` workspace:** across three separate process
invocations the journal went `m = 2 → 3 → 4` and never rewound — invariant 4 holds
across restart, which was the point of the milestone. `amp_cursor` resumed from stored
meta at 4281 (the mirror's head) rather than replaying history. The unique index on
`amp_seq` is what makes the changes loop idempotent: a re-read is refused by the
database rather than by a check the caller might forget.

Three things it corrected in this spec on first contact with real data:

1. **Lane rows carry no workspace** → §7 districts, rewritten above.
2. **A rating is `{value, n, why, bar}`**, not a bare float. `bar` is the threshold the
   rating must clear — so every gauge has a **redline**, and `why` is prose amp already
   wrote (*"no claim from this lane has ever been judged past `spec`"*). That is the
   best billboard and narration copy in the system and it costs nothing to carry.
3. **`/api/flow` enumerates the dashboard's controls** → §10, rewritten above.

It also confirmed invariant 6 works in the honest direction: all four substrate lanes
report `rung: null`, so they fly at ground level and the sign reads `unrecorded`. The
world does not round that up.

Not yet done in M1: the transcript-tailing loop (§5) is specced but unimplemented — it
is the only sub-second signal and it lands with M2, where there is something to render
it on.

### M2 — the road reads the work — **DONE (v0), 2026-08-04**

`RAVIO/world/index.html`, self-contained ES module, no build step, importing the
vendored `three.module.js` (r160). `tools/vendor.py` copies engine + sky across the
tree boundary and records source path, size and sha256 in
`world/assets/PROVENANCE.json`, so a drift between the two trees is detectable rather
than silent.

Built: conveyor origin (camera pinned at 0 forever), 3-ribbon curved road at
`RIB_SEG=160`, recycling centreline, 16 milepost-quantised billboards, `S=300`,
fog matched to the far plane, altitude easing, live HUD off `world.json`.

**Proof — the framebuffer, read back through `gl.readPixels` on a 40×22 grid**, since
screenshots need a displayed pane and this one is headless:

```
..........#  :: ##........              
..........########  :    ..############# 
............... :::::::: ..............:
.......:  ::::::::::::::::::::  :......:
:  ::::::::::::::::::::::::::::::::::  :
```

A vanishing-point road widening to the bottom of frame, billboards flanking it, and
transparent regions where the sky image shows through behind the alpha canvas.

Verified live against the `substrate` workspace: `signs: [30,30,31,31,…37,37]` — each
left/right pair on the same milepost and **static while on screen**, which is
invariant 2 holding; `steer: 0` with `dialRate: 0` — **dead straight, because nothing
is being proved**, which is invariant 1 holding; 6 of 7 gauges rendering the word
`unrecorded` rather than `0.00`, which is invariant 6 holding. Geometries 105,
textures 16, draw calls 105.

**Two defects found by running it, both predicted by this spec:**

1. **Canvas 0×0 → `camera.aspect = w/0` → Infinity → a NaN projection matrix**, which
   renders nothing *forever*, including after the pane returns. A hidden or
   not-yet-laid-out pane reports `innerHeight === 0`. Now clamped to ≥1, and polled,
   because a `resize` event does not fire when a pane is merely revealed.
2. **`requestAnimationFrame` stopped firing entirely** on a non-compositing page — the
   exact §13 hazard. rAF now only *schedules*; a 100 ms watchdog drives the frame when
   rAF has been quiet for >250 ms. Without it a stream freezes on a frame nobody
   notices. This was observed, not anticipated defensively.

**Deferred from M2, deliberately:** troika SDF text needs npm and there is no build
step, so signs use `CanvasTexture` at 1024×600 with §6.3's luma-contrast rules applied
(white on near-black, 84px Arial Black, flat plates, no thin outlines).

> **Superseded within the hour.** This paragraph originally ended "distance legibility is
> therefore unverified against a real encoder — that test is a §6.3 requirement and it
> has not been run." It was run: see §6.3's *MEASURED 2026-08-04*, worst case 0.9927 luma
> SSIM at 2000 kbps against a `qp 0` reference. `CanvasTexture` at 1024×600 is not a
> compromise the encoder can detect, and troika is no longer on the critical path. Left
> visible rather than deleted because the reasoning that predicted the risk was sound;
> only the conclusion expired.

`road-radio.html`'s 2D cockpit and painted sky are also not ported: they are ~250 lines
of canvas art whose behaviour I would be guessing at. The HUD is plain DOM in the
meantime, which is also what §10 wants long-term.

### M2.5 — the cockpit, the districts, and a hand on the controls — **DONE 2026-08-04**

Not a planned milestone. It is what got built between M2 and this line, and it is
recorded here because the build order otherwise reads as if nothing happened after the
road first drew. Everything below is in `world/` and verified against a live bridge.

**The world stopped being a rail.** `flyShip` gives the ship lateral and vertical
velocity with soft walls — the corridor is a lane and leaving it is *resisted* rather
than forbidden. `flyScrub` (PageUp/PageDown, **held**) scrubs the journal through the
same acceleration model, because a per-press jump read as a cut: the value was right,
the derivative was not. The ship still cannot overtake `baseM`; flying past the newest
recorded milepost would render a future nobody has written, which invariant 3 forbids.
Caught up, the speed *is* the arrival rate of new work.

**Districts became reachable.** `{` / `}` and a pointer picker switch workspace through
amp's own `/api/workspaces`; `[` / `]` cycle lanes. Per §7 a lane row carries no
workspace, so this is a **write** at the dashboard, not a scenic transition — and amp
refuses it outright while a worker is running (`do_workspace_use` rebinds every path the
harness writes to). That refusal is now surfaced verbatim instead of being swallowed.

**The dash became instruments.** `dash.js` draws a rack of seven **vacuum tubes**, one
per rating. A tube either glows or it doesn't, so an unrecorded rating is a **dark
tube** rather than a zeroed bar — invariant 6 rendered as hardware. `1`–`7` or a click
puts one tube's reading on the monitor with amp's own `why` prose beside it; `bar` is
drawn as the redline.

**Quiet mileposts carry the lane's advertisement.** A milepost with nothing to report
does not render blank: it renders the lane's authored direction as billboard copy
(§7's *Advertisement signs*). All 31 lanes have one, so this is real text, not filler.

**The narration lies on the road.** `crawl.js` textures spoken lines onto a plane along
the corridor, riding the *same* `drive` odometer as the tarmac, so the crawl and the
road move as one surface instead of sliding against each other. Perspective does the
legibility work.

**The sky became procedural.** `space.js` — see §6.3's addendum. Driven by an encoder
result, not by taste.

**And the cockpit can act.** `V` tips the eye down to the console; arrows select;
`Enter` fires. The action list is fetched from `/controls.json`, which reads amp's own
`/api/flow` — never hand-maintained — and `POST /act` refuses any route that is not in
the set amp last published. The act then **comes back down the road as a sign**, weight
6. The TV plays the amp console itself, proxied same-origin so its API works inside the
frame; the honest cost of that proxy is stated at `bridge.py:849`.

Per-viewer state (lane, district, tube, TV) lives in `localStorage`, not on the bridge:
two viewers of one stream must not fight over each other's selection.

**Three UI defects found by using it, all hiding one honest refusal.** `flash()` never
cancelled its prior timer, so an older message's clear wiped a newer message; `poll()`
blanked the same `#err` element every second, giving every message a ~1 s life; and
`openPicker` had an async race where a slow fetch resolving after a newer open rewrote
`innerHTML` and orphaned the rows already on screen — the buttons stayed visible and
clicking them did nothing at all. Every open now carries a token. The lesson worth
keeping: **capture what the POST actually returns rather than inferring from the UI.**
Three layers of interface bug looked exactly like "amp is broken", and amp was correct
throughout.

### M2.6 — pull over and talk — **DONE 2026-08-05**

The road is built to be read at 90 px through an encoder at speed, which is why a sign
carries a headline and nothing else. Everything under that headline — the path, the
digest, the assessment prose — has nowhere to go on a passing plate. So **the road is
clickable**, and clicking it stops the world and stands it up.

- **The reading phase.** Raycast picks the sign you clicked, or the milepost you are
  standing on if you clicked the tarmac. The panel rises and un-tilts, the ship holds
  station, the eye levels off, and the same row is re-rendered as a page. Nothing new is
  fetched — the row was already in `journal`, unread. It prints every field the row
  **has** and no field it does not: a pane printing `evidence: —` for a row with no
  evidence is inventing a measurement to fill a layout, which is invariant 6 in a
  different costume.
- **The briefing under it**, with a field to answer in and a mic beside it. See §11.6 for
  why that field talks to the briefer and not to the board.
- **The wheel scrubs**, feeding the same velocity the held PageUp/PageDown feed, as an
  impulse rather than a position jump, so the damping already there carries it to a stop.
  Calibrated against the road rather than against feel: measured 0.6 mileposts per notch
  at the first constant and tuned to **1.2**, because one milepost is one sign and
  "scroll to the next sign" is what a hand is trying to do.

**Proof, live:** two adjacent signs picked as mileposts 367 and 368, road centre picked
the ship's own 366, sky picked nothing; `drive` advanced **7.35 flying, 0.113 reading,
6.71 on resume**; a line sent from the cockpit reached the briefer and its answer came
back into the pane 15 s later.

#### The road IS the page — the hinge and the morph

The first version was a modal box over the scene, which is not what a world should do
with its own surface. Two nested groups fix it: `roadWorld` cancels the hinge's offset so
every vertex goes on being written in the world coordinates the conveyor already
computes — `updateRibbons()` and `crawl.update()` do not know the hinge exists — and
`roadHinge` rotates ribbons, dashes and the narration crawl about a line just ahead of
the ship. The crawl comes with it, so narration lying on the tarmac becomes readable in
place.

Standing it up was only half. Folded, it was still a *road*: kilometres long, curved,
vanishing to a point, with a panel pinned over the visible part. So the same `readPitch`
also collapses the span into the reading band and flattens the curvature out of it,
one lerp per vertex inside the conveyor that was rewriting them anyway — a morph that
cannot desynchronise from the road it is morphing.

Measured off the vertex buffer:

| `readPitch` | deck z-extent | deck y |
|---:|---|---|
| 0 | −3300 → 60 | −21.8 → 0 |
| 0.578 | −1683 → −148 | −8.3 → 0 |
| 0.998 | **−506.7 → −299.1** | **0 → 0** |

The band is `−300 … −500` and the corridor is ±90, so at rest the deck *is* the rectangle
`placeRead()` measures — both are computed from `READ_Z0`/`READ_Z1`/`CORRIDOR_HALF`.
Signs fade rather than fold (they are beside the road, not on it); dashes and crawl fade
because they bunch into the band as it closes.

**The four constants were swept, not chosen.** `__tuneRead()` walks angle, band length and
dolly distance while `__read().rect` reports what each combination projects to — the only
way to tune a surface in a pane that cannot be screenshotted. Three results worth keeping:

- The first band (`z −90…−430`) put its near edge at the camera's feet once folded:
  **1472×934 in a 1280×720 view**, near corners projecting to y=1138. The band must be
  mid-road.
- **The ship has to close on the surface as it folds.** Standing the road up 300 units out
  is honest and gives a panel less than half the frame across, because a road is a strip
  180 units wide: **582×343 before the dolly, 803×657 after.** The geometry did not change,
  the distance to it did.
- It will never be full-bleed, and no tuning changes that — the shape of the panel is the
  shape of the road. The viewport clamp is therefore a constraint, not a guard.

**Watch it, do not infer it.** `window.__grab(cols, rows)` reads the framebuffer back as
ASCII *immediately after* `renderer.render()` -- the drawing buffer is not preserved, so
anything asked for later returns a cleared one, and "I took a screenshot and it was black"
is the wrong conclusion drawn from the wrong hook. Sampling the fold at several values of
`readPitch` is the only way to see the transition in a pane that cannot be screenshotted,
and the first time it was actually watched it showed two things every endpoint measurement
had missed: the plate ran off the bottom of the frame, and the mid-fold was thick with
sign, dash and crawl texture. Both were fixed by looking. Note the readback contains the
WebGL scene ONLY -- the panel is DOM and never appears in it.

**A measurement that lied, and why.** An early sweep reported the dolly having no effect
at all. It sampled every 90 ms in a backgrounded tab rendering at **1 fps**, so most
samples read a frame that had never been posed. Measurements have to outlast a frame, and
this one looked exactly like a broken feature.

**Metadata is the smallest thing in the panel, not the biggest.** As a two-column
definition list it took **34%** of the panel height on a six-field row and letterboxed the
conversation. As a wrapped strip of key/value chips it takes **15%**, and the briefing went
from 187 px to 223 px — 43% of the panel.

**Three defects found by building it**, all in code that had been working:

1. **`ribbons` held `{g, x0, x1, yLift}` — the mesh was built inline and dropped on the
   floor.** Enough to rewrite the conveyor every frame, and not enough to raycast:
   clicking the road handed three.js a plain object and threw inside `intersectObject`.
2. **A conveyor's cached bounding sphere is stale by construction.** Positions are
   rewritten in place every frame while three.js caches the sphere from where the road
   was when first drawn, so the raycast misses the road entirely once it has scrolled.
   Null it before picking.
3. **`#dashcv` is `inset:0` with `pointer-events:auto` at z-index 6**, so it covers the
   whole viewport and **`#gl` never receives a click at all.** Scene picking has to live
   in the dashboard handler's no-hit fall-through. The first version attached to `#gl`
   and did nothing.

`window.__pick(x, y)` and `window.__voice()` are the debug surfaces for all of this, in
the same spirit as `__ravio()` — a headless pane cannot be screenshotted, so the world
has to be able to answer questions about itself.

### M3 — exits and altitude (1 week)
Path-indexed centreline (§6.4). Ramps become geometry. Altitude = rung. Advance-warning
signs. Auto-navigation policy.
**Proof:** force a rung retraction and watch the road *descend* to the lane.

**Status after M2.5:** altitude already tracks the rung and eases toward it, and the
corridor already bends with `corridorY`. What is **not** built is the part D2 asks
about — there is still no path-indexed centreline, so the entire visible road has
exactly one curvature at a time and a diverging ramp remains structurally
inexpressible. Note that "tube" in the code means the **gauge** instrument, not an
off-ramp; nothing in `world/` implements §6.4 yet.

### M4 — screens (3–4 days)
VideoTexture drive-in playing Travelmonstr films. Preview screen via Electron OSR.
Direction fields as billboards.

**Status after M2.5:** direction fields **are** billboards, and the screen exists as a
DOM iframe glued to the monitor rect — the amp console proxied same-origin,
`code.traaviis.com`, and a lane's own `preview.py` instance when one is running. What
remains is genuinely M4: no `VideoTexture`, so no Travelmonstr film has been played, and
an iframe is not a texture — it cannot be occluded by the road, which §9 already
predicted and is the same constraint that killed "any website on the drive-in".

### M5 — voice (1 week)
Kokoro + local LLM + moderation + prebuffer + generation-id queue. On-screen `filtered`.
**Proof:** force a moderation hit and a model failover, and confirm the gate holds on
the fallback path.

**Status after M2.5:** the gate is built and is on the *server* side of `POST /speak` —
text is moderated there even when the caller took it from `/narration.json`, because a
second client must not be able to reach the voice by a route that skips the filter. A
Voicebox client at `127.0.0.1:17493` is wired, and `/voice.json` currently reports
`available: false` with the road driving on unaffected: **voice absent is not an error
condition for the stream.** The proof above is still unrun — no moderation hit and no
failover has been forced against a live synthesiser.

### M6 — broadcast (3–4 days)
Xvfb + Chrome + PipeWire + NVENC + MediaMTX + tee. `enableAutoStop:false`.
**Proof:** a 24-hour soak with `renderer.info` and RSS logged every 5 minutes, before
anything is public.

**Status:** the soak instrument is built (§6.5) at a 1-minute cadence, and
`tools/soak_report.py` renders the verdict. The soak itself has not been run. Note the
constraint that instrument surfaced: **a pane that is not displayed runs at 1 fps**, so
this proof requires a real displayed window — which is what Xvfb + Chrome is for, and
is an argument for doing M6's plumbing *before* claiming M6's proof.

**Do not reorder M0.**

---

## 16. Open decisions

1. ~~**Cadence.**~~ **RATIFIED 2026-08-04: the stream runs when the harness runs.**
   §8's measurement made this one-sided — the repository was idle for four straight
   days during measurement.
2. ~~**Is the dial `evidence`?**~~ **RESOLVED 2026-08-04 — measured, and the answer is
   no, not on its own.** `evidence` moves on the order of a few times a *day*
   (40 `ladder`-carrying reviews all time, `external` never once reached). As the sole
   dial it is a dead-straight road ~99.9% of the time.

   **What replaces it is a three-scale split, each honest at its own tempo:**

   | Channel | Source | Tempo | Reads as |
   |---|---|---|---|
   | **curvature** | `evidence` rate | a few / day | rare, and *means something* when it happens |
   | **altitude** | rung | a few / week | the big move; a retraction is a visible descent |
   | **speed** | backlog | continuous | how fast work is landing right now |
   | **signs** | change feed | ~20 / hour | the actual content |

   Curvature stays on `evidence` **because it is rare.** A curve you see three times a
   day is an event; a curve you see constantly is wallpaper. The mistake was expecting
   one variable to carry every timescale.

   Two corrections to §2 that fall out of the same measurement:
   - The rung lives on a review under the key **`ladder`**, not `rung`. My first parser
     guessed `rung`/`claim_rung`/`verdict_rung`, found nothing, and would have reported
     "no ladder entries have ever been recorded" — which is false. Absence of evidence
     is not evidence of absence; `bridge.py` must read `ladder`.
   - A review also carries **`retractions`** (on 12 of 40) and a prose **`assessment`**.
     The assessment is several sentences of specific, already-written justification —
     *"WRL remains at `live_local`: the finished goal made the verifier genuinely
     repository-hermetic … but it did not exercise a qualifying deployed machine."*
     **That is the narration script, written by the harness, for free.** §11.1 says feed
     the narrator facts rather than pixels; this is the best fact source in the system.
3. **Does the viewer ever steer?** Chat-as-input ("chat votes the next exit") is the
   single strongest engagement mechanic in this genre's history — Twitch Plays Pokémon's
   anarchy/democracy vote was *invented mid-stream*. It is also a moderation surface and
   a whole subsystem. Not in v1; flagged because it changes §7.
4. **Public or unlisted.** M0 should be unlisted. When it goes public is a separate call.

---

## 17. Provenance

Existing-code claims: read directly from `~/Projects/Travelmonstr/tools/road/road-radio.html`,
`~/Projects/Travelmonstr/site/ravio/index.html`, and `~/ProjectAmp2/code/{amp,server,store,preview}.py`
on 2026-08-04. Line numbers are as-on-disk that day.

Platform, licensing, TTS, rendering and prior-art claims come from web research
conducted 2026-08-04. Findings carrying explicit uncertainty in that research and
**not independently verified here**:

- `HTMLTexture`'s origin trial end (M148–M150 vs M151; Chrome stable is 151) — **verify
  before relying on §10's upgrade path.**
- troika's WebGPU incompatibility is *inferred* from its GLSL-injection architecture,
  not confirmed by a maintainer. Irrelevant while on WebGLRenderer.
- CVE-2026-34764's patched-version range was not confirmed. §9.2 avoids the affected
  code path entirely.
- GEMA v. Suno (Munich) had a verdict scheduled 2026-07-31; outcome not retrieved.
  §12 does not depend on it.
- OBS PipeWire *audio* capture is still a third-party plugin per its own repo, though
  several 2026 blogs claim it shipped natively. §13 does not use OBS.
