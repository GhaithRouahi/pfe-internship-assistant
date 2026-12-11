"""Offline tests for the outreach tools: tracker CSV, invite-queue filter, message rendering, PFE-book parsing.
No browser, no network, fictional data only."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "outreach"))
import common  # noqa: E402
import li_build_messages  # noqa: E402
import li_queue  # noqa: E402
import pfe_books  # noqa: E402

bad = 0


def check(name, cond):
    global bad
    print(("PASS " if cond else "FAIL ") + name)
    bad += not cond


# slug: one key per profile, whatever the URL decoration
check("slug strips query/trailing slash/case",
      common.slug("https://www.linkedin.com/in/Jane-Doe-12/?miniProfile=x") == common.slug("https://www.linkedin.com/in/jane-doe-12"))

# tracker round trip + update + no duplicates
with tempfile.TemporaryDirectory() as d:
    t = Path(d) / "tracker.csv"
    check("add_invite new", common.add_invite("Jane Doe", "CTO", "Acme", "Paris", "https://www.linkedin.com/in/jane-doe/", path=t))
    check("add_invite duplicate refused", not common.add_invite("Jane Doe", "CTO", "Acme", "Paris", "https://www.linkedin.com/in/jane-doe", path=t))
    common.update("https://www.linkedin.com/in/jane-doe/", path=t, note="hello", Status="Accepted", Accepted_on="2026-01-01")
    r = common.read_tracker(t)[0]
    check("update sets fields", r["Status"] == "Accepted" and r["Accepted on"] == "2026-01-01" and r["Notes"].endswith("hello"))
    check("tracker header", list(r.keys()) == common.FIELDS)

# invite queue: keeps decision makers, drops students/recruiters/tracked/no-connect, max 2 per company, priority first
pool = [
    {"name": "Ann CTO", "headline": "CTO @ Acme", "url": "https://www.linkedin.com/in/ann/", "q": "cto", "connect_btn": True, "loc": "Paris, France"},
    {"name": "Bob Lead", "headline": "Tech Lead at Acme", "url": "https://www.linkedin.com/in/bob/", "q": "lead", "connect_btn": True},
    {"name": "Cid Head", "headline": "Head of Platform at Acme", "url": "https://www.linkedin.com/in/cid/", "q": "head", "connect_btn": True},
    {"name": "Dan Student", "headline": "DevOps student looking for internship", "url": "https://www.linkedin.com/in/dan/", "q": "x", "connect_btn": True},
    {"name": "Eve Recruiter", "headline": "Tech Recruiter at Beta", "url": "https://www.linkedin.com/in/eve/", "q": "x", "connect_btn": True},
    {"name": "Fay SRE", "headline": "SRE at Beta", "url": "https://www.linkedin.com/in/fay/", "q": "x", "connect_btn": False},
    {"name": "Gus Old", "headline": "CTO at Gamma", "url": "https://www.linkedin.com/in/gus/", "q": "x", "connect_btn": True},
    {"name": "Hal Alum", "headline": "Platform Engineer at Delta", "url": "https://www.linkedin.com/in/hal/", "q": "SCHOOL devops", "connect_btn": True},
]
q = li_queue.build([json.dumps(p) for p in pool], {"gus"}, max_per_company=2, priority=("SCHOOL",))
urls = [l.split("|")[1] for l in q]
check("queue priority first", urls and urls[0].endswith("/hal/"))
check("queue max 2 per company", sum("Acme" == l.split("|")[0] for l in q) == 2)
check("queue drops student/recruiter/no-connect/tracked", not any(u.rstrip("/").endswith(x) for u in urls for x in ("dan", "eve", "fay", "gus")))
check("company parsed from headline", li_queue.company_of("Head of Platform at Acme Cloud") == "Acme Cloud")

# message rendering from the example templates
import yaml  # noqa: E402
tpl = yaml.safe_load((ROOT / "outreach" / "templates.example.yaml").read_text(encoding="utf-8"))
txt, cv = li_build_messages.render(tpl, "Ann", "Acme", "en")
check("render EN default middle", txt.startswith("Hi Ann, thanks for connecting!") and "Acme" in txt and cv.endswith("CV_Your_Name_EN.pdf"))
txt, cv = li_build_messages.render(tpl, "Ann", "Acme", "fr", "Sujet précis pour {company} ?")
check("render FR custom middle", "Sujet précis pour Acme ?" in txt and txt.startswith("Bonjour Ann") and cv.endswith("_FR.pdf"))
check("template opening matches the never-twice guard",
      any(txt.find(a) >= 0 for a in ("merci d'avoir accepté ! Je suis",)))

# PFE books: Cloudflare email decoding
enc = "".join(f"{b:02x}" for b in [0x42] + [ord(c) ^ 0x42 for c in "hr@acme.tn"])
check("cfemail decode", pfe_books.cf_decode(enc) == "hr@acme.tn")

sys.exit(1 if bad else 0)
