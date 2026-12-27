import stat
from types import SimpleNamespace

import pytest

from scripts import osm_token

KEYS = "DC_MONITOR_OSM_CLIENT_ID=id\nDC_MONITOR_OSM_CLIENT_SECRET=s3\n"


def fake(stdout="tok-1\n", code=0):
    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=code, stdout=stdout)
    return runner, calls


def ensure(path, runner, **kw):
    return osm_token.ensure(path, ["docker", "compose"], **{"interactive": True, "env": {}, "runner": runner, **kw})


@pytest.mark.parametrize("before,after", [
    ("A=1\nDC_MONITOR_OSM_TOKEN=\nB=2\n", "A=1\nDC_MONITOR_OSM_TOKEN=tok-1\nB=2\n"),
    ("A=1", "A=1\nDC_MONITOR_OSM_TOKEN=tok-1\n"),
    ("# DC_MONITOR_OSM_TOKEN=x\r\nB=2\r\n", "# DC_MONITOR_OSM_TOKEN=x\r\nB=2\r\nDC_MONITOR_OSM_TOKEN=tok-1\n")])
def test_token_goes_in_env_and_the_rest_stays(before, after):
    assert osm_token.with_token(before, "tok-1") == after


def test_first_start_saves_the_token_without_showing_it(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text(KEYS + "DC_MONITOR_OSM_TOKEN=\nDC_MONITOR_OSM_DISCUSSION=\n", encoding="utf-8")
    runner, calls = fake()
    assert ensure(env, runner)
    assert env.read_text(encoding="utf-8") == KEYS + "DC_MONITOR_OSM_TOKEN=tok-1\nDC_MONITOR_OSM_DISCUSSION=\n"
    assert "tok-1" not in capsys.readouterr().out and stat.S_IMODE(env.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == [".env"]
    assert ensure(env, runner) and len(calls) == 1          # il secondo avvio non chiede più nulla


@pytest.mark.parametrize("text", ["", "A=1\n", "DC_MONITOR_OSM_CLIENT_ID=...\nDC_MONITOR_OSM_CLIENT_SECRET=...\n"])
def test_without_keys_the_start_asks_nothing(tmp_path, text):
    env = tmp_path / ".env"
    env.write_text(text, encoding="utf-8")
    runner, calls = fake()
    assert ensure(env, runner) and not calls


def test_without_a_terminal_it_only_warns(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text(KEYS, encoding="utf-8")
    runner, calls = fake()
    assert not ensure(env, runner, interactive=False)
    assert not calls and "make osm-login" in capsys.readouterr().out


@pytest.mark.parametrize("stdout,code", [("", 1), ("", 0), ("due parole\n", 0)])
def test_a_failed_login_leaves_env_alone(tmp_path, stdout, code):
    env = tmp_path / ".env"
    env.write_text(KEYS, encoding="utf-8")
    assert not ensure(env, fake(stdout, code)[0])
    assert env.read_text(encoding="utf-8") == KEYS


def test_a_missing_token_does_not_stop_the_start(monkeypatch):
    monkeypatch.setattr(osm_token, "ensure", lambda *a, **kw: False)
    assert osm_token.main([]) == 0 and osm_token.main(["--force"]) == 1
