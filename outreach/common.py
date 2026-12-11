"""Shared helpers for the outreach tools: settings, the LinkedIn tracker CSV and the bot-Chrome connection.

Every tool drives the SAME Chrome you started with start_chrome.bat (DevTools port, your own logins).
Settings come from the `outreach:` section of config.yaml; nothing personal is stored in code.
"""
import csv
import datetime
import os
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

for _s in (sys.stdout, sys.stderr):           # names/headlines contain emoji: never crash on Windows consoles
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def settings():
    import yaml
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    o = cfg.get("outreach") or {}
    return {
        "cdp": o.get("cdp", "http://127.0.0.1:9222"),
        "tracker": ROOT / o.get("tracker", "data/outreach/linkedin_tracker.csv"),
        "invite_gap": o.get("invite_gap_sec", [80, 140]),
        "message_gap": o.get("message_gap_sec", [75, 140]),
        "max_per_company": o.get("max_invites_per_company", 2),
    }


def my_first_name() -> str:
    """Your first name (env LI_MY_FIRST_NAME, else profile.yaml personal.first_name): used to tell your messages from theirs."""
    if os.environ.get("LI_MY_FIRST_NAME"):
        return os.environ["LI_MY_FIRST_NAME"]
    try:
        import yaml
        prof = yaml.safe_load((ROOT / os.environ.get("PROFILE_FILE", "profile.yaml")).read_text(encoding="utf-8"))
        return (prof.get("personal") or {}).get("first_name", "")
    except Exception:
        return ""


S = settings()
FIELDS = ["Name", "Role", "Company", "City", "URL", "Invite type", "Invited on", "Status",
          "Accepted on", "Messaged on", "Replied", "Notes"]
STATUSES = ("Pending", "Accepted", "Messaged", "Replied", "DoNotContact")


def today():
    return datetime.date.today().isoformat()


def slug(url: str) -> str:
    """Stable key for a profile URL: https://www.linkedin.com/in/jane-doe-12/?x -> jane-doe-12"""
    u = urllib.parse.unquote(url or "").split("?")[0].split("#")[0].rstrip("/").lower()
    return u.split("/in/")[-1]


# ---------------- tracker CSV ----------------
def read_tracker(path=None):
    p = Path(path or S["tracker"])
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def write_tracker(rows, path=None):
    p = Path(path or S["tracker"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, p)                       # atomic: a crash never leaves a half-written tracker


def add_invite(name, role, company, city, url, invite_type="blank", notes="", path=None):
    rows = read_tracker(path)
    if any(slug(r["URL"]) == slug(url) for r in rows):
        return False
    rows.append({"Name": name, "Role": role, "Company": company, "City": city, "URL": url,
                 "Invite type": invite_type, "Invited on": today(), "Status": "Pending", "Notes": notes})
    write_tracker(rows, path)
    return True


def update(url, path=None, note="", **fields):
    rows = read_tracker(path)
    for r in rows:
        if slug(r["URL"]) == slug(url):
            r.update({k.replace("_", " "): v for k, v in fields.items()})
            if note:
                r["Notes"] = (r.get("Notes", "") + " | " + note).strip(" |")
    write_tracker(rows, path)


# ---------------- browser ----------------
def connect(p):
    """Return the context of the already-running bot Chrome (never launches or closes it)."""
    try:
        return p.chromium.connect_over_cdp(S["cdp"]).contexts[0]
    except Exception as e:
        sys.exit(f"Cannot reach the bot Chrome at {S['cdp']} ({e}). Start it with start_chrome.bat first.")


def pause(gap):
    time.sleep(random.randint(int(gap[0]), int(gap[1])))


def stop_requested(folder) -> bool:
    """Create an empty file named STOP next to the queue to halt a batch cleanly."""
    return (Path(folder) / "STOP").exists()


TOPCARD = '[componentkey$="Topcard"]'
FIRST_DEGREE = re.compile(r"·\s*1(er|st)\b")
