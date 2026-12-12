"""Send ONE LinkedIn connection invite without a note, only through the person's own profile top card.

Usage:
  python outreach/li_connect.py <profile_url>          # check only: opens the dialog, does NOT send
  python outreach/li_connect.py <profile_url> --send   # really send

Exit codes: 0 sent/ready, 2 cannot invite (no button, already pending...), 3 LinkedIn warning or weekly limit -> stop all invites.
"""
import re
import sys

import li_budget
from common import TOPCARD, connect
from playwright.sync_api import sync_playwright

BAD = re.compile(r"limite hebdo|weekly|limit|captcha|unusual|inhabituel|adresse e-mail|email address|restreint|restricted", re.I)
NOT_SENT = re.compile(r"pas été envoy|was not sent|limite hebdo|weekly limit", re.I)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    url, send = sys.argv[1], "--send" in sys.argv
    with sync_playwright() as p:
        g = connect(p).new_page()
        try:
            li_budget.take("invite" if send else "profile")
            g.goto(url, wait_until="domcontentloaded"); g.wait_for_timeout(8000); li_budget.check_page(g); g.evaluate("window.scrollTo(0,0)")
            top = g.locator(TOPCARD).first
            name = top.locator("h2").first.inner_text().strip()
            print("TOP CARD:", name)
            sel = f'[aria-label^="Inviter {name}"], [aria-label^="Invite {name}"]'
            def invite_items():
                return [x for x in top.locator(sel).all() if x.is_visible()] or \
                       [x for x in g.locator("[role=menu] " + sel.replace(", ", ", [role=menu] ")).all() if x.is_visible()]
            items = invite_items()
            if not items:
                more = top.locator('button[aria-label="Plus"], button[aria-label="More"]')
                if not more.count():
                    print("STOP: no More button in the top card"); sys.exit(2)
                more.first.click(); g.wait_for_timeout(1500); items = invite_items()
            if not items:
                print(f"STOP: no 'Invite {name}' item (already pending or connected?)"); sys.exit(2)
            items[0].click(); g.wait_for_timeout(2500)
            box = g.locator("xpath=//*[contains(normalize-space(.),'votre invitation') or contains(normalize-space(.),'your invitation')]"
                            "[.//button][not(.//*[contains(normalize-space(.),'votre invitation') or contains(normalize-space(.),'your invitation')][.//button])]").last
            if not box.count():
                print("STOP: no invitation dialog appeared"); sys.exit(2)
            t = box.inner_text()
            if BAD.search(t.replace("illimité", "")):
                print("STOP: warning in dialog:", t[:200].replace("\n", " | ")); sys.exit(3)
            btn = [b for b in box.locator("button, a, [role=button]").all() if re.search(r"Envoyer sans note|Send without a note", b.inner_text() or "")]
            if not btn:
                print("STOP: no 'Send without a note' button"); sys.exit(2)
            if not send:
                g.keyboard.press("Escape"); print("READY (not sent)"); return
            btn[0].click(); g.wait_for_timeout(4000)
            warn = [l for l in g.inner_text("body").split("\n") if BAD.search(l)][:3]
            if any(NOT_SENT.search(w) for w in warn):          # LinkedIn shows a toast when the weekly limit is hit
                print("STOP: not sent / weekly limit:", warn[:1]); sys.exit(3)
            print("SENT to", name)
        finally:
            g.close()


if __name__ == "__main__":
    main()
