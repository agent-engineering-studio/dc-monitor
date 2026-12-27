"""Mac con Colima su un disco esterno (issue #101). Niente rete né macchine: colima, docker e diskutil sono finti."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("make") or not (ROOT / "Makefile").is_file(),
                                reason="servono bash, make e il Makefile")

# ogni comando finto scrive nel registro come è stato chiamato
STUBS = {
    "uname": 'echo "${FAKE_OS:-Darwin}"',
    "diskutil": 'echo "   File System Personality:  ${FAKE_FS:-APFS}"',
    "colima": 'printf "colima"  >> "$LOG"; printf " %s" "$@" >> "$LOG"; echo >> "$LOG"; echo "home $COLIMA_HOME" >> "$LOG"\n'
              'if [ "$1" = start ]; then printf "%s\\n" "$@" > "$LOG.args"; [ -d "$COLIMA_HOME" ] || exit 9; echo on > "$LOG.vm"; fi\n'
              '[ "$1" != stop ] || [ -n "${FAKE_STUCK:-}" ] || rm -f "$LOG.vm"\n'
              'case "$1" in status) [ -e "$LOG.vm" ] && [ -z "${FAKE_HALF:-}" ];; ssh) [ -z "${FAKE_OTHER_COPY:-}" ];;\n'
              'list) echo "PROFILE STATUS"; if [ -e "$LOG.vm" ]; then echo "dc-monitor Running"; else echo "dc-monitor Stopped"; fi;; esac',
    # quelli veri parlerebbero con i servizi accesi su questa macchina
    "curl": 'echo "curl $*" >> "$LOG"; [ -z "${FAKE_NO_ANSWER:-}" ]',
    "python3": 'echo "python3 $*" >> "$LOG"',
    "docker": 'echo "docker $* @$DOCKER_HOST" >> "$LOG"; [ -z "${FAKE_NO_DOCKER:-}" ] || exit 1'
              '; echo "image $DC_MONITOR_DB_IMAGE" >> "$LOG"; [ "$1" != ps ] || echo abc123',
}


@pytest.fixture
def mac():
    # cartella corta: tmp_path di pytest supererebbe il limite dei socket
    base = Path(tempfile.mkdtemp(prefix="dcm", dir="/tmp"))
    (base / "bin").mkdir()
    for name, body in STUBS.items():
        f = base / "bin" / name
        f.write_text(f"#!/bin/bash\n{body}\n")
        f.chmod(0o755)
    disk = base / "un disco"          # con uno spazio, come molti nomi di volume
    (disk / "dc-monitor").mkdir(parents=True)

    def run(target, root=disk, on=False, **env):
        log = base / "log"
        for f in base.glob("log*"):
            f.unlink()
        if on:
            (root / "dc-monitor-colima").mkdir(exist_ok=True)
            (base / "log.vm").touch()
        full = {**os.environ, "PATH": f"{base / 'bin'}:{os.environ['PATH']}", "LOG": str(log), "DC_MONITOR_COLIMA": "1",
                "DATA_ROOT": str(root), **env}
        r = subprocess.run(["make", "-s", "-C", str(ROOT), target],  # noqa: S603, S607  comando fisso
                           env=full, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout + r.stderr, log.read_text() if log.is_file() else ""

    run.disk, run.vm, run.args = disk, base / "log.vm", base / "log.args"
    yield run
    shutil.rmtree(base)


def test_stop_only_touches_its_own_machine(mac):
    code, out, log = mac("mac-stop", on=True)
    home = mac.disk / "dc-monitor-colima"
    assert code == 0, out
    assert f"docker stop abc123 @unix://{home}/dc-monitor/docker.sock" in log
    assert "colima stop dc-monitor\n" in log and log.index("docker stop") < log.index("colima stop")
    assert {ln for ln in log.splitlines() if ln.startswith("home")} == {f"home {home}"}


def test_stop_when_already_off_does_nothing(mac):
    code, _, log = mac("mac-stop")
    assert code == 0 and log == ""                    # senza la cartella Colima interrogherebbe ~/.colima
    (mac.disk / "dc-monitor-colima").mkdir()
    code, _, log = mac("mac-stop")
    assert code == 0 and "colima stop" not in log


@pytest.mark.parametrize("state", [{"FAKE_HALF": "1"}, {"FAKE_NO_DOCKER": "1"}])
def test_a_half_started_machine_is_really_turned_off(mac, state):
    code, out, log = mac("mac-start", on=True, **state)
    assert code != 0 and "make mac-stop" in out and "colima start" not in log
    assert "Docker non risponde" in mac("mac-status", on=True, **state)[1]
    code, out, log = mac("mac-stop", on=True, **state)
    assert code == 0, out
    assert "colima stop dc-monitor" in log and not mac.vm.exists()


def test_stop_never_claims_a_machine_that_is_still_on(mac):
    code, out, _ = mac("mac-stop", on=True, FAKE_STUCK="1")
    assert code != 0 and "NON espellere" in out and "è fermo" not in out


def test_start_shares_only_data_and_snapshot(mac):
    code, out, log = mac("mac-start", LIMA_HOME="/altrove")
    assert code == 0, out
    args = mac.args.read_text().splitlines()
    assert [a for a in args if a.endswith(":w")] == [f"{mac.disk}/dc-monitor:w", f"{ROOT}/pages/data:w"]
    assert "--activate=false" in args and "--ssh-config=false" in args
    assert args[-6:] == ["--cpus", "4", "--memory", "6", "--disk", "60"]
    assert "docker compose up -d" in log and f"@unix://{mac.disk}/dc-monitor-colima/" in log
    assert "image imresamu/postgis:17-3.5" in log


def test_start_alone_checks_the_services_and_refreshes_the_data(mac):
    code, out, log = mac("mac-start", WEB_PORT="18000", MCP_PORT="18765")
    assert code == 0, out
    steps = ["docker compose up -d", "https://localhost:443/api/health", "http://127.0.0.1:18000/", "http://127.0.0.1:18765/health",
             "python3 scripts/site_update.py refresh --country IT"]
    order = [log.index(s) for s in steps]
    assert order == sorted(order) and "apri http://127.0.0.1:18000" in out
    code, out, log = mac("mac-start", FAKE_NO_ANSWER="1")
    assert code != 0 and "site_update.py" not in log and "pronto" not in out


def test_missing_disk_creates_nothing(mac):
    gone = mac.disk.parent / "x"
    for target in ("mac-start", "mac-stop", "mac-status"):
        code, out, log = mac(target, root=gone)
        assert code != 0 and "collegato" in out and log == "" and not gone.exists()


@pytest.mark.parametrize("env, message", [
    ({"FAKE_FS": "ExFAT"}, "non è APFS"), ({"FAKE_OS": "Linux"}, "solo su macOS"),
    ({"DC_MONITOR_COLIMA": ""}, "DC_MONITOR_COLIMA=1"), ({"DATA_ROOT": ""}, "richiede DATA_ROOT"),
    ])
def test_start_refuses(mac, env, message):
    code, out, log = mac("mac-start", **env)
    assert code != 0 and message in out and "colima start" not in log
    assert not (mac.disk / "dc-monitor-colima").exists()


def test_start_refuses_a_machine_of_another_copy(mac):
    code, out, _ = mac("mac-start", on=True, FAKE_OTHER_COPY="1")
    assert code != 0 and "altra copia del progetto" in out


def test_too_long_path_is_refused(mac):
    long = mac.disk / ("a" * 40)
    (long / "dc-monitor").mkdir(parents=True)
    code, out, _ = mac("mac-start", root=long)
    assert code != 0 and "troppo lungo" in out


def test_env_can_be_evaluated_by_the_shell(mac):
    code, out, _ = mac("mac-env")
    assert code == 0
    shown = subprocess.run(["bash", "-c", out + 'printf "%s|" "$DOCKER_HOST" "$DC_MONITOR_DB_IMAGE"'],  # noqa: S603, S607
                           capture_output=True, text=True).stdout
    assert shown == f"unix://{mac.disk}/dc-monitor-colima/dc-monitor/docker.sock|imresamu/postgis:17-3.5|"


def test_without_the_option_nothing_changes(mac):
    _, _, log = mac("down", DC_MONITOR_COLIMA="", DOCKER_HOST="unix:///attivo")
    assert "@unix:///attivo" in log and "image \n" in log


def test_the_option_is_read_from_the_env_file(mac, tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path)
    (tmp_path / ".env").write_text(f'DATA_ROOT="{mac.disk}"\nDC_MONITOR_COLIMA=1   # acceso\n')
    env = {k: v for k, v in os.environ.items() if k not in ("DATA_ROOT", "DC_MONITOR_COLIMA", "DOCKER_HOST")}
    r = subprocess.run(["make", "-s", "-C", str(tmp_path), "down", "COMPOSE=echo $$DOCKER_HOST"],  # noqa: S603, S607
                       env=env, capture_output=True, text=True)
    assert f"unix://{mac.disk}/dc-monitor-colima/" in r.stdout, r.stderr


def test_the_smoke_check_uses_the_ports_of_the_env_file(tmp_path):
    shutil.copy(ROOT / "Makefile", tmp_path)
    (tmp_path / ".env").write_text('WEB_PORT=18000\nHTTPS_PORT=\n')
    env = {k: v for k, v in os.environ.items() if k not in ("WEB_PORT", "HTTPS_PORT", "DATA_ROOT", "DC_MONITOR_COLIMA")}

    def smoke(**more):
        return subprocess.run(["make", "-n", "-C", str(tmp_path), "smoke"], env={**env, **more},  # noqa: S603, S607
                              capture_output=True, text=True).stdout
    assert "127.0.0.1:18000/" in smoke() and "localhost:443/" in smoke()
    assert "127.0.0.1:8000/" in smoke(WEB_PORT="")
    assert "127.0.0.1:19000/" in smoke(WEB_PORT="19000")           # l'ambiente vince su .env, come in Compose


def test_database_image_changes_only_on_request():
    text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "${DC_MONITOR_DB_IMAGE:-postgis/postgis:17-3.5}" in text and "${DC_MONITOR_DB_PLATFORM:-linux/amd64}" in text
