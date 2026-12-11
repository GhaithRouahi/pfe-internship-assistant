"""Build the message queue for people who accepted your invites. Offline, sends nothing.

Step 1 - create an editable plan from the tracker (every Accepted row, not DoNotContact):
  python outreach/li_build_messages.py --init data/outreach/message_plan.csv
Then open the CSV and, for each person: fix `first`, choose `lang` (fr/en), write a personalised `middle`
(one concrete topic + the question) or leave it empty for the default, delete rows you don't want,
and ORDER the rows as you want them sent (e.g. small companies / startups first, big companies last).

Step 2 - render the final texts:
  python outreach/li_build_messages.py data/outreach/message_plan.csv data/outreach/message_queue.jsonl
It prints every message: READ THEM before sending (li_message_run.py).
Texts come from outreach/templates.yaml (copy of templates.example.yaml).
"""
import csv
import json
import sys
from pathlib import Path

import yaml
from common import ROOT, read_tracker, slug

PLAN_FIELDS = ["url", "name", "company", "first", "lang", "middle"]


def load_templates():
    p = ROOT / "outreach" / "templates.yaml"
    if not p.exists():
        sys.exit("Missing outreach/templates.yaml - copy outreach/templates.example.yaml and write your own texts.")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def render(t, first, company, lang, middle=""):
    lang = "fr" if lang == "fr" else "en"
    mid = (middle or t["default_middle"][lang]).format(first=first, company=company or "your team")
    text = " ".join(x.strip() for x in (t["intro"][lang].format(first=first, company=company), mid, t["outro"][lang]) if x.strip())
    return text, str(ROOT / t["cv"][lang])


def init_plan(out):
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    rows = [r for r in read_tracker() if r["Status"] == "Accepted"]
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=PLAN_FIELDS); w.writeheader()
        for r in rows:
            company = r["Company"] if r["Company"] not in ("-", "") else ""
            w.writerow({"url": r["URL"], "name": r["Name"], "company": company, "first": r["Name"].split()[0], "lang": "en", "middle": ""})
    print(f"plan with {len(rows)} accepted contacts -> {out}  (edit it, then run step 2)")


def build(plan, out):
    t = load_templates()
    tracked = {slug(r["URL"]): r["Status"] for r in read_tracker()}
    n = 0
    with open(plan, encoding="utf-8", newline="") as fh, open(out, "w", encoding="utf-8") as fo:
        for r in csv.DictReader(fh):
            if tracked.get(slug(r["url"])) != "Accepted":
                print("skip (tracker status", tracked.get(slug(r["url"])), "):", r["name"]); continue
            text, cv = render(t, r["first"], r["company"], r["lang"], r["middle"])
            if not Path(cv).exists():
                sys.exit(f"CV not found: {cv}")
            fo.write(json.dumps({"url": r["url"], "name": r["name"], "text": text, "cv": cv}, ensure_ascii=False) + "\n"); n += 1
            print(f"\n--- {r['name']} ({r['lang']}, {len(text)} chars)\n{text}")
    print(f"\n{n} messages -> {out}. Read them all before running li_message_run.py.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "--init":
        init_plan(a[1])
    elif len(a) == 2:
        build(a[0], a[1])
    else:
        sys.exit(__doc__)
