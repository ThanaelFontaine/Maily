# Changelog

All notable changes to Maily are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Maily uses [Semantic Versioning](https://semver.org/). Each version below has a matching GitHub release, created automatically by the CI with the section of this file as its notes.

## [Unreleased]

### Security

- A mail that repeats an inline image thousands of times can no longer make the reading pane build a huge page: every image is still shown once, repetitions share a budget of 16 MiB per message, and the references beyond it are left as they are (MAIL-40).

### Changed

- The MCP server runs on version 2 of the MCP SDK and speaks protocol 2026-07-28 as well as the older ones: a client set up for Maily today needs no change. Sending and trashing ask for your agreement exactly as before; with the new protocol, where the question and the answer travel in two calls, an agreement works once, within five minutes, and only for the message you were shown. The server now gives its clients the version of Maily, and the JSON text of the results is compact.
- The build documentation (`docs/BUILD.md`) now says that the Linux archive is also run with `--tls-selftest` on clean systems: a real TLS connection to Google through the embedded `certifi` (MAIL-9).

## [0.10.3] - 2026-12-05

A security release that follows 0.10.2: it hardens the files Maily writes from a mail, the app window, the local server and the logs. The only other changes are the saving of attachments and `.eml` files from the window, which now works on macOS and Windows, and the CI.

### Security

- The window's page carries a Content Security Policy (scripts from the local server only, no object, base URL or form, connections to itself only). The links of a mail open in a new window (`target="_blank"`, reading frame `sandbox="allow-popups"`) and relative links are removed, so a click can no longer show a page in place of the reading frame, with no address bar (MAIL-21).
- The local server now serves on the very socket Maily bound, so no other program can take its port in between; `/health` answers a challenge with a proof that needs the launch token, and Maily refuses a server that does not give it. `runtime.json`, which holds the token of a launch, is deleted when the window closes. Reading the sender and the preview of a mail takes linear time whatever the header or the HTML (MAIL-21).
- Log redaction is complete (MAIL-23): the keys `pass`, `passwd`, `pwd`, `secret` and `id_token` are covered, a quoted value with spaces and an `Authorization` header are redacted whole, and the records of every logger of the process (uvicorn, the Google libraries) are redacted, not only those of Maily. A badly formed log call never raises because of it.
- A file name saved from a mail is capped at 200 bytes of UTF-8, cut on a character boundary, so that a name made of long characters can no longer make the save fail (MAIL-26).
- An attachment whose download finishes after its account was disconnected no longer leaves a file in the data folder (MAIL-37).
- A mail that uses the same inline image many times makes one read of that image, not one per reference (MAIL-40).
- Files that `maily_download_attachment` and `maily_export_eml` write are now marked as coming from the internet before their content is written: the quarantine properties on macOS (agent `Maily`), a `Zone.Identifier` stream with `ZoneId=3` on Windows. Where the system has no such mark (Linux, a Windows volume without named streams) the file is written as before. If a supported mark cannot be set, nothing is saved (`quarantine_failed`). The mark is not a virus scan (MAIL-25).
- `dest_path` can no longer change the extension of the saved file, and write errors no longer reveal the full path (`save_failed`, `download_failed`, `export_failed`).

### Fixed

- Saving an attachment or a message as `.eml` from the app window now works, and on macOS and Windows the saved file is marked as coming from the internet like the files of the MCP tools. The window used to rely on the web view's own download, which Maily keeps off (the web view cancels the download), so nothing was saved on macOS and Windows; it now calls new local API routes (`POST /messages/{id}/attachments/{att_id}/save`, `POST /messages/{id}/eml/save`) that write in Downloads and say where the file went, in the five languages (MAIL-25).

### Changed

- The CI check of the workflows compares matrix keys without regard to case, as GitHub does, and refuses any file of the workflows folder that is not `.yml` or `.yaml` (MAIL-38).
- The CI also runs the tests marked `windows` on a Windows machine (job `pytest-windows`, `pytest -m windows`). It only runs in the CI; nothing changes in how Maily works (MAIL-25).

## [0.10.2] - 2026-11-27

A corrective release that follows 0.10.1: two security fixes (a crafted Content-ID in the reading pane, the release workflow's write token) and a Windows launch fix. Nothing else changes in how Maily works.

### Fixed

- On Windows, writing `runtime.json` at launch called `os.fchmod`, which does not exist there before Python 3.13: the call is now guarded for POSIX, like the other private-file writes. Nothing changes on macOS and Linux, where the file stays `0600` (MAIL-22).

### Changed

- The CI refuses a workflow that names a runner of our own or an action not pinned by a full commit SHA (`scripts/check_workflows.py`, in the `check-text` job). The workflows already complied; the check keeps them so.
- Two GitHub Actions updated: `actions/checkout` 7.0.1 and `astral-sh/setup-uv` 10.3.3 (Dependabot). They only run in the CI.

### Security

- A crafted Content-ID could move the quotes of the sanitized HTML when an inline image was substituted, and make the reading pane load a remote image (tracking pixel, IP address) although remote images were blocked. The `cid:` substitution now happens on the `src` value inside the sanitizer, only for a Content-ID shaped like a message id, and the reading frame carries a Content Security Policy (`img-src data:`, plus `http:` and `https:` once remote images are allowed). Regression tests keep both (MAIL-35).

- The `publish` job of the release workflow no longer leaves its write token in `.git/config`: the checkout runs with `persist-credentials: false` (as every other checkout of the repository), and the tag is pushed with the token given to that one command as an inline header, masked in the log and never written to the git configuration. A test refuses any checkout of the workflows that keeps its credentials (MAIL-36).

## [0.10.1] - 2026-11-09

A corrective release that follows 0.10.0: dependency updates and install instructions. Nothing changes in how Maily works.

### Security

- Dependencies: `oauthlib` 4.0.1, which closes the high-severity advisory GHSA-3jp2-3mrg-2vxc (Dependabot alert 69), with the monthly update of the uv group (fastapi 0.162.0, google-api-python-client 2.201.0, cryptography 50.0.2 and others; `opentelemetry-api` now arrives with fastapi). The advisory concerns OAuth servers that use the "device" flow; Maily, which is only an OAuth client of Google and does not use that flow, was not exposed: the update is made as hygiene. A test keeps the lock file past the vulnerable range (MAIL-34).

### Changed

- The one-line install commands of the README now use the installers attached to the latest release (`releases/latest/download/install.sh` and `install.ps1`, with their build attestation) instead of the copies on `main`; the `MAILY_VERSION` examples in the installer headers now show 0.10.0 (MAIL-34).

## [0.10.0] - 2026-11-09

A security release: update to it. It closes the findings of the security audit of 7 November 2026 that concern Maily (MA-1, MA-3, MA-4, MA-5, MA-7; MA-6 is done on the website, see below).

**If you use Maily with an AI assistant (MCP):** `maily_send` and `maily_trash` now need your agreement. A client that supports MCP elicitation (Claude Code in an interactive session) shows you a box before each call. A client that cannot ask refuses until you set `MAILY_ALLOW_SEND=1` (resp. `MAILY_ALLOW_TRASH=1`) in the environment of the Maily server: it is off by default and is a standing agreement. Whatever the client, one send goes to at most 5 recipients, and the server allows at most 10 sends and 30 trashes per hour. See [docs/MCP.md](docs/MCP.md#3-safety-rules).

### Security

- Inline images (`cid:`): the image type declared by a message is now checked against an allow-list of raster formats (PNG, JPEG, GIF, WebP, BMP, AVIF) before the image is shown; a forged type can no longer inject markup into the reading pane, and SVG is never displayed inline (MAIL-17, MA-3).
- MCP read tools (`maily_list_messages`, `maily_search`, `maily_get_message`): the content of received emails is now returned as untrusted data, in an `untrusted_email_content` object next to a fixed `notice`; long fields are cut (`truncated: true`), and text imitating the envelope or the notice is broken with a visible middle dot. The previous top-level fields are deprecated and will be removed in a later version (MAIL-34, MA-1).
- Disconnecting an account now erases its whole local copy: messages, cached attachment files (only inside the `attachments` folder, links never followed) and search index (FTS5 `secure-delete`, or a rebuild on SQLite older than 3.42), with SQLite `secure_delete` on and the write-ahead log truncated; `Maily --self-check` now requires SQLite 3.42 or later (MAIL-34, MA-7).
- Release provenance: every file of a release (the three apps and their three fixed-name copies, `install.sh`, `install.ps1` and the `.sha256` files, 13 files in all) now carries a signed build attestation tied to this repository and to the release workflow, checked by `gh attestation verify` (see *Verify a download* in `SECURITY.md`). The installers verify it when the GitHub CLI is installed and signed in, stop and install nothing if it is invalid, and `MAILY_REQUIRE_ATTESTATION=1` refuses to install what could not be checked; they pin the check to `refs/heads/main` and refuse files built on a self-hosted runner. A published release is never completed or modified afterwards, and a manual dry run of the release workflow checks the whole chain without tagging or publishing (MAIL-34, MA-5).
- Sync: a malformed message (unknown charset, absurdly nested multiparts) no longer stops the IMAP or Gmail sync: an unknown charset is decoded as UTF-8 with replacement characters, and a message that still cannot be read is stored as a placeholder card (headers only, local label `MAILY_UNREADABLE`, one log line without content); IMAP now saves its resume point after each message and restarts a folder from zero when its UIDVALIDITY changes (MAIL-34, MA-4).
- MCP tools `maily_send` and `maily_trash` are now guarded by the server, not only by a sentence of their description: each call needs the human's agreement, asked through MCP elicitation (a form with a checkbox showing the profile, the recipients as the sending code reads them, the subject and the start of the message; decline, cancel, error or a 5 minute delay refuse, with no fallback on the variable), or, for a client that cannot ask, `MAILY_ALLOW_SEND=1` / `MAILY_ALLOW_TRASH=1` (off by default, only the value `1`). At most 5 recipients (`to` and `cc`) per send, 10 sends and 30 trashes per sliding hour for the whole data folder, lowered only by settings. Every attempt is written to a journal `mcp_guard.sqlite` (mode 0600, never the message body, 90 days), erased for a profile when its account is disconnected; if the journal cannot be opened the tool refuses. The tools carry the MCP annotations `destructiveHint` (send, trash) and `readOnlyHint` (the four read tools) (MAIL-34, MA-1).
- Website (<https://maily.thanaelfontaine.eu>, its own repository): the publication chain now pins each action to a commit and `wrangler` to an exact version installed with `npm ci`, with no download by `npx` at deploy time (MAIL-34, MA-6). Nothing to do on your side.

### Changed

- `maily_send`: recipients are now sent as bare addresses (a display name is dropped, so what the human sees in the agreement box is exactly what is sent); an address with quotes, a local part over 64 characters, over 254 characters in all, or a local part that is not ASCII is refused. A client without MCP elicitation (Claude Desktop is to be checked) now has to set `MAILY_ALLOW_SEND=1` / `MAILY_ALLOW_TRASH=1` to send or trash; the `mcp` dependency floor is now `>=1.10,<2` (elicitation arrived in 1.10).
- `install.sh` and `install.ps1` now live in this repository (`packaging/install/`) and are attached to each release from this version (`releases/latest/download/`); the one-line install commands of the README keep using the copies on `main` (`raw.githubusercontent.com`); the website addresses still serve the previous installer, without the attestation check. Versions older than 0.10.0 have no attestation: the installers install them with a warning (MAIL-34, MA-5).

## [0.9.2] - 2026-11-02

A security release: update to it.

### Security

- Attachments and `.eml` files saved by the MCP tools: hardened file names, restricted to the Downloads, Desktop and Documents folders, never overwrite an existing file.
- IMAP: the server certificate is verified.
- Local API: the token changes at each launch and is no longer served by the page `/`.

### Changed

- The scripts (`scripts/claude_client.py`) read the API token in `runtime.json`; it is no longer kept in `secrets.enc`.
- An IMAP server whose certificate is invalid or self-signed is refused, with a message in the interface.

## [0.9.1] - 2026-10-26

A security release: update to it. The apps of 0.9.0 embed an outdated certificate bundle and outdated libraries, and the Linux archive could not open its window on Debian 13. It is also the first version under the PolyForm Shield 1.0.0 license (see *Changed*).

### Security

- **Safer CI.** Every action of the workflows is pinned to a commit (the version stays in a comment, and Dependabot keeps both up to date), checkouts keep no credentials unless they push, and the `Release` workflow can write only in the job that publishes. `.github/dependabot.yml` opens at most one monthly pull request per group for the version updates of the Python dependencies and the actions (security updates are not held by that monthly schedule), nothing merges by itself.
- **Text check.** A `check-text` job (`python3 scripts/check_text.py`) fails the CI on an em or en dash or on a personal path or address in any tracked file.
- **Dependencies updated for security advisories.** `certifi` 2026.10.23 (the CA bundle embedded in the apps no longer trusts the compromised emSign root, GHSA-6q48-6c7w-9gw2), `urllib3` 2.8.0 (three advisories, one in the TLS configuration through an HTTPS proxy), `PyJWT` 2.15.1, `mcp` 1.30.0 (still 1.x), `oauthlib` 4.0.0, `Pillow` 13.0.0 (build scripts only) and `setuptools` 84.2.1 (build only). The advisories on `PyJWT`, `mcp`, `oauthlib` and `Pillow` concern code Maily does not run (the app and its MCP server use no JWT decoding, no HTTP transport of `mcp`, no OAuth server and no image decoding of untrusted files); they are updated anyway so that no advisory stays open. The 0.9.0 apps carry the old certifi bundle: update to 0.9.1.

### Changed

- **License: PolyForm Shield 1.0.0 replaces MIT.** Anyone may still use, modify and share Maily, at work too, or to sell their own products and services; nobody may provide a competing product, even for free (reselling it, offering it as a hosted service). The code is public but no longer "open source" in the OSI sense, so the documentation says "public source code". Versions published up to 0.9.0 were released under the MIT license and remain available under it. Contributions are licensed to the author under MIT as well, see `CONTRIBUTING.md`.

### Fixed

- **Linux archive on Debian 13.** The archive was built on `ubuntu-latest`, which became Ubuntu 26.04 (GObject introspection 2.88) in October 2026: the PyGObject compiled there needs `gi_repository_dup_default`, missing from Debian 13 (2.84), and the window did not open (`undefined symbol`). The Linux build is now pinned to Ubuntu 24.04 (glibc 2.39, GObject introspection 2.80, the oldest system the archive supports, as `INSTALL.txt` says), and the CI also runs the archive on a clean `ubuntu:24.04` container, next to Debian 13 and Fedora.

## [0.9.0] - 2026-10-07

Maily can now be installed and kept up to date without going through GitHub: a download page on the website, a one-line install for each system, and a notice in the window when a new version is out.

### Added

- **Update notice.** Once a day, Maily asks the GitHub API for the number of the latest release; when it is newer than the running version, a bar at the top of the window says so, with *Download* (opens the download page of the website, in French when the interface is in French) and *Later*. A source install shows `git pull, then uv sync` and *What's new* instead. *Settings > About* shows the state (up to date, new version, could not check) with a *Check now* button. Nothing about your mail or accounts is sent, the answer is remembered for 24 hours in `update.json` (mode 0600), failures stay silent, and demo mode never checks. Turn it off in *Settings > Privacy > Check for updates*. In the five languages.
- **Fixed-name downloads.** Each release also carries `Maily-macos-arm64.dmg`, `Maily-windows-x64.zip` and `Maily-linux-x64.tar.gz`, copies of that version's builds, so that `releases/latest/download/<name>` always serves the latest version. `scripts/release_notes.py aliases X.Y.Z` lists them; the release workflow creates them before checking the files.
- **One-line install** (documented in the README, scripts served by the website): `curl -fsSL https://maily.thanaelfontaine.eu/install.sh | sh` on macOS and Linux, `irm https://maily.thanaelfontaine.eu/install.ps1 | iex` on Windows. It downloads the latest release, checks its SHA-256, installs it for the current user without administrator rights, and updates Maily when run again.
- `scripts/demo.py --lang fr` seeds the demo with French mailboxes, and `scripts/site_assets.py --lang fr` captures the French screenshots of the website.
- **Release announcements on Discord.** Once a release is published, the `Release` workflow posts its title, link and the first lines of its notes to Discord through the `DISCORD_RELEASES_WEBHOOK_URL` secret, with no mention. It is skipped when the secret is not set and never fails the release.

### Changed

- **The product page has its own repository.** The source of <https://maily.thanaelfontaine.eu> (the `site/` folder and `wrangler.jsonc`) moved to `ThanaelFontaine/maily.thanaelfontaine.eu`, which deploys it to the same Cloudflare Worker; this repository keeps only the app. `scripts/site_assets.py` still captures the app here and writes the page assets into a checkout of that repository (`../maily.thanaelfontaine.eu/site` by default, or `--site PATH`). The `maily-site` preview configuration of `.claude/launch.json` moved with the page.

## [0.8.0] - 2026-10-01

Maily now installs like a real app on every system: a disk image on macOS that asks you to drag Maily into Applications, a ready-to-run folder on Windows and an archive with a desktop entry on Linux. Each one is built and opened by the CI before a release is published. The product page and the documentation now describe Maily as what it is: a bridge from your mailboxes to your assistants.

### Added

- **macOS disk image.** Releases carry `Maily-X.Y.Z-macos-arm64.dmg` instead of a zip. Opening it shows a *Maily* volume with Maily next to an *Applications* shortcut, on a background (1x and Retina 2x) with an arrow, "Drag Maily to Applications" and a line about the first launch of an unsigned app. It is built by `scripts/build_dmg.sh` with [dmgbuild](https://github.com/dmgbuild/dmgbuild) (MIT), which writes the Finder layout without driving Finder; the script checks the image, mounts it read-only to check its content, and writes the `.sha256` file. It installs nothing. It needs `uv` and the build group (`uv sync --group build`).
- **Windows download.** `Maily-X.Y.Z-windows-x64.zip` holds a `Maily` folder with `Maily.exe` (with the Maily icon). It needs the Microsoft Edge WebView2 Runtime, part of Windows 11.
- **Linux download.** `Maily-X.Y.Z-linux-x64.tar.gz` holds a `Maily` folder with the `maily` binary, `maily.desktop`, a 512 x 512 icon and `INSTALL.txt`. The window uses the system's GTK 3 and WebKitGTK 4.1 (not embedded, so that WebKit's helper processes always match their library); the packages to install are listed for Debian, Ubuntu, Fedora and Arch. Built on Ubuntu 24.04 (glibc 2.39 or newer).
- **`--version` and `--self-check`.** `Maily --version` prints the version. `Maily --self-check` checks a built binary without touching the real data folder: embedded frontend and migrations, a database created from the migrations, encryption, TLS bundle, local API and window library; `--window` also opens a real window on a throwaway database and checks that the interface loads, and `--report FILE` writes the result to a file (a windowed Windows program has no console).
- New `linux-gui` dependency group (`uv sync --group linux-gui`) with PyGObject, for running from source on Linux.
- A new `Build` workflow (`.github/workflows/build.yml`) builds the three downloads, each with its `.sha256`, and runs every binary with `--self-check --window`: on macOS (after the `arm64` and version checks), on Windows, on Ubuntu under Xvfb, and the Linux archive again on clean Debian 13 and Fedora containers with only the documented packages. It runs for releases, on any other branch that touches the packaging, and by hand.
- `scripts/release_notes.py assets X.Y.Z` lists the six files every release must carry.

### Changed

- **The release waits for all three systems.** The `Release` workflow calls the `Build` workflow and publishes the tag and the release only when the macOS, Windows and Linux builds all succeeded: the draft release gets the six files, then is published. A published release that lacks some of them only gets the missing ones when the workflow runs again.
- **Install documentation for every system** in the README: download, checksum, first launch (Apple's *Open Anyway* steps, and Control-click > *Open* on macOS 12 to 14 only; SmartScreen's *More info* > *Run anyway* on Windows), prerequisites, updates, and from source with `uv sync` then `uv run maily`. `docs/BUILD.md` explains how each download is built, what differs between systems, and the release pipeline.
- **Maily is described as a bridge.** The README, the documentation, the package description and the product page now say what Maily is: one app on your computer that connects to all your mailboxes and gives every assistant on that computer one local MCP access to all of them. Your mail stays with your provider; Maily keeps a synced copy for speed and search. A new FAQ entry answers "Does my mail stay on my computer?" honestly.
- *Settings > About* says the same in the five languages: your mail stays with your provider, and the folder shown holds Maily's synced copy, the database and the attachments (instead of "Everything stays on this computer").
- **Product page.** Sharp 2x screenshots in AVIF and WebP, with a full-size view; light animations that respect the reduced motion setting; install cards for macOS, Windows and Linux; and the bridge positioning (every assistant, every mailbox).

### Fixed

- A windowed binary on Windows starts with no standard output, which would have made uvicorn's log formatter fail (`sys.stdout.isatty()` on `None`) and kept the local server from starting: the launcher now points the missing streams to the null device.

## [0.7.0] - 2026-10-01

Maily now speaks five languages, its hacker-style theme has an original name, everything in the repository is in English, it starts with `uv run maily`, and every release comes with a downloadable macOS app.

### Added

- **The interface is available in five languages: English (the default), French, German, Spanish and Portuguese.** Every text of the window goes through a small dependency-free translation layer (`frontend/i18n.js`, one JSON file per language in `frontend/i18n/`, keys in English): menus, buttons, tooltips, accessible names (`aria-label`), placeholders, confirmations, notifications, empty states, error messages, the Settings panel and the add-account flows.
- **Language choice.** On first launch, Maily follows the language of the system (or of the browser in demo mode) when it is one of the five, and English otherwise. A new *Language* tab in Settings lists the languages by their native names (English, Français, Deutsch, Español, Português); the choice applies at once, is stored in `prefs.json` like the theme (new `language` preference, `GET/POST /prefs`), and is kept between launches. `<html lang>` follows the active language.
- Replies and forwards always start their subject with `Re:` and `Fwd:`, whatever the interface language, so that every mail client understands them; prefixes already written by other clients (`AW:`, `Tr:`, `WG:`, `RV:`, `Enc:`, ...) are kept as they are. The quoted header lines of the body follow the interface language.
- Changing the language loads the new translation first: if it cannot be loaded, the interface keeps its language and nothing is saved, and when several languages are clicked quickly, the last one wins. Every visible text follows at once, including notifications, form messages, the empty reading pane and the density percentage, and the open message keeps its *Show images* choice.
- **Dates, times, sizes and percentages** are formatted with `Intl` in the active language (the French format was hard-coded). Plurals follow the rules of each language (`Intl.PluralRules`).
- **Stable error codes.** Every API error now carries a code in the `X-Maily-Error` header (`account_not_found`, `imap_login_failed`, `auth_timeout`, `provider_error`, ...) that the interface translates; the `detail` text is in English and only goes to logs and scripts.
- **`uv run maily`** launches the app from a clone: a `maily` console script is declared in `pyproject.toml` (`[project.scripts]`, pointing at `app.bootstrap:main`). `uv run python -m app.bootstrap` still works, with the same `--data-dir` option.
- **Downloadable macOS app.** The release workflow now builds `Maily.app` with PyInstaller on a macOS Apple Silicon runner (it fails if the app is not `arm64`), then creates the tag and a draft release with `Maily-X.Y.Z-macos-arm64.zip` and its `.sha256` checksum file, and publishes it last: a release is never visible without its macOS app, and running the workflow again after a failure resumes safely. Version and notes come from `scripts/release_notes.py`. The app is not signed nor notarized: `docs/BUILD.md` explains what macOS says and how to open it.
- Tests for the translations (every language has exactly the keys of English, with the same placeholders and no em or en dash; every key used by the interface exists; every API error code is translated), for the language preference, for the theme migration and for the console script.
- New screenshots: Glassmorphism theme and the *Language* tab of Settings.
- **Product page.** The source of the product page for <https://maily.thanaelfontaine.eu> lives in `site/` (static HTML and CSS, no build step, automatic dark mode); `site/README.md` explains the local preview. It is not deployed yet.

### Changed

- **The dark terminal theme is renamed Zero Day** (id `zeroday`, formerly `dedsec`), with the same look: its former name belonged to a video game brand. The terminal line, class names, animations and documentation no longer refer to it. A saved `dedsec` preference is read as `zeroday` and `prefs.json` is rewritten once with the new id.
- Theme names are in English in every language: *Classic*, *Frutiger Aero*, *Glassmorphism* (instead of *Glassmorphisme*) and *Zero Day*.
- **English everywhere in the repository:** code comments, docstrings, log messages, command-line output of the scripts, error messages, test names, the MCP tool descriptions and results, the demo data and the documentation are now in English. This changelog is rewritten in English, and so are the release notes taken from it. Only the translation files of the interface hold other languages.
- The Touch ID prompt, the startup error window and the MCP server's messages are in English.
- The repository is now `ThanaelFontaine/Maily`: every link points to <https://github.com/ThanaelFontaine/Maily>.
- The demo mode uses English fictitious data (accounts *Personal*, *Work* and *Old address*, labels *Invoices* and *Travel*).
- Every screenshot in `docs/images/` is regenerated from the English interface; `theme-dedsec.png` becomes `theme-zeroday.png`.
- The documentation explains how to add a language and that interface text always goes through a translation key (`CONTRIBUTING.md`, `docs/ARCHITECTURE.md`).
- The default name of a downloaded attachment without a name is `attachment`.

### Fixed

- **IMAP trash could delete a message for good.** When the server had no trash folder that Maily recognised, the message was still flagged `\Deleted` and expunged. Maily now finds the trash folder by its IMAP special-use flag (`\Trash`) or a usual name that really exists (no more substring match), moves or copies the message there, and only flags and expunges after a successful copy (with `UIDPLUS`, that message alone). Without a trash folder it refuses with "no trash folder on this IMAP account" (API code `no_trash_folder`, translated in the interface, also returned by the `maily_trash` MCP tool) and leaves the message untouched. Folder names that are not quoted in `LIST` responses are now read correctly.
- The reading pane no longer offers *Restore* for a trashed IMAP message: the engine refuses to restore IMAP messages, so the button only led to an error. The documentation now says that trash is reversible for Gmail accounts only, that `.env` only sets the `core/config.py` settings (`MAILY_DATA_DIR` and `MAILY_NO_BIOMETRIC` are environment variables only), and which `category` values `maily_list_messages` accepts.
- The blinking caret of the Zero Day terminal line referenced an animation that did not exist; it now blinks (and stays still when the system asks for reduced motion).

### Removed

- `README.fr.md` and the French copies of the guides in `docs/fr/` (the interface itself is translated instead).

## [0.6.0] - 2026-10-01

First open-source release: a new default look, a single settings panel, a hardened secret store, complete documentation and an automated release process.

### Added

- **Classic theme, now the default.** Light, flat and understated, in the spirit of Google's tools: white background, very light grey surfaces, blue accent `#1a73e8`, system font, no glass, light shadows only on floating windows, slightly rounded corners, WCAG AA contrast. It has a **dark variant** of the same design, in three modes: *Automatic* (follows the system), *Light* and *Dark*. Frutiger Aero, Glassmorphism and the dark terminal theme (named Zero Day since 0.7.0) remain available.
- **Settings panel.** One panel with tabs replaces the *Theme* button and the scattered settings: *Appearance* (theme, Classic mode, glass density), *Privacy* (remote images), *Accounts* (name, color, disconnect) and *About* (version, data folder, license). The Escape key closes dialogs.
- **Remote images: blocked by default, with a per-message override.** The API reports how many remote resources were removed (`X-Maily-Blocked-Remote` header) and the reading pane shows *Show images* to load them for that message only.
- **Automatic sync** of every mailbox every 3 minutes while the app is open (`MAILY_POLL_INTERVAL_SECONDS`), sharing a single lock with the Sync button; the last sync time and error of each account are recorded in `sync_state`.
- **Custom data folder:** `MAILY_DATA_DIR` environment variable and `--data-dir` option, for tests, demos or a separate profile.
- **Demo mode:** `scripts/demo.py` runs the interface on fictitious mailboxes, in a temporary folder, with an in-memory API token, and refuses to use the real data folder.
- `GET /about` endpoint (version and data folder).
- **Preferences are now really remembered between launches.** Theme, Classic mode, remote images and list width are stored in `prefs.json` (mode `0600`) in the data folder, through `GET/POST /prefs` (token required), and read when the window starts. They used to live in the webview's `localStorage`, which was lost at every launch because the local API uses a new random port (hence a new origin) each time, and pywebview ignores its storage folder on macOS. Values found in the old `localStorage` are migrated once.
- Settings tabs follow the ARIA tablist pattern: arrow keys, Home and End move between tabs.
- If the secret store is unreadable at launch, the desktop app now shows the explanation in a window (the packaged app has no terminal), in addition to stderr.
- `docs/ACCES_MAILY_MCP.md` is kept as a short page pointing to the new MCP guide, so that existing links keep working.
- The MCP tool `maily_get_message` now lists the message's attachments with their `attachment_id`.
- `runtime.json` now carries the local API token (file created with mode `0600`), so local automations can call the API without reading the secret store.
- Logs are now written to `logs/maily.log` in the data folder (rotating, with secrets redacted); the logging setup existed but was never enabled.
- **Documentation:** README in English and in French, architecture guide, Google Cloud setup guide (English and French), MCP guide (English and French), build guide, `CONTRIBUTING.md`, `SECURITY.md` (private reporting and threat model), `CODE_OF_CONDUCT.md`, this changelog, and screenshots in `docs/images/`.
- **MIT License.**
- **CI:** tests on macOS and Linux for every push to `main` and every pull request; automatic tag and GitHub release on `main` (after green tests) when the version in `pyproject.toml` has no tag yet, with the matching CHANGELOG section as notes.

### Changed

- The IMAP form is generic: *IMAP address*, with Orange as the default server and any other IMAP server possible.
- Dates are shown in the system time zone (the time zone was hard-coded).
- Buttons painted with an account color (*Reply*, *Send*) always use white text, readable in every theme.
- The Windows fallback window background is white, matching the Classic theme.
- The macOS bundle identifier is now `io.github.thanaelfontaine.maily`, and the bundle version is read from the code instead of being hard-coded.
- The Glassmorphism, Aero and dark terminal (now Zero Day) themes style the new settings panel.
- `.mcp.json` uses `${CLAUDE_PROJECT_DIR:-.}` instead of an absolute path.

### Fixed

- **Security: secret store integrity.** `secrets.enc` was rewritten in place, without any lock between processes, and a decryption error was silently treated as an empty store, so the next write erased every token. Writes are now atomic (temporary `0600` file, `fsync`, `os.replace`, `fsync` of the folder), serialized by an inter-process lock (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows), the key is created once with `O_EXCL` and mode `0600`, and an unreadable store (wrong key, damaged file, missing key next to existing secrets) raises a clear `SecretStoreError` without writing anything. The app stops with an explicit message in that case.
- Gmail sync: per-minute quota errors are retried, and incremental sync keeps its progress when interrupted.
- `runtime.json` permissions are enforced before any token byte is written, and file descriptors are closed exactly once on every error path.
- The remote-images privacy setting documented since 0.1.0 had been lost (images were always loaded); it is back, off by default.

### Removed

- The *Theme* button in the top bar (replaced by the settings panel).
- Internal planning documents that were not useful to users or contributors (`BRIEF_outil_email_local.md`, `docs/superpowers/`), and duplicate files created by iCloud.
- Personal addresses and absolute paths from code, tests and documentation (replaced by `example.com`, `example.org`, `example.net` and generic paths).

### Security

- Tests are isolated from real data: every test gets a temporary data folder, a null keyring backend and the Touch ID gate disabled.
- The data folder is created with mode `0700` even when the MCP server or a script creates it before the app.
- The local API no longer accepts the `testserver` host outside the test suite.
- The demo mode also refuses any subfolder of the real data folder.

## [0.5.1] - 2026-08-23

### Changed

- IMAP (Orange) imports everything: every IMAP folder (each becomes a label, `INBOX` keeps the inbox view), without date limit, with UIDVALIDITY and last-UID tracking per folder.

## [0.5.0] - 2026-08-23

### Added

- Read-only IMAP accounts (Orange), with login check before saving and encrypted password storage.
- Export any message as `.eml`, from the app and the MCP server.
- Account management: rename, recolor and disconnect an account from the settings (`DELETE /accounts/{id}` removes its secrets and local copy).
- **+ Add account** button and Google account addition from the app (OAuth consent in the system browser).
- Banner close button and automatic dismissal after 5 seconds.

### Fixed

- Packaged app: embedded `certifi` CA bundle (TLS error when adding an account), `_cffi_backend` and `anyio` (crash at startup).

## [0.4.0] - 2026-08-20

### Added

- Local MCP server `maily` (stdio) with multi-profile tools for AI agents: list accounts and messages, read, search, sync, send, download attachments, trash.
- `.mcp.json` provided by the repository; `mcp` is a main dependency.

## [0.3.0] - 2026-08-20

### Added

- Secrets moved from the system keychain to a local encrypted file (`secrets.enc` + `secrets.key`, Fernet, `0600`), with automatic one-time migration.
- Touch ID unlock at launch on macOS (session password fallback), `MAILY_NO_BIOMETRIC=1` to disable.

## [0.2.1] - 2026-08-19

### Changed

- The Glass theme adapts to the system light and dark modes.

## [0.2.0] - 2026-08-19

### Added

- App icon and macOS build installed in `/Applications`.

### Fixed

- List/message splitter only resizes while the mouse button is held; Cmd+click opens a tab on the first try; icon buttons with tooltips.
- Read-message dot hidden in every theme; composer legibility in the Glass theme; send button in the account color; glass opacity persisted.

## [0.1.0] - 2026-08-18

### Added

- First version: local multi-account Gmail client with a SQLite database, OAuth "bring your own credentials", bounded backfill and incremental sync.
- Reading with sanitized HTML, inline images, downloadable attachments, remote images blocked by default.
- Sending, replying and forwarding with attachments (25 MB limit).
- Archive, trash, restore, auto mark-as-read, Gmail categories, labels as folders, local full-text search, mail tabs.
- Themes Frutiger Aero, a dark terminal theme (named Zero Day since 0.7.0) and Glass (native macOS vibrancy), per-account names and colors.
- Local HTTP API with token and host checks, stable `v1_*` SQL views, `runtime.json`, and a ready-made Python client.
- PyInstaller packaging for macOS, Linux and Windows.

[Unreleased]: https://github.com/ThanaelFontaine/Maily/compare/v0.10.3...HEAD
[0.10.3]: https://github.com/ThanaelFontaine/Maily/compare/v0.10.2...v0.10.3
[0.10.2]: https://github.com/ThanaelFontaine/Maily/compare/v0.10.1...v0.10.2
[0.10.1]: https://github.com/ThanaelFontaine/Maily/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.9.2...v0.10.0
[0.9.2]: https://github.com/ThanaelFontaine/Maily/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/ThanaelFontaine/Maily/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/ThanaelFontaine/Maily/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ThanaelFontaine/Maily/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ThanaelFontaine/Maily/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ThanaelFontaine/Maily/releases/tag/v0.1.0
