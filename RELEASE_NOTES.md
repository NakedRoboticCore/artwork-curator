## What's new in Artwork Curator v1.7.6

### Bug Fixes
* **Season covers from TPDb & webhooks:** Fixed a bug where season covers coming from cached TPDb lookups or webhooks were saved as `None.jpg` in `save_to_kometa` and `plex_local_assets` modes.
* **`plex_year` normalization on ZIP uploads:** Parsed and validated `plex_year` as an `int` (or `None` for empty, non-positive, or invalid values) in `save_uploaded_file` before passing it to `extract_and_list_zip`, ensuring year matching compares `int` to `int` in `LibraryIndex.lookup`.
* **Merging colliding `final_artwork` keys:** Switched `extract_and_list_zip` from dict assignment to `setdefault(...).extend(...)` so multiple items resolving to the same canonical Plex title/year merge their assets instead of overwriting one another.
* **Removed `identified_media_map` side effect:** Removed the legacy `identified_media_map` dictionary from `extract_and_list_zip` so collection items can no longer hijack same-named movies or TV shows during ZIP parsing.

### Improvements
* **Media-type hint for Plex lookups:** Added an optional `kind` parameter to `PlexConnector.movie_or_show` and passed `MediaType.TV_SHOW` from `extract_and_list_zip` whenever a grouped item contains TV show markers (seasons, specials, episodes) for better matching.
* **Capture ZIP upload options up front:** Moved reading of upload options, filters, `plex_title`, and `plex_year` to the start of `uploadFile()` instead of when `upload_complete` fires, and disabled scrape/upload inputs, checkboxes, and controls while a job is actively running.

### Tests
* Added `tests/test_extract_and_list_zip.py` covering ZIP source/title/author detection, legacy `source.txt` rejection, same-named collection vs. movie separation, colliding key merging, TV show `kind` hints, filters/unsupported `thumb` skipping, and Plex override/error handling.
* Added `tests/test_parse_title.py` covering posters, special titles, episode title cards, season covers/backdrops, specials, Mediux suffixes (with and without years), collection posters, and unrecognized formats.
* Added `tests/test_upload_plex_year.py` covering valid and invalid `plex_year` normalization.