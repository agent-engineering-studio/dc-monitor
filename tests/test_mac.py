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
    "colima": 'echo "colima $*" >> "$LOG"; echo "home $COLIMA_HOME" >> "$LOG"\n'
              'case "$1" in status) [ -n "${FAKE_ON:-}" ];; ssh) [ -z "${FAKE_OTHER_COPY:-}" ];; esac',
    "docker": 'echo "docker $* @$DOCKER_HOST" >> "$LOG"; [ "$1" != ps ] || echo abc123',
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
    disk = base / "d"
    (disk / "dc-monitor").mkdir(parents=True)

    def run(target, root=disk, **env):
        log = base / "log"
        log.unlink(missing_ok=True)
        full = {**os.environ, "PATH": f"{base / 'bin'}:{os.environ['PATH']}", "LOG": str(log), "DC_MONITOR_COLIMA": "1",
                "DATA_ROOT": str(root), **env}
        r = subprocess.run(["make", "-s", "-C", str(ROOT), target],  # noqa: S603, S607  comando fisso
                           env=full, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout + r.stderr, log.read_text() if log.is_file() else ""

    run.disk = disk
    yield run
    shutil.rmtree(base)


def test_stop_only_touches_its_own_machine(mac):
    code, out, log = mac("mac-stop", FAKE_ON="1")
    home = mac.disk / "dc-monitor-colima"
    assert code == 0, out
    assert f"docker stop abc123 @unix://{home}/dc-monitor/docker.sock" in log
    assert "colima stop dc-monitor\n" in log and log.index("docker stop") < log.index("colima stop")
    assert {ln for ln in log.splitlines() if ln.startswith("home")} == {f"home {home}"}


def test_stop_when_already_off_does_nothing(mac):
    code, _, log = mac("mac-stop")
    assert code == 0 and "colima stop" not in log and "docker" not in log


def test_start_shares_only_data_and_snapshot(mac):
    code, out, log = mac("mac-start")
    start = next(ln for ln in log.splitlines() if ln.startswith("colima start"))
    assert code == 0, out
    assert [a for a in start.split() if a.endswith(":w")] == [f"{mac.disk}/dc-monitor:w", f"{ROOT}/pages/data:w"]
    assert "--activate=false" in start and "--ssh-config=false" in start
    assert "--cpus 4 --memory 6 --disk 60" in start
    assert "docker compose up -d" in log and f"@unix://{mac.disk}/dc-monitor-colima/" in log


def test_missing_disk_creates_nothing(mac):
    gone = mac.disk.parent / "x"
    for target in ("mac-start", "mac-stop", "mac-status"):
        code, out, log = mac(target, root=gone)
        assert code != 0 and "collegato" in out and log == "" and not gone.exists()


@pytest.mark.parametrize("env, message", [
    ({"FAKE_FS": "ExFAT"}, "non è APFS"), ({"FAKE_OS": "Linux"}, "solo su macOS"),
    ({"DC_MONITOR_COLIMA": ""}, "DC_MONITOR_COLIMA=1"), ({"DATA_ROOT": ""}, "richiede DATA_ROOT"),
    ({"FAKE_ON": "1", "FAKE_OTHER_COPY": "1"}, "altra copia del progetto"),
])
def test_start_refuses(mac, env, message):
    code, out, log = mac("mac-start", **env)
    assert code != 0 and message in out and "colima start" not in log
    assert not (mac.disk / "dc-monitor-colima").exists()


def test_too_long_path_is_refused(mac):
    long = mac.disk / ("a" * 40)
    (long / "dc-monitor").mkdir(parents=True)
    code, out, _ = mac("mac-start", root=long)
    assert code != 0 and "troppo lungo" in out


def test_env_prints_the_variables_for_the_shell(mac):
    code, out, _ = mac("mac-env")
    assert code == 0
    assert f"export DOCKER_HOST=unix://{mac.disk}/dc-monitor-colima/dc-monitor/docker.sock" in out
    assert "export DC_MONITOR_DB_IMAGE=imresamu/postgis:17-3.5" in out


def test_without_the_option_make_uses_the_active_docker(mac):
    _, _, log = mac("down", DC_MONITOR_COLIMA="", DOCKER_HOST="unix:///attivo")
    assert "@unix:///attivo" in log


def test_database_image_changes_only_on_request():
    text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "${DC_MONITOR_DB_IMAGE:-postgis/postgis:17-3.5}" in text and "${DC_MONITOR_DB_PLATFORM:-linux/amd64}" in text
