# Desktop app

Runs Jobbuffet on macOS, Windows and Linux without Docker, from the same code as the container. The shape follows [T3 Code](https://github.com/pingdotgg/t3code): one local server, the same web app everywhere, and a thin shell that starts the server and opens a window on it.

## How it fits together

- **`desktop/main.js`, the shell (Electron).** Opens a Jobbuffet that already runs on this computer ([below](#one-jobbuffet-with-docker-or-a-browser)). Otherwise it picks a port, starts the server, waits for `/health`, opens the window. It allows the app's own page the microphone and nothing else, sends outside links to the real browser, permits one instance, and starts the server again if it stops (three times, then it shows where the log is).
- **`desktop/browser.js`, `fill.js` and `preload.js`** open an employer's application form in the app and fill it in; see below.
- **`desktop/dist/server`, the server folder.** A relocatable Python with the packages, `backend/`, `defaults/` and the built web app, assembled by `desktop/build.py`.
- **`backend/desktop.py`** holds what differs from the container, all behind the `DESKTOP` variable the shell sets. Without it the server behaves as before.

| | Docker | Desktop |
|---|---|---|
| Address | `0.0.0.0:8000` in the container, published on `127.0.0.1:8741` | `127.0.0.1` on a free port; the same one next time when it is still free, because the page's saved settings and the Capture bookmark belong to the address |
| Data | `DATA_DIR` | `~/Library/Application Support/Jobbuffet/data`, `%LOCALAPPDATA%\Jobbuffet\data`, `~/.config/Jobbuffet/data` |
| Stopping | the container's signal | the shell closes the server's stdin, which also happens if the shell crashes, so no server is left behind |
| Entering and leaving the demo | the process replaces itself | the server exits with a code that asks the shell to start it again (Windows has no exec) |
| Restart when the code changes | yes | no |

## One Jobbuffet, with Docker or a browser

The app never keeps a second set of data without saying so. At the start:

| Used last | What opens |
|---|---|
| Nothing chosen yet | the Jobbuffet at `localhost:8741`, Docker's default, if it answers; the app's own data if not. When both hold something, it asks once. |
| The running one | that one. If it doesn't answer in 10 seconds: try again, or use the app's own data. It opens by itself once it answers. |
| The app's own data | that, without asking |

- **The Data menu** shows which one is in use, changes it, and takes another port if `PORT` is set in `.env`. On Windows and Linux, Alt shows the menu. The choice is in `choice.json` beside the data folder; nothing is copied or merged.
- **Open in Browser**, in the same menu, opens the same Jobbuffet in the ordinary browser. With the app's own data that works while the app is open.
- **Only Jobbuffet, only this computer.** It is recognised by its `/health` answer before every load of the page, and `localhost` always means `127.0.0.1` in the app. The address stays `localhost:8741`, as in the browser, so the Capture bookmark is the same one.
- **The other server is left alone.** Quitting the app doesn't stop it. After a restart the page reloads, unless it holds unsaved changes or an application form is open. While it is away a notice covers the top of the page.
- **It can't open Docker's data folder itself.** Two servers on one folder [corrupt the database](data.md#journal-mode).

## Design choices

**Why a plain Python folder and not PyInstaller.** Both are one self-contained folder. The plain one keeps the checkout's layout, so no path code changes; it has no import analysis that can miss a module; and it has no packed launcher, the part of PyInstaller builds that antivirus programs often flag.

**Why Electron and not Tauri.** Tauri's shell is a few MB where Electron's is about 100 MB of the download. But Tauri uses each system's own web view, so three engines to test (WebKit on macOS, WebView2 on Windows, WebKitGTK on Linux), with recording formats and microphone prompts that differ in each, and it adds a Rust toolchain. Recording is a feature here and the server is a large part of the download either way, so one engine is worth the size.

## Filling an application form

Apply on a Greenhouse, Lever or Ashby role opens the employer's form in the window, under a bar with its address. Fill enters your contact details, saved answers and this role's drafts, outlines each one on the page and lists what was filled, what to check and what was left empty. You submit it on the page. Clear takes back what was filled and not changed since. Fill or an upload saves the role in Applications, and closing a form that was used asks once whether you applied. Docker and an ordinary browser have no Apply button; Posting opens a new tab as before.

`fill.js` holds the matching and the code that runs in the page, and uses nothing from Electron. The shell reads the page's fields, matches them itself, and passes in only the answers it matched.

What each system's page sends by itself, read from its public scripts in December 2026:

| | Résumé | Location | Other answers |
|---|---|---|---|
| Greenhouse | uploaded when chosen | looked up as typed | on submit |
| Lever | uploaded when chosen, then read to fill untouched fields | looked up as typed | on submit |
| Ashby | uploaded when chosen | looked up as typed | **each saved as it is entered** |

So the résumé and the location have buttons of their own, and on Ashby the app says what Fill sets off.

**The résumé** is the target and length last picked or shown for the role, built again when it is uploaded. If it would no longer hold what was shown, because the résumé or the role's copy was edited, or if it can't be built, nothing goes until you have looked or picked another. The uploaded file is kept, and Record applied keeps that same file with the application.

**The keyboard** starts in the bar. F6 goes to the form and back, and Tab past either end of one enters the other.

`smoke-forms.js` checks this in the installed app against copies of the three forms in `fixtures/`, with invented employers, and against a page that attacks. It has not been run on real employers' live forms, which can differ from the copies and change at any time.

- Google and similar sign-ins may refuse a browser inside an app. Use **Open in my browser**; the app doesn't pretend to be another browser.
- Dropdowns whose site offers no way to clear them stay filled after Clear, and stay listed.
- A form inside a frame on the employer's own site isn't filled. Greenhouse roles open Greenhouse's own copy of the form instead.

## Optional parts

None of these is in the download.

| Missing | What happens |
|---|---|
| Codex CLI | Settings says it isn't installed. If the user has it, it is found on their terminal's PATH and shares their existing sign-in. Claude and Jev keys work without it, and everything that needs no AI is unaffected. |
| Speech model | Voice offers to download one in Settings (160 or 670 MB). Until then the microphone points there. |
| ffmpeg | Nothing is lost: the page records 16 kHz WAV, which the server reads by itself. With ffmpeg on the PATH it records compressed audio as in Docker. |

## Building

The `desktop` workflow builds and checks every system. It runs by hand or on a `desktop-v*` tag, uploads the files and creates no release. By hand, on the system you are building for, with Node and Python 3.12 or later:

```sh
(cd web && npm ci && npm run build)
python3 desktop/build.py
cd desktop && npm ci && npm run build     # desktop/dist/app
```

On each system the workflow installs the app with the installer below, updates it while it is open, refuses a download with a wrong checksum, then drives the installed app with `desktop/smoke.js`: `/health`, the setup page, the microphone permission, a second instance, a transcribed sentence, the database a first start creates, the demo and back, the setup wizard to its end, filling copies of the three application forms, quitting, and killing the shell, with no process left after either. Then it starts a second Jobbuffet on port 8741, joins it, and checks that quitting leaves it running and that a stop and return are noticed.

## Installing without paid signing

The builds are not signed by an identified developer. The Mac app has the free ad-hoc signature that Apple silicon requires. The one-line installers avoid the warnings, because macOS and Windows warn about files that a browser marked as downloaded, and `curl` and `irm` add no such mark:

```sh
curl -fsSL https://github.com/nitinnat/jobbuffet/releases/latest/download/install.sh | sh                                      # macOS and Linux
curl -fsSL https://github.com/nitinnat/jobbuffet/releases/latest/download/install.sh | sh -s -- --uninstall                    # keeps the data; --delete-data removes it
```

```powershell
irm https://github.com/nitinnat/jobbuffet/releases/latest/download/install.ps1 | iex                                           # Windows
& ([scriptblock]::Create((irm https://github.com/nitinnat/jobbuffet/releases/latest/download/install.ps1))) -Uninstall         # keeps the data; -DeleteData removes it
```

To release, run the `release` workflow with the id of a finished `desktop` run and a tag. It checks every file, joins the jobs' `SHA256SUMS` into one and drafts the release; publish it from the draft. The installers check the download against that file, which catches a damaged download but not a tampered release, since both come from the same place. They install for the current user, need no administrator, and never touch the data.

**If you downloaded the file in a browser instead:**

- **macOS:** open the .dmg, drag Jobbuffet to Applications and open it. macOS says it could not verify the app: choose Done. Then System Settings → Privacy & Security → Open Anyway, and confirm.
- **Windows:** if the browser holds the file back, choose Keep. At "Windows protected your PC", choose More info → Run anyway. Windows 11 with Smart App Control on blocks unsigned apps with no way past it, however they were installed.
- **Linux:** `sudo apt install ./<file>.deb`, or `chmod +x` the AppImage and run it. An AppImage needs FUSE (`fusermount` and `/dev/fuse`); without it, it prints an error and stops, and `./<file>.AppImage --appimage-extract-and-run` starts it. `install.sh` unpacks the AppImage, so what it installs never needs FUSE.

## Restoring a backup

The app keeps the last 14 days in `backups/daily/` inside its data folder: `~/Library/Application Support/Jobbuffet/data` on macOS, `%LOCALAPPDATA%\Jobbuffet\data` on Windows, `~/.config/Jobbuffet/data` on Linux.

1. Quit Jobbuffet.
2. In the data folder, make a folder named `replaced` and move `jobbasaur.db` into it, along with `jobbasaur.db-journal` if there is one.
3. Open `backups/daily/`, pick a date, and copy everything inside it into the data folder, replacing what is there.
4. Open Jobbuffet.

## What the workflow has shown

| | Download | First start on the runner, until the setup page |
|---|---|---|
| macOS, Apple silicon | 173 MB | 3 to 4 s |
| macOS, Intel | 181 MB | 8 to 10 s |
| Windows x64 | 157 MB | 3 to 4 s |
| Linux x64 | 178 MB AppImage, 149 MB .deb | 2 to 3 s |
| Linux arm64 | 177 MB AppImage, 141 MB .deb | 1 to 3 s |

These sizes are from before the fonts for every script (`backend/fonts`) and HarfBuzz, which add about 10 MB.

The window itself shows in under 2 s, with "Starting Jobbuffet…" in it.

- **Gatekeeper is on there.** The app that `install.sh` installs has no quarantine mark and opens with no question, though `spctl` rejects it, as it does any app that isn't notarized. A copy given the mark a browser leaves was held back with the "Not Opened" dialog.
- **Windows:** the downloaded installer and the installed files have no `Zone.Identifier` stream.
- **Linux:** the .deb was installed on Ubuntu 22.04. The unpacked AppImage started, answered and quit in containers of Ubuntu 20.04, 24.04 and 26.04, Debian 12 and 13, and Fedora, x64 only. Distributions without glibc, such as Alpine, won't work.

It can't show:

- what SmartScreen or Smart App Control do on a real Windows 11 computer: the runner is Windows Server and reports no SmartScreen setting;
- the microphone on a Mac: nobody is there to answer the system's prompt, so the test stops at the prompt. Elsewhere it uses a simulated microphone, and the transcription check sends a recorded file;
- a real Linux desktop (menus, Wayland, Ubuntu 24.04's sandbox limits): it runs on a virtual display and in containers. Where the system forbids Chromium's sandbox, the launcher starts the app without it.

## Known limits

- **Updates.** The app doesn't look for them; running the installer again updates it. Electron's own updater needs a paid signature on macOS. A notice in the app when a newer release exists would work without one.
- **The Mac microphone permission** is likely to be asked for again after each update, because an ad-hoc signature changes with every build.
- **Other programs on the computer** can reach the server while the app is open, as with Docker: it has no login.
- **Closing the window quits the app**, so the hourly scan runs only while it is open, unless it uses a Jobbuffet in Docker.
- **Moving from Docker** to the app's own data: quit both, then copy the contents of `DATA_DIR` into the data folder above.
- **The unit tests on Windows** mostly fail, because they delete folders and databases that are still open, expect Unix file permissions or run a fake Codex script. The workflow lists them without failing. The daily backup and Codex have not been checked in the running app there.
- **Leaving the demo on Windows** can leave its folder of fictional data in the temporary folder, since its database is still open.

A phone client comes later.
