"""Scan the Tunisian "PFE books" (companies' PDF lists of internship subjects) for subjects matching your keywords.

Usage:
  python outreach/pfe_books.py [--year 2027] [--out data/outreach/pfe_books] [--kw "kubernetes|devops|..."]

What it does (no browser, no login):
 1. reads the table on https://www.thetunisianengineers.com/pfe/<year> (company, domain, tags, contact, date, PDF link);
 2. downloads each book PDF into <out>/pdf/ (skips ones already there);
 3. extracts the text (PyMuPDF) and scores every page by keyword hits;
 4. writes <out>/books.json (the table) and <out>/hits.txt (per book: contact + the best-matching pages with their titles).
Then READ the shortlisted pages yourself: each book says how to apply (email + subject code, a form, or a portal)
and many have a deadline (often end of November / early December).
Requires: pymupdf (in requirements.txt)
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

from common import ROOT

DEFAULT_KW = (r"kubernetes|devops|devsecops|gitops|terraform|ansible|\bsre\b|observabilit|mlops|llmops|platform engineering|"
              r"aiops|finops|openshift|argo ?cd|helm|prometheus|infrastructure as code|\biac\b")
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.thetunisianengineers.com/"}


def cf_decode(e):                       # Cloudflare e-mail obfuscation (data-cfemail)
    k = int(e[:2], 16)
    return "".join(chr(int(e[i:i + 2], 16) ^ k) for i in range(2, len(e), 2))


def table(year):
    req = urllib.request.Request(f"https://www.thetunisianengineers.com/pfe/{year}", headers=UA)
    s = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")
    out = []
    for r in re.findall(r'<tr><td class="row-num">.*?</tr>', s, re.S):
        cells = dict(re.findall(r'data-label="([^"]+)"><span class="cell-v">(.*?)</span></td>', r, re.S))
        txt = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(
            r'data-cfemail="([0-9a-f]+)"[^>]*>.*?</a>', lambda m: ">" + cf_decode(m.group(1)), x)))).strip()
        d = {k: txt(v) for k, v in cells.items()}
        pdf = re.search(r'href="(https://files[^"]+\.pdf)"', r)
        d["pdf"] = pdf.group(1) if pdf else ""
        out.append(d)
    return out


def main():
    a = sys.argv[1:]
    year = a[a.index("--year") + 1] if "--year" in a else "2027"
    out = Path(a[a.index("--out") + 1]) if "--out" in a else ROOT / "data" / "outreach" / "pfe_books"
    kw = re.compile(a[a.index("--kw") + 1] if "--kw" in a else DEFAULT_KW, re.I)
    try:
        import pymupdf
    except ImportError:
        sys.exit("pip install pymupdf")
    (out / "pdf").mkdir(parents=True, exist_ok=True)
    rows = table(year)
    (out / "books.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(rows), "books listed")
    report = []
    for r in rows:
        if not r["pdf"]:
            continue
        name = "".join(c for c in r.get("Company", "book") if c.isalnum() or c in " -").strip()[:40] or "book"
        f = out / "pdf" / f"{name}.pdf"
        if not f.exists():
            try:
                data = urllib.request.urlopen(urllib.request.Request(r["pdf"].replace(" ", "%20"), headers=UA), timeout=90).read()
                if not data.startswith(b"%PDF"):
                    print("not a PDF (missing on server?):", name); continue
                f.write_bytes(data)
            except Exception as e:
                print("download failed:", name, e); continue
        try:
            pages = [p.get_text() for p in pymupdf.open(f)]
        except Exception as e:
            print("unreadable:", name, e); continue
        hits = sorted(((len(kw.findall(t)), i, t) for i, t in enumerate(pages)), reverse=True)
        hits = [h for h in hits if h[0] >= 2][:6]
        if not hits:
            continue
        lines = [f"\n### {name} | added {r.get('Date Added', '?')} | contact: {r.get('Contact', '-')} | {r['pdf']}"]
        for score, i, t in hits:
            title = " | ".join(l.strip() for l in t.splitlines() if l.strip())[:220]
            lines.append(f"  p{i + 1} (score {score}): {title}")
        report.append((sum(h[0] for h in hits), "\n".join(lines)))
    report.sort(reverse=True)
    (out / "hits.txt").write_text("\n".join(r[1] for r in report), encoding="utf-8")
    print(f"{len(report)} books with matching subjects -> {out / 'hits.txt'}")


if __name__ == "__main__":
    main()
