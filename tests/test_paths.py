"""Cartella dei dati con DATA_ROOT (issue #88). Niente rete, niente docker, niente Makefile."""
import json
import re
from pathlib import Path

import pytest

from pipeline import paths, publish, report, run, run_all, scheduler, verification_bundle

ROOT = Path(__file__).resolve().parent.parent


def test_precedence(tmp_path):
    (tmp_path / "dc-monitor").mkdir()
    assert paths.data_dir({}) == ROOT / "data"
    assert paths.data_dir({"DATA_ROOT": str(tmp_path)}) == tmp_path / "dc-monitor"
    assert paths.data_dir({"DATA_ROOT": str(tmp_path), "DC_MONITOR_DATA": "/altrove"}) == Path("/altrove")


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_values_count_as_absent(tmp_path, blank):
    (tmp_path / "dc-monitor").mkdir()
    assert paths.data_dir({"DATA_ROOT": blank, "DC_MONITOR_DATA": blank}) == ROOT / "data"
    assert paths.data_dir({"DATA_ROOT": str(tmp_path), "DC_MONITOR_DATA": blank}) == tmp_path / "dc-monitor"


def test_missing_disk_stops_and_creates_nothing(tmp_path):
    root = tmp_path / "Disco non collegato"
    with pytest.raises(SystemExit) as e:
        paths.data_dir({"DATA_ROOT": str(root)})
    message = str(e.value)
    assert str(root / "dc-monitor") in message and "collegato" in message and "make data-init" in message
    assert not root.exists()


@pytest.fixture
def unplugged(tmp_path, monkeypatch):
    root = tmp_path / "scollegato"
    monkeypatch.setenv("DATA_ROOT", str(root))
    monkeypatch.delenv("DC_MONITOR_DATA", raising=False)
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    return root


class Reached(Exception):
    """Segnala la cartella arrivata alla funzione sostituita, senza eseguire il resto."""


def _capture(index):
    def fake(*args, **kwargs):
        raise Reached(args[index])
    return fake


# (modulo, funzione sostituita, posizione della cartella, argomenti, opzione)
COMMANDS = [
    (run, "run", 2, ["--country", "IT"], "--out"),
    (run_all, "run_all", 1, ["--countries", "IT"], "--out"),
    (scheduler, "once", 1, ["--countries", "IT", "--once"], "--out"),
    (report, "write", 1, ["--country", "IT"], "--data"),
    (publish, "publish", 1, ["--country", "IT"], "--from"),
]


def _main(module, argv, monkeypatch):
    if module is run:                                   # run.main legge sys.argv
        monkeypatch.setattr("sys.argv", ["run", *argv])
        return module.main()
    return module.main(argv)


@pytest.mark.parametrize("module, name, index, argv, option", COMMANDS)
def test_commands_use_data_dir_unless_the_option_is_given(module, name, index, argv, option, tmp_path, unplugged,
                                                          monkeypatch):
    monkeypatch.setattr(module, name, _capture(index))
    out = tmp_path / "scelta"
    with pytest.raises(Reached) as e:                    # opzione esplicita: il disco scollegato non ferma nulla
        _main(module, [*argv, option, str(out)], monkeypatch)
    assert e.value.args[0] == out
    with pytest.raises(SystemExit, match="make data-init"):
        _main(module, argv, monkeypatch)
    (unplugged / "dc-monitor").mkdir(parents=True)
    with pytest.raises(Reached) as e:
        _main(module, argv, monkeypatch)
    assert e.value.args[0] == unplugged / "dc-monitor"


@pytest.mark.parametrize("argv", [["export", "--country", "IT"], ["import", "pacchetto.json"]])
def test_verification_bundle_uses_data_dir_unless_the_option_is_given(argv, tmp_path, unplugged, monkeypatch):
    monkeypatch.setattr(verification_bundle, "validate", lambda raw, country=None: {})
    monkeypatch.setattr(verification_bundle, "load_into", _capture(1))
    (tmp_path / "pacchetto.json").write_text("{}")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="make data-init"):
        verification_bundle.main(argv)
    out = tmp_path / "scelta"
    out.mkdir()
    (out / "summary_IT.json").write_text(json.dumps({"verification": {"performed": False}}))
    if argv[0] == "export":
        with pytest.raises(SystemExit, match="non è stata eseguita"):
            verification_bundle.main([*argv, "--out", str(out)])
    else:
        with pytest.raises(Reached) as e:
            verification_bundle.main([*argv, "--out", str(out)])
        assert e.value.args[0].dir == out / "cache" / "cdse"


# ---------- compose e .env.example ----------

def _app_block() -> str:
    text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    return text.split("x-app:")[1].split("\nservices:")[0]


def test_compose_binds_the_data_folder_without_creating_it():
    block = _app_block()
    assert "source: ${DATA_ROOT:-./data}${DATA_ROOT:+/dc-monitor}\n" in block
    assert "type: bind" in block and "target: /app/data\n" in block
    assert "create_host_path: false" in block


def test_compose_passes_personal_variables_but_not_data_root():
    block = _app_block()
    for name in ("DC_MONITOR_PERSONAL_DATA", "ENTSOE_API_TOKEN", "DC_MONITOR_PUBLIC_INSTANCE"):
        assert f"    {name}: ${{{name}:-}}\n" in block, name
    assert not re.search(r"^\s*DATA_ROOT\s*:", (ROOT / "compose.yaml").read_text(encoding="utf-8"), re.M)


def test_env_example_has_no_repeated_keys_and_personal_mode_off():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    pairs = [ln.split("=", 1) for ln in lines if "=" in ln and not ln.startswith("#")]
    keys = [k for k, _ in pairs]
    assert len(keys) == len(set(keys)), sorted(k for k in set(keys) if keys.count(k) > 1)
    values = dict(pairs)
    assert values["DC_MONITOR_PERSONAL_DATA"] == "" and values["DATA_ROOT"] == ""
