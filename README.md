# PFE / internship application assistant

A toolkit for a student looking for an internship (built for a 6-month **PFE**, the end-of-studies internship in
Tunisian/French engineering schools, in DevOps / Cloud / SRE). Everything runs **inside your own Chrome**
through its DevTools port, so you stay logged in and the sites see a normal browser.

It does four things:

| Part | What it does | Where |
|---|---|---|
| **Job applications** | Finds offers (LinkedIn, Welcome to the Jungle, Indeed, company career pages), scores them, picks the right resume, writes a cover letter, then fills the forms step by step. Anything uncertain goes to a review list instead of being guessed. | `main.py`, `agent.py`, `src/` |
| **LinkedIn outreach** | Collects decision makers (CTOs, platform leads, alumni of your school), sends invites **without a note**, detects who accepted, then sends each of them a short personal message **with your CV attached**. | `outreach/li_*.py` |
| **Email** | Sends an application email with an attachment from a Gmail account logged in in that Chrome. | `outreach/gmail_send.py` |
| **Tunisian PFE books** | Downloads the companies' "PFE books" (PDF lists of internship subjects) and shortlists the subjects matching your keywords. | `outreach/pfe_books.py` |

Full guide (every command, the data files, the safety rules and what we learned): **[HOW_IT_WORKS.md](HOW_IT_WORKS.md)**.

## Setup (Windows, about 10 minutes)
1. Install Python 3.11+ and Google Chrome, then:
   ```
   pip install -r requirements.txt
   playwright install chromium
   ```
2. Copy the templates and fill in **your own facts**. These files are git-ignored and never leave your machine:
   - `profile.example.yaml` → `profile.yaml` (contact, education, languages, work eligibility, skills)
   - `projects.example.yaml` → `projects.yaml` (the projects the bot is allowed to mention)
   - `resumes.example.yaml` → `resumes.yaml`; put your resume PDFs in `resumes/`
   - `.env.example` → `.env` (an OpenAI-compatible API key; used for the fit score and cover letters)
   - `outreach/templates.example.yaml` → `outreach/templates.yaml` (your LinkedIn message texts), only if you use the outreach tools
3. Double-click `start_chrome.bat`. It opens a separate Chrome profile (`data/chrome_profile`) with the DevTools port 9222.
   Log in once to LinkedIn, Gmail and the job sites in that window; the sessions are kept.
4. Check `config.yaml`: keywords, countries, filters (visa / language blockers), pacing, `llm.model` (your model or Azure deployment name;
   set `llm.enabled: false` to run without an API key) and the `outreach:` section.
5. Run the offline tests: `python tests/run_all.py` (fictional data, no login needed). All must pass.

## Quick start
```
python main.py                 # dry run: search, score, prepare resume + cover letter (never submits)
python main.py --live          # real mode
python report.py               # data/review.html: what was sent, what needs you
python agent.py look           # step-by-step form filling (see HOW_IT_WORKS.md §3.2)

python outreach/li_harvest.py data/outreach/pool.jsonl "CTO cloud" 105015875 3   # collect people (France)
python outreach/li_queue.py data/outreach/pool.jsonl data/outreach/queue.txt      # keep decision makers
python -u outreach/li_invite_run.py data/outreach/queue.txt                      # send blank invites
python outreach/li_check.py                                                      # who accepted?
python outreach/li_build_messages.py --init data/outreach/message_plan.csv        # plan the messages, edit it
python outreach/li_build_messages.py data/outreach/message_plan.csv data/outreach/message_queue.jsonl
python -u outreach/li_message_run.py data/outreach/message_queue.jsonl           # send them, CV attached

python outreach/pfe_books.py --year 2027                                         # scan the Tunisian PFE books
```
Every script prints its own help when run without arguments.

## Safety rules built in
- Never invents experience: only facts from `profile.yaml`, `projects.yaml` and your resumes are used.
- Never solves captchas and never ticks consent boxes for you; it stops and asks.
- Never stores passwords: they go through environment variables only.
- Never messages someone who already wrote to you, and never sends the same message twice (`outreach/li_message.py`).
- Stops at LinkedIn's first warning (weekly invitation limit, unusual-activity screen).
- Paced on purpose (random gaps between invites, messages and emails). Keep it that way, or your accounts get restricted.

## Never commit
`.env`, `profile.yaml`, `projects.yaml`, `resumes.yaml`, `resumes/`, `outreach/templates.yaml` and `data/`
(browser profile with your logins, database, tracker, cover letters). They are all in `.gitignore`.
