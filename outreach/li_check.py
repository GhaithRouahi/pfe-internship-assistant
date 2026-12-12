"""Find out who accepted your invites and mark them Accepted in the tracker. Reads only, sends nothing.

Usage:
  python outreach/li_check.py

Three passes, because no single LinkedIn page is reliable:
 1. "Connections" page (newest first): Pending rows found there -> Accepted.
 2. "Sent invitations" page: Pending rows that are no longer listed were accepted OR declined/withdrawn...
 3. ...so each of those profiles is opened and checked for the 1st-degree badge (· 1er / · 1st).
Prints the new acceptances and the status counts.
"""
import collections

import li_budget
from common import FIRST_DEGREE, connect, read_tracker, slug, today, write_tracker
from playwright.sync_api import sync_playwright

LINKS = "()=>[...document.querySelectorAll('main a[href*=\"/in/\"]')].map(a=>a.href)"
SCROLL = "()=>{const a=[...document.querySelectorAll('main a[href*=\"/in/\"]')]; if(a.length) a[a.length-1].scrollIntoView(); return new Set(a.map(x=>x.href.split('?')[0])).size}"
MORE = "button:has-text('Afficher plus'), button:has-text('Show more'), button:has-text('Load more'), button:has-text('Charger plus')"


def scroll_all(g, rounds=60):
    prev = -1
    for i in range(rounds):
        n = g.evaluate(SCROLL); g.keyboard.press("End"); g.wait_for_timeout(2000)
        for b in g.locator(MORE).all():
            try:
                if b.is_visible():
                    b.click(); g.wait_for_timeout(2500)
            except Exception:
                pass
        if n == prev and i > 5:
            break
        prev = n
    return {slug(h) for h in g.evaluate(LINKS)}


MAX_PROFILE_CHECKS = 5   # opening many profiles in a row triggers LinkedIn's scraping warning


def main():
    rows = read_tracker()
    pending = [r for r in rows if r["Status"] == "Pending"]
    new = []
    with sync_playwright() as p:
        g = connect(p).new_page()
        try:
            li_budget.take("page")
            g.goto("https://www.linkedin.com/mynetwork/invite-connect/connections/", wait_until="domcontentloaded"); g.wait_for_timeout(8000)
            li_budget.check_page(g)
            conns = scroll_all(g, 25)
            for r in pending:
                if slug(r["URL"]) in conns:
                    new.append(r)
            li_budget.take("page")
            g.goto("https://www.linkedin.com/mynetwork/invitation-manager/sent/", wait_until="domcontentloaded"); g.wait_for_timeout(8000)
            li_budget.check_page(g)
            still = scroll_all(g)
            gone = [r for r in pending if r not in new and slug(r["URL"]) not in still] if still else []
            if len(gone) > MAX_PROFILE_CHECKS:
                print(f"{len(gone)} invites left the sent list; opening only {MAX_PROFILE_CHECKS} profiles (budget), the rest stay Pending")
            for r in gone[:MAX_PROFILE_CHECKS]:
                li_budget.take("profile")
                g.goto(r["URL"], wait_until="domcontentloaded"); g.wait_for_timeout(6000)
                li_budget.check_page(g)
                top = g.evaluate("()=>(document.querySelector('main section')||document.body).innerText.slice(0,600)")
                if FIRST_DEGREE.search(top):
                    new.append(r)
                else:
                    r["Notes"] = (r.get("Notes", "") + " | invite gone, not connected " + today()).strip(" |")
        finally:
            g.close()
    for r in new:
        r["Status"], r["Accepted on"] = "Accepted", today()
    write_tracker(rows)
    print("NEW ACCEPTED:", len(new))
    for r in new:
        print(" -", r["Name"], "|", r["Role"][:60], "|", r["Company"], "|", r["City"])
    print("STATUS:", dict(collections.Counter(r["Status"] for r in rows)))


if __name__ == "__main__":
    main()
