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

# The PINNED screens -- the two sites the dashboard offers by name. They are no
# longer an allowlist (see EXT_OPEN); what they still are is the set of hosts
# whose fully-qualified self-links get rewritten back into the proxy even when a
# page names itself absolutely, which is what keeps the console same-origin.
EXT_HOSTS = ("code.traaviis.com", "traaviis.com")

# THE DRIVE-IN OPENS THE PROXY, and this is a decision rather than a slip.
#
# `/ext/<host>` was allowlisted with the sentence "this is a screen for two
# named sites, not an open proxy". The drive-in (spec §10.4) is a browser with
# tabs, and a browser that can only reach two addresses is not one -- so the
# allowlist is lifted for GET, deliberately, with the trade named here:
#
#   WHAT IT COSTS   the bridge will now fetch any https page a local pointer
#                   asks for and hand it back same-origin. It binds 127.0.0.1
#                   (see serve()), so the reachable set is "software already
#                   running as this user" -- and a browser tab on another origin
#                   still cannot use it, because nothing here sends CORS
#                   headers and Private Network Access blocks the preflight.
#   WHAT IT DOES NOT DO   no credentials are forwarded, no cookies are kept
#                   between requests, and POST is NOT proxied -- so a page on
#                   the screen cannot submit a form through the bridge. It is a
#                   READER. Log in to something and it will still look logged
#                   out, which is the honest behaviour rather than a bug.
#   WHAT WILL BREAK   URL rewriting is textual. Anything that builds its own
#                   addresses in script, registers a service worker, or streams
#                   over a websocket leaves the proxy or fails, and the tab says
#                   so instead of showing a blank frame.
#
# Set to False and the two pinned screens still work exactly as before.
EXT_OPEN = True

# What a proxied fetch calls itself. `ravio-screen/1.0` is honest and gets 403'd
# by a good share of the web; a browser string gets the page. Both are true
# statements about a program fetching a page for a person to look at, and the
# one that fails does not make the request more honest, only less useful.
EXT_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like "
          "Gecko) Chrome/126.0 Safari/537.36 ravio-screen/1.0")

# The right mirror's reel. Deliberately NOT added to EXT_HOSTS: the proxy exists
# so the TV's frame keeps the bridge's origin (the console fetches same-origin
# and the address bar has to be able to read the location). A mirror does
# neither -- it plays an mp4 in a <video>, which is a plain media load and wants
# no proxy at all. Fewer things routed through the bridge, not more.
CULATER_SITE = "https://c-u-l8er.link"
CULATER_TTL = 12 * 3600

# --- cadence (seconds) ---------------------------------------------------
# Deliberately slower than amp's own 3s console poll for /api/state: the
# renderer interpolates, and a stale rating is never wrong the way a stale
# milepost would be.
# --- road speed (units/sec) ----------------------------------------------
# The floor is what the DRIVE dial reads when the backlog is zero, which is most
# of the time, so it is the speed the road actually runs at rather than a
# starting point it leaves. Raised 5.25 -> 6.7 on request; the ceiling is
# untouched, so a busy harness still tops out where it did and only the quiet
# end of the range moved. At S=300 that is a milepost every 45s idle instead of
# every 57s -- the signs pass about a quarter faster with nothing happening.
SPEED_IDLE = 6.7
SPEED_MAX = 15.0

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
        """Units per second: the BACKLOG, as motion.

        A floor and a ceiling with tanh between them. Written as
        `15.0 * (0.35 + 0.65 * tanh(...))` it took arithmetic to find out what
        the road does when nothing is happening -- and that is the number on the
        dial almost all the time (spec section 8: the repo was idle four straight
        days during the measurement that set the cadence). Named, it reads off
        the constants.
        """
        import math
        k = SPEED_IDLE / SPEED_MAX
        return SPEED_MAX * (k + (1 - k) * math.tanh(self.backlog / 8.0))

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
            # REPLACED, not merged. `self.lanes` used to be written into and
            # never pruned, so every lane the console had EVER shown stayed in
            # it wearing whichever workspace was current the last time it was
            # seen. Switching district therefore left the previous one's lanes
            # in the roster labelled as members of the new one -- measured:
            # amp's `core` has 8 lanes and the cockpit offered 12, including
            # TRAAVIIS, which lives in `ws/substrate/config.json`.
            #
            # That is not cosmetic. Selecting it asked amp for a lane it does
            # not have, amp answered `unknown lane 'TRAAVIIS'`, and the dash
            # printed "the console is not reachable" over a console that was
            # answering perfectly. The picker's own rule already says it: never
            # offer a lane the console cannot act on.
            #
            # The rest of the portfolio is still there -- roster() unions this
            # with every config.json on disk, which is where the other 23 lanes
            # and their real districts come from.
            self.lanes = {}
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
            # WHERE the console is, not just whether it answered. The cockpit's
            # address bar shows what is actually loaded in the frame, and
            # `/console` is a proxy path -- our own plumbing, not an address.
            # The port is discovered by scanning 8787-8796 (server.py bumps to
            # the next free one), so this is the only place that knows it.
            "console_base": self.amp.base if console else None,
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


class Wall:
    """The dashboard's wall: what the cockpit posted, and what came back.

    One JSON object per line, append only, in RAVIO's own file -- the same
    shape and the same guarantee as SoakLog above. It never touches amp.

    KEYED ON ``origin|id``. A message id is unique only inside the service that
    minted it, so YouTube's ids collide with Twitch's and with ours; the origin
    is half the key. It is also half of what gets DISPLAYED, because a comment
    with no badge saying where it came from is a claim about an audience that
    nobody can check.

    ``at`` is stamped HERE, on arrival, and the source's own timestamp is kept
    beside it as ``said_at`` rather than instead of it. The fetcher is a browser
    reading somebody else's page: it can be wrong about when, and a log that
    sorts by a number the source controls can be reordered by the source.

    Deduplication is by key and it is the whole reason this class holds an
    index: a browser-driven fetch has no cursor to resume from, so it re-reads
    the same visible comments on every pass and would otherwise append the
    conversation again every cycle.
    """

    KEEP = ("id", "origin", "author", "text", "said_at", "url", "kind",
            "likes", "replies", "ref", "to")

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.rows = []
        self.keys = set()
        if self.path.exists():
            for line in self.path.open():
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    # A half-written line from a killed process is one lost
                    # post, not a wall that refuses to load.
                    continue
                self.rows.append(row)
                self.keys.add(self._key(row))

    @staticmethod
    def _key(row):
        return "%s|%s" % (row.get("origin") or "ravio", row.get("id"))

    def add(self, row):
        """Append unless the key is already held. Returns the row, or None."""
        out = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        for k in self.KEEP:
            if k in row:
                out[k] = row[k]
        out.setdefault("origin", "ravio")
        if not out.get("id"):
            # Ours to mint, and only ours: an inbound row without an id cannot
            # be deduplicated, so it is refused by the caller rather than given
            # a fresh id here (which would re-add it on every pass).
            out["id"] = "r%d" % int(time.time() * 1000)
        key = self._key(out)
        with self.lock:
            if key in self.keys:
                return None
            with self.path.open("a") as fh:
                fh.write(json.dumps(out, separators=(",", ":")) + "\n")
            self.keys.add(key)
            self.rows.append(out)
        return out

    def latest(self, limit=120):
        # Newest first, by ARRIVAL. See the class docstring: sorting on the
        # source's own clock hands the ordering to the source.
        with self.lock:
            return list(reversed(self.rows[-limit:]))


class Social:
    """Which accounts the wall watches, and how the fetcher is getting on.

    NO CREDENTIALS LIVE HERE, and that is a design constraint rather than a
    to-do. The fetcher drives a real browser against a profile the operator
    signed into by hand, once; RAVIO never sees a password, never holds a token
    and never sends one anywhere. So this file holds only: which page to read,
    how to find the comments on it, how often, and whether it is switched on.
    A config file that cannot leak an account is worth more than one that is
    convenient.

    It is also the only channel between the cockpit and the fetcher, in both
    directions. The page writes `sources`; the fetcher writes `status` and reads
    `requested_at`. **The bridge never spawns the fetcher** -- a local web server
    that starts processes because a page asked it to is a different and much
    larger thing than this one, and the button does not need it: FETCH NOW
    stamps `requested_at` and the running fetcher honours it on its next tick.

    Which means the cockpit has to be able to say "no fetcher is running", and
    it can: `status.seen_at` is stamped on every check-in, so a status with no
    recent check-in is reported as nobody listening rather than as nothing found.
    """

    #  Selectors are CONFIG, not code. Every one of these is a guess about a
    #  page nobody here can log into, and all three sites rewrite their markup
    #  without notice -- so they are editable in the cockpit, and a selector
    #  that matches nothing is reported as MATCHING NOTHING rather than as an
    #  empty conversation. Those two states look identical in a row count and
    #  are completely different facts.
    #  WHERE YOUR OWN HANDLE IS WRITTEN DOWN, per service. There is no OAuth
    #  here and there is no token: the fetcher already drives a browser you
    #  signed into, so the cheapest way to learn who you are is to ask that
    #  browser. `who.url` is a page only YOU can see; the handle is read either
    #  out of an element (`who.sel`) or out of the address the page LANDED on
    #  (leave `sel` empty) -- the second is the sturdier of the two, because a
    #  redirect to /u/<you> or /channel/<you> is a fact about the account and
    #  not a class name somebody can rename.
    #
    #  `watch` is what the handle is FOR: the page the fetch then reads,
    #  with {handle} substituted. That is the whole chain the user asked for --
    #  connect, learn the name, point the fetch at it.
    DEFAULTS = {
        "sources": [
            {"id": "x", "name": "X", "enabled": False, "url": "",
             "every_s": 600, "handle": "",
             "who": {"login": "https://x.com/i/flow/login",
                     "url": "https://x.com/home",
                     "sel": "[data-testid=SideNav_AccountSwitcher_Button]",
                     "re": "@([A-Za-z0-9_]{1,15})",
                     "watch": "https://x.com/{handle}/with_replies"},
             "sel": {"item": "article[data-testid=tweet]",
                     "author": "[data-testid=User-Name]",
                     "text": "[data-testid=tweetText]",
                     "link": "a[href*='/status/']"}},
            {"id": "youtube", "name": "YouTube", "enabled": False, "url": "",
             "every_s": 600, "handle": "",
             "who": {"login": "https://accounts.google.com/ServiceLogin?service=youtube",
                     "url": "https://studio.youtube.com/",
                     "sel": "",
                     "re": "channel/(UC[A-Za-z0-9_-]+)",
                     "watch": "https://www.youtube.com/channel/{handle}/community"},
             "sel": {"item": "ytd-comment-thread-renderer",
                     "author": "#author-text",
                     "text": "#content-text",
                     "link": "a.published-time-text"}},
            {"id": "twitch", "name": "Twitch", "enabled": False, "url": "",
             "every_s": 300, "handle": "",
             "who": {"login": "https://www.twitch.tv/login",
                     "url": "https://dashboard.twitch.tv/",
                     "sel": "",
                     "re": "/u/([A-Za-z0-9_]+)",
                     "watch": "https://www.twitch.tv/popout/{handle}/chat"},
             "sel": {"item": "[data-a-target=chat-line-message]",
                     "author": "[data-a-target=chat-message-username]",
                     "text": "[data-a-target=chat-message-body]",
                     "link": ""}},
        ],
        "profile": str(Path.home() / ".cache" / "ravio-social-profile"),
        # THE PORT OF A CHROME YOU STARTED YOURSELF, if you have one. This is
        # the answer to "I am using Chrome and that is where I am logged into
        # everything": a fresh automation profile is a browser nobody has ever
        # signed into, so it can only ever report signed out. Set this and the
        # fetcher attaches to YOUR browser over CDP -- every login already
        # there, nothing copied, no second Chrome fighting for the profile
        # directory's lock.
        #
        # It is a port and not a profile name on purpose. Pointing an
        # automation Chrome at a live profile DIRECTORY means two browsers on
        # one profile and, if the builds differ, a version-downgrade prompt on
        # the profile that holds all the logins. CDP touches none of that.
        "cdp": None,
        "requested_at": None,
        # Which source the cockpit asked to CONNECT, if any. Same shape as
        # `requested_at` and for the same reason: the bridge asks, the fetcher
        # acts, and nothing here starts a process.
        "connect": None,
        # And which one it asked to open a SIGN-IN page for. A separate field
        # rather than a mode on `connect`, because the two do opposite things:
        # connect READS the page and reports, sign-in opens it and gets out of
        # the way so a human can type into it. Collapsing them would be one
        # request that sometimes reports a handle and sometimes must not touch
        # the window at all.
        "signin": None,
        # WHEN A FETCHER LAST SAID IT WAS STILL THERE -- which is NOT the same
        # question as when a source was last read. A `--once` pass checks in and
        # exits, so treating any recent check-in as "a fetcher is running" would
        # answer yes for a process that finished two minutes ago and answer it
        # confidently. Only the loop stamps this.
        "daemon_at": None,
        "status": {},
    }

    KEEP_SRC = ("id", "name", "enabled", "url", "every_s", "sel", "handle",
                "who")
    KEEP_STATUS = ("at", "matched", "added", "skipped", "error", "note")

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.data = json.loads(json.dumps(self.DEFAULTS))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text() or "{}")
            except ValueError:
                saved = {}
            if isinstance(saved, dict):
                self._merge(saved)

    def _merge(self, saved):
        # BY ID, never by index. A saved file written before a platform was
        # added would otherwise shift every selector onto the wrong service --
        # and silently, because the shapes are identical.
        by_id = {s["id"]: s for s in self.data["sources"]}
        for row in saved.get("sources") or []:
            if not isinstance(row, dict):
                continue
            cur = by_id.get(row.get("id"))
            if not cur:
                continue
            for k in self.KEEP_SRC:
                if k in ("sel", "who") and isinstance(row.get(k), dict):
                    cur[k].update({a: str(b) for a, b in row[k].items()
                                   if a in cur[k]})
                elif k in row and k not in ("id", "sel", "who"):
                    cur[k] = row[k]
        if saved.get("profile"):
            self.data["profile"] = str(saved["profile"])[:200]
        if "cdp" in saved:
            try:
                port = int(saved["cdp"] or 0)
                self.data["cdp"] = port if 1 <= port <= 65535 else None
            except (TypeError, ValueError):
                self.data["cdp"] = None
        if isinstance(saved.get("status"), dict):
            self.data["status"] = saved["status"]
        self.data["requested_at"] = saved.get("requested_at")
        self.data["daemon_at"] = saved.get("daemon_at")
        self.data["connect"] = saved.get("connect")
        self.data["signin"] = saved.get("signin")

    def _write(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2))
        tmp.replace(self.path)

    def read(self):
        with self.lock:
            return json.loads(json.dumps(self.data))

    def save(self, body):
        with self.lock:
            # ONLY THE KEYS THE CALLER ACTUALLY SENT. `body.get("cdp")` is
            # None both for "clear it" and for "this client has never heard of
            # it", and _merge cannot tell those apart -- so a save from any
            # older page, or from curl, would silently erase the port and the
            # fetcher would quietly go back to a profile nobody is signed into.
            patch = {"sources": body.get("sources") or [],
                     "profile": body.get("profile"),
                     "status": self.data["status"],
                     "daemon_at": self.data["daemon_at"],
                     "connect": self.data["connect"],
                     "signin": self.data["signin"],
                     "requested_at": self.data["requested_at"]}
            if "cdp" in body:
                patch["cdp"] = body["cdp"]
            self._merge(patch)
            self._write()
            return json.loads(json.dumps(self.data))

    def heartbeat(self):
        """A running fetcher saying it is still there.

        SEPARATE FROM A CHECK-IN, and it has to be: the loop only reads a source
        when that source is due, so a fetcher watching three sources on ten
        minute intervals reports nothing for most of its life. Inferring
        liveness from the newest check-in would call that dead, and would call a
        `--once` pass that exited two minutes ago alive -- wrong in both
        directions, which is the worst kind of instrument.
        """
        with self.lock:
            self.data["daemon_at"] = time.time()
            self._write()
            return self.data["daemon_at"]

    def connect(self, sid):
        """The cockpit asking "go and find out who I am on this service"."""
        with self.lock:
            if not any(x["id"] == sid for x in self.data["sources"]):
                return None
            self.data["connect"] = {"id": sid, "at": time.time()}
            self._write()
            return self.data["connect"]

    def signin(self, sid):
        """The cockpit asking for the service's login page, in the fetcher's
        own profile. Nothing is read and nothing is stored; the point is to get
        a window in front of the operator that belongs to the right browser."""
        with self.lock:
            src = next((x for x in self.data["sources"] if x["id"] == sid), None)
            if not src:
                return None
            self.data["signin"] = {"id": sid, "at": time.time()}
            self._write()
            return self.data["signin"]

    def signed(self, sid):
        with self.lock:
            self.data["signin"] = None
            self._write()

    def connected(self, sid, handle, url=None):
        """The fetcher answering. Clears the request either way.

        A FAILED CONNECT MUST CLEAR IT TOO, or the request sits in the file and
        every tick of the loop re-runs a lookup that has already been shown not
        to work -- a browser opening the same page over and over for the life of
        the process, which is the shape of a bug nobody notices until they see
        the window.
        """
        with self.lock:
            self.data["connect"] = None
            for src in self.data["sources"]:
                if src["id"] != sid:
                    continue
                if handle:
                    src["handle"] = handle
                    # The URL is the POINT of knowing the handle, so connecting
                    # sets it. It stays editable: `watch` is a template and a
                    # sensible default, not a claim about what you want read.
                    if url:
                        src["url"] = url
                self._write()
                return src
            self._write()
            return None

    def request(self):
        with self.lock:
            self.data["requested_at"] = time.time()
            self._write()
            return self.data["requested_at"]

    def check_in(self, sid, row):
        """The fetcher reporting on one source. Clears `requested_at`."""
        with self.lock:
            out = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                   "seen_at": time.time()}
            for k in self.KEEP_STATUS:
                if k in row:
                    out[k] = row[k]
            self.data["status"][sid] = out
            self.data["requested_at"] = None
            self._write()
            return out


class Bridge:
    def __init__(self, amp_home, port, span=64):
        self.amp = Amp(amp_home)
        self.journal = Journal(HERE / ".ravio" / "journal.db")
        self.soak = SoakLog(HERE / ".ravio" / "soak.jsonl")
        self.wall = Wall(HERE / ".ravio" / "wall.jsonl")
        self.social = Social(HERE / ".ravio" / "social.json")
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

    # --- the right mirror's reel --------------------------------------------
    def culater(self, force=False):
        """The c u l8er playlist, read off the site's OWN published list.

        NOT derived from the filename pattern. Track 1 is `01.film.mp4` and
        track 2 is `02.film.mp4`, which makes "position N is NN.film.mp4" look
        like a rule -- but it is a guess checked against two of twenty-eight,
        and a guess that silently plays the wrong video or 404s a mirror is
        worse than a mirror that says it could not find the reel.

        Both halves come from the site instead:

          the homepage publishes a schema.org ItemList of every watch page
          each watch page names its own <video src> and poster

        Twenty-nine requests, once. Cached to disk with a TTL because it is a
        catalogue, not a feed -- and because the alternative is doing it on
        every page load of a thing that is decoration.
        """
        cache = self.journal.path.parent / "culater.json"
        if not force and cache.is_file():
            try:
                held = json.loads(cache.read_text())
                ttl = held.get("ttl") or CULATER_TTL
                if time.time() - held.get("at", 0) < ttl and held.get("videos"):
                    return held
            except Exception:
                pass          # a corrupt cache is a reason to refetch, not to fail

        def get(url, tries=2):
            """One retry, because the first pass lost one page in twenty-eight.

            Measured, not anticipated: `telefoldal/on-and-on` dropped out of a
            run and fetched perfectly on the next attempt -- so the catalogue
            was 27 long, reported ok, and nothing said a video was missing.
            """
            last = None
            for _ in range(tries):
                try:
                    req = urllib.request.Request(
                        url, headers={"User-Agent": "ravio-mirror/1.0"})
                    with urllib.request.urlopen(req, timeout=15) as fh:
                        return fh.read().decode("utf-8", "replace")
                except Exception as exc:
                    last = exc
            raise last

        try:
            home = get(CULATER_SITE + "/")
        except Exception as exc:
            return {"ok": False, "why": "c-u-l8er.link unreachable: %r" % exc,
                    "videos": [], "at": 0}

        watch = []
        for blob in re.findall(
                r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                home, re.S):
            try:
                doc = json.loads(blob)
            except Exception:
                continue
            if doc.get("@type") != "ItemList":
                continue
            for item in doc.get("itemListElement") or []:
                u = item.get("url")
                if u and u not in watch:
                    watch.append(u)
        if not watch:
            return {"ok": False, "videos": [], "at": 0,
                    "why": "the homepage published no ItemList of watch pages"}

        out, missed = [], []
        for u in watch[:40]:
            # A page that will not yield a video is NOT a dead reel -- but it is
            # not nothing either. Every skip is named, so a catalogue that came
            # back short says so instead of quietly being the whole thing.
            try:
                page = get(u)
            except Exception as exc:
                missed.append({"watch": u, "why": repr(exc)})
                continue
            tag = re.search(r"<video\b[^>]*>", page)
            if not tag:
                missed.append({"watch": u, "why": "no <video> on the page"})
                continue
            src = re.search(r'\ssrc="([^"]+)"', tag.group(0))
            if not src:
                missed.append({"watch": u, "why": "<video> names no src"})
                continue
            poster = re.search(r'\sposter="([^"]+)"', tag.group(0))
            title = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
            parts = [p for p in urllib.parse.urlparse(u).path.split("/") if p]
            out.append({
                "watch": u,
                "album": parts[1] if len(parts) > 2 else "",
                "title": re.sub(r"<[^>]+>", "", title.group(1)).strip()
                         if title else (parts[-1] if parts else u),
                # Relative in the page (`../../../assets/...`), so it is
                # resolved against the page it was found on rather than
                # against a prefix assumed here.
                "src": urllib.parse.urljoin(u, src.group(1)),
                "poster": urllib.parse.urljoin(u, poster.group(1)) if poster else None,
            })

        # W.W.W. RAVIO -- "Wicked Wide Window Radio Waves", the hour-long
        # broadcast at /ravio/. Its own channel, NOT a row in `videos`: it is
        # not an album track, and shuffling songs should not deal an hour.
        #
        # Discovered separately because it names its source differently -- the
        # <video> tag carries no src at all and the page sets it from script.
        # So this reads the URLs the page itself holds rather than the tag,
        # and it takes BOTH of them: the page falls back from the CDN copy to
        # a local one on error, and a mirror that only knew the first would go
        # dark exactly where the site would have kept playing.
        ravio, ravio_why = None, None
        try:
            page = get(CULATER_SITE + "/ravio/")
            prim = re.search(
                r'https://videos\.c-u-l8er\.link/ravio/[^"\']+\.mp4[^"\']*', page)
            fall = re.search(r'["\'](/assets/ravio/[^"\']+\.mp4[^"\']*)', page)
            post = re.search(r'poster="([^"]+)"', page)
            head = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            if prim or fall:
                base = CULATER_SITE + "/ravio/"
                ravio = {
                    "watch": base, "album": "ravio",
                    "title": (re.sub(r"<[^>]+>", "", head.group(1)).strip()
                              if head else "W.W.W. RAVIO"),
                    "src": prim.group(0) if prim
                           else urllib.parse.urljoin(base, fall.group(1)),
                    "fallback": urllib.parse.urljoin(base, fall.group(1))
                                if (fall and prim) else None,
                    "poster": urllib.parse.urljoin(base, post.group(1))
                              if post else None,
                }
            else:
                ravio_why = "/ravio/ names no mp4"
        except Exception as exc:
            ravio_why = "/ravio/ unreachable: %r" % exc

        held = {"ok": bool(out), "videos": out, "at": time.time(),
                "ravio": ravio, "ravio_why": ravio_why,
                "listed": len(watch), "missed": missed,
                # A SHORT TTL ON A SHORT CATALOGUE. Caching 27 of 28 for twelve
                # hours makes a transient network blip into a video that is gone
                # for the rest of the day. Complete keeps the full TTL.
                "ttl": CULATER_TTL if not missed else 600,
                "why": None if out else "no watch page named a <video src>"}
        try:
            cache.write_text(json.dumps(held))
        except Exception:
            pass              # an unwritable cache costs a refetch, nothing else
        return held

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

    def _rulings(self, lane):
        """The rulings behind `evidence`, for THIS lane, titled by themselves.

        Three faults in one list, all measured against the live console:

          NOT THIS LANE   `/api/rulings?lane=` takes the parameter and ignores
                          it (server.py:3310 calls `rulings_payload()` with no
                          argument). Asking for KILN returned nine rulings
                          belonging to wrlm, wrl, pulse, trvm, traaviis and
                          docs -- and the tube presented them as KILN's
                          evidence. Filtered here, since the console will not.
          A FILE NAME     a row is `{name, lane, size, mtime}`, so the generic
                          `_first_text` titled each record `wrlm-cc5f2d669f2.md`.
                          The ruling's own first line says what it is.
          NOTHING TO OPEN a record with no `rating` was inert, so the list was
                          a wall of names you could not read. Each one now
                          carries `open`, and the panel drills into the text.

        The text is fetched per row, which is only affordable because the lane
        filter runs FIRST -- it is a handful of localhost reads, not ninety.
        """
        rows = (self._amp("/api/rulings?lane=%s" % urllib.parse.quote(lane))
                or {}).get("rulings") or []
        want = (lane or "").lower()
        mine = [r for r in rows if isinstance(r, dict)
                and str(r.get("lane") or "").lower() == want]
        out = []
        for r in mine[:14]:
            fname = r.get("name") or ""
            title, model, opened = None, None, None
            body = self._amp("/api/ruling?name=%s" % urllib.parse.quote(fname)) or {}
            for ln in str(body.get("text") or "").splitlines()[:12]:
                ln = ln.strip()
                if ln.startswith("# ") and not title:
                    title = ln[2:].strip()
                elif ln.startswith("- model:"):
                    model = ln.split(":", 1)[1].strip()
                elif ln.startswith("- opened:"):
                    opened = ln.split(":", 1)[1].strip()[:10]
            out.append({
                # Fall back to the file name only when the ruling said nothing
                # about itself -- a name is a poor title but it is not a lie.
                "title": title or fname,
                "sub": " · ".join([x for x in (opened, model) if x]) or None,
                "meta": fname,
                "open": {"kind": "ruling", "name": fname},
            })
        return out

    def _records(self, name, route, key, lane):
        """The rows behind one rating. Empty is a result, not a failure."""
        if name == "evidence":
            return self._rulings(lane)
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

# --- rewriting a fetched page so it stays inside the proxy -------------------
# Textual, and it says so. A real browsing engine resolves URLs at parse time
# with full knowledge of <base>, the document's own address and every scheme
# rule; this reads bytes and substitutes. That is enough for a page you look at
# and not enough for an application you use, which is exactly the line §10.4
# draws around the drive-in.

# Hosts that appear in markup as IDENTIFIERS rather than as addresses. Rewriting
# `xmlns="http://www.w3.org/2000/svg"` into a proxy path does not fetch anything
# -- it renames the SVG namespace, and every <svg> on the page stops rendering.
# The bug looks like "images are broken on this site", which is a long way from
# the line that caused it.
NOREWRITE = frozenset((
    "www.w3.org", "w3.org", "schema.org", "www.schema.org", "purl.org",
    "ns.adobe.com", "creativecommons.org", "gmpg.org", "ogp.me",
    "www.opengis.net", "xml.apache.org",
))

# The host must be DOTTED (or an explicit localhost). Without that clause the
# `//` branch matches the start of a line comment in any script that got
# rewritten -- `// note` is not an address, and `/ext/note/` is a page that
# never existed. A real host in a url has a dot in it.
_ABS = re.compile(
    rb'(?<![A-Za-z0-9])(https?:)?//'
    rb'((?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}|localhost)((?::\d+)?)'
    rb'(/[^\s"\'<>)\\]*)?')
_BASE = re.compile(rb"<base\b[^>]*>", re.I)
_INTEGRITY = re.compile(rb'\sintegrity=(["\'])[^"\']*\1', re.I)


def ext_rewrite(body, host, is_html):
    """Point every address in `body` back through /ext/.

    Three passes, in this order, because the later ones would otherwise chew on
    what the earlier ones produced:

      1. absolute and protocol-relative urls -> /ext/<their host>/...
      2. root-absolute paths -> /ext/<this host>/...
      3. html-only surgery: drop <base> and drop subresource integrity

    Step 2 has to come after step 1 or `/ext/other/...` written by step 1 would
    be re-prefixed with this host and land nowhere.
    """
    def abs_sub(m):
        if m.group(2).decode("latin-1") in NOREWRITE:
            return m.group(0)
        return b"/ext/" + m.group(2) + m.group(3) + (m.group(4) or b"/")

    body = _ABS.sub(abs_sub, body)

    pre = ("/ext/%s/" % host).encode()
    for attr in (b'href="/', b'src="/', b"href='/", b"src='/",
                 b'action="/', b"action='/", b'poster="/', b"poster='/"):
        # Never touch a path that is already ours. `src="/ext/...` is what the
        # pass above just wrote, and prefixing it again would bury the real host
        # one level deeper on every hop.
        body = re.sub(re.escape(attr) + rb"(?!ext/)",
                      lambda m, a=attr: a[:-1] + pre, body)
    body = re.sub(rb"url\(/(?!ext/)", lambda m: b"url(" + pre, body)

    if is_html:
        # A <base href> would re-resolve every relative url on the page against
        # the ORIGINAL site, which walks the whole document straight out of the
        # proxy in one attribute. Removing it is correct rather than merely
        # convenient: without it, relatives resolve against /ext/<host>/<path>/,
        # which is where they actually live.
        body = _BASE.sub(b"", body)
        # Subresource integrity is a hash of bytes we have just changed. Left in
        # place the browser refuses the asset -- silently, as a console error --
        # so a rewritten stylesheet becomes an unstyled page for no visible
        # reason.
        body = _INTEGRITY.sub(b"", body)
    return body


def ext_page(title, detail):
    """An error the SCREEN can show. A 502 with a text/plain body renders as
    unstyled black-on-white in the frame, which reads as the drive-in being
    broken rather than as this page not loading."""
    esc = lambda s: (str(s).replace("&", "&amp;").replace("<", "&lt;")
                     .replace(">", "&gt;"))
    return ("""<!doctype html><meta charset="utf-8"><style>
 html,body{margin:0;height:100%%;background:#05070e;color:#cfd6ea;
   font:600 15px Arial,Helvetica,sans-serif;display:flex;align-items:center;
   justify-content:center}
 div{max-width:38em;padding:0 2em;text-align:center}
 h1{font:800 19px Arial;letter-spacing:.14em;color:#F2C14E;margin:0 0 .8em}
 p{margin:.5em 0;color:#8f9ab8;line-height:1.5}
 code{color:#2DE2E6;font:600 13px monospace;word-break:break-all}
</style><div><h1>%s</h1><p><code>%s</code></p></div>""" %
            (esc(title), esc(detail))).encode("utf-8")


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

            if path == "/social.json":
                return self._send(200, json.dumps(bridge.social.read()),
                                  "application/json")

            if path == "/wall.json":
                q = urllib.parse.parse_qs(
                    self.path.split("?")[1] if "?" in self.path else "")
                try:
                    limit = max(1, min(500, int((q.get("limit") or [120])[0])))
                except ValueError:
                    limit = 120
                return self._send(200, json.dumps(
                    {"posts": bridge.wall.latest(limit)}), "application/json")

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
                # AMP'S OWN WORDS FOR WHY THERE ARE NONE. `flow` carries an
                # `error` when it refuses -- `unknown lane 'TRAAVIIS'` is the one
                # that started this -- and dropping it left the dash to guess a
                # cause. It guessed "the console is not reachable" over a console
                # that was answering, which is a fabricated diagnosis: invariant
                # 6 says an absence is not a measurement, and a wrong reason is
                # worse than none.
                return self._send(200, json.dumps({
                    "lane": lane, "stage": stage, "actions": acts,
                    "screens": screens,
                    "why": (flow.get("error") if isinstance(flow, dict) else None)
                           or (f.get("error") if isinstance(f, dict) else None),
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
                #
                # `peek=1` is the same view WITHOUT the pop. A GET with a side
                # effect is why only the elected narrator was allowed to call
                # this at all: any other page polling it ate lines the speaking
                # page would then never say. The cockpit's voice plate wants
                # the ledger on every page and at every reload, and reading a
                # history must not consume the future -- so it asks to peek.
                #
                # `limit` is how far back the ledger goes. The deque holds 200;
                # the default 12 is sized for the two-line trail under the
                # caption, not for a panel you have opened to scroll.
                q = urllib.parse.parse_qs(
                    self.path.split("?", 1)[1] if "?" in self.path else "")
                peek = (q.get("peek") or ["0"])[0] not in ("", "0", "false")
                try:
                    limit = max(1, min(200, int((q.get("limit") or ["12"])[0])))
                except ValueError:
                    limit = 12
                u = None if peek else bridge.narrator.take()
                view = bridge.narrator.view(limit=limit)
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
                if not host:
                    return self._send(404, ext_page("no address",
                                      "/ext/ was asked for with no host"),
                                      "text/html; charset=utf-8")
                # EXT_OPEN is the drive-in's decision, written out at the top of
                # this file. With it off the two pinned screens still work and
                # everything else is refused BY NAME rather than by a blank
                # frame -- a refusal you cannot read is the same as a fault.
                if not EXT_OPEN and host not in EXT_HOSTS:
                    return self._send(403, ext_page(
                        "not an allowed screen",
                        "%s is outside the pinned screens, and this bridge is "
                        "running with EXT_OPEN off" % host),
                        "text/html; charset=utf-8")
                # https everywhere EXCEPT a loopback host, which does not have a
                # certificate and is the one place a plain-http server is
                # normal. Dialling https at 127.0.0.1 fails with a TLS error
                # that reads as the page being down.
                scheme = "http" if host.split(":")[0] in (
                    "localhost", "127.0.0.1", "[::1]") else "https"
                url = "%s://%s/%s" % (scheme, host, tail)
                if "?" in self.path:
                    url += "?" + self.path.split("?", 1)[1]
                try:
                    req = urllib.request.Request(
                        url, headers={
                            "User-Agent": EXT_UA,
                            "Accept": self.headers.get(
                                "Accept", "text/html,application/xhtml+xml,*/*"),
                            "Accept-Language": "en-US,en;q=0.9",
                        })
                    with urllib.request.urlopen(req, timeout=20) as fh:
                        body = fh.read()
                        ctype = fh.headers.get("Content-Type",
                                               "application/octet-stream")
                        # WHERE IT ENDED UP, not where it was asked for. A
                        # redirect is followed by urlopen without telling
                        # anyone, so a page fetched from `example.com` that
                        # lands on `www.example.com` would have its own
                        # root-absolute paths rewritten under the host that
                        # redirected -- and every asset would 404 one hop later.
                        landed = urllib.parse.urlparse(fh.geturl()).netloc or host
                except urllib.error.HTTPError as exc:
                    # The site's OWN error page is worth showing: a 404 from the
                    # site says something a 404 from us does not.
                    try:
                        body = exc.read()
                        ctype = exc.headers.get("Content-Type", "text/plain")
                    except Exception:
                        return self._send(exc.code, ext_page(
                            "the site refused", "%s — %s" % (url, exc)),
                            "text/html; charset=utf-8")
                    if "text/html" in ctype:
                        body = ext_rewrite(body, host, True)
                    return self._send(exc.code, body, ctype)
                except Exception as exc:
                    # Named, and with the address in it. "screen unreachable"
                    # alone cannot tell a typo from a site that is down.
                    return self._send(502, ext_page("could not reach it",
                                      "%s — %r" % (url, exc)),
                                      "text/html; charset=utf-8")
                # JavaScript is rewritten as well. An absolute https:// url in a
                # script is unambiguously somewhere to go, and leaving those
                # alone is how a page loads its own chrome and then fetches
                # every piece of content from outside the proxy.
                if "text/html" in ctype or "text/css" in ctype \
                        or "javascript" in ctype:
                    body = ext_rewrite(body, landed, "text/html" in ctype)
                return self._send(200, body, ctype)

            if path == "/inspect.json":
                q = urllib.parse.parse_qs(
                    self.path.split("?")[1] if "?" in self.path else "")
                return self._send(200, json.dumps(bridge.inspect(
                    (q.get("kind") or ["lane"])[0],
                    (q.get("name") or [""])[0],
                    (q.get("lane") or [""])[0] or bridge.world.current_lane,
                )), "application/json")
            if path == "/ruling.json":
                q = urllib.parse.parse_qs(
                    self.path.split("?")[1] if "?" in self.path else "")
                nm = (q.get("name") or [""])[0]
                # Path().name on amp's side already refuses traversal; the
                # quote here is so a name with a space reaches it intact.
                d = bridge._amp("/api/ruling?name=%s"
                                % urllib.parse.quote(nm)) if nm else None
                return self._send(200, json.dumps(
                    d or {"ok": False, "error": "no such ruling"}),
                    "application/json")
            if path == "/culater.json":
                # ThreadingHTTPServer, so the one-off 29-request discovery
                # blocks this connection and nothing else.
                return self._send(200, json.dumps(bridge.culater(
                    force="refresh" in self.path)), "application/json")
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
            # THE WALL. Two routes and they are deliberately not the same one.
            #
            # /wall is the cockpit speaking: it writes ONE row, origin `ravio`,
            # and it records which platforms were asked for as `to`. It does NOT
            # post to any of them. Nothing on this machine holds a session for X
            # or YouTube, and a route that answered "posted" for a send it never
            # made would be the plainest possible violation of invariant 1 --
            # a state the viewer cannot read off anything that actually
            # happened. The fetcher picks the queue up and reports back.
            if self.path.split("?")[0] == "/wall":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                text = (body.get("text") or "").strip()
                if not text:
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "empty"}), "application/json")
                if len(text) > 4000:
                    return self._send(413, json.dumps(
                        {"ok": False, "error": "too long"}), "application/json")
                to = [t for t in (body.get("to") or ["ravio"])
                      if t in ("ravio", "x", "youtube", "twitch")]
                row = bridge.wall.add({
                    "origin": "ravio", "author": "cockpit",
                    "text": text, "kind": "post", "to": to,
                })
                return self._send(200, json.dumps(
                    {"ok": True, "post": row, "queued": to}), "application/json")

            # /wall/ingest is the FETCHER speaking -- the browser that has the
            # sessions, reading each platform's own page and handing back what
            # it saw. Rows arrive with an origin and an id and are deduplicated
            # on the pair, because a browser has no cursor: every pass re-reads
            # the same visible comments and would otherwise append the
            # conversation again each cycle.
            #
            # An id is REQUIRED and never minted here. A row that cannot be
            # deduplicated is worse than a row that is dropped: it comes back
            # every twenty seconds forever, and the wall stops being a record.
            if self.path.split("?")[0] == "/wall/ingest":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                rows = body.get("rows")
                if not isinstance(rows, list):
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "rows must be a list"}),
                        "application/json")
                added, skipped = 0, 0
                for row in rows[:500]:
                    if not isinstance(row, dict) or not row.get("id") \
                            or not row.get("origin"):
                        skipped += 1
                        continue
                    if bridge.wall.add(row):
                        added += 1
                    else:
                        skipped += 1
                return self._send(200, json.dumps(
                    {"ok": True, "added": added, "skipped": skipped}),
                    "application/json")

            # ---- the accounts, and the fetcher's side of the conversation --
            # /social saves what the cockpit configured. It refuses nothing and
            # validates by MERGING BY ID against the defaults, so an unknown key
            # or an unknown platform is dropped rather than stored.
            if self.path.split("?")[0] == "/social":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                if not isinstance(body, dict):
                    return self._send(400, b"not an object", "text/plain")
                return self._send(200, json.dumps(
                    {"ok": True, "social": bridge.social.save(body)}),
                    "application/json")

            # FETCH NOW. It stamps a request; it does not start anything. See
            # Social's docstring -- a local web server that spawns processes
            # because a page asked it to is a much larger thing than this one,
            # and the cockpit can tell you honestly whether anyone is listening.
            if self.path.split("?")[0] == "/social/fetch":
                return self._send(200, json.dumps(
                    {"ok": True, "requested_at": bridge.social.request()}),
                    "application/json")

            # The fetcher checking in on one source. This is the route that
            # makes "the selector matched nothing" a different answer from
            # "nobody said anything" -- `matched` is counted before dedup, so a
            # page that rendered 40 comments and added 0 is visibly not the same
            # as a selector that found 0 elements.
            # CONNECT. The cockpit asks; the fetcher goes and looks. Same
            # shape as FETCH NOW and for the same reason -- nothing here starts
            # a process, so the cockpit has to be able to say when nobody is
            # listening, and it can (see daemon_at).
            if self.path.split("?")[0] == "/social/connect":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                got = bridge.social.connect(str(body.get("id") or ""))
                if not got:
                    return self._send(404, json.dumps(
                        {"ok": False, "error": "no such source"}),
                        "application/json")
                return self._send(200, json.dumps(
                    {"ok": True, "connect": got}), "application/json")

            # The fetcher answering a connect. `handle` empty means it looked
            # and could not tell -- which still clears the request, so a lookup
            # that does not work is not retried forever.
            if self.path.split("?")[0] == "/social/connected":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                src = bridge.social.connected(
                    str(body.get("id") or ""),
                    str(body.get("handle") or "")[:120],
                    str(body.get("url") or "")[:500])
                return self._send(200, json.dumps(
                    {"ok": True, "source": src}), "application/json")

            if self.path.split("?")[0] == "/social/signin":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                got = bridge.social.signin(str(body.get("id") or ""))
                if not got:
                    return self._send(404, json.dumps(
                        {"ok": False, "error": "no such source"}),
                        "application/json")
                return self._send(200, json.dumps(
                    {"ok": True, "signin": got}), "application/json")

            if self.path.split("?")[0] == "/social/signed":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                bridge.social.signed(str(body.get("id") or ""))
                return self._send(200, json.dumps({"ok": True}),
                                  "application/json")

            if self.path.split("?")[0] == "/social/heartbeat":
                return self._send(200, json.dumps(
                    {"ok": True, "daemon_at": bridge.social.heartbeat()}),
                    "application/json")

            if self.path.split("?")[0] == "/social/status":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"bad body", "text/plain")
                sid = str(body.get("id") or "")
                if not sid:
                    return self._send(400, json.dumps(
                        {"ok": False, "error": "no id"}), "application/json")
                return self._send(200, json.dumps(
                    {"ok": True, "status": bridge.social.check_in(sid, body)}),
                    "application/json")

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
