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
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

RISKY = ("pipeline/", "api/", "db/")      # qui servono due revisori, di modelli diversi
REVIEWERS_RISKY, REVIEWERS = 2, 1
TESTS_MAX_S = 420       # sotto il limite degli hook in settings.json: un hook scaduto non blocca nulla
REPO = r"(?:(?:-R|--repo)[ =]+\S+\s+)*"
CREATE = re.compile(rf"(?<![\w.-])gh\s+{REPO}pr\s+{REPO}(?:create|new)(?![\w-])")
MOVES = re.compile(r"\bgit\s+(?:-[cC]\s+\S+\s+)*(?:commit|merge|rebase|reset|checkout|switch|cherry-pick|pull|push|am)(?![\w-])")
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_]\w*)\1")
VERDICT = re.compile(r"^[\s*_#>`-]*Review: (complete|incomplete)\b", re.M)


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


def execute(command, root):
    """Esegue con un tempo massimo; alla scadenza chiude anche i processi aperti dal comando."""
    with subprocess.Popen(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,  # noqa: S603
                          start_new_session=True) as proc:
        try:
            return proc.communicate(timeout=TESTS_MAX_S)[0], proc.returncode
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            raise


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
        out, code = execute(command, root)
    except subprocess.TimeoutExpired:
        return None, f"test non provati: oltre {TESTS_MAX_S} secondi"
    if code:
        return False, "test falliti:\n" + out[-6000:]
    if tree(root) != before:
        return None, "test non provati: i file sono cambiati mentre giravano"
    write(record(root, "trees", before, "tests"), out[-2000:])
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
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: UP017 - python3 di sistema può essere 3.9
    write(record(root, "reviews", data.get("agent_id") or "?"), f"{tree(root)} {now}")


def said(data, since):
    """(rapporto finale, modello) di questa esecuzione. Il rapporto può passare da uno strumento, quindi si legge la trascrizione;
    un revisore ripreso ha nella stessa trascrizione anche le conclusioni di prima, che non contano."""
    report, last, model = "", "", data.get("model") or ""
    path = Path(data.get("agent_transcript_path") or "")
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            entry = json.loads(line)
            message = entry.get("message") or {}
        except (ValueError, AttributeError):
            continue
        # le righe di altro tipo ripetono messaggi vecchi, senza data
        if entry.get("type") != "assistant" or not isinstance(message.get("content"), list):
            continue
        model = model or message.get("model") or ""
        if (entry.get("timestamp") or "") < since:
            continue
        for block in message["content"]:
            if block.get("name") == "SubagentHandback":
                report = (block.get("input") or {}).get("message") or ""
            last = block.get("text") or last
    return f"{report or last}\n{data.get('last_assistant_message') or ''}", model


def review_stop(data, wait_s=0.5):
    root = project(data)
    start = record(root, "reviews", data.get("agent_id") or "?")
    if not start.exists():
        return
    before, since = start.read_text(encoding="utf-8").split()
    for _ in range(6):      # la trascrizione si scrive con un po' di ritardo
        text, model = said(data, since)
        verdicts = VERDICT.findall(text)
        if model and verdicts:
            break
        time.sleep(wait_s)
    start.unlink()
    if model and verdicts and verdicts[-1] == "complete" and tree(root) == before:
        family = next((f for f in ("opus", "sonnet", "haiku", "fable") if f in model), model)
        write(record(root, "trees", before, f"review-{family}"))


def bare(command):
    """Il comando con le sole parti che la shell esegue: commenti, heredoc e testi tra virgolette diventano «_», mentre il
    contenuto di $(…) e degli apici inversi resta. Le posizioni non cambiano. Nel dubbio restituisce il testo intero."""
    out, modes, pending, i = list(command), ["code"], [], 0

    def blank(start, end):
        out[start:end] = "_" * (min(end, len(out)) - start)
        return end
    while i < len(command):
        c, mode = command[i], modes[-1]
        if command.startswith("$(", i):
            modes.append("sub")
            i += 2
        elif c == "`":
            modes.pop() if mode == "tick" else modes.append("tick")
            i += 1
        elif c == "\\":
            out[i:i + 2] = "  " if command[i + 1:i + 2] == "\n" else "_" * len(out[i:i + 2])
            i += 2
        elif mode == "text":
            if c == '"':
                modes.pop()
            i = blank(i, i + 1)
        elif c == '"':
            modes.append("text")
            i = blank(i, i + 1)
        elif c == "'":
            end = command.find("'", i + 1)
            if end < 0:
                return command
            i = blank(i, end + 1)
        elif c == "#" and (i == 0 or command[i - 1] in " \t\n;&|()"):
            end = command.find("\n", i)
            i = blank(i, len(command) if end < 0 else end)
        elif command.startswith("<<<", i):
            i += 3
        elif HEREDOC.match(command, i):
            found = HEREDOC.match(command, i)
            pending.append(found[2])
            i = blank(i, found.end())
        elif c == "\n" and pending:
            i += 1
            for word in pending:
                end = re.compile(rf"^\s*{word}[ \t]*$", re.M).search(command, i)
                i = blank(i, end.end() if end else len(command))
            pending = []
        else:
            if c == "(":
                modes.append("sub")
            elif c == ")" and mode == "sub":
                modes.pop()
            i += 1
    return command if "text" in modes else "".join(out)


def ours(root, name):
    """Falso solo se il nome «proprietario/progetto» è di un altro progetto su GitHub."""
    try:
        url = git(root, "remote", "get-url", "origin")
    except RuntimeError:
        return True
    mine = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    name = re.sub(r"(?:\.git)?/*$", "", name.lower())
    return not name or not mine or name.split("/")[-2:] == mine[1].lower().split("/")


def has_ref(root, ref):
    return subprocess.run(["git", "-C", str(root), "show-ref", "-q", "--verify", ref],  # noqa: S603, S607
                          capture_output=True, check=False).returncode == 0


def default_base(root):
    """Ramo predefinito del progetto su GitHub, per come lo conosce questa copia."""
    try:
        return git(root, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")[len("refs/remotes/origin/"):]
    except RuntimeError:
        return "main"


def merge_base_setting(root, branch):
    """Destinazione scelta nella configurazione di git per il ramo proposto (gh-merge-base), vuota se non c'è."""
    try:
        return git(root, "config", f"branch.{branch}.gh-merge-base") if branch else ""
    except RuntimeError:
        return ""


def proposed(data):
    """(cartella, commit, ramo di destinazione) della pull request, None se è di un altro progetto; un errore dice che fare."""
    given, root = data.get("tool_input") or {}, project(data)
    if data.get("tool_name") == "Bash":
        command = given.get("command") or ""
        text = bare(command)
        found = CREATE.search(text)
        # il comando finisce al primo separatore fuori dai $(…) che contiene, per esempio un testo su più righe
        rest, inner = text[found.end():], 1
        while inner:
            rest, inner = re.subn(r"\$\([^()]*\)|(?<!\$)\([^()]*\)", lambda m: "_" * len(m[0]), rest)
        end = found.end() + re.search(r"[;&|\n)]|$", rest).start()
        masked = text[:found.end()] + rest      # stesse posizioni, senza le opzioni dei comandi dentro $(…)

        def option(names):
            # i flag brevi senza valore di gh (d, e, f, w) si possono unire a quello cercato; se ripetuta, vale l'ultima
            flags = names.replace("-", "-[defw]*", 1)
            every = list(re.compile(rf"\s(?:{flags})[ =]*").finditer(masked, found.start(), end))
            at = every[-1] if every else None
            value = at and re.compile(r"""["']?([^\s"';&|)]+)""").match(command, at.end())
            if value and re.search(r"[$`]", value[1]):
                raise RuntimeError(f"scrivi per esteso il valore di {names.replace('|', ' o ')}: qui non si può calcolare")
            return value[1] if value else ""
        place = Path(data.get("cwd") or root)
        moved = re.match(r"""\s*cd\s+("[^"]+"|'[^']+'|[^\s;&]+)\s*(?:&&|;|\n)""", command)
        if moved:
            place = place / Path(moved[1].strip("\"'")).expanduser()
        other = option("-R|--repo")
        if not ours(root, other) or not other and place.is_dir() and common_root(place / "x") not in (None, common_dir(root)):
            return None
        if MOVES.search(text[:found.start()]):
            raise RuntimeError("esegui commit e push prima, e gh pr create da solo in un altro comando")
        root = project({"cwd": str(place)})
        head = option("-H|--head")
        base = option("-B|--base")
    else:
        if given.get("repo") and not ours(root, f"{given.get('owner') or ''}/{given['repo']}"):
            return None
        head, base = given.get("head") or "", given.get("base") or ""
        if not head:
            raise RuntimeError("questo strumento non dice quale ramo propone: usa gh pr create")
    branch = head.split(":")[-1] or git(root, "branch", "--show-current")
    if not base and data.get("tool_name") == "Bash":
        base = merge_base_setting(root, branch)
    refs = [f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"]
    known = [r for r in refs if subprocess.run(["git", "-C", str(root), "rev-parse", "-q", "--verify", r],  # noqa: S603, S607
                                               capture_output=True, check=False).returncode == 0]
    if not known:
        raise RuntimeError(f"il ramo {branch or '(nessuno)'} non esiste in questa copia")
    commits = {git(root, "rev-parse", r) for r in known}
    if len(commits) > 1:
        raise RuntimeError(f"il ramo {branch} è diverso su GitHub: fai prima git push")
    return root, commits.pop(), base or default_base(root)


def missing(root, commit, base):
    """Che cosa manca per proporre questo commit verso il ramo di destinazione."""
    target = f"refs/remotes/origin/{base}"
    if not has_ref(root, target):
        return [f"il ramo di destinazione {base} non c'è in questa copia come origin/{base}: fai git fetch origin, "
                "oppure controlla il nome"]
    files = git(root, "rev-parse", f"{commit}^{{tree}}")
    changed = git(root, "diff", "--name-only", git(root, "merge-base", target, commit), commit).splitlines()
    if not changed:
        return [f"il ramo non ha modifiche rispetto a origin/{base}"]
    out = []
    here = tree(root)
    if not record(root, "trees", files, "tests").exists():
        if here != files:
            extra = git(root, "diff", "--name-only", files, here).splitlines()
            out.append("test sui file proposti: la copia di lavoro ha altro contenuto, quindi test e revisioni fatti qui non valgono "
                       f"per la pull request. File diversi: {', '.join(extra[:10])}")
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
    if data.get("tool_name") == "Bash" and not CREATE.search(bare((data.get("tool_input") or {}).get("command") or "")):
        return None
    try:
        found = proposed(data)
        gaps = missing(*found) if found else []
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
