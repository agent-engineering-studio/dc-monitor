"""Controlli automatici nelle sessioni di Claude Code (issue #206), collegati agli eventi in .claude/settings.json.

    lint                          dopo una modifica: ruff sul file Python toccato, senza riscriverlo
    turn, stop                    inizio e fine turno: test se i file sono cambiati, un solo rinvio al lavoro per turno
    review-start, review-stop     segnano le revisioni concluse sugli stessi file con cui erano iniziate
    pr                            niente pull request senza test e revisioni sui file proposti

Servono contro le dimenticanze, non contro chi vuole aggirarli. Solo libreria standard: python3 può essere quello di
sistema. L'esito è sempre JSON con codice 0, perché Claude Code ignora il codice 2 di uno Stop se il testo contiene
«No such file», che un test fallito può stampare.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RISKY = ("pipeline/", "api/", "db/")      # qui servono due revisori, di modelli diversi
REVIEWERS_RISKY, REVIEWERS = 2, 1
TESTS_MAX_S = 420       # sotto il limite degli hook in settings.json: un hook scaduto non blocca nulla
CREATE = re.compile(r"(?:^|[;&|(\n])\s*(?:\w+=\S*\s+)*gh\s+(?:(?:-R|--repo)[ =]\S+\s+)?pr\s+(?:create|new)\b")
MOVES = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?(?:commit|merge|rebase|reset|checkout|switch|cherry-pick|pull|push|am)\b")
HEREDOC = re.compile(r"(<<-?\s*(['\"]?)(\w+)\2[^\n]*\n)(.*?)(^\s*\3\s*$|\Z)", re.M | re.S)
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)
DONE = re.compile(r"^\W*Review: complete\W*$", re.M)


def git(root, *args, **env):
    clean = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False,  # noqa: S603, S607
                         env={**clean, **env})
    if out.returncode:
        raise RuntimeError(out.stderr.strip() or f"git {args[0]} non riuscito")
    return out.stdout.strip()


def common_dir(root):
    return Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def project(data):
    """Copia di lavoro in cui si trova la sessione, se è di questo progetto; altrimenti quella di partenza."""
    home = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    try:
        here = Path(git(data.get("cwd") or home, "rev-parse", "--show-toplevel"))
        if common_dir(here) == common_dir(home):
            return here
    except (RuntimeError, OSError):
        pass
    return Path(git(home, "rev-parse", "--show-toplevel"))


def tree(root):
    """Impronta di tutti i file non ignorati: è l'albero di git, quindi un commit con lo stesso contenuto ha la stessa."""
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        real = Path(root) / git(root, "rev-parse", "--git-path", "index")
        if real.exists():
            shutil.copy2(real, index)
        git(root, "add", "-A", GIT_INDEX_FILE=str(index))
        return git(root, "write-tree", GIT_INDEX_FILE=str(index))


def record(root, *parts):
    return common_dir(root).joinpath("claude-checks", *(re.sub(r"[^\w.-]", "_", p) for p in parts))


def write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tool(root, name):
    """Programma dell'ambiente del progetto, che è uno solo per tutte le copie di lavoro."""
    path = common_dir(root).parent / ".venv" / "bin" / name
    return str(path) if path.exists() else None


def run_tests(root):
    """(esito, testo): esito vero, falso o None se i test non sono partiti. Segna solo quelli riusciti sui file di adesso."""
    before = tree(root)
    if record(root, "trees", before, "tests").exists():
        return True, ""
    python = tool(root, "python")
    if not python:
        return None, "test non provati: manca .venv nella cartella principale del progetto"
    script = Path(root) / "scripts" / "run_tests.py"
    command = [python, str(script)] if script.exists() else [python, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    try:
        out = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False, timeout=TESTS_MAX_S)  # noqa: S603
    except subprocess.TimeoutExpired:
        return None, f"test non provati: oltre {TESTS_MAX_S} secondi"
    if out.returncode:
        return False, "test falliti:\n" + (out.stdout + out.stderr)[-6000:]
    if tree(root) != before:
        return None, "test non provati: i file sono cambiati mentre giravano"
    write(record(root, "trees", before, "tests"), out.stdout[-2000:])
    return True, ""


def lint(data):
    path = Path((data.get("tool_input") or {}).get("file_path") or "")
    root = project(data)
    if path.suffix != ".py" or not path.is_file() or common_root(path) != common_dir(root):
        return None
    ruff = tool(root, "ruff") or shutil.which("ruff")
    if not ruff:
        return {"decision": "block", "reason": "ruff non provato: manca nell'ambiente del progetto (.venv)."}
    out = subprocess.run([ruff, "check", "--no-fix", "--no-cache", str(path)], capture_output=True, text=True,  # noqa: S603
                         check=False, cwd=path.parent)
    return {"decision": "block", "reason": "ruff:\n" + (out.stdout + out.stderr)[-4000:]} if out.returncode else None


def common_root(path):
    try:
        return common_dir(path.parent)
    except RuntimeError:
        return None


def turn(data):
    root = project(data)
    write(record(root, "sessions", data.get("session_id") or "?"), tree(root))


def stop(data):
    root = project(data)
    start = record(root, "sessions", data.get("session_id") or "?")
    if start.exists() and start.read_text(encoding="utf-8") == tree(root):
        return None
    ok, text = run_tests(root)
    if ok:
        return None
    if data.get("stop_hook_active"):      # già rimandato al lavoro una volta: ora lo vede la persona
        return {"systemMessage": f"Il turno finisce senza test riusciti sui file cambiati. {text}"}
    return {"decision": "block", "reason": f"I file sono cambiati e i test non sono riusciti. {text}\n"
            "Correggi la causa, senza indebolire i test, oppure spiega alla persona perché restano così."}


def review_start(data):
    root = project(data)
    write(record(root, "reviews", data.get("agent_id") or "?"), tree(root))


def said(data):
    """Testi del revisore e modello usato. Il rapporto può passare da uno strumento, quindi si legge anche la trascrizione."""
    texts, model = [data.get("last_assistant_message") or ""], data.get("model") or ""
    path = Path(data.get("agent_transcript_path") or "")
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            message = json.loads(line).get("message") or {}
        except (ValueError, AttributeError):
            continue
        if message.get("role") != "assistant" or not isinstance(message.get("content"), list):
            continue
        model = model or message.get("model") or ""
        for block in message["content"]:
            texts += [block.get("text") or "", (block.get("input") or {}).get("message") or ""]
    return [t for t in texts if isinstance(t, str)], model


def review_stop(data, wait_s=0.5):
    root = project(data)
    start = record(root, "reviews", data.get("agent_id") or "?")
    if not start.exists():
        return
    for _ in range(6):      # la trascrizione si scrive con un po' di ritardo
        texts, model = said(data)
        if model and any(DONE.search(t) for t in texts):
            break
        time.sleep(wait_s)
    else:
        return
    before = start.read_text(encoding="utf-8")
    start.unlink()
    if tree(root) == before:
        family = next((f for f in ("opus", "sonnet", "haiku", "fable") if f in model), model)
        write(record(root, "trees", before, f"review-{family}"))


def shell(command):
    """(testo senza heredoc, testo anche senza virgolette): scrivere di un comando non è eseguirlo. Le posizioni non cambiano."""
    plain = HEREDOC.sub(lambda m: m[1] + " " * len(m[4]) + m[5], command)
    return plain, QUOTED.sub(lambda m: "_" * len(m[0]), plain)


def proposed(data):
    """(cartella, commit) della pull request, oppure un errore che dice che cosa fare."""
    given, root = data.get("tool_input") or {}, project(data)
    if data.get("tool_name") == "Bash":
        command, bare = shell(given.get("command") or "")
        found = CREATE.search(bare)
        if MOVES.search(bare[:found.start()]):
            raise RuntimeError("esegui commit e push prima, e gh pr create da solo in un altro comando")
        moved = re.match(r"""\s*cd\s+("[^"]+"|'[^']+'|[^\s;&]+)\s*(?:&&|;|\n)""", command)
        if moved:
            place = Path(data.get("cwd") or root) / Path(moved[1].strip("\"'")).expanduser()
            root = project({"cwd": str(place)})
        head = re.search(r"""(?:--head|-H)[ =]+["']?([^\s"']+)""", command[found.end():])
        head = head[1] if head else ""
    else:
        head = given.get("head") or ""
        if not head:
            raise RuntimeError("questo strumento non dice quale ramo propone: usa gh pr create")
    branch = head.split(":")[-1] or git(root, "branch", "--show-current")
    refs = [f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"]
    known = [r for r in refs if subprocess.run(["git", "-C", str(root), "rev-parse", "-q", "--verify", r],  # noqa: S603, S607
                                               capture_output=True, check=False).returncode == 0]
    if not known:
        raise RuntimeError(f"il ramo {branch or '(nessuno)'} non esiste in questa copia")
    commits = {git(root, "rev-parse", r) for r in known}
    if len(commits) > 1:
        raise RuntimeError(f"il ramo {branch} è diverso su GitHub: fai prima git push")
    return root, commits.pop()


def missing(root, commit):
    """Che cosa manca per proporre questo commit."""
    files = git(root, "rev-parse", f"{commit}^{{tree}}")
    changed = git(root, "diff", "--name-only", git(root, "merge-base", "origin/main", commit), commit).splitlines()
    if not changed:
        return ["il ramo non ha modifiche rispetto a origin/main"]
    out = []
    if not record(root, "trees", files, "tests").exists():
        if tree(root) != files:
            out.append("test sui file proposti: la copia di lavoro ha altro contenuto, quindi non si possono eseguire qui")
        else:
            ok, text = run_tests(root)
            out += [] if ok else [text]
    need = REVIEWERS_RISKY if any(f.startswith(RISKY) for f in changed) else REVIEWERS
    folder = record(root, "trees", files)
    done = sorted(p.name[7:] for p in folder.glob("review-*")) if folder.exists() else []
    if len(done) < need:
        out.append(f"revisioni concluse su questi file: {len(done)} di {need} ({', '.join(done) or 'nessuna'}). "
                   "Servono agenti reviewer" + (" di modelli diversi, opus e sonnet" if need > 1 else ""))
    return out


def pr(data):
    if data.get("tool_name") == "Bash" and not CREATE.search(shell((data.get("tool_input") or {}).get("command") or "")[1]):
        return None
    try:
        gaps = missing(*proposed(data))
    except Exception as e:  # noqa: BLE001 - nel dubbio la pull request non parte
        gaps = [str(e)]
    if not gaps:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Pull request non ancora pronta. Manca:\n- " + "\n- ".join(gaps)}}


ACTIONS = {"lint": lint, "turn": turn, "stop": stop, "review-start": review_start, "review-stop": review_stop, "pr": pr}


def main():
    try:
        out = ACTIONS[sys.argv[1]](json.load(sys.stdin))
    except Exception as e:  # noqa: BLE001 - un controllo rotto si dice, non blocca la sessione
        out = {"systemMessage": f"Controllo «{sys.argv[1]}» non eseguito: {e}"}
    if out:
        print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
