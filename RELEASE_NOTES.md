# Artwork Curator v1.7.2

**Artwork Uploader for Plex** is now **Artwork Curator**, hosted in a new standalone repository at [`NakedRoboticCore/artwork-curator`](https://github.com/NakedRoboticCore/artwork-curator). This release establishes full feature parity with v1.7.1 under the new name, repository, and container image.

## ⚠️ Action Required When Upgrading from v1.7.1

Because the repository, Docker image, and entrypoint have all changed, existing users will need to update their setup manually:

* **Docker (`docker-compose.yml`):**
  * Update `image:` to `ghcr.io/nakedroboticcore/artwork-curator:latest` (or `:1.7.2`).
  * Update `container_name:` to `artwork-curator` and the service name to `artwork_curator` (optional).
  * Update container bind-mount targets from `/artwork-uploader/...` to `/artwork-curator/...` (`bulk_imports`, `config`, and `logs`).
  * You can safely remove `RUNNING_IN_DOCKER=1` from your `environment:` section—it is now baked into the image itself.
* **Native Python / CLI:**
  * Point your git remote or re-clone from `https://github.com/nakedroboticcore/artwork-curator.git`.
  * Invoke the app with `python artwork_curator.py` instead of `python artwork_uploader.py`.

## What's Changed

### Rebranding & Repository Migration
* Renamed project, web UI, templates, CLI help, and documentation from **Artwork Uploader for Plex** to **Artwork Curator**.
* Migrated repository, GitHub Actions workflows, badges, and release archives to `NakedRoboticCore/artwork-curator`.
* Renamed the main entry point from `artwork_uploader.py` to `artwork_curator.py` and updated all module imports, tests, and internal references.

### Docker & Build
* Moved `RUNNING_IN_DOCKER=1` from `docker-compose.example.yml` directly into the `Dockerfile` so container runtime detection works automatically across `docker run`, Compose, and Unraid templates.
* Updated Dockerfile `WORKDIR`, `VOLUME`, and `ENTRYPOINT` paths to `/artwork-curator` and `artwork_curator.py`.
* Removed the obsolete PyInstaller spec file (`_ArtworkScraper.spec`).

### Documentation & Assets
* Refreshed `assets/banner.png`, `assets/social-preview.png`, and all desktop and mobile UI screenshots to reflect the **Artwork Curator** branding.
* Split the Settings screenshots in `README.md` into individual tabs (`General`, `Artwork`, `Additional Settings`, `Authentication`) and added the `History Log Viewer` screenshot.
* Updated `README.md`, `RELEASE.md`, `TECHNICAL_INFO.md`, and `config/config.json.example` with new repository URLs, image tags, and CLI examples.