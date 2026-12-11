"""Turn a harvested pool (li_harvest.py) into an invite queue of decision makers. Offline, sends nothing.

Usage:
  python outreach/li_queue.py <pool.jsonl> <queue.txt> [--priority "<query prefix>"]...

Rules: keeps people whose headline shows a decision/technical role (CTO, VP, Head, Lead, Founder, SRE, Platform...),
drops students/recruiters/job seekers, people already in the tracker, people without a Connect button,
and keeps at most `max_invites_per_company` (config.yaml) per company. Rows from a --priority query go first
(e.g. your school's alumni). Output lines: company|profile_url|name (headline)|location
"""
import collections
import json
import re
import sys
from pathlib import Path

from common import S, read_tracker, slug

ROLE = re.compile(r"\b(CTO|C\.T\.O|VP|Vice|Head|Director|Directeur|Directrice|Lead|Manager|Founder|Co-?founder|Fondat\w*|"
                  r"Architect|Principal|Staff|Chief|DSI|Responsable|SRE|DevOps|Platform|Infra\w*|Cloud)\b", re.I)
JUNK = re.compile(r"(étudiant|student|stagiaire|\bintern\b|internship|alternan|looking for|à la recherche|open to work|recruteur|recruiter)", re.I)
COMPANY = re.compile(r"(?:@|\bat\b|\bchez\b|\|)\s*([A-Z0-9][\w&.\- ]{1,30})")


def company_of(headline: str) -> str:
    m = COMPANY.search(headline or "")
    return m.group(1).strip().split(" |")[0].strip() if m else ""


def build(pool_lines, tracked_slugs, max_per_company=2, priority=()):
    seen, per_co, rows = set(), collections.Counter(), []
    for line in pool_lines:
        d = json.loads(line)
        name = re.sub(r"\s*•.*$", "", d["name"]).strip()
        s, h = slug(d["url"]), d.get("headline", "")
        if s in seen or s in tracked_slugs or not d.get("connect_btn") or len(name) < 3:
            continue
        if JUNK.search(h) or not ROLE.search(h):
            continue
        co = company_of(h)
        key = (co or "?" + s).lower()
        if per_co[key] >= max_per_company:
            continue
        seen.add(s); per_co[key] += 1
        rank = 0 if any(d.get("q", "").startswith(p) for p in priority) else 1
        rows.append((rank, f"{co or '-'}|{d['url']}|{name} ({h[:80].replace('|', '/')})|{d.get('loc', '').split(',')[-1].strip() or '-'}"))
    rows.sort(key=lambda r: r[0])
    return [r[1] for r in rows]


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    prio = [a[i + 1] for i, x in enumerate(a) if x == "--priority"]
    tracked = {slug(r["URL"]) for r in read_tracker()}
    lines = [l for l in open(a[0], encoding="utf-8") if l.strip()]
    q = build(lines, tracked, S["max_per_company"], prio)
    Path(a[1]).parent.mkdir(parents=True, exist_ok=True)
    with open(a[1], "w", encoding="utf-8") as fh:
        fh.write("\n".join(q) + ("\n" if q else ""))
    print(f"queue: {len(q)} people -> {a[1]}")


if __name__ == "__main__":
    main()
