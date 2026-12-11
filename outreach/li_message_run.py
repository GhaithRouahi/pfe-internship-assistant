"""Send the queued messages (li_build_messages.py output) one by one, with random gaps, and update the tracker.

Usage:
  python -u outreach/li_message_run.py <message_queue.jsonl>

- Each send goes through li_message.py, with all its safety rules (never to someone who already wrote, never twice).
- Each attempt is capped at 4 minutes; a hung browser step is killed and the run continues.
- Resumable: progress is kept in <queue>.done; re-running skips what is done. Failed sends are retried on the next run.
- Stops after 3 real errors in a row (internet down, Chrome closed). Create a file named STOP next to the queue to halt.
- Gap between messages: outreach.message_gap_sec in config.yaml (default 75-140 s).
Run it ONCE (never two copies at the same time).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

from common import S, pause, read_tracker, slug, stop_requested, today, update

HERE = Path(__file__).resolve().parent


def send_one(o, workdir):
    msg = workdir / "cur_message.txt"; msg.write_text(o["text"], encoding="utf-8")
    log = workdir / "cur_output.txt"
    with open(log, "w", encoding="utf-8") as fo:
        pr = subprocess.Popen([sys.executable, "-u", str(HERE / "li_message.py"), o["url"], str(msg), o["cv"], "--send"],
                              stdout=fo, stderr=subprocess.STDOUT)
        try:
            rc = pr.wait(timeout=240)
        except subprocess.TimeoutExpired:            # kill the whole tree (python + playwright driver)
            subprocess.run(["taskkill", "/PID", str(pr.pid), "/T", "/F"] if sys.platform == "win32" else ["kill", "-9", str(pr.pid)],
                           capture_output=True)
            rc = 99
    return rc, log.read_text(encoding="utf-8", errors="replace")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    queue = Path(sys.argv[1]); done_f = queue.with_suffix(".done")
    done = {l.split("\t")[0] for l in done_f.read_text(encoding="utf-8").splitlines()} if done_f.exists() else set()
    items = [json.loads(l) for l in queue.read_text(encoding="utf-8").splitlines() if l.strip()]
    fails = sent = 0
    for n, o in enumerate(items, 1):
        if o["url"] in done:
            continue
        if stop_requested(queue.parent):
            print("STOP file found"); break
        status = next((r["Status"] for r in read_tracker() if slug(r["URL"]) == slug(o["url"])), None)
        if status != "Accepted":
            print(f"#{n} skip {o['name']} (tracker status {status})"); continue
        rc, out = send_one(o, queue.parent)
        print(f"[{time.strftime('%H:%M')}] #{n} {o['name']} rc={rc} :: {out.strip().replace(chr(10), ' || ')[-250:]}", flush=True)
        if "SENT to" in out or "UNCERTAIN" in out:
            update(o["url"], Status="Messaged", Messaged_on=today(), note="CV msg" + (" UNCERTAIN-verify" if "UNCERTAIN" in out else ""))
            sent += 1; fails = 0
            with open(done_f, "a", encoding="utf-8") as fh:
                fh.write(f"{o['url']}\t0\n")
        elif rc == 4:
            reason = "already messaged" if "already sent" in out else "they wrote - answer by hand"
            update(o["url"], **({"Status": "Messaged"} if reason == "already messaged" else {}), note=reason)
            with open(done_f, "a", encoding="utf-8") as fh:
                fh.write(f"{o['url']}\t4\n")
        elif rc in (1, 99):
            fails += 1
            if fails >= 3:
                print("3 errors in a row (internet? Chrome closed?) - stopping. Fix it and re-run."); break
        pause(S["message_gap"])
    print("DONE, sent:", sent)


if __name__ == "__main__":
    main()
