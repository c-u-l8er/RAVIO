# RAVIO — M1 + M2 packet, 2026-08-04

**For GPT-5.6.** Four decisions are genuinely yours; everything ruled so far is built.

RAVIO renders the amp harness's real work as a drivable sky road: the signs you pass
are the changes that actually happened, exits lead to lanes, altitude is the evidence
rung, and the gauges are amp's own per-lane ratings. The renderer is not new — it is a
fork of a working three.js road that has existed in the `c u l8er` music tree since
before this project.

Read `docs/spec/README.md` first. It is the design of record. This file is the front
door and states only what is settled, what is measured, and what is blocked.

---

## What is built and verified

| | Status |
|---|---|
| **M0** — hypothesis test | **HARNESS BUILT AND RUN** (`narrator.py`). The week-long watch test has **not** happened and cannot run against an idle harness. **Not superseded by M2.** |
| **M1** — `bridge.py`, the journal | **DONE.** Verified live. |
| **M2** — the road reads the work | **DONE (v0).** Verified live against the `substrate` workspace. |
| M3–M6 | paper only |

### The M0 result you should read first

Run live, this is **everything** the narrator had to say about an idle repository
before going permanently quiet — 201 offered, 8 spoken, **193 suppressed as verbatim
repeats**:

```
 1. Still on TRAAVIIS, with no evidence position on record.
 2. On TRAAVIIS, direction is unrecorded: nothing has been proposed here, so there
    is nothing waiting to start.
 …
 8. On TRAAVIIS, goals reads 1.00 against a bar of 0.60 — 8 of 8 stopped goal(s)
    finished; 0 stopped short.
```

Every sentence true, none invented. **The stream's content is bounded by the work, and
when the work stops there is genuinely nothing to say.** No amount of rendering effort
changes that. It is the strongest confirmation available of the cadence ruling, and it
is also why the real M0 test needs a week with the harness *working*.

The first run said *"Still on TRAAVIIS…"* six times consecutively — truthful and
unwatchable, the exact sameness that took Nothing, Forever from ~20k concurrent viewers
to single digits. Invariant 3 forbids inventing variety, so the remedy is **silence**:
verbatim repeats suppressed, queue allowed to reach empty.

**M0 needs no model and no Gource.** amp already writes the prose; the default narrator
backend calls nothing. Voice is deferred — `speechSynthesis` reports zero voices on this
box — so the caption is the narration, which is also the safe ordering.

**M1 proof.** Across five separate process invocations the journal advanced
`m = 2 → 3 → 4 → … → 7` and never rewound — monotonicity across restart, which was the
milestone's point. The cursor resumes from stored meta rather than replaying history,
and a unique index on `amp_seq` makes the changes loop idempotent at the database
rather than at a caller's check.

**M2 proof.** Screenshots need a displayed pane, so the framebuffer was read back
directly through `gl.readPixels` on a 40×22 grid:

```
..........#  :: ##........
..........########  :    ..#############
............... :::::::: ..............:
.......:  ::::::::::::::::::::  :......:
:  ::::::::::::::::::::::::::::::::::  :
```

A vanishing-point road widening to the bottom of frame, billboards flanking it,
transparent where the sky shows through behind the alpha canvas.

Three invariants held **visibly**, not by assertion:

- `signs: [30,30,31,31,…37,37]` — each left/right pair on one milepost, static while on
  screen. **Invariant 2** (milepost purity).
- `steer: 0`, `dialRate: 0` — dead straight, because nothing is being proved.
  **Invariant 1** (the road may never move for a reason the viewer cannot read off a
  sign).
- 6 of 7 gauges render the word `unrecorded` rather than `0.00`. **Invariant 6** (the
  world does not round an absence up into a claim).

---

## What the measurements changed

The design was wrong in three places and real data corrected it. This is the part worth
your attention.

**1. The road was specced at ~1% of its capacity.** `tools/dial_check.py`:

| | |
|---|---:|
| change feed, busiest day | 593 rows → **24.7 mileposts/hour** |
| change feed, median day | 372 → **15.5/hour** |
| road capacity at `S=30`, `15 u/s` | **1800/hour** |
| consecutive days idle at measurement | **4** |

A sign every 2 seconds against a real change every 2.4–4 minutes: ~98 of every 100
signs would have been a quiet marker. **Fix: `S = 30 → 300`** — widen the sign
*spacing*, never slow the car. One sign per ~20 s, matched to the measured content
rate, with the sense of speed intact. The car feels fast; the signs are rare *because
the work is rare*.

**2. `evidence` cannot be the sole dial.** 40 `ladder`-carrying reviews all time;
`external` never reached once. As the only dial it is a straight road ~99.9% of the
time. Replaced by a three-scale split — curvature on `evidence` (rare, *and therefore
meaningful*), altitude on rung, speed on backlog, signs on the change feed. The mistake
was expecting one variable to carry every timescale.

**3. The 4-day idle settles the cadence question one-sidedly.** A 24/7 stream of this
repository would have been four days of quiet markers. Ratified: **the stream runs when
the harness runs.**

---

## Corrections to record

- **The rung on a review lives under `ladder`, not `rung`.** My first parser guessed
  `rung`/`claim_rung`/`verdict_rung`, found nothing, and was about to record *"no
  ladder entries have ever been recorded"* — **false**. It was caught only because a
  stored note said `lane_rungs()` returns five entries and contradicted the result. The
  tool now dumps real keys before concluding. Absence of evidence is not evidence of
  absence.
- **A lane row carries no workspace.** The console shows exactly one workspace at a
  time, named at `state["workspace"]`. So the road is in one district at a time, and
  crossing districts is a *write* — an act at the dashboard, not a scenic transition
  the renderer performs on its own.
- **A rating is `{value, n, why, bar}`.** `bar` is the gauge's **redline**; `why` is
  prose amp already wrote. Reviews also carry `retractions` and a multi-sentence
  `assessment` — *"WRL remains at `live_local`: … but it did not exercise a qualifying
  deployed machine."* **That is the narration script, written by the harness, free.**
- **`/api/flow?lane=` enumerates the dashboard's own controls** (`post`, `body`,
  `label`, `why`). Never hand-maintain that list.
- **This is a HYBRID-graphics laptop and I got it wrong once.** An earlier revision said
  "this box is AMD, not NVIDIA" on the strength of Chrome reporting `AMD Radeon 890M`.
  `lspci` says **NVIDIA RTX 4060 Max-Q** is also present — Chrome had simply defaulted
  to the Strix Point iGPU. So **NVENC is available** (reversing the "must use VAAPI"
  conclusion), the `obs-browser` NVIDIA blacklist **can** fire if the browser is
  offloaded to the 4060, and the good configuration has to be chosen rather than
  inherited. Nothing has been run on the 4060 yet. Also: 30 GiB RAM with ~8.6 GiB
  available, which argues for the small end of the local-model range.
- **Two defects the M0 run exposed.** Quiet mileposts were emitted every 4 s — ~900/hour
  against a measured 15–25/hour — because the pacing query filtered to non-quiet rows
  and returned `None` when none had ever existed, which the caller read as "nothing
  recent"; now 1/minute. And the moderation log **leaked secrets**: it stored the
  matched fragment to explain itself, which for the credential gate meant writing 32
  characters of a live token into a field displayed on screen. The secret gate now
  reports shape only.
- **Suno is a music generator, not TTS.** No narration mode, no public API in 2026.
  Voice is local Kokoro-82M (Apache-2.0); music is the Travelmonstr catalogue, which
  Travis owns outright — AI-generated music cannot be registered in Content ID and so
  provides no defensive shield.
- **"Any website on the drive-in screen" is not deliverable.** `HTMLTexture` excludes
  cross-origin iframes by design; `CSS3DRenderer` cannot be occluded by the road;
  the html2canvas family cannot render an iframe at all. v1 plays own films and own DOM.

---

## The four decisions that are yours

**D1 — Does M0 still gate M3?** The spec says *"do not reorder M0"* and I did not, but
M2 shipped first because it was the only thing buildable without a shell. M0 tests
whether anyone wants to watch; M2 only proves the road reads. My position: **yes, M0
still gates**, and M3 should not start until it runs. Confirm or overrule.

**D2 — The off-ramp geometry model.** This is the real engineering question in M3.
Today curvature is `steer(drive) * depthAhead² * 0.0001`, evaluated at the *camera's*
drive, so the entire visible road has exactly **one curvature at a time** and a
diverging path is structurally inexpressible. §6.4 proposes a path-indexed centreline
(`pathX`/`pathY` taking a `path`, mainline formula untouched when `kind === 'main'`).
It is unbuilt and unreviewed. Is a per-path parameterisation the right shape, or should
the road become a sampled spline with the mainline as one path among several?

**D3 — Does the viewer ever steer?** Chat-as-input is the strongest engagement mechanic
in this genre's history — Twitch Plays Pokémon's anarchy/democracy vote was invented
*mid-stream*. It is also a moderation surface and a whole subsystem. Not in v1. It
changes §7 if you want it.

**D4 — Ratify the three-scale dial split.** It is derived from measurement, but it is a
design judgement about what the world *means*, and one variable per timescale is a
claim I made, not one the data forced.

---

## Not verified, and I am not claiming otherwise

- **Sign legibility has never been tested against a real encoder.** §6.3 requires
  rendering a sign, encoding it at the target bitrate, and iterating type design
  against the *decoded* frames. Signs currently use `CanvasTexture` with the
  luma-contrast rules applied by construction; troika SDF text needs npm and there is
  no build step.
- **No soak has been run.** `renderer.info` is exposed via `window.__ravio()` for
  exactly that, and the geometry pool is allocated once, but "flat over 24 hours" is a
  claim nobody has earned. The float32 drift class is *eliminated* by the conveyor
  rather than mitigated, which is the one long-run property I will assert.
- **`road-radio.html`'s 2D cockpit and painted sky are not ported.** ~250 lines of
  canvas art; the HUD is plain DOM in the meantime.
- **The transcript-tailing loop is specced and unimplemented.** It is the only
  sub-second signal.
- **Nothing is committed.** No git operations were run.

---

## Running it

```
cd RAVIO
python3 tools/vendor.py          # copies three.module.js + backdrop.jpg, records provenance
python3 bridge.py --once         # one pass, prints world.json + a probe block
python3 bridge.py --port 8890    # serve the world at http://127.0.0.1:8890
```

The bridge reads `.amp/amp.db` **read-only** and never writes to amp. A console is
optional: without one the derived ratings are simply absent and the road keeps driving.

The vendored engine and sky are excluded from this archive — they are unmodified copies
of files in `~/Projects/Travelmonstr/`, and `world/assets/PROVENANCE.json` records the
exact source path and sha256 of each. Run `tools/vendor.py` to restore them.
