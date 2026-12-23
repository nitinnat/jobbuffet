# Third-party notices

Jobbasaur is licensed under the Apache License 2.0 (see `LICENSE` and `NOTICE`). The container image and the web app it serves include the third-party software and data below. The license texts that don't travel with a package are in `licenses/`; the image carries them, with this file, in `/usr/share/licenses/job-hunt/`.

## In the container image

| Component | Version | License | Where the text is |
|---|---|---|---|
| OpenAI Codex CLI and its code-mode host (binaries, left out with `--build-arg CODEX=0`) | rust-v0.177.4 | Apache-2.0, with a NOTICE (includes code derived from Ratatui, MIT) | `licenses/codex-LICENSE`, `licenses/codex-NOTICE` |
| pypdfium2 | 5.15.2 | Apache-2.0 and BSD-3-Clause; some data files CC-BY-4.0 | `pypdfium2-5.15.2.dist-info/licenses/` in site-packages |
| PDFium and the libraries built into pypdfium2's binary (FreeType, HarfBuzz, ICU, libjpeg-turbo, libpng, libtiff, OpenJPEG, Little CMS, zlib, Abseil, fast_float, Highway, simdutf, musl and others) | bundled with pypdfium2 | BSD-3-Clause, Apache-2.0, MIT, FreeType License, IJG, ICU, zlib and similar permissive licenses | `pypdfium2-5.15.2.dist-info/licenses/BUILD_LICENSES/` in site-packages |
| reportlab | 5.1.3 | BSD-3-Clause | `reportlab-5.1.3.dist-info/licenses/LICENSE` in site-packages |
| anthropic (Python SDK) and its dependencies (httpx2, httpcore2, anyio, pydantic, pydantic-core, jiter, idna, h11, sniffio, truststore, typing-extensions, annotated-types, typing-inspection, docstring-parser, charset-normalizer, opentelemetry-api, pillow) | anthropic 2.21.0 | MIT, Apache-2.0, BSD-3-Clause, PSF-2.0, MIT-CMU | each package's `*.dist-info` in site-packages |
| Python | 3.12 (`python:3.12-slim` base image, Debian) | PSF-2.0; Debian packages under their own licenses | `/usr/share/doc/*/copyright` in the image |

The résumé PDFs use reportlab's built-in Helvetica (one of the PDF standard 14 fonts; metrics only, nothing embedded).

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
| Fictional persona and demo data (`backend/fixtures/`, `examples/`, `backend/demo.py`) | Written for this project | Apache-2.0 with the project |

Sponsor data shows past filings, not a promise to sponsor. Immigration and tax figures are informational, not legal or tax advice.

## Services

The app can call third-party services you choose to use: public job boards and their posting APIs, SEC EDGAR, Wikidata, GDELT, Hacker News (Algolia), Jobicy, and the AI providers (OpenAI through the Codex CLI, Anthropic, TypeSafe). Their terms apply to your use of them. Jobbasaur is not affiliated with or endorsed by any of them.
