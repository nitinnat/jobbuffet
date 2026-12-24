# Security

## Threat model

Jobbuffet is a single-user app that runs on your own computer. It holds sensitive data (your résumé, contacts from your LinkedIn export, immigration details, API keys), so the design keeps it reachable only from that computer.

**No authentication, by design.** The port is published on `127.0.0.1` only, so other machines can't connect. In exchange, the server defends against the ways a web page in your own browser could reach it:

- **Host allowlist:** requests must carry `Host: localhost:PORT` or `127.0.0.1:PORT`, which blocks DNS-rebinding attacks.
- **Origin and content-type checks:** every state-changing request needs a matching `Origin` and `Content-Type: application/json`, which a cross-site form or simple request can't send (CSRF).
- **Outbound requests:** fetches of user-supplied URLs (Vet) refuse private, loopback and cloud-metadata addresses (SSRF), and the server only sends GETs except to the AI providers you turn on and to Google's sign-in when you connect Gmail.
- **Container:** the code is mounted read-only, the root filesystem is read-only, the process runs as a non-root user with all capabilities dropped and `no-new-privileges`.
- **Secrets:** API keys come from `.env` or Settings and are stored in `DATA_DIR/llm-settings.json`, outside the checkout. They are never sent back to the page.
- **Gmail:** the sign-in asks for read-only access and is kept in `DATA_DIR/gmail.key`, outside the database and its backups. It uses PKCE and a one-time state, and Google sends the browser back to `127.0.0.1` only.

**Out of scope:** exposing the app on a LAN, behind a reverse proxy or on the internet. Don't. There is no login, so anyone who can reach the port can read and change everything. Use a VPN or SSH tunnel to your own machine if you need remote access.

## Reporting a vulnerability

Report privately through GitHub's private vulnerability reporting: https://github.com/nitinnat/jobbuffet/security/advisories/new. Please don't open a public issue. Include the version or commit, what an attacker can do, and steps to reproduce, with personal data removed. You'll get a reply within a week.
