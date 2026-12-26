<p align="center"><img src="web/src/brand/icon.svg" width="112" alt=""></p>

<h1 align="center">Jobbuffet</h1>

<p align="center"><strong>A self-hosted job search that ranks the roles worth your time, tailors your résumé for each one and tracks every application, all on your own machine.</strong></p>

<p align="center">
  <a href="https://github.com/nitinnat/jobbuffet/actions/workflows/ci.yml"><img src="https://github.com/nitinnat/jobbuffet/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" alt="React 19">
  <img src="https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white" alt="Tailwind CSS 4">
  <img src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
</p>

<!-- Launch video: replace this comment with the https://github.com/user-attachments/assets/... link on its own line once it is uploaded. -->

<p align="center">
  <img src="docs/screenshots/hero.gif" width="720" alt="Jobbuffet demo: Today's queue, a role's match reasons, finding roles, and the applications board">
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-it-is">What it is</a> ·
  <a href="#features">Features</a> ·
  <a href="#built-with">Built with</a> ·
  <a href="#reference">Reference</a>
</p>

The images on this page show the built-in demo: a fictional person searching at fictional companies.

## Install

**Mac or Linux:** open Terminal, paste this line and press Enter.

```sh
curl -fsSL https://github.com/nitinnat/jobbuffet/releases/latest/download/install.sh | sh
```

**Windows:** open PowerShell from the Start menu, paste this line and press Enter.

```powershell
irm https://github.com/nitinnat/jobbuffet/releases/latest/download/install.ps1 | iex
```

> **The download is version 0.3.0.** This page describes the code here, which is ahead of it. Coming in 0.4.0: filling in application forms, sharing data with a copy in Docker or your browser, entry and mid levels, reading a résumé file without AI, whole-résumé edits, saved searches and choosing the job boards. [Run it with Docker](#run-it-with-docker) for all of these today except filling in forms.

The app opens when it is done. It starts empty, takes you through a short setup and keeps your data on your computer. You need no account, no AI and no administrator password. Choose **Try with demo data** to look around first.

- **Open it later** from Applications in your home folder on a Mac, or from the Start or applications menu.
- **Use it in your browser too:** Data → Open in Browser, while the app is open.
- **Already running it with Docker?** The app opens that one, with the same data. [How it chooses](docs/desktop.md#one-jobbuffet-with-docker-or-a-browser).
- **Update it** by running the same line again. Your data stays.
- **Remove it**, or read about the warnings if you download it in a browser instead: [docs/desktop.md](docs/desktop.md#installing-without-paid-signing).

The app isn't signed with a paid Apple or Microsoft certificate. On Windows 11, Smart App Control blocks it if that is on.

## What it is

Jobbuffet is a job-search app you run on your own computer. It scans over 200 public company job boards, ranks the roles against a profile you set (roles, level, places, pay, work authorization) and explains each score. It drafts, tailors and, in the desktop app, fills in application forms when you ask. You decide and send: it never submits an application or messages anyone for you.

## Features

<table>
  <tr>
    <td width="33%" valign="top">
      <img src="docs/screenshots/today.png" alt="Today: one role at a time with its match score and reasons, beside today's queue"><br>
      <b>A ranked daily queue.</b> New roles from Greenhouse, Lever, Ashby, SmartRecruiters, Workday and other public boards, deduplicated, screened and scored, with the reasons for each score. Pass, save or apply from the keyboard.
    </td>
    <td width="33%" valign="top">
      <img src="docs/screenshots/find.png" alt="Find: every live role with filters for market, family, sponsorship and AI fit"><br>
      <b>Find, with an optional AI fit read.</b> Every live role, filtered by market, role family, sponsorship and pay. Save a set of filters as a search and Today counts what each hourly scan adds to it. Turn on Codex or Claude and it re-reads your top roles against your profile; a Jev pre-screen skips the sure misses first.
    </td>
    <td width="33%" valign="top">
      <img src="docs/screenshots/role.png" alt="A role's workspace: match score, why this one, and the score breakdown by factor"><br>
      <b>Every score explained.</b> A role opens into a workspace with the reasons it is on your list, a breakdown of the six scoring factors, and tabs to tailor, find who to ask, prep and keep notes.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="docs/screenshots/people.png" alt="People: connections you already have at a role's company"><br>
      <b>Referrals from people you know.</b> Import your LinkedIn data export and every role and company shows who you already know there. Nothing is scraped.
    </td>
    <td valign="top">
      <img src="docs/screenshots/resume.png" alt="Résumé editor with a live PDF preview and versions"><br>
      <b>A résumé tailored per role.</b> One structured master with versions and a live PDF preview; each target gets its own headline and summary, and a fact check flags any line the master doesn't support.
    </td>
    <td valign="top">
      <img src="docs/screenshots/applications.png" alt="Applications: a board from Saved to Offer with follow-ups"><br>
      <b>An applications board.</b> Saved to Offer with follow-up reminders, an interview log per role, a funnel and response rates. Paste a recruiter message and it becomes a lead; paste a rejection, an interview invitation, a test or an offer and it finds the application and fills in the next step for you to confirm. Connect Gmail, read-only, and those emails come in on their own. Offers line up side by side, filled in from what you recorded.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="docs/screenshots/vet.png" alt="Vet: paste a company or a recruiter's message to check it"><br>
      <b>Company and recruiter checks.</b> A dossier from public sources (SEC EDGAR, Wikidata, news, Hacker News) with scam checks, before you reply to an unfamiliar recruiter.
    </td>
    <td valign="top">
      <img src="docs/screenshots/voice.png" alt="The command bar: a spoken or typed request and what it will do"><br>
      <b>Local voice.</b> Dictate into any text box and give commands ("save the Acme role") with a speech model that runs inside the container. Audio never leaves your machine.
    </td>
    <td valign="top">
      <img src="docs/screenshots/market.png" alt="Market: where the roles are, what they pay and skills in demand"><br>
      <b>Market insights, if you want them.</b> Where your roles are, what they pay, which skills they ask for, and what a salary is worth after tax and local prices. Switch the tab on in Settings.
    </td>
  </tr>
</table>

<b>Visa sponsorship from DOL data.</b> If you set a work authorization that needs sponsorship, each employer shows its H-1B and PERM filing history from public Department of Labor disclosures and the queue weighs it. Leave it unset and none of this shows. (The demo persona doesn't need sponsorship, so it isn't pictured.)

A setup wizard builds your profile and imports your résumé (PDF, .docx, JSON, paste or a form) on first run, and **Try with demo data** lets you look around before entering anything.

## Built with

| Part | Stack |
|---|---|
| Server | Python 3.12 standard library HTTP server, SQLite and JSON files in a data folder you own |
| Web app | React 19, Tailwind CSS 4, Vite |
| Speech | sherpa-onnx with NVIDIA Parakeet TDT 0.6B v3 or Whisper base.en, on CPU |
| AI (optional) | Codex CLI sign-in or Claude API for generative reads; TypeSafe Jev for yes/no decisions |
| Packaging | Desktop app (Electron with its own Python), or Docker Compose with a read-only container bound to `127.0.0.1` |
| Checks | `unittest` with the network off, TLA+ specs checked with TLC, gitleaks in CI |

---

## Reference

- [What it never does](#what-it-never-does)
- [Privacy model](#privacy-model)
- [Run it with Docker](#run-it-with-docker)
- [AI providers](#ai-providers)
- [Voice](#voice)
- [Data and backups](#data-and-backups)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)
- [Contributing and security](#contributing-and-security)
- [License](#license)

## What it never does

Jobbuffet **never submits an application, sends an email or messages anyone** on your behalf. It does not scrape LinkedIn.

The desktop app can open a Greenhouse, Lever or Ashby application form and fill it in when you press Fill. You check it and press Submit on the employer's page yourself. It never presses submit, apply, next or continue, never overwrites what you typed, and leaves these empty: questions about gender, race, veteran status or disability, consent and legal statements, CAPTCHAs, and anything it isn't sure of. Work authorization, sponsorship and salary are filled only from an answer you saved for that question, and are marked for you to check.

## Privacy model

- **Local only.** The server binds to `127.0.0.1` and has no login, because nobody else can reach it. Don't expose it to a network (see [SECURITY.md](SECURITY.md)).
- **Your data lives in `DATA_DIR`**, a folder outside the code checkout (default `../job-hunt-data`; the desktop app has [its own](docs/desktop.md#how-it-fits-together)). The code is mounted read-only, so nothing you enter can end up in a git commit of this repository.
- **What leaves your machine:** requests to public job boards, where Workday and Amazon are searched for your kind of work. When you check a company, its name or web address goes to its own site, SEC EDGAR (with the contact you set for it), Wikidata, Wikipedia, GDELT, Google News, Hacker News, GitHub, rdap.org and Google Public DNS. A speech model comes from Hugging Face if you download one. Only if you turn AI on, the text a feature needs is sent to the provider you chose. AI is off by default, and each provider has its own "Send your data" switch.
- **Application forms, in the desktop app.** The employer's page is an ordinary website: it can read what is filled into it and see that it is open in Jobbuffet, and it may keep cookies. All three systems upload a résumé as soon as it is chosen and look up a typed location, so each has its own button that says so. The résumé that goes is the one you last saw or picked for that role; the button names it and you can look at it first. Ashby also saves every answer as it is entered, before you submit, whether you or Jobbuffet enters it; the app says so beside Fill.
- **Gmail, if you connect it, is read-only.** The app searches it for likely job mail, downloads only what matches and sorts it on your computer; a provider sees an email only if the rules can't sort it and you allowed that provider. Nothing changes on an application until you confirm it. The connection uses a Google project of your own (the steps are in Settings, under Email), and Disconnect ends it and deletes the emails waiting for review.

## Run it with Docker

The [desktop app](#install) is the easier way. With Docker the app runs in the background and keeps scanning while no window is open. You need Docker Desktop on macOS or Windows, or Docker Engine with the compose plugin on Linux. On Windows, clone inside the WSL filesystem.

```sh
git clone https://github.com/nitinnat/jobbuffet.git
cd jobbuffet
cp .env.example .env
docker compose up -d
```

Open http://localhost:8741 (or the `PORT` you set in `.env`). A setup wizard asks for the roles and places you want, your pay target, your work authorization, an optional AI provider and your résumé (upload a PDF, .docx, [JSON Resume](https://jsonresume.org) or Reactive Resume file, paste it, or fill in a form). Choose **Try with demo data** to look around first; the demo is read-only and you can leave it from its banner.

![The setup wizard's first step](docs/screenshots/setup.png)

Your first roles show within a minute or so, while the first scan of the job boards goes on for a few minutes. After that the app scans on a schedule. To choose the companies it checks, open Settings, Job boards: add one by pasting a link to its careers page or a posting, or turn any off.

To run the demo on its own: `DEMO=1 docker compose up -d`.

## AI providers

**Without AI**, fixed rules do the work: they read over 200 job boards, score every role and show why, read your résumé file into the editor, and tailor your résumé by reordering lines you wrote.

**With AI**, a model also reads your top matches against your résumé, drafts answers and edits, and can search the web for more jobs. Turn it on in Settings, under AI.

| Provider | How to connect | What it enables |
|---|---|---|
| None | Nothing to do | Everything listed above. Nothing is sent to an AI. |
| Codex sign-in | `docker compose run --rm dashboard codex login --device-auth`, then follow the device code | Generative features: the AI fit read that re-ranks your top roles, résumé import and AI résumé edits, form-answer drafts, prep outlines and likely questions, the people read, Vet company resolution with web search and summaries, and an optional daily web search for jobs. Uses your own OpenAI account and its terms. |
| Claude API key | `ANTHROPIC_API_KEY` in `.env`, or paste it in Settings | The same generative features. Pay per use, with a daily budget you set. |
| Jev key (TypeSafe) | `TYPESAFE_API_KEY` in `.env`, or paste it in Settings | Cheap yes/no and score decisions: a fit pre-screen over every live role so the generative read skips sure misses, a typed read of recruiter messages, and a second opinion on scam signals. |

Codex and Claude are interchangeable; Settings picks which goes first and which is the fallback. This project is not affiliated with OpenAI, Anthropic or TypeSafe. Build with `docker compose build --build-arg CODEX=0` to leave the Codex CLI (about 300 MB) out of the image.

## Voice

Voice runs on a local speech model inside the container, so audio never leaves your machine. Turn it on in Settings → Voice and download a model there: Parakeet V3 (about 670 MB, the default) or Whisper base.en (smaller, a little less accurate). The model loads on first use and unloads after a few idle minutes.

- **Dictation:** a mic appears on whichever text box has focus. Hold Right Option (Right Alt) to talk, or press Ctrl+Shift+Space to start and stop. Both keys can be changed in Settings.
- **Commands:** ⌘K or Ctrl+K opens the command bar. Say or type what you want ("show remote roles in Austin", "save the Acme role", "open settings"); anything that changes data asks you to confirm first.

## Data and backups

Everything you create is in `DATA_DIR`: the résumé master and its versions, leads, preferences, your profile, settings and API keys, the LinkedIn import and cached reads. The app saves a copy once a day under `DATA_DIR/backups/daily/` and keeps the last 14. [docs/data.md](docs/data.md) describes the folder and how to restore a backup.

A research agent of your own can add to the app by writing JSON files there. Jobs in `boardsearch.json`, `marketsearch.json` or `startupsearch.json` (`{"sources": [], "jobs": [{"id", "company", "title", "location", "pay", "visa", "url", "notes", "source", "next", "posted", "description"}]}`) join Find and Today, labelled "Found by research"; tips in `community.json` (`[{"source", "date", "title", "insight", "action", "url"}]`) show in Market. Changes appear on the next page load.

To back it all up, copy that folder. `scripts/init-data.sh` turns it into its own private git repository (no remote, secrets and backups ignored) so you can commit snapshots:

```sh
scripts/init-data.sh            # uses DATA_DIR from .env, default ../job-hunt-data
git -C ../job-hunt-data add -A && git -C ../job-hunt-data commit -m snapshot
```

Never push that repository anywhere public: it holds your résumé, your contacts' names and your API keys.

## Updating

Desktop app: run the [install line](#install) again. With Docker:

```sh
git pull
docker compose up -d --build
```

Your data folder is untouched by updates. Python changes are picked up without a rebuild (the server restarts itself when the code changes); `--build` refreshes the web app and dependencies.

## Troubleshooting

- **Port 8741 is taken:** set `PORT` in `.env` and open that port. The allowed host names follow it.
- **"404" or a blank error on every page:** the page was opened under a host name the app doesn't accept (it checks the Host header to block DNS rebinding). Use `localhost:PORT` or `127.0.0.1:PORT`.
- **Permission denied writing data on Linux:** the app runs as uid 1000 and takes over a data folder only when Docker creates it. If you made the folder yourself, make `DATA_DIR` writable by it, for example `sudo chown -R 1000:1000 ../job-hunt-data`.
- **The Codex card says "Not signed in" or "CLI not installed":** run the sign-in command above, or rebuild without `CODEX=0`.
- **Roles are empty right after setup:** the first scan is still running. Today and Roles show its progress.
- **Something else:** `docker compose logs --tail 100 dashboard`. Before posting logs in an issue, remove anything personal.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

Apache License 2.0; see [LICENSE](LICENSE) and [NOTICE](NOTICE). Third-party software and data shipped with it are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
