# Third-party notices

Jobbuffet is licensed under the Apache License 2.0 (see `LICENSE` and `NOTICE`). The container image and the web app it serves include the third-party software and data below. The license texts that don't travel with a package are in `licenses/`; the image carries them, with this file, in `/usr/share/licenses/jobbuffet/`.

## In the container image

| Component | Version | License | Where the text is |
|---|---|---|---|
| OpenAI Codex CLI and its code-mode host (binaries, left out with `--build-arg CODEX=0`) | rust-v0.177.4 | Apache-2.0, with a NOTICE (includes code derived from Ratatui, MIT) | `licenses/codex-LICENSE`, `licenses/codex-NOTICE` |
| pypdfium2 | 5.15.2 | Apache-2.0 and BSD-3-Clause; some data files CC-BY-4.0 | `pypdfium2-5.15.2.dist-info/licenses/` in site-packages |
| PDFium and the libraries built into pypdfium2's binary (FreeType, HarfBuzz, ICU, libjpeg-turbo, libpng, libtiff, OpenJPEG, Little CMS, zlib, Abseil, fast_float, Highway, simdutf, musl and others) | bundled with pypdfium2 | BSD-3-Clause, Apache-2.0, MIT, FreeType License, IJG, ICU, zlib and similar permissive licenses | `pypdfium2-5.15.2.dist-info/licenses/BUILD_LICENSES/` in site-packages |
| reportlab | 5.1.3 | BSD-3-Clause | `reportlab-5.1.3.dist-info/licenses/LICENSE` in site-packages |
| uharfbuzz, with HarfBuzz built in | 0.57.0 | Apache-2.0; HarfBuzz under the Old MIT license | `uharfbuzz-0.57.0.dist-info/licenses/LICENSE` in site-packages; HarfBuzz's is in `pypdfium2-5.15.2.dist-info/licenses/BUILD_LICENSES/` |
| anthropic (Python SDK) and its dependencies (httpx2, httpcore2, anyio, pydantic, pydantic-core, jiter, idna, h11, sniffio, truststore, typing-extensions, annotated-types, typing-inspection, docstring-parser, charset-normalizer, opentelemetry-api, pillow) | anthropic 2.21.0 | MIT, Apache-2.0, BSD-3-Clause, PSF-2.0, MIT-CMU | each package's `*.dist-info` in site-packages |
| sherpa-onnx (speech recognition) | 2.0.4 | Apache-2.0 | `sherpa_onnx-2.0.4.dist-info/licenses/LICENSE` in site-packages |
| ONNX Runtime, inside sherpa-onnx, and the libraries built into it | 1.28.2 | MIT; the libraries under their own permissive licenses | `licenses/onnxruntime-MIT.txt`, `licenses/onnxruntime-ThirdPartyNotices.txt` |
| ALSA library (`libasound`, a separate shared library inside sherpa-onnx's Linux package) | 2.0.0 (library version) | LGPL-2.1-or-later; source at https://github.com/alsa-project/alsa-lib | `licenses/LGPL-2.1.txt` |
| FFmpeg (a separate `ffmpeg` program, built by the `Dockerfile` without GPL or nonfree parts) | 9.1 | LGPL-2.1-or-later; source at https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz | `licenses/LGPL-2.1.txt` |
| Python | 3.12 (`python:3.12-slim` base image, Debian) | PSF-2.0; Debian packages under their own licenses | `/usr/share/doc/*/copyright` in the image |

The résumé PDFs use reportlab's built-in Helvetica (one of the PDF standard 14 fonts; metrics only, nothing embedded). What Helvetica lacks is drawn with the fonts below, and the PDF carries only the shapes it uses.

## Fonts for the résumé PDFs

In `backend/fonts/`, unchanged, in the desktop app too.

| Font | Version | For | License | Where the text is |
|---|---|---|---|---|
| Liberation Sans, regular and bold | 2.1.5 | Latin with any accent, Greek, Cyrillic | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |
| Noto Sans Arabic, Armenian, Bengali, Devanagari, Ethiopic, Georgian, Gujarati, Gurmukhi, Hebrew, Kannada, Khmer, Lao, Malayalam, Myanmar, Oriya, Sinhala, Tamil, Telugu and Thai, regular and bold | from https://github.com/notofonts/notofonts.github.io at `fd17544` | the script each is named for | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |
| Noto Sans Symbols, Noto Sans Symbols 2 | 2.003, 2.008 | arrows, check marks and other symbols | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |
| Noto Emoji | 3.002 | emoji, in one color | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |
| Droid Sans Fallback (copyright 2006 to 2010 Google) | 1.00c | Chinese | Apache-2.0 | `LICENSE` |
| M PLUS 1p | 1.062 | Japanese | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |
| Nanum Gothic | 3.020 | Korean | SIL Open Font License 1.1 | `licenses/fonts-OFL.txt` |

## In the desktop app

The desktop app (`docs/desktop.md`) carries the web app, the Python packages above with what is inside them (the ALSA library on Linux only), and:

| Component | Version | License | Where the text is |
|---|---|---|---|
| Electron, with Chromium and Node.js | 45.8.2 | MIT; Chromium's components under their own licenses | `LICENSE.electron.txt` and `LICENSES.chromium.html` beside the app |
| CPython, as built by python-build-standalone (includes OpenSSL, SQLite, zlib, libffi, XZ and others) | 3.12.16 (20261215) | PSF-2.0; the libraries under their own permissive licenses | `server/python` in the app's resources |
| tzdata (Windows only) | 2026.6 | Apache-2.0; the time zone data is public domain | `tzdata-2026.6.dist-info` in site-packages |

It has no Codex CLI, ffmpeg or speech model.

## In the web app

| Component | Version | License | Where the text is |
|---|---|---|---|
| Inter (variable font, via @fontsource-variable/inter) | 5.3.2 | SIL Open Font License 1.1 | `licenses/inter-OFL.txt` |
| React, React DOM, scheduler | 19.3.1, 19.3.1, 0.28.0 | MIT | `licenses/react-MIT.txt` |
| Tailwind CSS (generated CSS, including its preflight) | 4.3.5 | MIT | `licenses/tailwindcss-MIT.txt` |

Build-only tools (Vite, its React plugin, the Tailwind compiler, lightningcss and their dependencies) are not shipped.

## Data

| Data | Source | Status |
|---|---|---|
| `defaults/dol.json`, `defaults/sponsors.json` (H-1B LCA and PERM filing counts, wages and employer names) | US Department of Labor, Office of Foreign Labor Certification, LCA and PERM disclosure data (fiscal years 2025 and 2026), https://www.dol.gov/agencies/eta/foreign-labor/performance | US federal government work, public domain (17 U.S.C. 105) |
| H-1B employer approvals in `defaults/sponsors.json` | US Citizenship and Immigration Services, H-1B Employer Data Hub, https://www.uscis.gov/tools/reports-and-studies/h-1b-employer-data-hub | US federal government work, public domain |
| JSON Resume schema (`tests/json-resume/schema.json`, used by the tests, not in the image or the desktop app) | https://github.com/jsonresume/jsonresume.org (`packages/schema`, 1.11.0) | MIT, `tests/json-resume/LICENSE.md` |
| Fictional persona and demo data (`backend/fixtures/`, `examples/`, `backend/demo.py`) | Written for this project | Apache-2.0 with the project |

Sponsor data shows past filings, not a promise to sponsor. Immigration and tax figures are informational, not legal or tax advice.

## Services

The app can call third-party services you choose to use: public job boards and their posting APIs, SEC EDGAR, Wikidata, GDELT, Hacker News (Algolia), Jobicy, and the AI providers (OpenAI through the Codex CLI, Anthropic, TypeSafe). Their terms apply to your use of them. Jobbuffet is not affiliated with or endorsed by any of them.
