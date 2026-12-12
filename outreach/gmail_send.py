"""Send ONE email with an attachment from a Gmail account that is logged in in the bot Chrome.

Usage:
  python outreach/gmail_send.py <email.txt> [--account N] [--send]

<email.txt> format (header lines, one blank line, then the body):
  TO: hr@example.com
  SUBJECT: Candidature PFE - REF-01 - Jane Doe
  ATTACH: resumes/CV_Your_Name_FR.pdf   (several files: comma-separated)

  Bonjour, ...

--account N  = the N in mail.google.com/mail/u/N (0 = first account logged in that Chrome). Check it in the address bar.
Without --send: fills To/Subject/Body and attaches, then stops so you can look at the draft.
With --send: sends, then checks the subject appears at the top of "Sent".
Pace big batches: about 40-50 mails per run, 45 s+ apart, or Gmail may flag the account.
"""
import os
import sys
import urllib.parse

from common import ROOT, connect
from playwright.sync_api import sync_playwright


def parse(path):
    head, body = open(path, encoding="utf-8").read().split("\n\n", 1)
    h = {k.strip().upper(): v.strip() for k, v in (l.split(":", 1) for l in head.splitlines() if ":" in l)}
    for k in ("TO", "SUBJECT", "ATTACH"):
        if k not in h:
            sys.exit(f"{path}: missing header {k}:")
    return h, body.strip()


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    h, body = parse(a[0])
    acct = a[a.index("--account") + 1] if "--account" in a else "0"
    send = "--send" in a
    atts = [(ROOT / x.strip()).resolve() for x in h["ATTACH"].split(",") if x.strip()]   # several files: comma-separated
    for att in atts:
        if not att.exists():
            sys.exit(f"attachment not found: {att}")
    base = f"https://mail.google.com/mail/u/{acct}/"
    with sync_playwright() as p:
        ctx = connect(p)
        g = ctx.new_page()
        q = urllib.parse.urlencode({"view": "cm", "fs": "1", "to": h["TO"], "su": h["SUBJECT"], "body": body})
        g.goto(base + "?" + q, wait_until="domcontentloaded"); g.wait_for_timeout(10000)
        print("ACCOUNT TAB:", g.title())
        print("Subject:", g.locator("input[name=subjectbox]").input_value())
        g.locator("input[type=file][name=Filedata]").first.set_input_files([str(a) for a in atts]); g.wait_for_timeout(8000)
        for att in atts:
            if att.name not in g.inner_text("body"):
                sys.exit(f"STOP: attachment not visible: {att.name} (nothing sent)")
            print("Attachment OK:", att.name)
        if not send:
            print("READY (not sent) - the draft is open in the bot Chrome"); return
        g.locator("div[role=button][data-tooltip^='Envoyer'], div[role=button][data-tooltip^='Send']").first.click()
        g.wait_for_timeout(8000)
        s = ctx.new_page()
        s.goto(base + "#sent", wait_until="domcontentloaded"); s.wait_for_timeout(9000)
        top = s.locator("tr.zA:visible").first.inner_text().replace("\n", " | ")
        print("SENT" if h["SUBJECT"][:40] in top else "UNCERTAIN - check Sent/Drafts", "| top of Sent:", top[:160])
        s.close()
        if not g.is_closed():
            g.close()


if __name__ == "__main__":
    main()
