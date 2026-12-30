## What's Changed in Artwork Curator v1.7.8

- Introduced host checking when authentication is disabled.
- In a future release, unknown hostnames that are not explicitly declared via an `ALLOWED_HOSTS` environment variable in `docker-compose.yml` or via the `--allowed-hosts` CLI flag will be blocked. Artwork Curator v1.7.8 just displays a warning when authentication is turned off and the app is reached via an undeclared hostname.