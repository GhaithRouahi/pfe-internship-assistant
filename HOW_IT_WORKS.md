# How this repo works

This guide explains everything the toolkit does to find a 6-month internship (here: a **PFE**, the end-of-studies
internship of Tunisian/French engineering schools, in DevOps / Cloud / SRE / Platform / MLOps). It is written for a
new user and for any AI agent (e.g. Claude Code) continuing the work in a new session.

Personal facts (contact details, school, dates, languages, eligibility) are **never** in the code or this file. They
live in `profile.yaml`, `projects.yaml`, `resumes.yaml` and `outreach/templates.yaml`, all git-ignored. Passwords are
never stored anywhere.

Contents: 1 Big picture · 2 The bot Chrome · 3 Job applications · 4 LinkedIn outreach · 5 Email · 6 Tunisian PFE books ·
7 Inbox follow-up · 8 Data · 9 Configuration and secrets · 10 House rules · 11 What we learned · 12 Recipes · 13 Tests ·
14 Troubleshooting

---

## 1. The big picture

```
 discovery                         action                                  tracking
 job sites / career portals  ──►  main.py selects + prepares  ──►  agent.py fills forms ─────┐
 LinkedIn people search      ──►  li_queue.py  ──►  li_invite_run.py (blank invites) ──────┤
                                  li_check.py (who accepted) ──► li_message_run.py (CV) ───┤──► data/applications.db
 Tunisian PFE books (PDF)    ──►  pfe_books.py shortlist ──► gmail_send.py / company forms ┤    data/outreach/linkedin_tracker.csv
 Gmail inbox                 ──►  read, then statuses updated by hand or by the agent ─────┘
```

Four channels, one rule: **quality beats volume** (see §11). Mass applications produced almost no interviews;
targeted offers, named people and alumni did.

---

## 2. The bot Chrome (everything runs through it)

All browser work happens in **one dedicated Chrome** driven over the DevTools protocol (CDP). No headless browser:
logins persist and sites see a normal browser.

- Start it with `start_chrome.bat`. It uses its own profile folder `data/chrome_profile`, because Chrome (v136+)
  refuses the debug port on your default profile. Log in once to LinkedIn, Gmail and the job sites in that window.
- Scripts attach to it: `p.chromium.connect_over_cdp("http://127.0.0.1:9222")` (the URL is `outreach.cdp` in config.yaml).
- Check it is up: open `http://127.0.0.1:9222/json/version` in any browser.

**Pitfalls**
- **Never close all its tabs**: Chrome exits and every script fails.
- If it freezes (heavy LinkedIn / Gmail / Workday tabs, an open address-bar popup), close the heavy tabs, or kill only
  the `chrome.exe` processes whose command line contains `chrome_profile` (not your normal Chrome) and start it again.
- Run **one** browser script at a time. Two scripts in the same Chrome steal each other's tabs.
- Internet drops show up as `ERR_INTERNET_DISCONNECTED` / `ERR_NAME_NOT_RESOLVED`; the batch runners stop after
  3 errors in a row, and are safe to re-run (they skip what is done).

---

## 3. Job applications

### 3.1 Discovery and selection: `main.py`

```
python main.py                  # dry run: search, score, prepare (never submits)
python main.py --live           # real mode
python main.py --retry-review   # re-try the review list after adding answers to profile.yaml
python report.py                # data/review.html: what was sent / what needs you
```

- Every keyword × country in `config.yaml` (`keywords`, `local_keywords`, `countries`, `sites`) is searched.
- Offers go through the filters in `src/matcher.py`: internship words, title exclusions (alternance, working
  student…), seniority words, role keywords, the heuristic `min_match_score`, an LLM second opinion `llm_fit_min`,
  `visa_blockers` (no sponsorship / EU only → skip), `requirement_blockers` (fluent German/Dutch… → skip),
  `visa_friendly` mentions (score up).
- A resume is picked (`pick_resume`, from `resumes.yaml`) and a tailored cover letter is written
  (`src/llm_cover.py`, facts from profile and projects only). The PDF goes to `data/covers/`.
- `apply_mode: claude` (default) means `main.py` **only selects and prepares**; the forms are then filled with
  `agent.py`. `apply_mode: auto` is the older scripted engine (`src/flow.py`, `src/form.py`), kept as a fallback.

Site adapters live in `src/sites/`: `linkedin.py` (Easy Apply), `generic.py` (WTTJ / Indeed / a list of URLs) and
`external.py` (company ATS: Greenhouse, Lever, Workable, SmartRecruiters, Teamtailor, Recruitee, Ashby…).

### 3.2 Filling forms: `agent.py` (look → think → act)

One command per call, in its own tab of the bot Chrome:

| Command | What it does |
|---|---|
| `queue` / `prep <url>` | offers waiting, and their prepared resume / letter / fit |
| `open <url>` | open a page |
| `look` | numbered list of fields and buttons, plus a screenshot `data/agent/screen.png` |
| `text` / `show <n>` | visible page text / the block around field n |
| `fill <n> <text>`, `select <n> <opt>`, `check <n>`, `click <n>`, `pick <n> <text>` | act on element n |
| `upload <n> resume\|cover\|<path>` | attach a file |
| `press <Key>`, `scroll up\|down` | keyboard and scroll |
| `secret <n> <ENV_VAR>` | type a password read from an environment variable (never printed or stored) |
| `record <url> <status> <note>` | write the outcome to the database |

Rule: **look, think, fill**. Submit only when every answer is a true fact from your files; otherwise stop and ask.

### 3.3 Portal notes (learned the hard way)

- **Workday** (Airbus, Renault, Intel…): custom dropdowns are `button[aria-haspopup=listbox]` then `[role=option]`;
  buttons are often covered by an overlay `div[data-automation-id=click_filter]`, so click that; date fields need
  focus + typing. The public job API is `POST /wday/cxs/<tenant>/<site>/jobs` (rate-limited: retry on 429).
- **SuccessFactors**: combo boxes need their arrow button.
- **Phenom / Thales**: keep CV file names short (long names are silently dropped); each application triggers an
  emailed screening questionnaire with a 3–5 day deadline.
- **BPCE TalentLink**: click the confirmation link in the email within 24 h or the application is deleted.
- **Hellowork**: the account flow rejects some countries; the inline quick-apply form works. Never fake a country.
- Defence / aerospace internships often require the host country's nationality or a security clearance: skip them.

---

## 4. LinkedIn outreach (`outreach/li_*.py`)

The idea: invite the right people **without a note** (higher acceptance), then message the ones who accept with one
concrete topic and your CV. Everything is tracked in `data/outreach/linkedin_tracker.csv`.

### 4.1 Pipeline

| Step | Command | Sends? |
|---|---|---|
| 1. Collect people (2nd-degree) | `python outreach/li_harvest.py <pool.jsonl> "<keywords>" <geoUrn\|-> <pages> [--school <id>]` | no |
| 2. Keep decision makers | `python outreach/li_queue.py <pool.jsonl> <queue.txt> [--priority "<query prefix>"]` | no |
| 3. Invite (blank) | `python -u outreach/li_invite_run.py <queue.txt> [--note "<batch name>"] [--max N]` | **yes** |
| 4. Who accepted? | `python outreach/li_check.py` | no |
| 5. Plan messages | `python outreach/li_build_messages.py --init <plan.csv>`, then edit the CSV | no |
| 6. Render texts | `python outreach/li_build_messages.py <plan.csv> <queue.jsonl>` (prints every message: read them) | no |
| 7. Send with CV | `python -u outreach/li_message_run.py <queue.jsonl>` | **yes** |

Single-item tools (useful to test): `li_connect.py <url> [--send]`, `li_message.py <url> <msg.txt> <cv.pdf> [--send]`.
Without `--send` they stop just before sending.

**Search parameters.** In LinkedIn's people search, apply a filter and read the URL: `geoUrn=["105015875"]` is
France, `schoolFilter=["…"]` is a school. Examples: France 105015875, Germany 101282230, Netherlands 102890719,
Belgium 100565514, Switzerland 106693272, Luxembourg 104042105, Portugal 100364837, Tunisia 102134353, Canada 101174742.
Use `--school` with your school's id to find **alumni**, and `--priority` to put them first in the queue.

**Messages.** `outreach/templates.yaml` holds the intro / default middle / outro in French and English, plus which CV
to attach per language. In the plan CSV write a personal `middle` per person (one concrete topic about their
company + the question) and **order the rows**: small companies and startups first (they answer more), big companies last.

### 4.2 Limits and pacing
- LinkedIn has a **weekly invitation limit** (rolling 7 days; in our runs about 130–140 blank invites before the
  toast "…n'a pas été envoyée car vous avez atteint la limite hebdomadaire"). `li_connect.py` detects that toast and
  `li_invite_run.py` stops; re-run the same queue a week later and it continues where it stopped.
- People search also has a monthly limit on free accounts ("commercial use"); `li_harvest.py` stops on it.
- Gaps are random (`invite_gap_sec`, `message_gap_sec` in config.yaml). Don't lower them.
- Messages to 1st-degree connections have no hard daily cap, but send them spread out (the runner does ~25/hour).

### 4.3 Safety rules in the code
- `li_message.py` **refuses** when the other person already wrote anything in the conversation (exit 4): read it and
  answer yourself. It also refuses when the same message (or the template's opening) is already in the thread.
  It recognises your own messages by your first name (`profile.yaml` → `personal.first_name`, or env `LI_MY_FIRST_NAME`).
- It checks the person is 1st-degree, that the CV is visibly attached, and that the box is empty after sending.
- People you never want to contact: set their tracker `Status` to `DoNotContact`; they are never planned or messaged.
- Runners are resumable (`queue.done`, tracker statuses), cap each attempt at 4 minutes, and stop on a `STOP` file.

### 4.4 Tracker columns
`Name, Role, Company, City, URL, Invite type, Invited on, Status, Accepted on, Messaged on, Replied, Notes`.
Status flow: `Pending → Accepted → Messaged → Replied`, or `DoNotContact`. When someone replies, write the gist in
`Replied` and set `Status=Replied` yourself.

---

## 5. Email (`outreach/gmail_send.py`)

`python outreach/gmail_send.py <email.txt> [--account N] [--send]` sends one email with an attachment from the Gmail
account logged in at `mail.google.com/mail/u/N` in the bot Chrome. The file has `TO:`, `SUBJECT:`, `ATTACH:` lines, a
blank line, then the body. Without `--send` it leaves the draft open for you to check; with `--send` it verifies the
subject at the top of "Sent".

Tips: send applications from your **school address** when the recipient is a local company (looks more credible);
for big batches keep 40–50 mails per run, 45 s+ apart; after a batch check Drafts (nothing stuck) and Sent.
Generic addresses (contact@, info@) mostly answer "apply on our careers page": prefer named people and real offers.

---

## 6. Tunisian PFE books (`outreach/pfe_books.py`)

From late October to December, Tunisian companies publish their internship subjects as PDF "PFE books".
Aggregators: thetunisianengineers.com/pfe/<year> and pfebooks.com.

`python outreach/pfe_books.py --year 2027 [--kw "<regex>"]` reads the thetunisianengineers table, downloads every
book, scores each page against your keywords and writes `data/outreach/pfe_books/hits.txt` (best pages per book,
with the contact). Then read the shortlisted subjects: each book says how to apply (email with the subject code in
the subject line, a Google/Airtable form, or a careers portal) and **most close end of November / early December**,
so scan as soon as books appear. Some books are only on pfebooks.com, and some PDFs are missing from the server (404):
check the company's page or LinkedIn post (the application link is sometimes only in the post's first comment).

---

## 7. Inbox follow-up

Read Gmail in the bot Chrome (`https://mail.google.com/mail/u/<N>/#search/<query>`). Useful queries:
`newer_than:2d -from:me`, `in:anywhere <company>` (password resets and some replies land in Trash/Spam).

| Mail | Database status | Tracker / sheet |
|---|---|---|
| acknowledgement | unchanged (`applied`) | note |
| rejection / "no internships at the moment" | `rejected` | `Replied` + gist |
| "apply via our portal" / "send more info" | unchanged + note | `Replied` |
| interview / call request | `interview` | `Replied` |
| screening questionnaire | answer before the deadline | |
| "confirm your application" link | click it (some delete the application after 24 h) | |

Interview requests: answer fast, propose concrete slots, and prepare from the offer text (project, stack, the company).

---

## 8. Data (all under `data/`, git-ignored)

| Path | Content |
|---|---|
| `data/applications.db` | SQLite table `applications`: `url` (PK), `site`, `title`, `company`, `status`, `reason`, `resume`, `projects`, `score`, `ts`, `country`, `answers`, `cover`, `cover_pdf`, `attempts`, `cv_used`, `channel` |
| `data/outreach/linkedin_tracker.csv` | every LinkedIn invite and its status (§4.4) |
| `data/outreach/pool.jsonl`, `queue.txt`, `message_plan.csv`, `message_queue.jsonl` | outreach working files |
| `data/outreach/pfe_books/` | downloaded books, `books.json`, `hits.txt` |
| `data/covers/` | generated cover letters (txt + PDF) |
| `data/review.html` | review report (`python report.py`) |
| `data/chrome_profile/` | the bot Chrome's profile (**your logins**: never share it) |

**Statuses:** `applied`, `unconfirmed` (submitted, no confirmation seen), `needs_review` (needs a fact or decision
from you), `skipped` (filtered: visa, language, fit), `rejected`, `interview`, `selected` (prepared, waiting),
`dry_run`, `error` (retried later). All but `dry_run` and `error` are final in live mode (never re-processed).

**Recording from code** (`channel` lets you measure what works, see §11):
```python
from src import store
store.record(url, site, title, company, status, reason, resume="resumes/CV.pdf", country="France",
             channel="targeted offer")   # portal | generic email | targeted offer | linkedin named | alumni | pitch | referral
```
`cv_used` is filled automatically as `<cv_version>:<file name>` (`cv_version` in config.yaml). Email applications
use `mailto:<address>` as the URL. Quick counts:
```bash
python -c "import sqlite3;c=sqlite3.connect('data/applications.db');print(c.execute('select channel,status,count(*) from applications group by 1,2').fetchall())"
```

---

## 9. Configuration and secrets

| File | Purpose | In git? |
|---|---|---|
| `config.yaml` | keywords, countries, filters, submit policy, pacing, LLM model, `cv_version`, `outreach:` | yes |
| `profile.yaml` | every personal fact the bots may use | **no** |
| `projects.yaml` | projects the bot may mention | **no** |
| `resumes.yaml` + `resumes/` | which resume for which kind of offer, and the PDFs | **no** |
| `outreach/templates.yaml` | your LinkedIn message texts and which CV to attach | **no** |
| `.env` | LLM endpoint + key (any OpenAI-compatible API) | **no** |
| `data/` | browser profile, database, tracker, letters, logs | **no** |

Passwords: never in files, logs or chat. Put them in an environment variable for the session and use
`python agent.py secret <n> MY_PORTAL_PW`. Verification codes are typed by you.

---

## 10. House rules (non-negotiable)

1. **Truth only.** Every answer comes from your files. Never claim a work permit, residence, nationality, skill or
   tool you don't have; never present a finished job as current.
2. **Consent / certification boxes** (GDPR, "I certify…", diversity questions such as gender or disability) are
   answered by you personally.
3. **Captchas and online assessments** are done by you, never by the bot.
4. **Unknown question → stop and ask.** The tools refuse to submit when a question is unknown.
5. **Never message someone who already answered**, never send the same message twice, respect your do-not-contact list.
6. **You approve the texts.** Review the first messages of every new template before a batch runs.
7. **Pacing** as configured; one runner at a time; never launch the same runner twice.

---

## 11. What we learned (one full season, ~800 contacts)

| Channel | Sent | Interviews |
|---|---|---|
| Spontaneous emails to generic addresses (contact@, careers@) | ~360 | 0 |
| Job portals / Easy Apply | ~315 | 0 (template rejections) |
| Cold LinkedIn messages with a note | ~45 | 0 (mostly "we don't take interns") |
| **Targeted offers, named contacts, alumni** | ~25 | **3** |
| Tunisian PFE books (email/forms per subject) | ~40 | 1+ (incl. a pre-hire offer process) |

- **Apply to real posted internship offers**, one subject each, with a letter about that subject.
- **Alumni of your school are the warmest channel**: find them with `li_harvest.py --school`, ask for advice, not a job.
- Blank invites to CTOs / platform leads get a **~35–40 % acceptance** rate; message only those who accept, small
  companies first, one concrete topic, CV attached.
- Startups often answer "no internships"; consulting firms and companies with offices in your country know the
  internship-agreement process and hire interns every year.
- Foreign students: visa and nationality filters kill many offers (defence, some public bodies, "already in country X").
  Keep a **home-country plan** (local PFE books) running in parallel with the abroad plan, and watch their deadlines.
- Your online proof matters: dead links on a CV or an empty GitHub hurt more than one more application helps.

---

## 12. Typical session recipes

**Morning check (10 min)**
1. Start the bot Chrome. 2. Gmail: `newer_than:1d -from:me` → update statuses (§7). 3. `python outreach/li_check.py`.
4. LinkedIn messages: read replies, answer them yourself, set `Replied` in the tracker.

**Weekly LinkedIn batch**
1. `li_harvest.py` for 3–6 queries (alumni first) → `li_queue.py` → `li_invite_run.py` (stops at the weekly limit).
2. A few days later: `li_check.py` → `li_build_messages.py --init` → edit the plan (order: startups → big) → render,
   read every text → `li_message_run.py`.

**Apply to new offers**
1. `main.py` (or `pfe_books.py` in season) → shortlist by fit, visa and language.
2. For each: `agent.py open` → `look` → fill → `upload resume/cover` → review → submit only if every answer is a known
   fact → `record`. Then watch the inbox for confirmations and questionnaires.

---

## 13. Tests

`python tests/run_all.py` runs offline tests with fictional data and HTML fixtures (`tests/fixtures/`): answer rules,
form filling on LinkedIn-like and ATS-like pages, the pipeline, safety (no invented facts, no submit on uncertainty),
and the outreach tools (tracker, queue filter, message rendering, PFE-book parsing). No login, no network.

---

## 14. Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot reach the bot Chrome at http://127.0.0.1:9222` | run `start_chrome.bat`; only one Chrome may use that profile |
| `UnicodeEncodeError` on Windows | already handled in `outreach/`; for other scripts set `PYTHONUTF8=1` |
| `STOP: no chat window for …` | LinkedIn opened the chat under a different name; the tool tries the longest name word and the first name. Send that one by hand |
| `STOP: weekly limit` | wait ~7 days, re-run the same queue |
| A runner seems frozen | each attempt is killed after 4 minutes; if the runner itself hangs, kill it, then re-run (resumable) |
| `Target page, context or browser has been closed` | Chrome crashed or was closed: restart it, re-run |
| `cv_used = unknown` in the database | pass `resume=` (or `cv_used=`) to `store.record` for applications |
