"""Send blank invites for every line of a queue (li_queue.py output), with random gaps, and log them in the tracker.

Usage:
  python -u outreach/li_invite_run.py <queue.txt> [--note "<tracker note>"] [--max N]

- Skips people already in the tracker, so re-running after an interruption is safe.
- Stops at the first LinkedIn warning (weekly invitation limit, captcha...). Re-run next week; it resumes.
- Create a file named STOP next to the queue to halt cleanly.
- Gap between invites: outreach.invite_gap_sec in config.yaml (default 80-140 s).
Run it ONCE (never two copies at the same time).
"""
import os
import subprocess
import sys
from pathlib import Path

from common import S, add_invite, pause, read_tracker, slug, stop_requested

HERE = Path(__file__).resolve().parent


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    queue = Path(a[0])
    note = a[a.index("--note") + 1] if "--note" in a else "invite batch"
    cap = int(a[a.index("--max") + 1]) if "--max" in a else 10**9
    sent = 0
    for line in [l.strip() for l in queue.read_text(encoding="utf-8").splitlines() if l.strip()]:
        if sent >= cap or stop_requested(queue.parent):
            break
        co, url, who, loc = (line.split("|") + ["", "", "", ""])[:4]
        if any(slug(r["URL"]) == slug(url) for r in read_tracker()):
            continue
        try:
            r = subprocess.run([sys.executable, str(HERE / "li_connect.py"), url, "--send"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=200, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            out, rc = r.stdout + r.stderr, r.returncode
        except subprocess.TimeoutExpired:
            out, rc = "STOP: timeout", 2
        last = next((l for l in out.splitlines() if l.startswith(("SENT", "STOP"))), out.strip()[-150:])
        print(co, "|", who[:60], "|", last, flush=True)
        if rc == 3:
            print(f"HALT: LinkedIn warning/limit after {sent} invites. Re-run later to continue.")
            break
        if last.startswith("SENT"):
            name, role = (who.split(" (", 1) + [""])[:2]
            add_invite(name, role.rstrip(")"), co, loc, url, "blank", note)
            sent += 1
            pause(S["invite_gap"])
    print("DONE, invites sent:", sent)


if __name__ == "__main__":
    main()
