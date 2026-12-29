"""Install ESS POS without replacing the local RetroBBS configuration."""
import argparse
import configparser
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
FILES = ("plugins/esspos.py", "LICENSE-ESS.txt", "LEGGIMI-ESS-POS.md", "tests/test_esspos.py")
# Exact Omega64 Games menu test. Never patch a user's customised test.
CHAT = "f31fcb0c02db3d7ab3e863e63168612a91a9fd7dee428ffd84c6bace2b9e3e32"


def update_menu(source, standard=False):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(source)
    target = "MAINMENUSECTION2" if standard else "MAINMENUSECTION1"
    taken = set()
    for i in range(1, cfg["MAINMENU"].getint("sections")+1):
        sec = cfg[f"MAINMENUSECTION{i}"]
        for n in range(1, sec.getint("entries")+1):
            key = sec.get(f"entry{n}key", "").lower()
            if sec.get(f"entry{n}func", "").upper() == "ESSPOS":
                return source, key
            taken.add(key)
    if "s" in taken:
        raise ValueError("Il tasto S è occupato. Usa la procedura manuale del LEGGIMI.")
    section = cfg[target]
    count = section.getint("entries")
    if any(re.match(rf"entry{count+1}[a-z]", k) for k in section):
        raise ValueError(f"Numerazione incoerente in [{target}].")
    before_exit = section.get(f"entry{count}func", "").upper() == "EXIT"
    n = count if before_exit else count+1
    nl = "\r\n" if "\r\n" in source else "\n"
    lines = source.splitlines(keepends=True)
    lo = next(i for i, line in enumerate(lines) if line.strip() == f"[{target}]")+1
    hi = next((i for i in range(lo, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    pos = hi
    for i in range(lo, hi):
        lines[i] = re.sub(r"^(\s*entries\s*=\s*)\d+", lambda m: m[1]+str(count+1), lines[i], flags=re.I)
        if before_exit and re.match(rf"^\s*entry{count}[a-z]", lines[i], re.I):
            pos = min(pos, i)
            lines[i] = re.sub(rf"^(\s*entry){count}", lambda m: m[1]+str(count+1), lines[i], flags=re.I)
    if not lines[pos-1].endswith(nl):
        lines[pos-1] += nl
    lines.insert(pos, nl.join([f"entry{n}title = ESS POS", f"entry{n}key   = s",
                               f"entry{n}func  = ESSPOS", "", ""]))
    result = "".join(lines)
    check = configparser.ConfigParser(interpolation=None)
    check.read_string(result)
    if check[target].getint("entries") != count+1 or check[target].get(f"entry{n}func") != "ESSPOS":
        raise ValueError("Verifica del menu fallita.")
    return result, "s"


def chat_update(old):
    if hashlib.sha256(old).hexdigest() != CHAT:
        return old
    return old.replace(b"len(entries), 9)", b"len(entries), 10)\n        self.assertEqual(entries['s'], 'ESSPOS')"
                       ).replace(b", 'EXIT'}", b", 'ESSPOS', 'EXIT'}")


def install(bbs, standard=False, dry_run=False):
    bbs = Path(bbs).resolve()
    if not (bbs/"common/extensions.py").is_file() or not (bbs/"plugins").is_dir():
        raise ValueError("Indica la cartella RetroBBS che contiene common e plugins.")
    if (bbs/"plugins/esspos").exists():
        raise ValueError("Esiste già un pacchetto plugins/esspos.")
    cfg = bbs/("config.ini" if standard else "omega.ini")
    original = cfg.read_bytes()
    result, key = update_menu(original.decode("utf8"), standard)
    changes, copies = {}, {}
    if result.encode("utf8") != original:
        changes[cfg] = result.encode("utf8")
        chat = bbs/"tests/test_chat.py"
        if not standard and chat.is_file():
            old = chat.read_bytes()
            new = chat_update(old)
            if new != old:
                changes[chat] = new
    for name in FILES:
        target = bbs/name
        source = ROOT/name
        if not source.is_file():
            raise ValueError(f"File mancante nel kit, {name}.")
        if not target.exists():
            copies[target] = source
        elif target.read_bytes() != source.read_bytes():
            raise ValueError(f"Conflitto con {target}. Il file locale è stato conservato.")
    backups = {p: p.with_name(p.name+".pre-esspos") for p in changes}
    for path, backup in backups.items():
        if backup.exists() or path.is_symlink():
            raise ValueError(f"Controlla il file {path} e il suo backup {backup}.")
        print("Aggiornamento", path, "  Backup", backup)
    for path in copies:
        print("Nuovo file", path)
    if not dry_run:
        for path, backup in backups.items():
            shutil.copy2(path, backup)
        for path, source in copies.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(source.read_bytes())
        for path, data in changes.items():
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
                out.write(data)
            shutil.copymode(path, out.name)
            os.replace(out.name, path)
    print("Simulazione" if dry_run else "Configurato", cfg.name, "  Tasto", key.upper())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Installa ESS POS per Omega64 o RetroBBS.")
    parser.add_argument("bbs", type=Path)
    parser.add_argument("--standard", action="store_true", help="Usa config.ini al posto di omega.ini")
    parser.add_argument("--prova", action="store_true", help="Mostra le modifiche senza scrivere")
    args = parser.parse_args()
    try:
        install(args.bbs, args.standard, args.prova)
    except (OSError, ValueError, configparser.Error, KeyError) as err:
        parser.error(str(err))
