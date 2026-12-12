"""Hard LinkedIn activity budget shared by every LinkedIn script.

Call take(kind) BEFORE each LinkedIn page load or action. It refuses (exit code 9) when a daily or
weekly cap would be exceeded, while a lock file exists, or before the cool-down date. It also waits
a random gap since the previous action, so actions never come in bursts.

Call check_page(page) after each load: if LinkedIn shows a login wall, a checkpoint or an
"unusual activity" notice, it writes the lock file and stops. Only the user removes the lock.

Log: data/outreach/li_budget.jsonl (git-ignored). Usage report: python outreach/li_budget.py
"""
import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "outreach" / "li_budget.jsonl"
LOCK = ROOT / "data" / "outreach" / "li_LOCKED.txt"

# Conservative caps, set after LinkedIn's "unusual activity / too much profile data" warning (12/12/2026).
DAILY = {"page": 40, "profile": 15, "invite": 10, "message": 8}
WEEKLY = {"page": 200, "profile": 60, "invite": 50, "message": 40}
GAP_SECONDS = (60, 150)            # random wait between two actions of any kind
COOLDOWN_UNTIL = dt.date(2026, 12, 14)   # no LinkedIn automation at all before this date

BAD_PAGE = re.compile(r"activit[ée] inhabituelle|unusual activity|grand nombre de donn[ée]es|large amount of .*data|"
                      r"limite hebdomadaire|weekly invitation limit|restreint|restricted|captcha|v[ée]rification de s[ée]curit[ée]|security verification", re.I)


def _events():
    if not LOG.exists():
        return []
    out = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def usage(now=None):
    now = now or dt.datetime.now()
    ev = _events()
    day = {k: 0 for k in DAILY}
    week = {k: 0 for k in WEEKLY}
    last = None
    for e in ev:
        t = dt.datetime.fromisoformat(e["t"])
        k = e["kind"]
        if t.date() == now.date():
            day[k] = day.get(k, 0) + 1
        if now - t < dt.timedelta(days=7):
            week[k] = week.get(k, 0) + 1
        last = t if last is None or t > last else last
    return day, week, last


def _refuse(msg):
    print("BUDGET STOP:", msg, flush=True)
    sys.exit(9)


def take(kind, wait=True):
    """Reserve one action of `kind` (page|profile|invite|message). A profile view or an action also counts as a page."""
    if kind not in DAILY:
        raise ValueError(kind)
    if LOCK.exists():
        _refuse(f"lock file present ({LOCK.name}): {LOCK.read_text(encoding='utf-8').strip()[:200]}")
    now = dt.datetime.now()
    if now.date() < COOLDOWN_UNTIL:
        _refuse(f"cool-down until {COOLDOWN_UNTIL} after LinkedIn's warning")
    day, week, last = usage(now)
    kinds = {kind, "page"}
    for k in kinds:
        if day.get(k, 0) + 1 > DAILY[k]:
            _refuse(f"daily cap reached for {k}: {day.get(k, 0)}/{DAILY[k]}")
        if week.get(k, 0) + 1 > WEEKLY[k]:
            _refuse(f"weekly cap reached for {k}: {week.get(k, 0)}/{WEEKLY[k]}")
    if wait and last is not None:
        gap = random.uniform(*GAP_SECONDS)
        rest = gap - (now - last).total_seconds()
        if rest > 0:
            time.sleep(rest)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        stamp = dt.datetime.now().isoformat(timespec="seconds")
        for k in sorted(kinds):
            fh.write(json.dumps({"t": stamp, "kind": k}) + "\n")


def check_page(page):
    """Stop and lock everything if LinkedIn shows a login wall, a checkpoint or a warning."""
    url = page.url
    try:
        body = page.locator("body").inner_text(timeout=10000)[:3000]
    except Exception:
        body = ""
    reason = None
    if re.search(r"/(authwall|login|checkpoint|uas/login)", url):
        reason = f"login wall / checkpoint at {url[:120]}"
    elif BAD_PAGE.search(body):
        reason = "warning text on page: " + BAD_PAGE.search(body).group(0)
    if reason:
        LOCK.parent.mkdir(parents=True, exist_ok=True)
        LOCK.write_text(f"{dt.datetime.now().isoformat(timespec='seconds')} {reason}\n"
                        "Delete this file only after the user has checked the LinkedIn account.\n", encoding="utf-8")
        _refuse(reason + " -> locked")


if __name__ == "__main__":
    d, w, last = usage()
    print("locked:", LOCK.exists(), "| cool-down until:", COOLDOWN_UNTIL, "| last action:", last)
    for k in DAILY:
        print(f"  {k:8s} today {d.get(k, 0):3d}/{DAILY[k]:<3d}  7 days {w.get(k, 0):3d}/{WEEKLY[k]}")
