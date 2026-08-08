#!/usr/bin/env python3
"""Read each configured social page in a real browser; put what it says on the wall.

Travis chose browser automation over the platforms' APIs for every service, so
this is what that decision looks like when it is built. It drives `agent-browser`
-- the tool this repo already uses for every other browser job -- against a
Chrome profile that YOU signed into by hand, once. Nothing here handles a
password, a token or a cookie; it opens a page you are already logged into and
reads what is rendered.

    tools/social_fetch.py --once     # one pass over every enabled source
    tools/social_fetch.py            # stay up; honour each source's interval

WHAT THIS CAN AND CANNOT PROMISE
--------------------------------
It can promise that what reaches the wall is what the page actually showed, and
that a row is never added twice (`origin|id`, deduplicated by the bridge).

It cannot promise the selectors. All three sites rewrite their markup without
notice, so the selectors are CONFIG -- editable in the cockpit's ACCOUNTS tab --
and every pass reports `matched` (elements the item selector found, counted
BEFORE dedup) separately from `added`. Those two numbers are what tell a quiet
night apart from a broken selector, and collapsing them into "0 new" is the one
mistake that would make this instrument lie. A pass that matches nothing says so
in the cockpit, loudly, with the selector it used.

It also cannot promise the accounts survive it. Reading your own pages in your
own browser is a different thing from a headless scraper hammering an endpoint,
but it is still automation against services whose terms do not invite it. Use a
profile you can afford to lose, and do not point it at the account that carries
the broadcast.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

# The bridge's address, rebound once by main(). A module global rather than a
# parameter threaded through six functions for the same reason dash.js holds the
# deck's rise as module state: it is one value for the whole run, and a copy is
# a place for it to disagree with itself.
BRIDGE = "http://127.0.0.1:8890"
TIMEOUT = 60


def _set_bridge(url):
    global BRIDGE
    BRIDGE = url.rstrip("/")


def _set_profile(name):
    global PROFILE
    if name:
        PROFILE = str(name)


# ---------------------------------------------------------------------------
# the bridge

def get(path):
    with urllib.request.urlopen(BRIDGE + path, timeout=TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


def post(path, body):
    req = urllib.request.Request(
        BRIDGE + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


# ---------------------------------------------------------------------------
# the browser

# ITS OWN BROWSER, and this is not a nicety. agent-browser keeps one session
# per profile, so a fetcher running on the default profile navigates the SAME
# window anybody else is using -- measured the hard way: a fetch pass yanked the
# cockpit out from under a live session mid-test. `--profile` gives it a
# persistent directory of its own, which is also where the logins live, and
# `--session-name` keeps its daemon separate.
#
# The profile is a NAME OR A PATH the operator chose. RAVIO never touches what
# is inside it -- that directory is where Chrome keeps the sessions you signed
# into by hand, and the whole point is that this program cannot read them.
# A PATH, not a name. `--profile <name>` means one of Chrome's own existing
# profiles and fails if there is no such profile; `--profile <path>` creates a
# persistent directory of its own, which is what a purpose-built automation
# login wants.
PROFILE = str(pathlib.Path.home() / ".cache" / "ravio-social-profile")
CDP = None

# MEASURED, AND IT IS A REAL LIMIT: agent-browser runs ONE browser per machine.
# If any session is already up, `--profile` is ignored and the call drives THAT
# browser -- so a fetch pass will navigate whatever window somebody is using,
# and worse, it will read whatever account THAT browser is logged into. Verified
# directly: two calls with different profiles landed in one session.
#
# It prints a warning when it does this ("--profile ignored: daemon already
# running") and **that warning is not reliable** -- measured: a call against a
# foreign profile went through without it. So the warning is not the test. The
# test is a FACT: which --user-data-dir do the running browsers actually have?
#
# `--cdp PORT` is the way out for anyone who wants real isolation: point it at a
# Chrome started separately with its own --remote-debugging-port and
# --user-data-dir, and nothing is shared.
SHARED_WARN = "--profile ignored"


# WORK IN A TAB OF OUR OWN when we are attached to somebody's real browser.
# On CDP the browser is the one the operator is USING -- every login is there,
# which is the whole point, and so is whatever they were reading. Navigating
# their active tab every ten minutes to a page they did not ask for is not a
# trade worth making for a comment count, so each read opens a tab, works in
# it, and closes it.
#
# On our own profile there is nobody to disturb and the extra two calls buy
# nothing, so this is only done on CDP.
def open_page(url, timeout=90):
    if not CDP:
        return ab("open", url, timeout=timeout)
    ab("tab", "new", timeout=30)
    return ab("open", url, timeout=timeout)


def close_page():
    if CDP:
        ab("tab", "close", timeout=30)


def cdp_alive():
    """Is a browser really listening on the configured port?

    MEASURED, AND IT IS WHY THIS EXISTS: with nothing on the port, agent-browser
    does not fail -- it falls back to AUTO-LAUNCHING a browser of its own. The
    fetch then runs perfectly happily in a browser the operator has never seen,
    reports "the item selector matched nothing" about a page it was signed out
    of, and every one of those words is false about the browser they think they
    configured. An instrument that answers from the wrong instrument is worse
    than one that refuses.

    So the port is proved before it is used, with CDP's own version endpoint.
    """
    return True if not CDP else cdp_alive_at(CDP)


# BOTH WAYS CHROME REFUSES THIS, because the operator hit each in turn and
# neither is guessable from the outside:
#   * an instance already running -> "Opening in existing browser session.",
#     the flag is dropped silently and an ordinary window appears;
#   * the DEFAULT profile -> "DevTools remote debugging requires a non-default
#     data directory." Chrome will not expose a port on the profile that holds
#     your logins, on purpose, because an open port can read its cookies.
# Which means a port can only ever be opened on a profile that is NOT the one
# you are signed into -- so the port is for watching the fetcher work, and
# SIGN IN is how the logins get there.
CDP_DEAD = ("nothing is listening on CDP port %s. Chrome refuses a debugging "
            "port on the DEFAULT profile (\"requires a non-default data "
            "directory\"), and silently drops the flag entirely if an instance "
            "is already running. Start one with "
            "`--remote-debugging-port=%s --user-data-dir=$HOME/.cache/"
            "ravio-social-profile`, or clear the port in ACCOUNTS and use "
            "SIGN IN instead.")


# THE BINARY THAT OWNS THE PROFILE. agent-browser ships its own Chrome and uses
# it for every launch, so the profile is written by THAT build -- and opening it
# with the system Chrome is a DOWNGRADE. Measured: agent-browser's 147 created
# the profile, `google-chrome-stable` (142) opened it, reset the quota database
# and died with SIGTRAP after the port was already listening. Alternating the
# two builds on one --user-data-dir will keep doing that.
#
# So there is one command for this, and it uses the same binary the fetcher
# does. Falls back to whatever `chrome` is on PATH only if the bundled one is
# missing, and says which it picked -- a silent fallback here is the exact bug
# it exists to prevent.
def bundled_chrome():
    root = pathlib.Path.home() / ".agent-browser" / "browsers"
    picks = sorted(root.glob("chrome-*/chrome")) if root.is_dir() else []
    if picks:
        return str(picks[-1])
    for name in ("google-chrome-stable", "chromium", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def profile_owner():
    """PIDs of live Chromes on our profile. Empty means the profile is free."""
    try:
        out = subprocess.run(["pgrep", "-af", "user-data-dir=" + PROFILE],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [ln.split()[0] for ln in out.splitlines()
            if "user-data-dir=" + PROFILE in ln and "pgrep" not in ln]


def clear_stale_lock():
    """Remove a SingletonLock whose owning process is gone.

    Chrome that dies on a signal does not clean up: measured, a SIGTRAP left
    `SingletonLock -> PX13-2448741` behind and every launch after it aborted
    with "File exists (17). Aborting now to avoid profile corruption." -- a
    dead end with no way out that does not involve knowing to delete files in
    a profile directory.
    
    The lock names host-pid, so staleness is CHECKABLE rather than assumed, and
    nothing is removed while the owner is alive. That check is the whole reason
    this is safe to do automatically.
    """
    lock = pathlib.Path(PROFILE) / "SingletonLock"
    try:
        target = os.readlink(lock)
    except OSError:
        return
    host, _, pid = target.rpartition("-")
    if host != socket.gethostname() or not pid.isdigit():
        return                      # another machine's lock: not ours to judge
    try:
        os.kill(int(pid), 0)
        return                      # alive
    except ProcessLookupError:
        pass
    except OSError:
        return                      # exists but not ours: leave it
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        try:
            (pathlib.Path(PROFILE) / name).unlink()
        except OSError:
            pass
    print("[social] cleared a stale lock left by pid %s (that process is gone)"
          % pid, flush=True)


def launch_browser(port):
    """Start a Chrome on our profile with a debugging port, and stay out of it."""
    exe = bundled_chrome()
    if not exe:
        print("no Chrome found to launch", file=sys.stderr)
        return 2
    # NOT browser_state(): that short-circuits to "ours" the moment a port is
    # configured, which is exactly when this runs -- so it reported a browser
    # that was not there. Ask the two questions that actually matter.
    if cdp_alive_at(port):
        print("[social] something is already listening on port %d — that is "
              "your browser, nothing to do." % port)
        return 0
    if profile_owner():
        print("[social] a browser is already on that profile — close it first "
              "(`agent-browser close --all`), or Chrome will refuse with "
              "\"SingletonLock: File exists\".", file=sys.stderr)
        return 2
    clear_stale_lock()
    print("[social] launching %s\n         profile %s\n         port %d"
          % (exe, PROFILE, port), flush=True)
    subprocess.Popen([exe, "--remote-debugging-port=%d" % port,
                      "--user-data-dir=" + PROFILE,
                      "--no-first-run", "--no-default-browser-check"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    for _ in range(20):
        time.sleep(1)
        if cdp_alive_at(port):
            print("[social] up on port %d — put %d in ACCOUNTS if it is not "
                  "there already" % (port, port), flush=True)
            return 0
    print("[social] the port never came up", file=sys.stderr)
    return 1


def cdp_alive_at(port):
    try:
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/json/version" % port, timeout=3) as r:
            json.loads(r.read() or b"{}")
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def browser_state():
    """'none' | 'ours' | 'foreign' -- whose browser is up, as a fact.

    'none'    nothing running; our next call starts one on our own profile.
    'ours'    a browser is up on PROFILE. Fine to use. It may ALSO have somebody
              looking at it -- that is undetectable from here, and is the
              limitation the README states rather than pretends away.
    'foreign' a browser is up on some other profile. Refuse: `--profile` would
              be ignored, so we would drive that window and read whatever it is
              signed into, which is not evidence about the configured account.
    """
    if CDP:
        return "ours"                      # our own Chrome, by construction
    try:
        out = subprocess.run(["pgrep", "-af", "agent-browser/browsers"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "foreign"                   # cannot tell: assume the worst
    dirs = set(re.findall(r"--user-data-dir=(\S+)", out))
    if not dirs:
        return "none"
    return "ours" if PROFILE in dirs else "foreign"


def ab(*args, timeout=TIMEOUT):
    """One agent-browser call. Returns (ok, stdout, shared)."""
    pre = ["--cdp", str(CDP)] if CDP else ["--profile", PROFILE]
    p = subprocess.run(["agent-browser", *pre, "--session-name", "ravio-social",
                        *args],
                       capture_output=True, text=True, timeout=timeout)
    # THE VALUE AND THE WARNING COME BACK SEPARATELY. Folding stderr into the
    # returned text put agent-browser's banner around the JSON the page
    # returned, and `eval` results stopped parsing -- a page that was read
    # perfectly well reported as "unreadable answer". The warning is a fact
    # about the RUN; the stdout is the answer.
    out, err = (p.stdout or "").strip(), (p.stderr or "").strip()
    return p.returncode == 0, (out or err), (SHARED_WARN in (out + err))


# The extractor, run INSIDE the page. It is one script for all three services
# because the shape of "a list of messages, each with an author, a body and a
# permalink" is the same everywhere -- only the selectors differ, and those come
# from the config.
#
# The ID is the hard part and it is worth stating why it is done this way:
#   * A permalink is the only identifier any of these pages actually exposes,
#     so it is preferred wherever one exists.
#   * Where there is none (Twitch chat), the fallback is a hash of
#     author + text. That is genuinely lossy -- somebody who says "lol" twice
#     is one row -- and it is still the right trade, because the alternative is
#     an un-deduplicable row that comes back on every pass forever.
# Both cases are reported, so the cockpit can say which one a source is using.
EXTRACT = r"""
(() => {
  const S = __SEL__;
  const items = [...document.querySelectorAll(S.item)];
  const txt = (el, sel) => {
    const n = sel ? el.querySelector(sel) : null;
    return (n ? n.innerText : '').trim().replace(/\s+\n/g, '\n');
  };
  const hash = s => { let h = 5381; for (let i = 0; i < s.length; i++)
    h = ((h * 33) ^ s.charCodeAt(i)) >>> 0; return 'h' + h.toString(36); };
  let byLink = 0, byHash = 0;
  const rows = items.map(el => {
    const author = txt(el, S.author);
    const text = txt(el, S.text);
    if (!text) return null;
    const a = S.link ? el.querySelector(S.link) : null;
    const href = a && a.getAttribute('href');
    let id;
    if (href) { id = href.split('?')[0]; byLink++; }
    else { id = hash(author + '\u241F' + text); byHash++; }
    const t = el.querySelector('time');
    return { id, author: author || '—', text,
             url: href ? new URL(href, location.href).href : null,
             said_at: t ? (t.getAttribute('datetime') || null) : null };
  }).filter(Boolean);
  return JSON.stringify({ matched: items.length, byLink, byHash, rows });
})()
"""


# WHO AM I, asked of a browser that already knows. This is what stands in for
# an OAuth "connect" button, and it is a better fit than one would be: the
# fetcher does not use tokens -- it drives a signed-in browser -- so a token
# obtained at real cost (a registered developer app per platform, a client
# secret on disk, and a paid tier on X) would exist purely to learn one string
# that this browser can simply be asked for.
#
# Two ways to read it, and the second is the sturdier:
#   * `who.sel` -- an element on a page only you can see.
#   * no `who.sel` -- the address the page LANDED on. studio.youtube.com
#     redirects to /channel/<you> and dashboard.twitch.tv to /u/<you>, and a
#     redirect target is a fact about the account rather than a class name
#     somebody can rename between releases.
# Either way `who.re` pulls the handle out, and group 1 is the handle.
WHO_READ = r"""
(() => {
  const S = __SEL__;
  const el = S ? document.querySelector(S) : null;
  return JSON.stringify({
    href: location.href,
    text: el ? (el.innerText || '').trim() : null,
    found: !!el,
  });
})()
"""


def connect_source(src):
    """Open the service's own page and read the handle off it."""
    who = dict(src.get("who") or {})
    url = (who.get("url") or "").strip()
    if not url:
        return None, None, "no sign-in page configured for this service"
    if not cdp_alive():
        return None, None, CDP_DEAD % (CDP, CDP)
    if browser_state() == "foreign":
        return None, None, ("a browser is already running on a different "
                            "profile — this would read whoever THAT one is "
                            "signed in as. Run `agent-browser close` first.")

    ok, out, _ = open_page(url, timeout=90)
    if not ok:
        close_page()
        return None, None, "could not open the page: " + out[:200]
    time.sleep(4)

    ok, out, _ = ab("eval", WHO_READ.replace("__SEL__",
                                             json.dumps(who.get("sel") or "")),
                    timeout=60)
    if not ok:
        return None, None, "could not read the page: " + out[:200]
    try:
        got = json.loads(out)
        if isinstance(got, str):
            got = json.loads(got)
    except ValueError:
        return None, None, "unreadable answer from the page: " + out[:200]

    # SAY WHICH NOTHING, the same rule the fetch itself runs under. "Signed out"
    # and "the selector moved" are the same empty string and completely
    # different problems, and only one of them is fixed by signing in.
    hay = got.get("text") if who.get("sel") else got.get("href")
    if who.get("sel") and not got.get("found"):
        return None, None, ("the element that holds your handle was not on the "
                            "page — either you are signed out in this profile, "
                            "or the selector has moved: " + who["sel"])
    close_page()
    m = re.search(who.get("re") or "", hay or "")
    if not m:
        return None, None, ("read the page but could not find a handle in it. "
                            "Landed on %s — if that is a login screen, sign in "
                            "with --login first." % (got.get("href") or "?"))
    handle = m.group(1)
    watch = (who.get("watch") or "").replace("{handle}", handle)
    return handle, watch, None


def read_source(src):
    """Open one page and pull what it is showing. Returns a status dict."""
    url = (src.get("url") or "").strip()
    if not url:
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": "no page configured"}

    # ASKED BEFORE ANYTHING IS OPENED. Checking after the fact would already
    # have navigated the other window, which is most of the harm.
    if not cdp_alive():
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": CDP_DEAD % (CDP, CDP)}
    if browser_state() == "foreign":
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": "a browser is already running on a different profile, "
                         "and agent-browser shares one per machine — this fetch "
                         "would drive that window and read whatever it is "
                         "signed into. Run `agent-browser close` first, or give "
                         "the fetcher its own Chrome with --cdp."}
    ok, out, _ = open_page(url, timeout=90)
    if not ok:
        close_page()
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": "could not open the page: " + out[:200]}

    # These pages render their lists after the shell, and every one of them is a
    # single-page app -- so a read taken the instant `open` returns is a read of
    # an empty container. That is indistinguishable, in the numbers, from a
    # selector that no longer matches, which is exactly the confusion this whole
    # file is arranged to prevent. So: wait, then read.
    time.sleep(4)

    sel = dict(src.get("sel") or {})
    script = EXTRACT.replace("__SEL__", json.dumps(sel))
    ok, out, _ = ab("eval", script, timeout=90)
    close_page()
    if not ok:
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": "could not read the page: " + out[:200]}
    try:
        # agent-browser hands back the value JSON-encoded, and the script
        # already returned a JSON string -- so it arrives double-encoded.
        got = json.loads(out)
        if isinstance(got, str):
            got = json.loads(got)
    except ValueError:
        return {"matched": 0, "added": 0, "skipped": 0,
                "error": "unreadable answer from the page: " + out[:200]}

    rows = got.get("rows") or []
    matched = int(got.get("matched") or 0)
    if not matched:
        # SAY WHICH NOTHING. An empty list and a dead selector are the same row
        # count and completely different facts, and only one of them is worth
        # waking up for.
        return {"matched": 0, "added": 0, "skipped": 0, "error": None,
                "note": "the item selector matched nothing on the page — "
                        + (sel.get("item") or "(none set)")}

    payload = [{"origin": src["id"], "id": r["id"], "author": r["author"],
                "text": r["text"], "url": r.get("url"),
                "said_at": r.get("said_at"), "kind": "comment"}
               for r in rows]
    res = post("/wall/ingest", {"rows": payload})
    note = None
    if got.get("byHash"):
        note = ("%d of %d rows have no permalink and are keyed on their text — "
                "an identical repeat reads as the same message"
                % (got["byHash"], len(rows)))
    return {"matched": matched, "added": int(res.get("added") or 0),
            "skipped": int(res.get("skipped") or 0), "error": None,
            "note": note}


# ---------------------------------------------------------------------------

def do_connect(cfg, sid):
    """Answer one connect request. Always reports, success or not."""
    src = next((x for x in (cfg.get("sources") or []) if x["id"] == sid), None)
    if not src:
        return
    print("[social] connecting %s" % sid, flush=True)
    try:
        handle, watch, err = connect_source(src)
    except subprocess.TimeoutExpired:
        handle, watch, err = None, None, "the browser did not answer in time"
    try:
        # ALWAYS, including on failure -- the empty handle is what clears the
        # request. A connect that is never answered sits in the config and the
        # loop re-runs it every tick for the life of the process.
        post("/social/connected",
             {"id": sid, "handle": handle or "", "url": watch or ""})
        post("/social/status", {"id": sid, "matched": 0, "added": 0,
                                "skipped": 0, "error": err,
                                "note": None if err else
                                ("connected as %s — watching %s"
                                 % (handle, watch))})
    except (urllib.error.URLError, OSError) as e:
        print("[social] could not report: %s" % e, file=sys.stderr)
    print("[social]   %s" % (err or ("connected as %s" % handle)), flush=True)


def do_signin(cfg, sid):
    """Open the service's login page in OUR browser, then get out of the way.

    It reads nothing and reports nothing but "done" -- which is the whole
    difference from a connect. A human is about to type into this window, and
    the one thing this program must not do is be looking at it.
    """
    src = next((x for x in (cfg.get("sources") or []) if x["id"] == sid), None)
    if not src:
        return
    url = ((src.get("who") or {}).get("login") or "").strip()
    if not url:
        print("[social] no login page configured for %s" % sid, flush=True)
    elif not cdp_alive():
        print("[social] " + CDP_DEAD % (CDP, CDP), file=sys.stderr)
    elif browser_state() == "foreign":
        print("[social] REFUSED to open the login page: a browser is already "
              "running on a different profile, so you would sign in to the "
              "wrong one. Run `agent-browser close` first.", file=sys.stderr)
    else:
        ok, out, _ = ab("open", url, timeout=120)
        print("[social] opened %s — sign in there, then press CONNECT" % url
              if ok else "[social] could not open %s: %s" % (url, out[:160]),
              flush=True)
    try:
        # ALWAYS clear, success or not -- an unanswered request re-opens the
        # login page on every tick, on top of whatever is being typed into it.
        post("/social/signed", {"id": sid})
    except (urllib.error.URLError, OSError):
        pass


def pass_once(cfg, only=None, force=False, now=None):
    now = now or time.time()
    ran = 0
    for src in cfg.get("sources") or []:
        if only and src["id"] not in only:
            continue
        if not force and not src.get("enabled"):
            continue
        last = ((cfg.get("status") or {}).get(src["id"]) or {}).get("seen_at")
        if not force and last and now - last < max(60, int(src.get("every_s") or 600)):
            continue
        print("[social] reading %s" % src["id"], flush=True)
        try:
            st = read_source(src)
        except subprocess.TimeoutExpired:
            st = {"matched": 0, "added": 0, "skipped": 0,
                  "error": "the browser did not answer in time"}
        except (urllib.error.URLError, OSError) as e:
            st = {"matched": 0, "added": 0, "skipped": 0,
                  "error": "bridge unreachable: %s" % e}
        st["id"] = src["id"]
        try:
            post("/social/status", st)
        except (urllib.error.URLError, OSError) as e:
            print("[social] could not report: %s" % e, file=sys.stderr)
        print("[social]   matched=%s added=%s skipped=%s%s"
              % (st.get("matched"), st.get("added"), st.get("skipped"),
                 (" error=" + st["error"]) if st.get("error") else ""),
              flush=True)
        ran += 1
    return ran


def main(argv=None):
    ap = argparse.ArgumentParser(description="RAVIO social fetcher")
    ap.add_argument("--bridge", default=BRIDGE)
    ap.add_argument("--once", action="store_true",
                    help="one pass over every enabled source, then stop")
    ap.add_argument("--source", action="append",
                    help="only this source id (repeatable); implies --force")
    ap.add_argument("--force", action="store_true",
                    help="ignore both the enabled flag and the interval")
    ap.add_argument("--tick", type=int, default=30,
                    help="seconds between checks of the config (default 30)")
    ap.add_argument("--profile",
                    help="Chrome profile name or path to drive; defaults to "
                         "whatever the cockpit's ACCOUNTS tab has configured")
    ap.add_argument("--cdp", type=int, metavar="PORT",
                    help="drive a Chrome you started yourself, e.g. "
                         "`google-chrome-stable --remote-debugging-port=9223 "
                         "--user-data-dir=$HOME/.cache/ravio-social-profile`. This "
                         "is the only way to keep the fetcher off the browser "
                         "you are using -- agent-browser runs one daemon per "
                         "machine and shares it otherwise.")
    ap.add_argument("--browser", nargs="?", const=-1, type=int, metavar="PORT",
                    help="launch a Chrome on the fetcher's profile with a "
                         "debugging port and exit. Uses the SAME build "
                         "agent-browser does -- opening that profile with the "
                         "system Chrome is a version downgrade and crashes. "
                         "Defaults to the port set in ACCOUNTS.")
    ap.add_argument("--connect", metavar="ID",
                    help="read your handle for this source out of the "
                         "signed-in browser and point its watch page at you")
    ap.add_argument("--login", metavar="URL",
                    help="just open URL in the fetcher's own profile and stop, "
                         "so you can sign in by hand. Nothing is read or sent.")
    a = ap.parse_args(argv)

    _set_bridge(a.bridge)
    global CDP
    CDP = a.cdp
    try:
        cfg0 = get("/social.json")
        _set_profile(a.profile or cfg0.get("profile"))
        # THE COCKPIT CAN SET THIS TOO, and usually should: the operator is
        # already signed into their own Chrome, and a second profile nobody has
        # signed into is a fetcher that can only ever report "signed out".
        if CDP is None and cfg0.get("cdp"):
            CDP = int(cfg0["cdp"])
    except (urllib.error.URLError, OSError, ValueError) as e:
        print("bridge unreachable: %s" % e, file=sys.stderr)
        return 2

    if not shutil.which("agent-browser"):
        print("agent-browser is not on PATH — this fetcher IS a browser, so "
              "there is nothing it can do without one.", file=sys.stderr)
        return 2

    # THE SIGN-IN DOOR. There has to be one, because the profile the fetcher
    # drives is not the browser you have open -- so "log in first" is not an
    # instruction anybody can follow without a way to reach that profile. This
    # opens the page and stops: it reads nothing, sends nothing and posts
    # nothing, which is why it can be pointed at a login form safely.
    if a.browser is not None:
        port = a.browser if a.browser and a.browser > 0 else (CDP or 9223)
        return launch_browser(port)

    if a.login:
        if browser_state() == "foreign":
            # THE WORST FAILURE THIS PROGRAM HAS, so it is the one place that
            # refuses hardest: --profile is ignored when a daemon is already up,
            # so the login form would open in SOMEBODY ELSE'S browser, you would
            # sign in perfectly successfully, and the session would land in a
            # profile the fetcher never opens. Nothing would look wrong until
            # every fetch came back empty for a reason nothing reports.
            print("[social] REFUSED: a browser is already running on a "
                  "different profile, and agent-browser shares one per machine "
                  "— --profile would be ignored and you would sign in to the "
                  "wrong profile.\n"
                  "         Run `agent-browser close` first, or start a Chrome "
                  "of your own with --user-data-dir=%s and pass --cdp <port>."
                  % PROFILE, file=sys.stderr)
            return 2
        ok, out, _ = ab("open", a.login, timeout=120)
        print("[social] opened %s in profile '%s' — sign in there; the session "
              "persists in that profile." % (a.login, PROFILE)
              if ok else "[social] could not open: " + out)
        return 0 if ok else 1

    only = set(a.source or [])
    force = a.force or bool(only)

    if a.connect:
        cfg = get("/social.json")
        do_connect(cfg, a.connect)
        return 0

    if a.once:
        cfg = get("/social.json")
        want = cfg.get("connect") or {}
        if want.get("id"):
            do_connect(cfg, want["id"])
            cfg = get("/social.json")
        n = pass_once(cfg, only=only, force=force)
        if not n:
            # NOT SILENCE. "Nothing ran" has three causes and the operator
            # cannot tell them apart from an empty log.
            print("[social] nothing ran — no source is both enabled and due. "
                  "Use --force, or switch one on in the cockpit's ACCOUNTS tab.")
        return 0

    print("[social] watching %s — ctrl-c to stop" % BRIDGE, flush=True)
    while True:
        try:
            cfg = get("/social.json")
        except (urllib.error.URLError, OSError) as e:
            print("[social] bridge unreachable: %s" % e, file=sys.stderr)
            time.sleep(a.tick)
            continue
        # FETCH NOW from the cockpit. The bridge only stamps a request -- it
        # never starts anything -- so this is the half that makes that button
        # real, and the reason the cockpit can say "no fetcher is running".
        # THE PORT IS RE-READ EVERY TICK, not just at startup. It is set from
        # the cockpit's ACCOUNTS tab, so a fetcher that only looked once meant
        # typing a port changed nothing until somebody restarted the process --
        # and nothing said so. Measured: set 9223 in the panel, and the running
        # fetcher went on refusing on profile grounds as though the field did
        # not exist.
        if a.cdp is None:
            try:
                port = int(cfg.get("cdp") or 0)
            except (TypeError, ValueError):
                port = 0
            want_cdp = port if 1 <= port <= 65535 else None
            if want_cdp != CDP:
                CDP = want_cdp
                print("[social] now driving %s" % ("Chrome on CDP port %d"
                      % CDP if CDP else "its own profile at " + PROFILE),
                      flush=True)
                if CDP:
                    # LET GO OF THE PROFILE. A Chrome holds an exclusive
                    # SingletonLock on its --user-data-dir, so as long as our
                    # own browser is up on PROFILE, the operator cannot start
                    # one there themselves -- they get "Failed to create
                    # .../SingletonLock: File exists (17). Aborting now to
                    # avoid profile corruption." Reported exactly that way, and
                    # it was our window holding it.
                    #
                    # Once a port is configured we never launch our own again
                    # (every call goes through --cdp), so the one we already
                    # have is pure obstruction.
                    ab("close", "--all", timeout=30)
                    print("[social] closed my own browser so you can start one "
                          "on that profile yourself", flush=True)

        # EVERY TICK, whether or not anything was due. This is the only thing
        # the cockpit can honestly build "a fetcher is running" on: a loop
        # watching three sources on ten-minute intervals reports nothing for
        # most of its life, and a --once pass that exited still has a recent
        # check-in. See Social.heartbeat in bridge.py.
        try:
            post("/social/heartbeat", {})
        except (urllib.error.URLError, OSError):
            pass
        # CONNECT BEFORE FETCH, in the same tick. Connecting sets the watch
        # URL, so a fetch that ran first would read the OLD page and report a
        # result for a source the operator has just re-pointed.
        # SIGN IN BEFORE CONNECT, in the same tick: connecting reads a page
        # that only works once you are signed in, so running it first would
        # report "signed out" about a browser one tick from not being.
        wants = cfg.get("signin") or {}
        if wants.get("id"):
            do_signin(cfg, wants["id"])
            cfg = get("/social.json")
        want = cfg.get("connect") or {}
        if want.get("id"):
            do_connect(cfg, want["id"])
            cfg = get("/social.json")
        asked = bool(cfg.get("requested_at"))
        pass_once(cfg, only=only, force=force or asked)
        time.sleep(a.tick)


if __name__ == "__main__":
    sys.exit(main())
