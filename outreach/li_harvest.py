"""Collect people from LinkedIn people search (2nd-degree) into a JSONL pool. Reads only, sends nothing.

Usage:
  python outreach/li_harvest.py <out.jsonl> "<keywords>" <geoUrn|-> <pages> [--school <schoolId>]

Examples:
  python outreach/li_harvest.py data/outreach/pool.jsonl "CTO cloud" 105015875 3            # France
  python outreach/li_harvest.py data/outreach/pool.jsonl "DevOps" - 5 --school 15099605      # alumni of a school

Find a geoUrn / schoolId by applying the filter in LinkedIn's UI and reading the URL (geoUrn=["..."], schoolFilter=["..."]).
Each line: {"name","headline","loc","url","q","geo","connect_btn"}. Stops if LinkedIn shows the search limit.
"""
import json
import re
import sys
from pathlib import Path
import urllib.parse

import li_budget
from common import connect
from playwright.sync_api import sync_playwright

EXTRACT = """() => {
  const seen = new Set(), res = [];
  for (const a of document.querySelectorAll('main a[href*="/in/"]')) {
    const m = a.href.match(/linkedin\\.com\\/in\\/([^/?#]+)/); if (!m || seen.has(m[1])) continue;
    const li = a.closest('li') || a.closest('[data-view-name]') || a.parentElement?.parentElement?.parentElement;
    const txt = (li ? li.innerText : a.innerText).trim(); if (!txt) continue;
    seen.add(m[1]); res.push({url: 'https://www.linkedin.com/in/' + m[1] + '/', txt});
  } return res; }"""
NOISE = re.compile(r"(•.*|\d+e|3e\+?|Se connecter|Connect|Suivre|Follow|Message|Envoyer un message|.*relations? en commun.*|.*mutual.*|Statut .*)")


def parse(txt):
    lines = [l.strip() for l in txt.split("\n") if l.strip() and not NOISE.fullmatch(l.strip())]
    if not lines or "Membre LinkedIn" in lines[0] or "LinkedIn Member" in lines[0]:
        return None
    return {"name": lines[0], "headline": lines[1] if len(lines) > 1 else "", "loc": lines[2] if len(lines) > 2 else "",
            "connect_btn": "Se connecter" in txt or "Connect" in txt}


def main():
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    out, kw, geo, pages = a[0], a[1], a[2], int(a[3])
    school = a[a.index("--school") + 1] if "--school" in a else None
    total = 0
    Path(out).parent.mkdir(parents=True, exist_ok=True)       # fresh clone: data/outreach/ does not exist yet
    with sync_playwright() as p:
        g = connect(p).new_page()
        try:
            for pg in range(1, pages + 1):
                q = {"keywords": kw, "network": '["S"]', "page": pg}
                if geo != "-":
                    q["geoUrn"] = f'["{geo}"]'
                if school:
                    q["schoolFilter"] = f'["{school}"]'
                li_budget.take("page")
                g.goto("https://www.linkedin.com/search/results/people/?" + urllib.parse.urlencode(q), wait_until="domcontentloaded")
                g.wait_for_timeout(6000); g.mouse.wheel(0, 2500); g.wait_for_timeout(2000)
                if re.search(r"limite de recherche|commercial use|utilisation commerciale", g.inner_text("body"), re.I):
                    print("SEARCH LIMIT reached - stop for today"); break
                got = 0
                with open(out, "a", encoding="utf-8") as fh:
                    for it in g.evaluate(EXTRACT):
                        d = parse(it["txt"])
                        if d:
                            d.update(url=it["url"], q=kw, geo=geo)
                            fh.write(json.dumps(d, ensure_ascii=False) + "\n"); got += 1
                total += got
                print(f"page {pg}: {got}", flush=True)
                if not got:
                    break
                g.wait_for_timeout(4000)
        finally:
            g.close()
    print("TOTAL", total)


if __name__ == "__main__":
    main()
