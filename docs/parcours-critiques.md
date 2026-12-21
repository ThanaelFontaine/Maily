# Critical user journeys

The journeys that must keep working for a person using Maily (local app, local API, MCP server), with how to run each one by hand, what to expect, and what runs them automatically. Use it as the non-regression checklist before a release.

- Last verified: 2026-12-05
- Commit of `origin/main` verified: `ae82453900bb43fa2bb67c0410071e8588b83575` (version 0.10.2 plus the 9 security and CI commits merged since, before 0.10.3)
- Environment: macOS, Python 3.12 from `uv sync --locked`, everything local, fictitious data only (demo mode), no real mailbox, no network to a provider.
- "Automated" results marked "suite" come from the full `uv run pytest` run of the same day on that commit (green: 810 passed, 5 skipped: Pillow absent, the GUI contrast audit, three Windows-only tests), re-run for this page.

## P1. Start the app and the local API on demo data

- **Proves:** the local API starts, serves the interface, and refuses requests without the token.
- **Run:**
  ```bash
  uv run python scripts/demo.py --port 8765 --data-dir /tmp/maily-demo
  curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/health            # 200
  curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/accounts          # 401, no token
  ```
  The demo prints its launch address with the token (`/#k=<token>`, or pass `--token`); send it as `Authorization: Bearer <token>`. `GET /accounts` then returns the three fictitious accounts.
- **Expected:** 200, then 401 without token, then 3 accounts (`example.com`, `example.org`, `example.net`).
- **Automated:** `tests/test_api.py`, `tests/test_api_static.py` (`test_index_never_serves_the_token`, `test_static_served`), `tests/test_demo.py` (the demo refuses the real data folder).
- **Result 2026-12-05:** green (manual: `/health` 200, `/accounts` 401 without token, 3 accounts; the page served at `/` now carries a `Content-Security-Policy` header and never the token; suite green).

## P2. List and read messages

- **Proves:** the unified inbox, one account, a full message, its sanitized HTML and its attachments.
- **Run:** with the token of P1: `GET /messages?limit=100`, `GET /messages?account_id=2`, `GET /messages/1`, `GET /messages/1/html`, `GET /messages/1/attachments`, `GET /messages/1/attachments/1/download`.
- **Expected:** 9 inbox messages in the unified view, 2 for account 2; the message has its subject and body; the HTML answer carries `X-Maily-Blocked-Remote: 0` and no script; the attachment list holds `meeting-minutes.pdf`; the download returns the demo file.
- **Automated:** `tests/test_store_listing.py`, `tests/test_api_v2.py`, `tests/test_sanitize.py`, `tests/test_attachments.py`.
- **Result 2026-12-05:** green (manual: 9 inbox messages, 2 for account 2, subject read, HTML 200 with `X-Maily-Blocked-Remote: 0` and no script, attachment `meeting-minutes.pdf` listed and downloaded with 200; suite green). The sanitizer now removes relative links and `#x` anchors and adds `target="_blank"` to the others (see P12).

## P3. Actions on a message: archive, trash, restore

- **Proves:** the reading-pane actions change the local state and are reversible.
- **Run:** with the token: `POST /messages/1/modify` with `{"remove_labels":["INBOX"]}` (archive), then `GET /messages?archived=true`; `POST /messages/1/modify` with `{"add_labels":["INBOX"]}`; `POST /messages/2/trash`, `GET /messages?trashed=true`, `POST /messages/2/untrash`.
- **Expected:** each call answers `{"ok":true}`; the inbox drops from 9 to 8 after the archive and returns to 9; the trash holds message 2, then is empty after the restore.
- **Automated:** `tests/test_actions.py`, `tests/test_accounts_service.py` (`test_trash_message_imap`), `tests/test_sync_labels.py`.
- **Result 2026-12-05:** green (manual: archive 9 to 8 with 1 archived, restore to 9, trash 1 then untrash 0 with the inbox back to 9; suite green).

## P4. Search

- **Proves:** local full-text search across accounts, empty result for an unknown word.
- **Run:** `GET /search?q=meeting`, then `GET /search?q=zzzqqq` (with the token).
- **Expected:** two results ("Thursday's progress meeting", "General meeting on October 12"), then an empty list.
- **Automated:** `tests/test_store.py`, `tests/test_api.py`.
- **Result 2026-12-05:** green (manual: 2 results then an empty list; suite green).

## P5. The web interface in a real browser

- **Proves:** the page served by FastAPI loads, lists mail, opens a message, runs archive, trash and restore from the buttons, searches and opens Settings, without a script error.
- **Run:** start the demo (P1), open `http://127.0.0.1:8765/` in a headless Chromium (Playwright), then: select the first account, open the first message, click *Archive*, open *Archived*, trash a message, open *Trash*, click *Restore*, type `meeting` in the search box, open *Settings* then *About*. Watch the page console.
- **Expected:** the message list appears; opening a message shows its subject in the reading pane and a sandboxed frame; the lists follow each action (the archived message leaves the inbox and shows in *Archived*, the trashed one shows in *Trash* and leaves it after *Restore*); the search shows the matching row; *About* shows `Version 0.10.2` and the demo data folder; no console or page error.
- **Automated:** none for the browser flow (the API behind it is covered by P1 to P4; `tests/test_frontend_defaults.py` and `tests/test_i18n.py` cover the static side). The packaged app has `--self-check --window` in `build.yml`.
- **Result 2026-12-05:** green (headless Chromium, one-off Playwright script not kept in the repository: list loads, opening a message fills the reading pane in a frame with `sandbox="allow-popups"`, *Archive* moves the mail to *Archived* and out of the inbox, *Trash* then *Restore* empties *Trash*, `meeting` finds the 2 rows in the unified view, *About* shows `Version 0.10.2` and the demo data folder; 0 page errors). Console: the only messages are the sandbox refusing scripts in the popup opened from a mail link (P12), expected. Search from a single account is scoped to that account, as before.

## P6. Connect an account, and send

- **Proves:** adding a Google or IMAP account, syncing it, removing it, and sending through the outbox.
- **Run:** in the app, *+ Add account* (Google OAuth in the browser, or IMAP with host, port and password). By hand this needs a real Google OAuth client or a real IMAP mailbox.
- **Expected:** the account appears in the rail, its mail is imported, *Disconnect* removes its secrets and local copy, a sent message is never sent twice.
- **Automated:** `tests/test_accounts_service.py` (`test_add_google_account_*`, `test_add_imap_account_ok`, `test_add_imap_account_bad_credentials`, `test_logout_account_deletes_secret_and_cache`), `tests/test_sync.py`, `tests/test_imap_sync.py`, `tests/test_outbox.py`, `tests/test_sender.py`, `tests/test_auth.py`, all on test doubles.
- **Result 2026-12-05:** green for the doubles (suite, including the malformed-mail sync test and the purge on disconnection). Real connection and real send: not verifiable locally (needs a real provider account, forbidden for this check). In demo mode `POST /send` answers an error and `POST /accounts/1/sync` answers `{"changed":0}`.

## P7. The MCP server

- **Proves:** the nine tools are registered and answer with the documented shape.
- **Run:** `uv run pytest tests/test_mcp_server.py`. To use it for real, add it to an assistant as described in `docs/MCP.md`.
- **Expected:** `maily_list_accounts`, `maily_list_messages`, `maily_get_message`, `maily_search`, `maily_sync`, `maily_export_eml`, `maily_download_attachment`, `maily_trash`, `maily_send` are all registered.
- **Automated:** `tests/test_mcp_server.py` (`test_all_tools_registered`, `test_get_message_lists_real_attachments`), `tests/test_mcp_guard.py` (the confirmation of `maily_send` and `maily_trash`).
- **Result 2026-12-05:** green (suite, `tests/test_mcp_server.py` and `tests/test_mcp_guard.py` included; the tools write attachments and `.eml` through the new marked-as-downloaded path, covered by `tests/test_quarantine.py` and `tests/test_save_from_mail.py`). A session with a real assistant over stdio: not verifiable locally here (needs an MCP client and real accounts).

## P8. Text check

- **Proves:** no em dash or en dash, no personal path or address in any tracked text file (CI job `check-text`).
- **Run:** `python3 scripts/check_text.py`
- **Expected:** `check-text ok (N files)`, exit 0.
- **Automated:** `.github/workflows/tests.yml` (job `check-text`), `tests/test_check_text.py` (`test_the_repository_itself_passes`).
- **Result 2026-12-05:** green (`check-text ok (144 files)`), and `python3 scripts/check_workflows.py` answers `check_workflows ok (3 workflows: GitHub-hosted runners only, actions pinned)`.

## P9. Launcher self-check

- **Proves:** the launcher starts and the embedded pieces work (frontend, migrations, encryption, TLS bundle, local API libraries, window library).
- **Run:** `uv run python run_maily.py --version` then `uv run python run_maily.py --self-check`
- **Expected:** `Maily 0.10.2`, then eight `ok` lines and `Self-check passed.`, exit 0.
- **Automated:** `tests/test_selfcheck.py`, and `--self-check --window` on every built binary in `build.yml`.
- **Result 2026-12-05:** green (version 0.10.2, 8 checks ok, exit 0). With `--window` on macOS: `ok window: page loaded (cocoa backend)`, `Self-check passed.`, exit 0: the real window starts and loads the page with the new socket, launch proof and Content Security Policy.

## P10. Build the downloadable apps

- **Proves:** PyInstaller builds the macOS, Windows and Linux apps, and each built binary passes its self-check.
- **Run:** `uv sync --group build` then the steps of `docs/BUILD.md`; or push a branch that touches the packaging (the paths listed in `.github/workflows/build.yml`), or run the Build workflow by hand (`workflow_dispatch`).
- **Expected:** `Maily.app` and the `.dmg`, the Windows zip, the Linux archive, with their `.sha256` files.
- **Automated:** `.github/workflows/build.yml` (on a pushed branch that touches the packaging, by hand, and from `release.yml`), `tests/test_release_workflow.py`.
- **Result 2026-12-05:** not rebuilt locally (the `build` dependency group is not installed here). The Build workflow passed on the branches of the security lots on 2026-12-04 (runs 47345946761 for the socket and launch proof of MAIL-21, 47349506632, 47349558145), macOS arm64, Windows x64 and Linux x64, with the Linux archive self-checked on fedora:latest, debian:trixie and ubuntu:24.04. None of those branches holds the page policy and link change of PR 57, so its first build with the window self-check on Windows and Linux is the release of 0.10.3 (`release.yml` calls `build.yml` before it publishes). The Tests workflow of `ae82453` on `main` is green, and so is its Release workflow.

## P11. A mail with inline images (`cid:`)

- **Proves:** the reading pane shows the inline images of a mail, and a hostile Content-ID can neither inject markup nor load anything (MAIL-35).
- **Run:** on a throwaway demo data folder, add a message whose HTML holds `<img src="cid:logo1@example.com">`, a `cid:` with a space, and a `cid:` in plain text, with attachments carrying those Content-IDs (one of them hostile, with a quote and a tag in it) and a small PNG cached as their file. Serve the API with `inline_fn=make_attachment_fns(...)[1]` (the demo does not wire `inline_fn`), then `GET /messages/<id>/html` and open the message in a headless Chromium.
- **Expected:** the legitimate Content-IDs (`logo1@example.com`, `image001.png@01D6A5B2.4F3C2A10`) become `data:image/png;base64,...` and the images load (natural width 1); the hostile one and the one with a space stay `cid:` and nothing loads; the plain text `cid:logo1@example.com` is untouched; no `onerror` in the frame.
- **Automated:** `tests/test_attachments.py` (`test_attachments_endpoints`, `test_hostile_content_id_with_space_is_ignored`, `test_cid_in_the_text_is_not_rewritten` and the msg-id shapes), `tests/test_sanitize.py`, `tests/test_frontend_defaults.py` (the frame CSP).
- **Result 2026-12-05:** green on the suite (`tests/test_attachments.py`, `tests/test_sanitize.py` and `tests/test_frontend_defaults.py` pass on `ae82453`). The manual replay of 2026-11-27 was not redone: the sanitizer change since then (links) does not touch `cid:` images.

## P12. Links in a mail and the window page policy (MAIL-21)

- **Proves:** an HTML mail displays as before, its links never replace the reading frame (they open in a new window), a link that is relative or `javascript:` is dead, and the window page carries its Content Security Policy.
- **Run:** on a throwaway demo data folder, set the HTML of a message to a paragraph with an absolute link `https://example.com/page`, a relative link, a `#x` anchor, a `mailto:` link, a `javascript:` link and a `<script>`; serve the demo (P1); `GET /messages/<id>/html`; in a headless Chromium open the page, open the message, click each link. For the window: `uv run python run_maily.py --self-check --window` (macOS, needs a screen session).
- **Expected:** the HTML answer keeps `target="_blank"` and `rel="noopener noreferrer nofollow"` on the absolute and `mailto:` links, has no `href` on the others and no script; the frame has `sandbox="allow-popups"` and keeps showing the mail after every click; the absolute link opens a new window and the others do nothing; `GET /` carries `content-security-policy: default-src 'none'; script-src 'self' 'unsafe-eval'; ...; object-src 'none'; base-uri 'none'; form-action 'none'`; the window self-check ends with `ok window: page loaded` and `Self-check passed.`.
- **Automated:** `tests/test_sanitize.py` (links, `allow-popups` in the frame), `tests/test_api_static.py` (page policy, no inline script or handler), `tests/test_bootstrap_window.py`, `tests/test_runtime.py`.
- **Result 2026-12-05:** green (all of the Expected, by hand in headless Chromium with the same one-off script, and the real macOS window self-check). Not verifiable locally: a click on a link inside the real window (pywebview's Cocoa view hands a `target="_blank"` link to the system browser by default, read in its source, not clicked here; Windows and Linux windows not run), and a real mail from a provider.

## P13. Release checks beyond the journeys

- **Proves:** the lock file matches the project, the update check and the TLS bundle work against the real servers, the Google sign-in exchanges its code, the published files match their checksums, and no known vulnerability is left open.
- **Run:**
  1. `uv lock --check`
  2. `uv run python -c "from core import updates; print(updates.fetch_latest())"`, and `uv run python run_maily.py --tls-selftest` (`Maily --tls-selftest` on a binary); both make one real network request.
  3. The `certifi` bundle, in the environment and in each archive, holds no certificate of `emSign ECC Root CA - G3`.
  4. The real `InstalledAppFlow` against a local fake token endpoint: authorization address with PKCE, code exchange, refresh.
  5. `shasum -a 256 -c <file>.sha256` on every downloaded file.
  6. `gh api repos/ThanaelFontaine/Maily/dependabot/alerts` (needs the rights of a maintainer).
- **Expected:** exit 0; the tag and the address of the latest release, then `TLS OK`; no such certificate; a token, then a refreshed one; `OK` for each file; no open alert.
- **Automated:** the logic of the update check in `tests/test_updates.py`; the sign-in in `tests/test_auth.py`, on a fake flow, so item 4 stays by hand; `--tls-selftest` on the Linux archive in `build.yml`; the checksums in `release.yml`, before it publishes.
- **Result 2026-12-21:** green for items 1, 2, 3 (environment only) and 6, on version 0.10.3. Not replayed: item 3 in the archives, items 4 and 5.

`Build` does not run on a push to `main`: it runs through `Release` once the version is new. To get the binaries of a `main` that keeps the same version, run it by hand (`gh workflow run build.yml --ref main`); it publishes nothing and keeps the files for 7 days.

## How to add a journey

1. Add a section `P<next number>` with the same six fields: what it proves, how to run it (exact command or steps, on demo or fictitious data only), expected result, automated or manual, result of the day.
2. Prefer an automated test: name it in the section, and keep manual steps only for what a test cannot do.
3. If it cannot be checked locally, write "not verifiable locally" and say why.
4. Update the date and the commit at the top each time the page is re-run. Use only `example.com`, `example.org` or `example.net` addresses, and run `python3 scripts/check_text.py`.
