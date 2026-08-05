"""RAVIO narrator — commentary built from what the harness already wrote.

Spec §11. The order of operations is non-negotiable:

    facts -> generate -> MODERATE -> (synthesise) -> prebuffer -> play

Never synthesise unreviewed text. Every AI-stream ban in the 2023 cohort was
text that reached audio, and Nothing, Forever's real defect was not a filter
that failed -- there was no filter, because they believed model-level safety
behaviour covered them, and it evaporated on failover to a different model.
So the gate lives here, outside any generator, and it runs identically no
matter which backend produced the line.

THE DEFAULT BACKEND CALLS NO MODEL AT ALL. amp already writes prose: every
rating carries a `why` ("no claim from this lane has ever been judged past
`spec`"), every review an `assessment`. Quoting what the harness wrote is more
truthful than paraphrasing it, needs no GPU, and cannot hallucinate. An LLM
backend is an ENHANCEMENT for connective tissue, never the source of fact.

§11.1: feed facts, not pixels. The narrator reads the journal and amp's state.
It never reads the rendering.
"""

import json
import re
import threading
import time
import urllib.error
import urllib.request
from collections import deque

# --- Voicebox ---------------------------------------------------------------
# https://github.com/jamiepine/voicebox -- MIT, local, and it PACKAGES the
# engines this spec had already settled on (Kokoro, Chatterbox, Qwen3-TTS)
# behind one HTTP surface, with voice cloning on top. That makes it strictly
# better than wiring an engine up directly: same models, one install, and the
# voice becomes a profile rather than a hardcoded checkpoint.
#
# NOT Meta's Voicebox, which was announced in 2023 and never released.
VOICEBOX_URL = "http://127.0.0.1:17493"
VOICEBOX_TIMEOUT = 25.0


def voicebox_speak(text, profile=None, timeout=VOICEBOX_TIMEOUT):
    """Synthesise one line. Returns (audio_bytes, content_type) or (None, why).

    Fail-soft by design: if Voicebox is not running the narration stays
    text-only and the stream keeps flying. A missing voice must never be able
    to stop the world -- §11 puts the caption first for exactly this reason.
    """
    body = {"text": text}
    if profile:
        body["profile"] = profile
    req = urllib.request.Request(
        VOICEBOX_URL + "/speak", method="POST",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "X-Voicebox-Client-Id": "ravio"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return fh.read(), fh.headers.get("Content-Type", "audio/wav")
    except Exception as exc:
        return None, repr(exc)


def voicebox_listen(raw, content_type="application/octet-stream", timeout=120.0):
    """Transcribe recorded audio. Returns (dict, None) or (None, why).

    `POST /listen` is not part of jamiepine/voicebox's surface -- it is an
    addition made by `tools/voicebox_server.py`, which implements the rest of
    that contract. A real Voicebox install will 404 here, and the cockpit is
    written to treat that as "no ear", not as an error: the mic button
    disappears and typing still works.

    The timeout is long because the first call downloads a model. Nothing here
    holds a lock; a slow transcription must not stall the road.
    """
    req = urllib.request.Request(
        VOICEBOX_URL + "/listen", method="POST", data=raw,
        headers={"Content-Type": content_type,
                 "X-Voicebox-Client-Id": "ravio"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return json.loads(fh.read().decode("utf-8")), None
    except Exception as exc:
        return None, repr(exc)


def voicebox_profiles(timeout=4.0):
    """Voice profiles, or None when Voicebox is not reachable."""
    try:
        with urllib.request.urlopen(
                VOICEBOX_URL + "/profiles", timeout=timeout) as fh:
            return json.loads(fh.read().decode("utf-8"))
    except Exception:
        return None

NARRATOR_VERSION = "ravio.narrator.v1"

# --- how a name is SAID, which is not how it is written ---------------------
# This repository names things for the eye. `TRAAVIIS` reads fine on a sign and
# a synthesiser has no idea it is a person's name with the vowels stretched --
# it either spells it out or attacks the double A. Same for every ALL-CAPS lane
# and every dotted domain.
#
# The transform runs on the way to the SYNTHESISER ONLY. The caption keeps the
# real name, because the caption is what makes the claim and the name on the
# sign has to match the name in the graph. Sound is a rendering; spelling is
# the record.
#
# It also lives here rather than in the voice server, so that swapping in a
# real Voicebox does not take the pronunciations with it.
SPOKEN = {
    # Said "Sivart" -- Travis backwards, which is what the lane is named for.
    # The written form never changes: the sign, the graph and the caption all
    # still say TRAAVIIS, and only the ear gets this.
    "TRAAVIIS": "Sivart",
    "RAVIO": "Ravio",
    "TRVM": "T R V M",              # no vowels: an initialism, spell it
    "WRL": "W R L",
    "WRLM": "W R L M",
    "KAG": "K A G",
    "amp": "amp",                   # already a word; keep it out of the caps rule
}

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_CAPS = re.compile(r"\b[A-Z][A-Z0-9]{1,}\b")
# Only real TLDs. `systems` was in here and ate the second half of
# `WebHost.Systems`, which is a product name and not a domain.
_TLD = re.compile(r"\.(com|org|net|io|dev)\b", re.I)
# A dot BETWEEN LETTERS joins an identifier and is said as a pause, not as
# the word "dot". Digits are excluded so 0.60 stays a number.
_DOTJOIN = re.compile(r"(?<=[A-Za-z])\.(?=[A-Za-z])")
_VOWEL = re.compile(r"[AEIOUY]")


def _say_word(w):
    """One ALL-CAPS token, spoken.

    A word with vowels is a word -- title-case it so it is pronounced rather
    than shouted or spelled. A word without them is an initialism, and letters
    are the only honest reading.
    """
    if w in SPOKEN:
        return SPOKEN[w]
    if len(w) <= 4 and not _VOWEL.search(w):
        return " ".join(w)
    return w.title()


def spoken(text):
    """Rewrite a line for the ear. Never for the record."""
    if not text:
        return text
    # amp writes "1 document(s)" because it does not know the count in advance.
    # A synthesiser reads the parentheses out loud.
    text = re.sub(r"\(s\)", "s", text)
    for k, v in SPOKEN.items():
        text = re.sub(r"\b%s\b" % re.escape(k), v, text)
    text = _TLD.sub("", text)             # "agentelic.com" -> "agentelic"
    text = _DOTJOIN.sub(" ", text)        # "WebHost.Systems" -> "WebHost Systems"
    text = _CAMEL.sub(" ", text)          # AmpersandBoxDesign -> Ampersand Box Design
    text = _CAPS.sub(lambda m: _say_word(m.group(0)), text)
    # Identifiers are written with separators and said without them. `.` is
    # excluded on purpose: it still has to end a sentence.
    text = text.replace("_", " ").replace("-", " ")
    return re.sub(r"\s{2,}", " ", text).strip()

# --- moderation ------------------------------------------------------------
# Gate 1: a local deny-list, always on, no network, no key. Gate 2 (OpenAI's
# free moderation endpoint) is specced but not wired -- it needs a key and this
# machine may be offline, and a gate that silently no-ops is worse than none.
#
# The narrator talks about THIS REPOSITORY. YouTube's inauthentic-content policy
# makes "AI personas delivering information on sensitive topics" -- health,
# legal, finance, politics -- a flat channel-level disqualification, so those
# are refused outright rather than filtered word by word.
DENY_TOPICS = re.compile(
    r"\b(diagnos|symptom|medication|dosage|prescri|therapy|cancer|covid"
    r"|lawsuit|attorney|legal advice|liable|sue[sd]?\b"
    r"|invest|stock|crypto|token price|portfolio|financial advice"
    r"|election|senator|president|democrat|republican|vote for)\w*",
    re.I)

DENY_ABUSE = re.compile(
    r"\b(kill|murder|rape|nazi|holocaust|slur|suicide|bomb|explosive"
    r"|hate\s+\w+\s+people)\w*", re.I)

# A finding of the same class as the above: secrets must never be spoken. The
# journal carries file paths and headlines, and a path can contain a token.
DENY_SECRET = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN|"
    r"[A-Za-z0-9+/]{40,}={0,2}$|\.token\b|\.credentials\b|api[_-]?key)", re.I)


class Verdict:
    """Why a line was refused. Named, because §11 says SHOW the filter firing."""

    def __init__(self, ok, reason=None, gate=None):
        self.ok, self.reason, self.gate = ok, reason, gate

    def __repr__(self):
        return "Verdict(ok=%r, gate=%r, reason=%r)" % (
            self.ok, self.gate, self.reason)


def moderate(text):
    """Return a Verdict. Pure; no I/O; identical for every backend."""
    if not text or not text.strip():
        return Verdict(False, "empty", "sanity")
    if len(text) > 400:
        return Verdict(False, "over 400 chars", "sanity")
    for rx, gate in ((DENY_SECRET, "secret"),
                     (DENY_ABUSE, "abuse"),
                     (DENY_TOPICS, "sensitive-topic")):
        m = rx.search(text)
        if m:
            # The reason names WHY the gate fired, because a filter you cannot
            # explain is a filter nobody will trust. But NEVER echo the match
            # for the secret gate -- that would write the first 32 characters
            # of a live token into a log that is displayed on screen, which is
            # the exact leak the gate exists to prevent. Report only its shape.
            if gate == "secret":
                return Verdict(False, "matched a credential pattern (%d chars, "
                                      "not recorded)" % len(m.group(0)), gate)
            return Verdict(False, "matched %r" % m.group(0)[:32], gate)
    return Verdict(True)


# --- the fact source -------------------------------------------------------
# One journal row (plus the world around it) becomes at most one line. Every
# sentence is either amp's own prose or a statement of a number this process
# read. Nothing is invented -- invariant 3.

RUNG_PHRASE = {
    None: "with no evidence position on record",
    "unrecorded": "with no evidence position on record",
    "spec": "at spec — written down, not yet in the tree",
    "in_tree": "at in_tree — the code exists",
    "live_local": "at live_local — it runs on this machine",
    "live_deployed": "at live_deployed — it runs somewhere real",
    "external": "at external — somebody outside used it",
}

KIND_PHRASE = {
    "board": "the board moved",
    "goal": "a goal file changed",
    "direction": "a direction record changed",
    "ruling": "a ruling landed",
    "report": "a report was published",
    "consult": "an escalation thread moved",
    "config": "configuration changed",
    "note": "a note was added",
    "state": "state moved",
}


def place(row):
    """Where a milepost happened, in words. None when it truly has no home.

    A lane row names its lane; a row with only a workspace names the district.
    Both are more use to a listener than the milepost number, and one of the
    two is almost always present.
    """
    lane, ws = row.get("lane"), row.get("workspace")
    if lane and ws:
        return "%s, in %s" % (lane, ws)
    if lane:
        return lane
    if ws:
        return "the %s district" % ws
    return None


def line_for(row, world):
    """The commentary line for one milepost, or None to stay quiet.

    Silence over music is fine (§11.3); filler is not. Returning None is a
    legitimate and frequent outcome.
    """
    kind = row.get("kind")
    lane = row.get("lane")
    m = row.get("m")

    if kind == "quiet":
        # A quiet milepost is a fact about now. Speak it rarely and only when
        # it carries a rung -- otherwise it is "nothing happened" on repeat,
        # which is exactly the sameness that kills these streams.
        if m is None or m % 12 != 0:
            return None
        rung = row.get("rung")
        where = place(row)
        if where:
            return "Still on %s, %s." % (where, RUNG_PHRASE.get(rung, ""))
        return None

    what = KIND_PHRASE.get(kind, "something changed")
    detail = row.get("detail") or {}
    path = detail.get("path")
    tail = ""
    if path:
        # The file, without its dotfile leader or its extension. ".brief.json"
        # spoken literally is "dot brief dot json", which is three words of
        # punctuation for one word of meaning.
        stem = str(path).split("/")[-1].lstrip(".").rsplit(".", 1)[0]
        if stem:
            tail = " — %s" % stem
    # LEAD WITH WHERE, NOT WITH THE ODOMETER.
    #
    # This used to open "Mile 1,847: ..." on every line. The number is already
    # on the sign, on the dashboard and in the HUD -- reading it aloud spends
    # the only channel that cannot be skimmed on the one fact that is hardest
    # to miss. Worse, the lane was appended only when the row HAD a lane, and
    # most rows do not: they carry a workspace instead. So the spoken line
    # announced a number and then declined to say where it happened.
    where = place(row) or "the board"
    return "%s: %s%s." % (where[0].upper() + where[1:], what, tail)


def gauge_lines(world):
    """Every gauge's `why`, as its own line. amp wrote these; we only quote.

    Returns a LIST, not a single best. An earlier version picked one "best"
    gauge every time, which meant the same sentence forever -- and once repeat
    suppression is in place, that degrades to permanent silence instead of
    permanent repetition. Neither is right: there are seven genuinely different
    true statements available per lane, and the narrator should work through
    them rather than pick a favourite.

    Unrecorded gauges sort FIRST: an absence is more interesting than a number,
    and saying it out loud is invariant 6 spoken.
    """
    gauges = (world or {}).get("gauges") or {}
    lane = ((world or {}).get("car") or {}).get("lane") or "this lane"
    out = []
    for name, g in gauges.items():
        if not isinstance(g, dict):
            continue
        why = g.get("why")
        if not why:
            continue
        val = g.get("value")
        rank = 0 if val is None else 1
        if val is None:
            text = "On %s, %s is unrecorded: %s." % (lane, name, why)
        else:
            bar = g.get("bar")
            against = ""
            if isinstance(bar, (int, float)):
                against = " against a bar of %.2f" % bar
            text = "On %s, %s reads %.2f%s — %s." % (
                lane, name, val, against, why)
        out.append((rank, text))
    out.sort(key=lambda t: t[0])
    return [t[1] for t in out]


# --- the queue -------------------------------------------------------------

class Utterance:
    def __init__(self, text, priority, ttl, gen, source):
        self.text = text
        self.priority = priority
        self.ttl = ttl
        self.gen = gen
        self.source = source
        self.born = time.time()

    def expired(self):
        return time.time() - self.born > self.ttl

    def as_dict(self):
        return {"text": self.text, "priority": self.priority,
                "source": self.source, "gen": self.gen,
                "age": round(time.time() - self.born, 1)}


class Narrator:
    """Priority queue with TTL, a generation counter, and a visible filter log.

    The generation counter is what stops the narrator talking over itself: on
    preempt the generation is bumped and every arriving item with a stale
    generation is dropped, INCLUDING ones already in flight. Without that last
    part you get the classic bug -- you cancelled, three chunks were already on
    the wire, they play over the new utterance.
    """

    def __init__(self, lookahead=8):
        self.lock = threading.Lock()
        self.queue = []                     # [Utterance], kept sorted
        self.spoken = deque(maxlen=200)
        self.filtered = deque(maxlen=50)    # §11: SHOW the filter firing
        self.gen = 0
        self.lookahead = lookahead
        self.seen = set()                   # mileposts already narrated
        self.recent = deque(maxlen=24)      # verbatim lines, for repeat suppression
        self.stats = {"offered": 0, "queued": 0, "refused": 0, "spoken": 0,
                      "dropped_stale": 0, "expired": 0,
                      "suppressed_repeat": 0}

    def bump_generation(self):
        with self.lock:
            self.gen += 1
            self.queue.clear()
            return self.gen

    def offer(self, text, *, priority=5, ttl=90.0, source="journal"):
        """Moderate, then queue. Refusal is RECORDED, never silent."""
        self.stats["offered"] += 1
        # Say nothing rather than say the same thing again. Observed live: six
        # consecutive "Still on TRAAVIIS, with no evidence position on record."
        # Every sentence was TRUE, and the result was unwatchable -- the exact
        # sameness that took Nothing, Forever from ~20k concurrent viewers to
        # single digits. Invariant 3 forbids inventing variety to fill quiet,
        # so the only honest remedy is silence. Silence over music is fine;
        # repetition is not.
        with self.lock:
            if text in self.recent:
                self.stats["suppressed_repeat"] += 1
                return Verdict(False, "identical to a recent line", "repeat")
        v = moderate(text)
        if not v.ok:
            self.stats["refused"] += 1
            with self.lock:
                self.filtered.append({
                    "at": time.strftime("%H:%M:%S"), "gate": v.gate,
                    "reason": v.reason, "source": source,
                    # the text is NOT stored verbatim: a refused line is
                    # exactly the thing not to write down somewhere it might
                    # later be displayed by accident.
                    "chars": len(text or ""),
                })
            return v
        with self.lock:
            if len(self.queue) >= self.lookahead:
                return Verdict(False, "lookahead full", "backpressure")
            self.queue.append(Utterance(text, priority, ttl, self.gen, source))
            self.queue.sort(key=lambda u: (-u.priority, u.born))
            self.recent.append(text)
            self.stats["queued"] += 1
        return v

    def take(self):
        """Next line to speak, or None. Drops stale generations and expiries."""
        with self.lock:
            while self.queue:
                u = self.queue.pop(0)
                if u.gen != self.gen:
                    self.stats["dropped_stale"] += 1
                    continue
                if u.expired():
                    self.stats["expired"] += 1
                    continue
                self.stats["spoken"] += 1
                self.spoken.append({"at": time.strftime("%H:%M:%S"),
                                    "text": u.text, "source": u.source})
                return u
            return None

    def feed(self, world):
        """Turn a world payload into offers. Idempotent per milepost."""
        if not world:
            return
        rows = world.get("mileposts") or []
        for row in rows:
            m = row.get("m")
            if m is None or m in self.seen:
                continue
            self.seen.add(m)
            text = line_for(row, world)
            if text:
                pri = 8 if row.get("kind") in ("ruling", "report") else 5
                self.offer(text, priority=pri, source="milepost:%s" % m)
        # Connective tissue only when there is room -- never to fill silence.
        # Offer every gauge line and let repeat suppression decide: an unseen
        # one gets queued, an already-said one is refused. When all seven have
        # been said and nothing has changed, the narrator goes QUIET, which is
        # the correct outcome and the one the queue must be allowed to reach.
        with self.lock:
            room = len(self.queue) < 2
        if room:
            for text in gauge_lines(world):
                if self.offer(text, priority=2, ttl=240.0, source="gauge").ok:
                    break

    def view(self, limit=12):
        with self.lock:
            return {
                "version": NARRATOR_VERSION,
                "generation": self.gen,
                "queued": [u.as_dict() for u in self.queue],
                "spoken": list(self.spoken)[-limit:][::-1],
                "filtered": list(self.filtered)[-8:][::-1],
                "stats": dict(self.stats),
            }
