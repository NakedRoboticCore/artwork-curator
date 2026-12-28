"""With authentication off, the app answers only to the hostnames it knows.

ALLOWED_HOSTS, or --allowed-hosts, lists them. Until one of the two is set, any other hostname still
works and gets a line in the log. These tests send the Host header through the Flask test client,
which runs the same WSGI stack as the real server, Socket.IO's part of it included.
"""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

import core.globals as app_globals
import web_routes
from core.constants import MAX_HOSTNAME_LENGTH, MAX_WARNED_HOSTS
from services import UtilityService
from services.update_service import UpdateService
from web_routes import parse_allowed_hosts

REPO_ROOT = Path(__file__).resolve().parent.parent
HANDSHAKE = "/socket.io/?EIO=4&transport=polling"
UNLISTED = "other.example.com:4567"


@pytest.fixture(autouse=True)
def _no_hosts_warned_about_yet(monkeypatch):
    monkeypatch.setattr(web_routes, "warned_hosts", set())


@pytest.fixture
def allow(monkeypatch):
    def set_allowed_hosts(setting):
        monkeypatch.setattr(app_globals, "allowed_hosts", parse_allowed_hosts(setting))
    set_allowed_hosts(None)
    return set_allowed_hosts


def get(web_harness, path, host, **headers):
    return web_harness.http_client().get(path, headers={"Host": host, **headers})


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/", HANDSHAKE])
def test_a_hostname_that_is_not_listed_is_refused(web_harness, allow, path):
    allow("artwork.example.com")

    assert get(web_harness, path, UNLISTED).status_code == 403


@pytest.mark.unit
def test_the_refusal_says_what_to_change(web_harness, allow):
    allow("artwork.example.com")

    message = get(web_harness, "/", UNLISTED).text

    assert "ALLOWED_HOSTS" in message
    assert "--allowed-hosts" in message
    assert "restart" in message


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/", HANDSHAKE])
@pytest.mark.parametrize("host", [
    "artwork.example.com",
    "ARTWORK.example.com:8443",
    "my-server.my-ts-domain.ts.net:4567",
    "my-server.local:4567",
])
def test_every_listed_hostname_works_on_any_port(web_harness, allow, host, path):
    allow("Artwork.Example.com, my-server.my-ts-domain.ts.net,my-server.local")

    assert get(web_harness, path, host).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/", HANDSHAKE])
@pytest.mark.parametrize("host", [
    "localhost:4567",
    "LocalHost",
    "192.0.2.10:4567",
    "[2001:db8::1]:4567",
    "[::ffff:192.0.2.10]:4567",
    "artwork-curator:4567",
])
def test_localhost_ip_addresses_and_container_names_never_need_listing(web_harness, allow, host, path):
    allow("artwork.example.com")

    assert get(web_harness, path, host).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("host", ["", ":4567", "[other.example.com", "192.0.2.10.example.com", "sub.artwork.example.com", "artwork.example.com.other.example"])
def test_a_host_that_only_resembles_a_known_one_is_refused(web_harness, allow, host):
    allow("artwork.example.com")

    assert get(web_harness, "/", host).status_code == 403


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/", HANDSHAKE])
def test_only_the_host_header_counts(web_harness, allow, path):
    allow("artwork.example.com")
    headers = {"X-Forwarded-Host": "artwork.example.com", "Forwarded": "host=artwork.example.com"}

    assert get(web_harness, path, UNLISTED, **headers).status_code == 403


@pytest.mark.unit
def test_the_external_url_is_not_an_allowed_host(web_harness, allow):
    web_harness.config.external_url = "https://oidc.example.com"
    allow("artwork.example.com")

    assert get(web_harness, "/", "oidc.example.com").status_code == 403


@pytest.mark.unit
def test_the_health_check_answers_to_any_hostname(web_harness, allow):
    allow("artwork.example.com")

    assert get(web_harness, "/api/health", UNLISTED).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("path", ["/webhook/radarr", "/webhook/sonarr"])
def test_a_webhook_answers_to_its_token_under_any_hostname(web_harness, allow, path):
    allow("artwork.example.com")
    web_harness.config.enable_webhooks = True
    web_harness.config.webhook_token = "s3cret"

    def post(token):
        headers = {"Host": UNLISTED, "X-Webhook-Token": token}
        return web_harness.http_client().post(path, json={"eventType": "Test"}, headers=headers)

    assert post("s3cret").status_code == 200
    assert post("wrong").status_code == 401


@pytest.mark.unit
def test_a_path_that_only_starts_like_an_open_route_is_refused(web_harness, allow):
    allow("artwork.example.com")

    assert get(web_harness, "/api/health/../browse", UNLISTED).status_code == 403
    assert get(web_harness, "/webhook/radarr/socket.io", UNLISTED).status_code == 403


@pytest.mark.unit
@pytest.mark.parametrize("login", ["auth_enabled", "oidc_enabled"])
def test_any_hostname_works_while_login_is_on(web_harness, allow, login, capsys):
    setattr(web_harness.config, login, True)

    for setting in ("artwork.example.com", None):
        allow(setting)
        response = get(web_harness, "/", UNLISTED)
        assert response.status_code == 302
        assert response.headers["Location"] == "/login"
        assert get(web_harness, HANDSHAKE, UNLISTED).status_code == 200

    assert "ALLOWED_HOSTS" not in capsys.readouterr().out


@pytest.mark.unit
def test_the_check_is_back_as_soon_as_login_is_turned_off(web_harness, allow):
    allow("artwork.example.com")
    web_harness.config.auth_enabled = True
    assert get(web_harness, "/", UNLISTED).status_code == 302

    web_harness.config.auth_enabled = False
    assert get(web_harness, "/", UNLISTED).status_code == 403


@pytest.mark.unit
def test_with_no_list_an_unknown_hostname_works_and_is_logged_once(web_harness, allow, capsys):
    for path in ("/", HANDSHAKE, "/"):
        assert get(web_harness, path, UNLISTED).status_code == 200
    assert get(web_harness, "/", "my-server.local:4567").status_code == 200

    warnings = [line for line in capsys.readouterr().out.splitlines() if "ALLOWED_HOSTS" in line]
    assert len(warnings) == 2
    assert "'other.example.com'" in warnings[0]
    assert "'my-server.local'" in warnings[1]


@pytest.mark.unit
def test_with_no_list_nothing_is_logged_for_a_host_that_will_keep_working(web_harness, allow, capsys):
    for path, host in (("/", "localhost:4567"), ("/", "192.0.2.10:4567"), ("/", "artwork-curator"), ("/api/health", UNLISTED)):
        assert get(web_harness, path, host).status_code == 200

    assert "ALLOWED_HOSTS" not in capsys.readouterr().out


@pytest.mark.unit
def test_the_warnings_stop_after_a_while(web_harness, allow, capsys):
    """Any client can send any Host header, so the names cannot be kept and logged without end."""
    for number in range(MAX_WARNED_HOSTS + 5):
        assert get(web_harness, "/", f"host{number}.example.com").status_code == 200

    printed = capsys.readouterr().out
    assert printed.count("ALLOWED_HOSTS") == MAX_WARNED_HOSTS
    assert printed.count("no more hostnames will be logged") == 1


@pytest.mark.unit
def test_a_very_long_hostname_is_cut_short_in_the_log(web_harness, allow, capsys):
    assert get(web_harness, "/", "a" * 5000 + ".example.com").status_code == 200

    printed = capsys.readouterr().out
    assert "a" * MAX_HOSTNAME_LENGTH in printed
    assert "a" * (MAX_HOSTNAME_LENGTH + 1) not in printed


@pytest.mark.unit
def test_with_no_list_a_request_with_no_hostname_works_and_is_not_logged(web_harness, allow, capsys):
    assert get(web_harness, "/", "").status_code == 200

    assert "ALLOWED_HOSTS" not in capsys.readouterr().out


@pytest.mark.unit
@pytest.mark.parametrize("listed", ["artwork.example.com", "artwork.example.com."])
@pytest.mark.parametrize("host", ["artwork.example.com", "artwork.example.com.:4567"])
def test_a_trailing_dot_makes_no_difference(web_harness, allow, listed, host):
    allow(listed)

    assert get(web_harness, "/", host).status_code == 200


@pytest.mark.unit
@pytest.mark.parametrize("setting", [None, "", "  ", ",", " , ", '""'])
def test_a_blank_setting_counts_as_not_set(setting):
    """The Unraid template passes the variable empty when it is not filled in."""
    assert parse_allowed_hosts(setting) is None


@pytest.mark.unit
@pytest.mark.parametrize("setting", [
    "artwork.example.com",
    " artwork.example.com , ",
    "artwork.example.com:8443",
    "https://Artwork.Example.com:8443/artwork/",
    '"artwork.example.com"',
    "'artwork.example.com'",
])
def test_an_entry_typed_loosely_still_names_its_host(setting):
    """Compose keeps the quotes in `- ALLOWED_HOSTS="artwork.example.com"`."""
    assert parse_allowed_hosts(setting) == {"artwork.example.com"}


@pytest.mark.unit
def test_quotes_round_the_whole_list_are_dropped():
    assert parse_allowed_hosts('"artwork.example.com,my-server.local"') == {"artwork.example.com", "my-server.local"}


@pytest.mark.unit
def test_a_list_with_no_readable_hostname_still_turns_the_check_on(web_harness, allow):
    allow("https://[artwork.example.com")

    assert get(web_harness, "/", UNLISTED).status_code == 403
    assert get(web_harness, "/", "").status_code == 403
    assert get(web_harness, "/", "192.0.2.10:4567").status_code == 200


@pytest.fixture
def allowed_hosts_at_startup(tmp_path, monkeypatch):
    """Runs artwork_curator.py as a script up to the web server, and returns the hosts it allows."""
    # The script fills core.globals as it starts, so each value goes back afterwards
    for name, value in list(vars(app_globals).items()):
        if not name.startswith("__"):
            monkeypatch.setattr(app_globals, name, value)
    monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
    monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
    monkeypatch.setattr(UtilityService, "get_exe_dir", staticmethod(lambda: str(tmp_path)))
    monkeypatch.setattr(UpdateService, "start_periodic_check", lambda self, on_update_available: True)
    monkeypatch.setattr("plex.plex_connector.PlexServer", MagicMock(side_effect=requests.exceptions.ConnectTimeout("timed out")))
    monkeypatch.setattr("web_routes.start_web_server", lambda *args, **kwargs: app_globals.scheduler_service.stop())
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "config.json").write_text(json.dumps({
        "base_url": "http://plex.example:32400", "token": "invented",
        "tv_library": ["TV Shows"], "movie_library": ["Movies"], "schedules": [],
    }), encoding="utf-8")

    def start(*arguments):
        monkeypatch.setattr(sys, "argv", ["artwork_curator.py", *arguments])
        runpy.run_path(str(REPO_ROOT / "artwork_curator.py"), run_name="__main__")
        return app_globals.allowed_hosts

    return start


def test_the_variable_sets_the_list_at_startup_and_logs_it(allowed_hosts_at_startup, monkeypatch, capsys):
    monkeypatch.setenv("ALLOWED_HOSTS", "my-server.local,https://artwork.example.com")

    assert allowed_hosts_at_startup() == {"artwork.example.com", "my-server.local"}
    assert "Allowed hosts while authentication is off: artwork.example.com, my-server.local" in capsys.readouterr().out


def test_the_flag_wins_over_the_variable(allowed_hosts_at_startup, monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS", "artwork.example.com")

    assert allowed_hosts_at_startup("--allowed-hosts", "my-server.local,my-server.example") == {"my-server.local", "my-server.example"}


def test_a_blank_flag_leaves_the_variable_in_use(allowed_hosts_at_startup, monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS", "artwork.example.com")

    assert allowed_hosts_at_startup("--allowed-hosts", ",") == {"artwork.example.com"}
