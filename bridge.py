"""RAVIO bridge — turns amp's state into a mileposted world the road can read.

The bridge owns the *journal*: its own append-only table in its own database,
one row per milepost. It exists as a separate process, rather than as fetches
from the renderer page, for four reasons that are properties of amp rather than
preferences:

  1. amp refuses cross-origin (``server.py:3283``) and requires ``X-Amp-Token``
     on every ``/api/`` path (``server.py:3292``). A browser page on another
     port cannot talk to it. The bridge holds the token and serves the renderer
     from its own origin, so the renderer needs no auth at all.
  2. amp's change feed is pruned to 20 revisions per document
     (``store.py:227``). It is a live tail, not an archive. Mileposts driven
     past are gone unless somebody keeps a copy. Invariant 4 (monotonicity)
     requires that copy.
  3. amp has no event bus, no SSE, no websocket and no webhooks. Everything is
     a full-snapshot re-fetch on a timer.
  4. Worker transcripts live outside the state root (``~/.claude/projects/``),
     so they are not in the change feed at all.

THE MILEPOST IS ASSIGNED HERE, NOT COPIED FROM ``revisions.seq``. amp's seq is
sparse and bursty; mileposts must be dense and ordered, and the bridge also
emits rows amp has no seq for (worker phases, quiet markers). ``amp_seq`` is
kept alongside for provenance, so any sign can be traced back to the exact
revision that caused it.

Reading amp: the change feed is read **directly from ``.amp/amp.db`` in
read-only mode**, so the bridge works whether or not the console is running.
Derived state (lane ratings, rungs — computed per-poll, not stored) comes from
``GET /api/state`` when a console is up, and is simply absent when it is not.
A missing console degrades the world; it never stops the road.

Pure stdlib. No dependencies. Never writes to amp.

    python3 bridge.py [--amp-home PATH] [--port 8890] [--once]
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import narrator

VERSION = "ravio.bridge.v1"

HERE = Path(__file__).resolve().parent
DEFAULT_AMP_HOME = HERE.parent / ".amp"
WORLD_DIR = HERE / "world"

# Pages the TV may show through the same-origin proxy. Not a general egress.
EXT_HOSTS = ("code.traaviis.com", "traaviis.com")

# --- cadence (seconds) ---------------------------------------------------
# Deliberately slower than amp's own 3s console poll for /api/state: the
# renderer interpolates, and a stale rating is never wrong the way a stale
# milepost would be.
CHANGES_TICK = 2.0
STATE_TICK = 3.0
QUIET_TICK = 4.0

# Units per milepost. RAISED 30 -> 300 on measurement (spec §8): the change feed
# delivers 15-25 rows/hour while the road at S=30 and 15 u/s passes 1800 signs/
# hour, so ~98 of every 100 signs would have been a quiet marker. Widening the
# SPACING rather than slowing the car keeps the sense of motion and puts a sign
# every ~20s, which is what the measured content rate actually supports.
S_UNITS = 300.0

# A quiet milepost is still a sign, so it should arrive on the sign cadence and
# not faster. At the idle speed floor (~5.25 u/s) S_UNITS is ~57s of driving.
QUIET_AFTER = 45.0

NARRATE_TICK = 3.0

# --- the ladder ----------------------------------------------------------
# LADDER_RUNGS, amp.py:11467. The altitudes are this spec's, not amp's: the
# rung names are amp's vocabulary and must not drift from it.
RUNG_ALTITUDE = {
    None: 0, "": 0, "unrecorded": 0,
    "spec": 40,
    "in_tree": 90,
    "live_local": 150,
    "live_deployed": 220,
    "external": 300,
}

# Paths in the change feed whose movement is worth a sign, mapped to the
# headline verb. Anything unmatched still gets a milepost -- silently dropping
# a real change would violate invariant 3 in the other direction -- but it is
# marked low-salience so the renderer can prefer the interesting ones.
SALIENT = [
    (re.compile(r"\.board\.json$"), "board", 3),
    (re.compile(r"\.direction\.json$"), "direction", 4),
    (re.compile(r"goals/.*\.json$"), "goal", 4),
    (re.compile(r"rulings/.*\.md$"), "ruling", 5),
    (re.compile(r"reports/"), "report", 5),
    (re.compile(r"consults/"), "consult", 4),
    (re.compile(r"config\.json$"), "config", 2),
    (re.compile(r"\.chat\.json$"), "note", 1),
]


def salience(path):
    """(kind, weight) for a change-feed path. Unmatched paths are kept at 1."""
    for rx, kind, weight in SALIENT:
        if rx.search(path):
            return kind, weight
    return "state", 1


def clip(text, n=40):
    """Sign copy is 40 chars. Longer than that does not survive H.264 (spec 6.3)."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


# =========================================================================
# reading amp
# =========================================================================

class Amp:
    """Read-only view of an amp state directory. Never writes."""

    def __init__(self, home):
        self.home = Path(home).resolve()
        self.db_path = self.home / "amp.db"
        self.token = self._read_token()
        self.base = None            # discovered lazily; None means no console
        self._probed_at = 0.0

    def _read_token(self):
        try:
            return (self.home / ".console.token").read_text().strip()
        except OSError:
            return None

    # --- the change feed, straight off the mirror ------------------------
    def changes(self, since, limit=500):
        """Rows from store.py's revisions table with seq > since.

        Read-only URI so a broken bridge can never corrupt amp's mirror. The
        console holds this database open in WAL mode; a read-only connection
        coexists with that fine, and a busy timeout covers checkpointing.
        """
        if not self.db_path.exists():
            return []
        try:
            db = sqlite3.connect(
                "file:%s?mode=ro" % self.db_path, uri=True, timeout=5.0)
        except sqlite3.Error:
            return []
        try:
            db.execute("PRAGMA query_only = ON")
            rows = db.execute(
                "SELECT seq, path, workspace, sha, bytes, written_at"
                "  FROM revisions WHERE seq > ? ORDER BY seq LIMIT ?",
                (since, limit)).fetchall()
        except sqlite3.Error:
            return []
        finally:
            db.close()
        return [
            {"seq": r[0], "path": r[1], "workspace": r[2],
             "sha": r[3], "bytes": r[4], "written_at": r[5]}
            for r in rows
        ]

    def head_seq(self):
        """Largest seq currently in the mirror, or 0."""
        if not self.db_path.exists():
            return 0
        try:
            db = sqlite3.connect(
                "file:%s?mode=ro" % self.db_path, uri=True, timeout=5.0)
        except sqlite3.Error:
            return 0
        try:
            row = db.execute("SELECT MAX(seq) FROM revisions").fetchone()
            return int(row[0] or 0)
        except sqlite3.Error:
            return 0
        finally:
            db.close()

    # --- the ladder, read from every workspace on disk --------------------
    def ladder_from_disk(self):
        """Highest rung each lane has EVER earned, across ALL workspaces.

        This exists because of a real finding, not a preference. `/api/state`
        reported `rung: null` for TRAAVIIS while the on-disk record shows it
        reaching `live_local` five separate times. The entries are real; they
        just live in the ROOT workspace's `.direction.json`, and the console is
        currently on `substrate`. **A lane that moves workspace leaves its
        earned rungs behind**, so every gauge read `unrecorded` and the world
        flew at ground level while the evidence for altitude was on disk the
        whole time.

        A ladder entry is a TRANSITION -- {claim, evidence, from, to} -- so the
        rung a lane holds is the highest `to` it has ever recorded. That mirrors
        amp's own max-ever semantics.

        CAVEAT, stated rather than hidden: retractions are NOT applied here.
        amp has `retract_rung`, and a retracted claim would still be counted by
        this function. It is therefore an UPPER BOUND on earned evidence, and
        must never be used to claim a lane is higher than amp itself says when
        amp has an opinion.
        """
        order = {r: i for i, r in enumerate(
            ("spec", "in_tree", "live_local", "live_deployed", "external"))}
        best = {}
        files = [self.home / ".direction.json"]
        ws = self.home / "ws"
        if ws.is_dir():
            files += sorted(ws.glob("*/.direction.json"))
        for path in files:
            try:
                doc = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            for rev in (doc.get("reviews") or []):
                if not isinstance(rev, dict):
                    continue
                lane = rev.get("lane")
                for entry in (rev.get("ladder") or []):
                    if not isinstance(entry, dict):
                        continue
                    to = entry.get("to")
                    if lane and to in order:
                        cur = best.get(lane)
                        if cur is None or order[to] > order[cur[0]]:
                            best[lane] = (to, entry.get("claim"),
                                          str(path.parent.name))
        return best

    def lanes_from_disk(self):
        """Every configured lane, from every workspace's config.json.

        The console exposes only the workspace it is currently on. The world
        should know the whole portfolio -- 31 lanes across 7 workspaces -- or it
        renders a quarter of the work and calls it everything.
        """
        # DO NOT guess the district name from the directory. `.workspaces.json`
        # maps every workspace to its dir, and one of them has dir="" -- that is
        # the workspace living in the ROOT config, which on this machine is
        # `core`. Labelling it "(root)" made core's lanes members of a district
        # that does not exist, so they matched no filter and could be selected
        # while standing somewhere else entirely.
        by_dir = {}
        try:
            reg = json.loads((self.home / ".workspaces.json").read_text())
            for slug, w in (reg.get("workspaces") or {}).items():
                by_dir[str((w or {}).get("dir") or "")] = slug
        except (OSError, ValueError):
            pass

        out = {}
        files = [(by_dir.get("", "core"), self.home / "config.json")]
        ws = self.home / "ws"
        if ws.is_dir():
            files += [(by_dir.get("ws/" + p.name, p.name), p / "config.json")
                      for p in sorted(ws.glob("*")) if p.is_dir()]
        for wsname, path in files:
            try:
                cfg = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            for name, row in (cfg.get("lanes") or {}).items():
                if isinstance(row, dict):
                    out[name] = {"workspace": wsname, "stage": row.get("stage"),
                                 "repo": row.get("repo"), "mode": row.get("mode")}
        return out

    # --- derived state, only available while a console is up -------------
    def _probe(self):
        """Find the console. server.py binds 8787 and bumps to the next free
        port, so a short scan is honest where a hardcoded port is a lie."""
        if self.base and time.time() - self._probed_at < 30:
            return self.base
        self.token = self._read_token() or self.token
        if not self.token:
            self.base = None
            return None
        for port in range(8787, 8797):
            base = "http://127.0.0.1:%d" % port
            try:
                self._get(base + "/api/state", timeout=1.5)
            except Exception:
                continue
            self.base = base
            self._probed_at = time.time()
            return base
        self.base = None
        self._probed_at = time.time()
        return None

    def _get(self, url, timeout=6.0):
        req = urllib.request.Request(url, headers={
            "X-Amp-Token": self.token or "",
            # server.py:3269 checks Host against an allow-list, and :3283
            # checks Sec-Fetch-Site. A server-side caller sends neither a
            # browser Origin nor Sec-Fetch-Site, which is the permitted case.
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return json.loads(fh.read().decode("utf-8"))

    def directions(self):
        """Every lane's authored direction, from every workspace config.

        These eight fields -- for, thesis, claim, bar, unknown, not_for,
        after_bar, represents -- are the lane's own pitch for its existence,
        written by hand. They are the billboard copy (spec §7), and they are
        why the signs need not all read `unrecorded`: a quiet milepost has
        nothing to report, but the lane always has something to SAY.
        """
        out = {}
        files = [self.home / "config.json"]
        ws = self.home / "ws"
        if ws.is_dir():
            files += sorted(ws.glob("*/config.json"))
        for path in files:
            try:
                cfg = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            for name, row in (cfg.get("lanes") or {}).items():
                d = (row or {}).get("direction") if isinstance(row, dict) else None
                if isinstance(d, dict) and any(d.values()):
                    out[name] = d
        return out

    def flow(self, lane):
        """`GET /api/flow?lane=` -- per-stage state, blockers and ACTIONS.

        Each action carries a route, a body, a label and a justification, all
        written by amp. The cockpit renders these rather than a hand-kept list,
        which is the only version that cannot drift when a stage gains an
        action (spec §10).
        """
        base = self._probe()
        if not base or not lane:
            return None
        try:
            return self._get("%s/api/flow?lane=%s" % (base, lane))
        except Exception:
            return None

    def state(self):
        """/api/state, or None. None is a normal condition, not an error."""
        base = self._probe()
        if not base:
            return None
        try:
            return self._get(base + "/api/state")
        except Exception:
            self.base = None
            return None


# =========================================================================
# the journal
# =========================================================================

JOURNAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS milepost(
  m         INTEGER PRIMARY KEY AUTOINCREMENT,
  kind      TEXT NOT NULL,
  amp_seq   INTEGER,
  lane      TEXT,
  workspace TEXT,
  headline  TEXT NOT NULL,
  detail    TEXT,
  evidence  REAL,
  rung      TEXT,
  weight    INTEGER DEFAULT 1,
  at        TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS milepost_seq ON milepost(amp_seq)
  WHERE amp_seq IS NOT NULL;
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


class Journal:
    """Append-only. m never decreases and is never reused (invariant 4).

    The unique index on amp_seq is what makes the changes loop idempotent: a
    restart re-reads from the stored cursor, and any row already recorded is
    refused by the database rather than by a check the caller might forget.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.executescript(JOURNAL_SCHEMA)
        self.db.commit()

    def append(self, kind, headline, *, amp_seq=None, lane=None, workspace=None,
               detail=None, evidence=None, rung=None, weight=1, at=None):
        at = at or time.strftime("%Y-%m-%dT%H:%M:%S%z")
        with self.lock:
            try:
                cur = self.db.execute(
                    "INSERT INTO milepost"
                    " (kind, amp_seq, lane, workspace, headline, detail,"
                    "  evidence, rung, weight, at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (kind, amp_seq, lane, workspace, clip(headline),
                     json.dumps(detail) if detail is not None else None,
                     evidence, rung, weight, at))
                self.db.commit()
                return cur.lastrowid
            except sqlite3.IntegrityError:
                return None          # already recorded; the index said so

    def head(self):
        with self.lock:
            row = self.db.execute("SELECT MAX(m) FROM milepost").fetchone()
        return int(row[0] or 0)

    def window(self, lo, hi):
        with self.lock:
            rows = self.db.execute(
                "SELECT m, kind, amp_seq, lane, workspace, headline, detail,"
                "       evidence, rung, weight, at"
                "  FROM milepost WHERE m BETWEEN ? AND ? ORDER BY m",
                (lo, hi)).fetchall()
        out = []
        for r in rows:
            out.append({
                "m": r[0], "kind": r[1], "amp_seq": r[2], "lane": r[3],
                "workspace": r[4], "headline": r[5],
                "detail": json.loads(r[6]) if r[6] else None,
                "evidence": r[7], "rung": r[8], "weight": r[9], "at": r[10],
            })
        return out

    def last_at(self):
        """Timestamp of the newest row of ANY kind.

        This deliberately does NOT filter to non-quiet rows. It did once, and
        the bug that caused is worth keeping the note for: with no real change
        ever recorded the query returned None, the caller read that as "nothing
        recent", and appended a quiet milepost on EVERY tick -- one every 4
        seconds, ~900/hour, against a measured real-event rate of 15-25/hour.
        The road burned through mileposts faster than the work could ever fill
        them, which defeats the entire §8 calibration. Quiet is paced against
        the last row written, whatever kind it was.
        """
        with self.lock:
            row = self.db.execute(
                "SELECT at FROM milepost ORDER BY m DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def get_meta(self, k, default=None):
        with self.lock:
            row = self.db.execute(
                "SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
        return row[0] if row else default

    def set_meta(self, k, v):
        with self.lock:
            self.db.execute(
                "INSERT INTO meta(k,v) VALUES(?,?)"
                " ON CONFLICT(k) DO UPDATE SET v = excluded.v", (k, str(v)))
            self.db.commit()


# =========================================================================
# the world
# =========================================================================

class World:
    """Derives the drivable world from the journal plus amp's derived state."""

    def __init__(self, amp, journal):
        self.amp = amp
        self.journal = journal
        self.lock = threading.Lock()
        self.lanes = {}             # name -> {rung, ratings, running, workspace}
        self.workers = {}
        self.current_lane = None
        self.workspace = None
        self.backlog = 0
        self.state_at = None
        self.console = False
        self.ladder = {}
        self.all_lanes = {}
        self.directions = {}

    # --- §8: speed is the backlog readout, not a constant ---------------
    def speed(self):
        import math
        return 15.0 * (0.35 + 0.65 * math.tanh(self.backlog / 8.0))

    def evidence(self, lane=None):
        lane = lane or self.current_lane
        row = self.lanes.get(lane) or {}
        ratings = row.get("ratings") or {}
        ev = ratings.get("evidence")
        if isinstance(ev, dict):
            return ev.get("value")
        return ev if isinstance(ev, (int, float)) else None

    def rung(self, lane=None):
        lane = lane or self.current_lane
        return (self.lanes.get(lane) or {}).get("rung")

    def altitude(self, lane=None):
        return RUNG_ALTITUDE.get(self.rung(lane), 0)

    def absorb_state(self, state):
        """Fold /api/state into the lane table. Shape-tolerant on purpose:
        state_payload() (server.py:261) is not a versioned contract, and a
        renamed key must degrade a gauge, not crash the road."""
        if not isinstance(state, dict):
            self.console = False
            return
        lanes = state.get("lanes")
        if not isinstance(lanes, list):
            self.console = False
            return
        # Verified against a live console 2026-08-04: a lane row carries no
        # workspace of its own. The console shows exactly ONE workspace at a
        # time and names it at the top level, so a lane's district is the
        # console's current workspace -- not a per-lane field.
        workspace = state.get("workspace")
        if isinstance(workspace, dict):
            workspace = workspace.get("current")
        with self.lock:
            self.console = True
            self.workspace = workspace
            self.state_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            running_lane = None
            for row in lanes:
                if not isinstance(row, dict):
                    continue
                name = row.get("name")
                if not name:
                    continue
                ratings = row.get("ratings") or {}
                rung = None
                ev = ratings.get("evidence")
                if isinstance(ev, dict):
                    rung = ev.get("rung")
                # amp's own answer wins when it has one. Fall back to the
                # cross-workspace ladder only where amp says nothing, so the
                # world never claims a lane is higher than amp itself does.
                earned = self.ladder.get(name)
                if rung is None and earned:
                    rung = earned[0]
                self.lanes[name] = {
                    "repo": row.get("repo"),
                    "stage": row.get("stage"),
                    "mode": row.get("mode"),
                    "running": bool(row.get("running")),
                    "ratings": ratings,
                    "rung": rung,
                    "workspace": workspace,
                }
                if row.get("running") and running_lane is None:
                    running_lane = name
            self.workers = state.get("workers") or {}
            # §7 policy, partial: the lane with a live worker wins. Rung-change
            # precedence needs a previous reading to compare against and lands
            # with M3, where the road can actually descend to show it.
            if running_lane:
                self.current_lane = running_lane
            elif self.current_lane not in self.lanes and self.lanes:
                self.current_lane = sorted(self.lanes)[0]

    def phase(self):
        """What the car is doing. _PHASES, amp.py:4144."""
        for rec in (self.workers or {}).values():
            if isinstance(rec, dict) and rec.get("phase"):
                return rec["phase"]
        return "waiting"

    def roster(self, lanes):
        """Every configured lane in the portfolio, with the rung it earned.

        `all_lanes` is read from every `config.json` on disk; `ladder` is the
        highest rung each lane has ever recorded, across all workspaces. A lane
        the console currently owns keeps amp's live answer; the rest fall back
        to disk and are flagged `live: false`.
        """
        out = []
        names = set(lanes) | set(self.all_lanes) | set(self.ladder)
        for name in sorted(names):
            row = lanes.get(name) or {}
            earned = self.ladder.get(name)
            rung = row.get("rung") or (earned[0] if earned else None)
            cfg = self.all_lanes.get(name) or {}
            ratings = row.get("ratings") or {}
            gauges = {}
            for key, val in ratings.items():
                if isinstance(val, dict):
                    gauges[key] = {"value": val.get("value"),
                                   "bar": val.get("bar"),
                                   "n": val.get("n"), "why": val.get("why")}
            out.append({
                "name": name,
                "rung": rung,
                "gauges": gauges,
                "altitude": RUNG_ALTITUDE.get(rung, 0),
                "running": bool(row.get("running")),
                "stage": row.get("stage") or cfg.get("stage"),
                "workspace": row.get("workspace") or cfg.get("workspace"),
                "live": name in lanes,
                "claim": earned[1] if earned else None,
            })
        return out

    def payload(self, span=64):
        head = self.journal.head()
        with self.lock:
            lane = self.current_lane
            lanes = dict(self.lanes)
            console = self.console
            backlog = self.backlog
            workspace = self.workspace
        # A rating is a _rate(value, n, why) triple plus a `bar` -- the
        # threshold it has to clear. Carry all four: `bar` is the gauge's
        # REDLINE, and `why` is prose amp already wrote, which is the best
        # narration and billboard copy in the system and costs nothing.
        gauges = {}
        for key, val in ((lanes.get(lane) or {}).get("ratings") or {}).items():
            if isinstance(val, dict):
                gauges[key] = {"value": val.get("value"), "bar": val.get("bar"),
                               "n": val.get("n"), "why": val.get("why")}
            else:
                gauges[key] = {"value": val, "bar": None, "n": None, "why": None}
        return {
            "version": VERSION,
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "console": console,
            "cursor": head,
            "car": {
                "drive": head * S_UNITS,
                "lane": lane,
                "workspace": workspace,
                "phase": self.phase(),
                "speed_u": round(self.speed(), 2),
                "altitude": self.altitude(lane),
            },
            "dial": {
                "evidence": self.evidence(lane),
                "rung": self.rung(lane),
            },
            "gauges": gauges,
            "backlog": backlog,
            "directions": self.directions,
            "mileposts": self.journal.window(max(1, head - span), head),
            # The console shows one workspace, but the PORTFOLIO is 31 lanes
            # across 7 workspaces and most earned evidence lives outside
            # whichever one happens to be open. The roster is therefore the
            # union: lanes the console knows (with their live ratings) plus
            # every other configured lane, carrying the rung it earned on disk.
            # `live` says which is which, so nothing claims a freshness it
            # does not have.
            "lanes": self.roster(lanes),
        }


# =========================================================================
# loops
# =========================================================================

def _flat(v, n=200):
    """A value as one line, without pretending a structure is prose."""
    if isinstance(v, (list, tuple)):
        return clip(" · ".join(_flat(x, 60) for x in v[:6]), n)
    if isinstance(v, dict):
        return clip(" · ".join("%s %s" % (k, _flat(x, 40))
                               for k, x in list(v.items())[:6]), n)
    return clip(str(v), n)


def _text(v, n=400):
    """Prose out of a field that may be prose or may be a record.

    amp's direction fields are {title, body} rather than strings, and a panel
    that renders one of those with str() shows `[object Object]` -- which is
    what the first pass did.
    """
    if isinstance(v, dict):
        for k in ("body", "text", "summary", "why", "title"):
            if isinstance(v.get(k), str) and v[k].strip():
                return clip(v[k].strip(), n)
    if isinstance(v, str):
        return clip(v, n)
    return _flat(v, n)


def _first_text(row):
    """The most title-ish field a record has, without guessing a schema."""
    if not isinstance(row, dict):
        return _flat(row)
    for k in ("objective", "title", "text", "claim", "what", "name",
              "summary", "id"):
        if row.get(k):
            return str(row[k])
    return _flat(row)


def _sub(row):
    if not isinstance(row, dict):
        return None
    bits = []
    for k in ("state", "status", "rung", "ladder", "verdict", "at", "lane",
              "kind", "drifted", "broken"):
        if row.get(k) not in (None, "", False):
            bits.append("%s %s" % (k, _flat(row[k], 40)))
    return " · ".join(bits[:4]) or None


class SoakLog:
    """Renderer telemetry, appended one JSON object per line.

    §6.5 asks for "flat over 24 hours" and the packet says plainly that nobody
    has earned that claim. This is the instrument that could earn it. It is a
    write path, but it writes RAVIO's OWN file and never touches amp -- the
    read-only guarantee is about `.amp/amp.db`, not about the bridge keeping
    notes on itself.

    The page's clock is recorded but never trusted for ORDER: `at` is stamped
    here, on arrival, so a tab that was suspended and resumed cannot reorder
    the log by lying about `uptime_s`.
    """

    KEEP = ("sid", "uptime_s", "frames", "win", "hidden_frac", "info", "heap_mb",
            "drive", "shipM", "baseM", "journal", "boards", "world_at",
            "visibility", "note")

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.n = sum(1 for _ in self.path.open()) if self.path.exists() else 0

    def append(self, sample):
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        for k in self.KEEP:
            if k in sample:
                row[k] = sample[k]
        line = json.dumps(row, separators=(",", ":"))
        with self.lock:
            with self.path.open("a") as fh:
                fh.write(line + "\n")
            self.n += 1
        return self.n


class Bridge:
    def __init__(self, amp_home, port, span=64):
        self.amp = Amp(amp_home)
        self.journal = Journal(HERE / ".ravio" / "journal.db")
        self.soak = SoakLog(HERE / ".ravio" / "soak.jsonl")
        self.world = World(self.amp, self.journal)
        self.narrator = narrator.Narrator()
        self.port = port
        self.span = span
        self.stop = threading.Event()
        self.last_actions = []

    # ---- the inspector ---------------------------------------------------
    # A rating on the dash is one number and one sentence. Behind each one amp
    # holds the records that PRODUCED the number, and the controls that could
    # move it -- and until now the cockpit showed neither, so a dark tube said
    # "unrecorded" and left you with nowhere to go.
    #
    # The mapping from a rating to its evidence lives HERE rather than in the
    # page, for the same reason the flow list is never hand-maintained: it is a
    # claim about amp's own shape, and claims about amp belong on the side that
    # can be run without a browser (`--once` prints it).
    #
    # Nothing in here invents a number. Every fact is either amp's own field or
    # a count of amp's own rows; when a route returns nothing the section says
    # so rather than rendering an encouraging zero -- invariant 6, in a panel.

    #  rating   -> (route template, payload key, which action ids can move it)
    RATINGS = {
        "direction": ("/api/direction?lane=%s", "direction",
                      ("explore", "case", "adopt", "open-direction")),
        "spec":      ("/api/spec?lane=%s", "spec",
                      ("spec-auto", "spec-draft", "open-specs")),
        "goals":     (None, None, ("open-goals", "open-dispatch")),
        "workers":   (None, None, ("open-dispatch", "open-diff")),
        "evidence":  ("/api/rulings?lane=%s", "rulings",
                      ("open-prs", "open-publish", "open-diff")),
        "standing":  ("/api/obligations?lane=%s", "obligations", ()),
        "settled":   ("/api/findings", "findings", ()),
    }

    def _amp(self, route):
        base = self.amp._probe()
        if not base:
            return None
        return self.amp._get(base + route)

    def _lane_row(self, lane):
        for row in (self.world.payload(span=1).get("lanes") or []):
            if row.get("name") == lane:
                return row
        return {}

    def _actions(self, lane, want=()):
        """amp's own published controls, split into what fires and what does not.

        An action with no `post` is a console NAVIGATION -- the console can open
        that page, the cockpit cannot fire it. Marking them rather than hiding
        them matters: they are the answer to "where do I go next", and a panel
        that silently dropped half the controls would read as amp offering less
        than it does.
        """
        flow = (self.amp.flow(lane) or {}).get("flow") or {}
        out = []
        for step in (flow.get("flow") or []):
            if not isinstance(step, dict):
                continue
            for a in (step.get("actions") or []):
                if not isinstance(a, dict):
                    continue
                # `tab` is what makes a console action openable AT something
                # rather than just openable. Dropping it meant every one of
                # them landed on whatever page the console happened to be on.
                out.append({"id": a.get("id"), "label": a.get("label"),
                            "why": a.get("why"), "post": a.get("post"),
                            "body": a.get("body"), "stage": step.get("stage"),
                            "tab": a.get("tab"), "lane": a.get("lane") or lane,
                            "fires": bool(a.get("post")),
                            "relevant": a.get("id") in want})
        self.last_actions = [a for a in out if a.get("post")]
        return out

    def inspect(self, kind, name, lane):
        out = {"kind": kind, "name": name, "lane": lane,
               "facts": [], "records": [], "actions": [], "note": None}
        if not lane:
            out["note"] = "no lane is selected"
            return out

        if kind == "rating":
            spec = self.RATINGS.get(name)
            if not spec:
                out["note"] = "no such rating"
                return out
            route, key, want = spec
            row = self._lane_row(lane)
            g = ((row.get("gauges") or {}).get(name)) or {}
            out["title"] = name
            out["subtitle"] = lane
            out["why"] = g.get("why")
            out["facts"] = [
                {"k": "reading", "v": "unrecorded" if g.get("value") is None
                                       else "%.2f" % g["value"]},
                {"k": "redline", "v": "none" if g.get("bar") is None
                                       else "%.2f" % g["bar"]},
                {"k": "samples", "v": g.get("n")},
                {"k": "rung", "v": row.get("rung") or "unrecorded"},
            ]
            out["records"] = self._records(name, route, key, lane)
            out["actions"] = self._actions(lane, want)
            return out

        if kind == "lane":
            row = self._lane_row(lane)
            d = (self._amp("/api/direction?lane=%s" % urllib.parse.quote(lane))
                 or {}).get("direction") or {}
            out["title"] = lane
            out["subtitle"] = row.get("workspace") or ""
            out["why"] = _text(d.get("thesis"))
            out["facts"] = [
                {"k": "rung", "v": row.get("rung") or "unrecorded"},
                {"k": "stage", "v": row.get("stage")},
                {"k": "running", "v": "yes" if row.get("running") else "no"},
                {"k": "ladder", "v": _text(d.get("ladder"), 160)},
            ]
            for f in ("values", "owed"):
                if d.get(f):
                    out["facts"].append({"k": f, "v": _text(d[f], 160)})
            # every rating, so the sign is a way IN to all seven rather than a
            # dead end that only repeats the billboard
            for rname, g in (row.get("gauges") or {}).items():
                if not isinstance(g, dict):
                    continue
                out["records"].append({
                    "title": rname,
                    "sub": "unrecorded" if g.get("value") is None
                           else "%.2f against %s" % (
                               g["value"], "no bar" if g.get("bar") is None
                               else "%.2f" % g["bar"]),
                    "meta": g.get("why"), "rating": rname})
            out["actions"] = self._actions(lane)
            return out

        out["note"] = "no such view"
        return out

    def _records(self, name, route, key, lane):
        """The rows behind one rating. Empty is a result, not a failure."""
        if name == "goals":
            st = self._amp("/api/state") or {}
            rows = [g for g in (st.get("goals") or []) if g.get("lane") == lane]
            return [{"title": clip(g.get("objective") or g.get("id"), 150),
                     "sub": "%s · %s/%s tasks · %s round(s)" % (
                         g.get("state"), g.get("tasks_done"),
                         g.get("tasks_total"), g.get("rounds")),
                     "meta": g.get("stopped_why") or g.get("dod")} for g in rows]
        if name == "workers":
            st = self._amp("/api/state") or {}
            row = next((l for l in (st.get("lanes") or [])
                        if l.get("name") == lane), {})
            tasks = row.get("tasks") or []
            if not tasks:
                return []
            return [{"title": clip(t.get("prompt") or t.get("task_id"), 150),
                     "sub": "%s · %s" % (t.get("backend"), t.get("model")),
                     "meta": t.get("state") or t.get("finished_at")} for t in tasks]
        if not route:
            return []
        data = self._amp(route % urllib.parse.quote(lane)
                         if "%s" in route else route) or {}
        body = data.get(key)
        if isinstance(body, list):
            return [{"title": clip(_first_text(r), 150),
                     "sub": _sub(r), "meta": None} for r in body]
        if isinstance(body, dict):
            # A dict payload is a record set of its own: show the fields that
            # carry text or counts, and skip the ones that carry structure.
            out = []
            for k, v in body.items():
                if v in (None, "", [], {}):
                    continue
                # A {title, body} field names itself; do not label it with the
                # dictionary key and then repeat the title inside the value.
                if isinstance(v, dict) and v.get("title"):
                    out.append({"title": str(v["title"]), "sub": _text(v),
                                "meta": k})
                else:
                    out.append({"title": k, "sub": _flat(v), "meta": None})
            return out
        return []

    def tick_narrate(self):
        """Feed the narrator facts (§11.1), never the rendering."""
        self.narrator.feed(self.world.payload(span=self.span))

    def cursor(self):
        return int(self.journal.get_meta("amp_cursor", "0") or 0)

    def bootstrap(self):
        """First run starts at the mirror's head, not at zero.

        Replaying tens of thousands of historical revisions would spend the
        odometer on history nobody is watching, and §8's quiet mode is the
        correct way to render 'nothing is happening', not a backlog crawl.
        """
        if self.journal.get_meta("amp_cursor") is None:
            head = self.amp.head_seq()
            self.journal.set_meta("amp_cursor", head)
            self.journal.append(
                "quiet", "RAVIO · bridge online",
                detail={"amp_seq_at_start": head, "version": VERSION})
            return head
        return self.cursor()

    def tick_changes(self):
        since = self.cursor()
        rows = self.amp.changes(since)
        if not rows:
            self.world.backlog = max(0, self.world.backlog - 1)
            return 0
        self.world.backlog = min(64, self.world.backlog + len(rows))
        n = 0
        for row in rows:
            kind, weight = salience(row["path"])
            lane = self._lane_for(row["path"])
            name = Path(row["path"]).name
            headline = "%s · %s" % (lane or (row.get("workspace") or "amp"), kind)
            if kind in ("goal", "ruling", "report", "consult"):
                headline = "%s · %s %s" % (lane or "amp", kind, name)
            self.journal.append(
                kind, headline,
                amp_seq=row["seq"], lane=lane, workspace=row.get("workspace"),
                detail={"path": row["path"], "bytes": row.get("bytes"),
                        "sha": row.get("sha")},
                evidence=self.world.evidence(lane),
                rung=self.world.rung(lane),
                weight=weight, at=row.get("written_at"))
            n += 1
        self.journal.set_meta("amp_cursor", rows[-1]["seq"])
        return n

    def _lane_for(self, path):
        """Deepest configured lane whose name appears as a path segment.

        Containment, not an exact match -- the same defect the publish tab had,
        where an exact path match left AmpersandBoxDesign/box-and-box owned by
        nobody. Deepest wins.
        """
        parts = [p for p in Path(path).parts if p]
        best = None
        for name in self.world.lanes:
            if name in parts:
                if best is None or len(name) > len(best):
                    best = name
        return best

    def tick_state(self):
        self.world.ladder = self.amp.ladder_from_disk()
        self.world.all_lanes = self.amp.lanes_from_disk()
        self.world.directions = self.amp.directions()
        state = self.amp.state()
        if state is not None:
            self.world.absorb_state(state)

    def tick_quiet(self):
        """A quiet milepost is a fact about now, never invented activity."""
        last = self.journal.last_at()
        if last:
            try:
                t = time.mktime(time.strptime(last[:19], "%Y-%m-%dT%H:%M:%S"))
                if time.time() - t < QUIET_AFTER:
                    return
            except (ValueError, OverflowError):
                # An unparseable timestamp must NOT read as "nothing recent" --
                # that is the same failure by another route. Stay quiet.
                return
        lane = self.world.current_lane
        rung = self.world.rung(lane) or "unrecorded"
        head = self.journal.head()
        if lane:
            headline = "%s · %s" % (lane, rung)
        else:
            headline = "— %s —" % format(head, ",")
        self.journal.append(
            "quiet", headline, lane=lane,
            evidence=self.world.evidence(lane), rung=rung,
            detail={"milepost": head, "reason": "no change"}, weight=0)

    def run_loops(self):
        def loop(fn, period, name):
            while not self.stop.is_set():
                try:
                    fn()
                except Exception as exc:             # a loop must not die
                    sys.stderr.write("[ravio] %s: %r\n" % (name, exc))
                self.stop.wait(period)
        for fn, period, name in (
            (self.tick_changes, CHANGES_TICK, "changes"),
            (self.tick_state, STATE_TICK, "state"),
            (self.tick_quiet, QUIET_TICK, "quiet"),
            (self.tick_narrate, NARRATE_TICK, "narrate"),
        ):
            threading.Thread(target=loop, args=(fn, period, name),
                             daemon=True, name="ravio-" + name).start()


# =========================================================================
# http
# =========================================================================

def make_handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ravio/1.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, code, body, ctype):
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _proxy(self, path, body=None, method="GET"):
            base = bridge.amp._probe()
            if not base:
                return self._send(503, b"no console", "text/plain")
            try:
                req = urllib.request.Request(
                    base + path, data=body, method=method,
                    headers={"X-Amp-Token": bridge.amp.token or "",
                             "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as fh:
                    data = fh.read()
                    ctype = fh.headers.get("Content-Type", "application/octet-stream")
            except urllib.error.HTTPError as exc:
                return self._send(exc.code, exc.read(), "application/json")
            except Exception as exc:
                return self._send(502, repr(exc).encode(), "text/plain")
            return self._send(200, data, ctype)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/world.json", "/api/world"):
                payload = bridge.world.payload(span=bridge.span)
                return self._send(200, json.dumps(payload), "application/json")
            # ---- same-origin proxy for the amp console ---------------------
            # The console FRAMES fine (200 cross-site, no X-Frame-Options), but
            # its own /api/ calls from inside a cross-site iframe are refused
            # 403 by server.py's Sec-Fetch check -- so embedding it directly
            # gives a dead shell that loads and then cannot fetch anything.
            # Proxying makes every one of those calls same-origin.
            #
            # HONEST TRADE-OFF, stated rather than buried: this exposes amp's
            # FULL api through the bridge, so the /act allowlist no longer
            # bounds what the embedded console can do. That is the point -- it
            # is the operator's own editor -- but it means the bridge is no
            # longer read-only, and it is why it binds 127.0.0.1 only.
            if path == "/console" or path.startswith("/console/"):
                return self._proxy("/" + path[len("/console"):].lstrip("/"))
            if path.startswith("/api/") or path in (
                    "/app.js", "/app.css", "/cytoscape.min.js") \
                    or path.startswith("/reports/"):
                return self._proxy(self.path)

            if path == "/controls.json":
                # an explicit ?lane= wins: the pilot may be reading a lane the
                # console is not currently running
                q = urllib.parse.parse_qs(
                    self.path.split("?")[1] if "?" in self.path else "")
                lane = (q.get("lane") or [None])[0] or bridge.world.current_lane
                flow = bridge.amp.flow(lane) or {}
                f = flow.get("flow") or {}
                acts, stage = [], f.get("stage")
                for step in (f.get("flow") or []):
                    if not isinstance(step, dict):
                        continue
                    for a in (step.get("actions") or []):
                        if isinstance(a, dict):
                            acts.append({"id": a.get("id"),
                                         "label": a.get("label"),
                                         "why": a.get("why"),
                                         "post": a.get("post"),
                                         "tab": a.get("tab"),
                                         "lane": a.get("lane") or lane,
                                         "primary": bool(a.get("primary")),
                                         "stage": step.get("stage"),
                                         "state": step.get("state")})
                # Screens the TV can show. A lane's PREVIEW is amp's own child
                # server for what that lane built (preview.py) -- a real running
                # localhost instance, served at its own origin with no auth, so
                # it frames directly.
                screens = [
                    {"id": "editor", "label": "the code editor · amp console",
                     "why": "the real console, proxied same-origin so its api works",
                     "url": "/console", "lane": lane,
                     # WHERE the console should land, taken from amp rather
                     # than picked here: the action amp marks `primary` for the
                     # stage this lane is actually in. Opening the editor with
                     # no tab left it on whatever page it was last on, which is
                     # the same "opens somewhere arbitrary" the action buttons
                     # had before they carried a tab.
                     "tab": next((a.get("tab") for a in acts
                                  if a.get("primary") and a.get("tab")
                                  and a.get("stage") == stage), None)},
                    {"id": "code", "label": "code.traaviis.com",
                     "why": "the deployed marketing site, proxied so it frames "
                            "and navigates like a local page",
                     "url": "/ext/code.traaviis.com/"},
                ]
                try:
                    base = bridge.amp._probe()
                    if base and lane:
                        pv = bridge.amp._get(
                            "%s/api/preview?lane=%s" % (base, lane)) or {}
                        purl = ((pv.get("preview") or {}).get("url"))
                        pstate = ((pv.get("preview") or {}).get("state"))
                        if purl:
                            screens.append({
                                "id": "preview", "label": "lane preview · " + lane,
                                "why": "what this lane built · " + str(pstate),
                                "url": purl})
                except Exception:
                    pass
                bridge.last_actions = acts
                return self._send(200, json.dumps({
                    "lane": lane, "stage": stage, "actions": acts,
                    "screens": screens,
                    "console": bool(bridge.amp.base)}), "application/json")
            if path == "/voice.json":
                profs = narrator.voicebox_profiles()
                return self._send(200, json.dumps({
                    "available": profs is not None,
                    "url": narrator.VOICEBOX_URL,
                    "profiles": profs if profs is not None else [],
                }), "application/json")
            if path == "/narration.json":
                # take() pops one line; the view shows the queue, what was
                # spoken, and -- deliberately visible -- what the filter refused.
                u = bridge.narrator.take()
                view = bridge.narrator.view()
                view["next"] = u.as_dict() if u else None
                return self._send(200, json.dumps(view), "application/json")
            # ---- a framed OUTSIDE page, made same-origin ------------------
            # A cross-origin iframe is opaque: its navigation is its own, its
            # console is unreadable, and nothing here can tell whether it drew
            # anything at all. code.traaviis.com frames and loads, and that was
            # as much as could ever be established about it from this side.
            #
            # Proxying it is the same move already made for the amp console,
            # for the same reason. Root-absolute URLs are rewritten so its own
            # assets and links stay inside the proxy; relative ones resolve on
            # their own under the prefix.
            #
            # ALLOWLISTED, deliberately. An unrestricted /ext/<host> on a
            # loopback port is an open proxy, and this one exists to show two
            # named pages on a screen.
            if path.startswith("/ext/"):
                rest = path[len("/ext/"):]
                host, _, tail = rest.partition("/")
                if host not in EXT_HOSTS:
                    return self._send(403, b"not an allowed screen", "text/plain")
                url = "https://%s/%s" % (host, tail)
                if "?" in self.path:
                    url += "?" + self.path.split("?", 1)[1]
                try:
                    req = urllib.request.Request(
                        url, headers={"User-Agent": "ravio-screen/1.0",
                                      "Accept": self.headers.get("Accept", "*/*")})
                    with urllib.request.urlopen(req, timeout=20) as fh:
                        body = fh.read()
                        ctype = fh.headers.get("Content-Type", "application/octet-stream")
                except Exception as exc:
                    return self._send(502, ("screen unreachable: %r" % exc).encode(),
                                      "text/plain")
                if "text/html" in ctype or "text/css" in ctype:
                    pre = ("/ext/%s/" % host).encode()
                    text = body
                    for attr in (b'href="/', b'src="/', b"href='/", b"src='/"):
                        text = text.replace(attr, attr[:-1] + pre)
                    text = text.replace(b'url(/', b'url(' + pre)
                    body = text
                return self._send(200, body, ctype)

            if path == "/inspect.json":
                q = urllib.parse.parse_qs(
                    self.path.split("?")[1] if "?" in self.path else "")
                return self._send(200, json.dumps(bridge.inspect(
                    (q.get("kind") or ["lane"])[0],
                    (q.get("name") or [""])[0],
                    (q.get("lane") or [""])[0] or bridge.world.current_lane,
                )), "application/json")
            if path == "/favicon.ico":
                # The browser asks for this unprompted on every load, and a 404
                # for it is a red line in the console that is not a fault. The
                # cyan wordmark is already vendored; point at it.
                svg = WORLD_DIR / "assets" / "ravio_logo_cool.svg"
                if svg.is_file():
                    return self._send(200, svg.read_bytes(), "image/svg+xml")
                return self._send(204, b"", "image/svg+xml")
            if path == "/healthz":
                return self._send(200, json.dumps({
                    "ok": True, "cursor": bridge.journal.head(),
                    "soak": bridge.soak.n,
                    "console": bridge.world.console}), "application/json")
            # static, from world/ only, with the usual traversal guard
            rel = path.lstrip("/") or "index.html"
            target = (WORLD_DIR / rel).resolve()
            if not str(target).startswith(str(WORLD_DIR.resolve())):
                return self._send(403, "no", "text/plain")
            if not target.is_file():
                return self._send(404, "no such file", "text/plain")
            ctype = {
                ".html": "text/html", ".js": "text/javascript",
                ".css": "text/css", ".json": "application/json",
                ".jpg": "image/jpeg", ".png": "image/png",
                ".mp4": "video/mp4", ".svg": "image/svg+xml",
            }.get(target.suffix, "application/octet-stream")
            return self._send(200, target.read_bytes(), ctype)

        # ---- the ONLY write path into amp (spec invariant 5) -------------
        # The renderer never writes on its own initiative. This forwards a
        # control the OPERATOR selected and confirmed, and only a route amp
        # itself published through /api/flow -- so the set of things that can
        # be fired is defined by amp, not by anything typed here.
        def do_POST(self):
            # Synthesis goes THROUGH the gate. The text is moderated here even
            # though the caller took it from /narration.json, because a second
            # client -- or a future one -- must not be able to reach the voice
            # by a route that skips the filter. §11: never synthesise
            # unreviewed text, and never rely on the caller having done it.
            if self.path.split("?")[0] == "/speak":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                text = body.get("text") or ""
                v = narrator.moderate(text)
                if not v.ok:
                    bridge.narrator.stats["refused"] += 1
                    return self._send(403, json.dumps(
                        {"ok": False, "gate": v.gate, "reason": v.reason}),
                        "application/json")
                # Pronunciation is applied HERE: after the gate, before the
                # synthesiser, and never to the caption. Moderating the spoken
                # form rather than the written one would mean the deny-list
                # was checking a string nobody ever wrote down.
                audio, ctype = narrator.voicebox_speak(
                    narrator.spoken(text), body.get("profile"))
                if audio is None:
                    # Voicebox absent is NOT an error condition for the stream.
                    return self._send(503, json.dumps(
                        {"ok": False, "why": ctype}), "application/json")
                return self._send(200, audio, ctype)
            # Telemetry about the RENDERER, not a control. Nothing here reaches
            # amp, and a malformed or hostile sample can at worst write a line
            # of its own keys to a local file the report tool reads.
            if self.path.split("?")[0] == "/soak":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    sample = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                if not isinstance(sample, dict):
                    return self._send(400, b"not an object", "text/plain")
                return self._send(200, json.dumps(
                    {"ok": True, "n": bridge.soak.append(sample)}),
                    "application/json")
            # The ear. Raw recorded audio in, text out, and NOTHING is done
            # with that text here -- it is handed back to the cockpit, which
            # shows it to the operator for confirmation before anything is
            # sent. A transcription is a guess, and a guess must not become an
            # instruction without a human reading it first.
            if self.path.split("?")[0] == "/listen":
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0:
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "no audio"}), "application/json")
                if n > 32 * 1024 * 1024:
                    return self._send(413, json.dumps(
                        {"ok": False, "error": "too much audio"}), "application/json")
                out, why = narrator.voicebox_listen(
                    self.rfile.read(n),
                    self.headers.get("Content-Type") or "application/octet-stream")
                if out is None:
                    # No ear is not an error condition for the stream, same as
                    # no voice. The cockpit keeps its keyboard.
                    return self._send(503, json.dumps(
                        {"ok": False, "why": why}), "application/json")
                return self._send(200, json.dumps(
                    {"ok": True, **out}), "application/json")

            # The operator's own words, to THE BRIEFER -- not to the board.
            #
            # This pointed at /api/chat first, and that was the wrong end of
            # amp. `do_chat_send` with no lane starts the orchestrator, which
            # can run git and dispatch to lanes; from a cockpit, a spoken line
            # that dispatches work is a way to start a worker by mishearing a
            # sentence. `/api/brief` is the route amp itself describes as the
            # one where "nothing reaches the board, no lane hears it, and no
            # work starts" -- the briefer reads and talks, and that is the
            # whole of what it can do. That is the right correspondent for a
            # microphone.
            if self.path.split("?")[0] == "/say":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "bad body"}), "application/json")
                text = (body.get("text") or "").strip()
                if not text:
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "nothing to say"}), "application/json")
                base = bridge.amp._probe()
                if not base:
                    return self._send(503, json.dumps(
                        {"ok": False, "error": "no console"}), "application/json")
                try:
                    req = urllib.request.Request(
                        base + "/api/brief", method="POST",
                        data=json.dumps({"text": text}).encode(),
                        headers={"X-Amp-Token": bridge.amp.token or "",
                                 "Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=30) as fh:
                        out = json.loads(fh.read().decode("utf-8"))
                    ok = bool(out.get("ok"))
                except Exception as exc:
                    out, ok = {"error": repr(exc)}, False
                # Speaking is an act, so it comes back down the road as a sign,
                # exactly like firing a control does.
                bridge.journal.append(
                    "act", "you · %s" % clip(text, 60),
                    lane=bridge.world.current_lane,
                    detail={"said": text[:400], "ok": ok, "response": out},
                    weight=6)
                return self._send(200 if ok else 502, json.dumps(
                    {"ok": ok, **out}), "application/json")

            if self.path.startswith("/api/"):
                n = int(self.headers.get("Content-Length") or 0)
                return self._proxy(self.path, self.rfile.read(n), "POST")
            if self.path.split("?")[0] != "/act":
                return self._send(404, json.dumps({"ok": False}), "application/json")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
            except (ValueError, OSError):
                return self._send(400, json.dumps(
                    {"ok": False, "error": "bad body"}), "application/json")

            route = body.get("post")
            allowed = {a.get("post") for a in bridge.last_actions if a.get("post")}
            if not route or route not in allowed:
                # Refuse rather than guess. A route that is not in the set amp
                # last published is not a control, whatever it looks like.
                return self._send(403, json.dumps({
                    "ok": False,
                    "error": "route not offered by amp for this lane",
                    "route": route}), "application/json")

            base = bridge.amp._probe()
            if not base:
                return self._send(503, json.dumps(
                    {"ok": False, "error": "no console"}), "application/json")
            try:
                payload = json.dumps(body.get("body") or {}).encode()
                req = urllib.request.Request(
                    base + route, data=payload, method="POST",
                    headers={"X-Amp-Token": bridge.amp.token or "",
                             "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as fh:
                    out = fh.read().decode("utf-8")
                ok = True
            except Exception as exc:
                out, ok = repr(exc), False

            # The act itself becomes a milepost, so a control fired from the
            # cockpit comes back down the road as a sign. The world records
            # that you touched it.
            bridge.journal.append(
                "act", "%s · %s" % (bridge.world.current_lane or "amp",
                                    body.get("label") or route),
                lane=bridge.world.current_lane,
                detail={"route": route, "ok": ok, "response": out[:400]},
                weight=6)
            return self._send(200 if ok else 502, json.dumps(
                {"ok": ok, "route": route, "response": out[:2000]}),
                "application/json")

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="RAVIO bridge")
    ap.add_argument("--amp-home", default=os.environ.get(
        "AMP_HOME", str(DEFAULT_AMP_HOME)))
    ap.add_argument("--port", type=int, default=8890)
    ap.add_argument("--span", type=int, default=300,
                    help="mileposts of journal returned in world.json")
    ap.add_argument("--once", action="store_true",
                    help="one pass of each loop, print world.json, exit")
    args = ap.parse_args(argv)

    bridge = Bridge(args.amp_home, args.port, span=args.span)
    start = bridge.bootstrap()

    if args.once:
        bridge.tick_state()
        n = bridge.tick_changes()
        bridge.tick_quiet()
        out = bridge.world.payload(span=args.span)
        out["_probe"] = {
            "amp_home": str(bridge.amp.home),
            "db_exists": bridge.amp.db_path.exists(),
            "token": bool(bridge.amp.token),
            "console_base": bridge.amp.base,
            "amp_head_seq": bridge.amp.head_seq(),
            "cursor_at_start": start,
            "new_rows": n,
        }
        print(json.dumps(out, indent=2))
        return 0

    bridge.run_loops()
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(bridge))
    sys.stderr.write("[ravio] bridge on http://127.0.0.1:%d "
                     "(amp_home=%s, cursor=%d)\n"
                     % (args.port, bridge.amp.home, start))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        bridge.stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
