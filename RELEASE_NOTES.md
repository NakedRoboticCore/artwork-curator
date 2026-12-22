## What's Changed in Artwork Curator v1.7.5

### New Features & Improvements
* **Clear Logo support:** Added `clear_logo` support across enums, constants, Plex uploads (`LID:` / `clearLogo`), local asset downloads and log parsing, the Mediux scraper, CLI filters, web UI filters, and log filtering.
* **Mediux quality & fallback settings:** Added configurable `mediux_original_quality` and `mediux_quality_fallback` settings in Settings and `config.json`. Original assets over Plex's 10 MB API upload limit automatically fall back to Mediux's JPEG alternative when pushing directly to Plex or downloading to Kometa asset directory, while preserving original full-quality files for `plex_local_assets` mode and Clear Logos.
* **Deterministic ZIP upload pipeline:** Refactored `parse_title` and `extract_and_list_zip` to rely on explicit Mediux filename suffixes (`Backdrop`, `Logo`, `Square Art`, `Thumb`) instead of image-orientation guessing, grouped assets by media item before calling `movie_or_show`, added proper season-level backdrop and Clear Logo handling, and skipped unsupported asset types (e.g., `Thumb`).
* **Dropped legacy Mediux ZIP format:** Legacy Mediux ZIP files containing `source.txt` are now rejected with a clear message to download a fresh ZIP from Mediux.
* **Cleaner configuration model:** Removed the CLI-only `--local_assets` and `--kometa` overrides so `config.json` serves as the single source of truth for storage and delivery mode, eliminating mixed-mode edge cases.
* **UI & startup polish:** Made the main app header and Settings sub-tabs sticky, logged the active web port on startup, and standardized Mediux casing across the UI.

### Security & Hardening (@Thoroslives)
* **PR #10 — Restrict run log access to run history:** Fixed a path traversal vulnerability in `get_log_file` so it strips paths from requested filenames and only opens logs explicitly referenced in run history, returning a standard error for unlisted files.
* **PR #9 — Safe text rendering & scheduler fix:** Rendered the status bar, session log, clear history log table, and schedule labels as plain text instead of raw HTML, and fixed `next_run` to advance when no live job is found.
* **PR #8 — OIDC callback fallback:** Updated `get_oidc_redirect_uri` to fall back to the Flask callback URL when `external_url` is a non-string (number or list).
* **PR #7 — Socket, upload, bulk import & run history hardening:**
  * Restricted Socket.IO connections to the app's own origin and kept the socket open when `external_url` is malformed, includes a port, or is a non-string.
  * Confined uploaded files and bulk import filenames to their respective folders, rejected NUL bytes and non-ZIP uploads, and accurately reported/excluded failed saves and unpacks.
  * Built run history label and outcome cells client-side on the page instead of on the server.

### Internal & Refactoring
* Deprecated support for season-level `SquareArt` assets since Mediux does not support them anymore.

### Tests
* Added unit tests covering Mediux quality/fallback decisions and the `plex_local_assets` exception.
* Added test coverage across PRs #7–#10 for `get_log_file` path stripping, socket origin checks, non-string `external_url` handling, chunked upload filenames, schedule routing, and text-escaping assertions.