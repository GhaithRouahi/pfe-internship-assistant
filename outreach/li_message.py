"""Send ONE LinkedIn message with your CV attached to a 1st-degree connection.

Usage:
  python outreach/li_message.py <profile_url> <message.txt> <cv.pdf>          # check only, types nothing
  python outreach/li_message.py <profile_url> <message.txt> <cv.pdf> --send   # really send

Safety (hard rules):
- refuses if the person is not a 1st-degree connection;
- refuses (exit 4) if the conversation already contains ANY message from the other person -> read it and answer yourself;
- refuses (exit 4) if this message (or the standard opening) is already in the conversation -> never sends twice.
Exit codes: 0 sent/ready, 2 could not send (nothing sent), 4 refused by a safety rule.
"""
import os
import re
import sys

import li_budget
from common import FIRST_DEGREE, TOPCARD, connect, my_first_name
from playwright.sync_api import sync_playwright

ALREADY = ("thanks for connecting! I'm a", "merci d'avoir accepté ! Je suis")   # openings of the templates


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    url, msg_file, cv = sys.argv[1:4]
    send = "--send" in sys.argv
    msg = open(msg_file, encoding="utf-8").read().strip()
    if not os.path.exists(cv):
        sys.exit(f"CV not found: {cv}")
    me = my_first_name()                                 # to recognise your own messages in the thread
    with sync_playwright() as p:
        g = connect(p).new_page()
        try:
            li_budget.take("message" if send else "profile")
            g.goto(url, wait_until="domcontentloaded"); g.wait_for_timeout(8000); li_budget.check_page(g); g.evaluate("window.scrollTo(0,0)")
            top = g.locator(TOPCARD).first
            name = top.locator("h2").first.inner_text().strip()
            print("TOP CARD:", name)
            if not FIRST_DEGREE.search(top.inner_text()):
                print("STOP: not a 1st-degree connection"); sys.exit(2)
            btn = [b for b in top.locator("a, button").all() if b.is_visible() and re.fullmatch(r"(Message|Envoyer un message)", (b.inner_text() or "").strip())]
            if not btn:
                print("STOP: no Message button"); sys.exit(2)
            btn[0].click(); g.wait_for_timeout(5000)
            words = [w for w in name.split() if any(c.isalpha() for c in w)] or [name]
            bubble = None
            for key in (max(words, key=len), words[0]):        # chat header may differ slightly from the profile name
                found = [b for b in g.locator(".msg-overlay-conversation-bubble:visible").all() if key.lower() in b.inner_text()[:200].lower()]
                if found:
                    bubble = found[-1]; break
            if bubble is None:
                print("STOP: no chat window for", name); sys.exit(2)
            g.wait_for_timeout(2000)
            senders = [x.inner_text().strip() for x in bubble.locator(".msg-s-message-group__name").all()]
            theirs = [s for s in senders if s and (not me or me not in s)]
            if theirs and me:
                print(f"STOP: they already wrote in this conversation ({theirs[0]}) - read it and answer yourself"); sys.exit(4)
            lst = bubble.locator(".msg-s-message-list")
            thread = lst.inner_text() if lst.count() else ""
            if msg[:80] in thread or any(a in thread for a in ALREADY):
                print("STOP: this message was already sent in this conversation"); sys.exit(4)
            if not me and senders:
                print("STOP: conversation not empty and LI_MY_FIRST_NAME is not set - cannot tell who wrote; check by hand"); sys.exit(4)
            box = bubble.locator("div.msg-form__contenteditable[contenteditable=true]").first
            if not box.count():
                print("STOP: no message box"); sys.exit(2)
            if box.inner_text().strip():
                print("STOP: the draft box already has text"); sys.exit(2)
            if not send:
                print("READY (not sent)"); g.keyboard.press("Escape"); return
            box.click()
            for i, part in enumerate(msg.split("\n")):
                if i:
                    g.keyboard.press("Shift+Enter")
                if part:
                    g.keyboard.type(part, delay=4)
            g.wait_for_timeout(800)
            bubble.locator("input[type=file]:not([accept='image/*'])").last.set_input_files(cv); g.wait_for_timeout(8000)
            if os.path.basename(cv) not in bubble.inner_text():
                print("STOP: CV not attached (nothing sent)"); sys.exit(2)
            sb = [b for b in bubble.locator("button.msg-form__send-button, button.msg-form__send-btn").all() if b.is_visible() and b.is_enabled()]
            if not sb:
                print("STOP: send button disabled"); sys.exit(2)
            sb[-1].click(); g.wait_for_timeout(5000)
            ok = box.inner_text().strip() == "" and os.path.basename(cv) in bubble.inner_text()[-400:]
            print(("SENT to " if ok else "UNCERTAIN for ") + name)
        finally:
            try:
                g.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
