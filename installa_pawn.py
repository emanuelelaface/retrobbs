"""Install only the plug-in and the selected menu entry. Run from the extracted kit."""
import argparse
import configparser
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / 'plugins' / 'pawn'
CHAT_HASH = '92a481e2a5959b96ec8149a77c32a72169ab4a0eb1264447fad7dc2cadd68e49'


def destination(cfg, standard):
    """Recognise the Games submenu in both editions and older single-menu layouts."""
    if standard:
        return 'MENU9', 'e'
    main = cfg['MAINMENUSECTION1']
    for n in range(1, main.getint('entries') + 1):
        if main.get(f'entry{n}func') == 'SWITCHMENU':
            menu = 'MENU' + main.get(f'entry{n}id','')
            if cfg.get(menu, 'title', fallback='').strip().lower() == 'games':
                return menu, main.get(f'entry{n}key', '')
    return 'MAINMENU', ''


def update_menu(source, standard=False):
    """Preserve comments, case, line endings and all unrelated settings."""
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(source)
    menu, _ = destination(cfg, standard)
    target = menu + 'SECTION1'
    if standard and cfg[menu]['title'].strip().lower() != 'games':
        raise ValueError('MENU9 non è Games. Integra la voce manualmente.')
    used = {}
    for i in range(1, cfg[menu].getint('sections') + 1):
        section = cfg[menu + 'SECTION' + str(i)]
        for n in range(1, section.getint('entries') + 1):
            key = section.get(f'entry{n}key', '').strip().lower()
            func = section.get(f'entry{n}func', '')
            if func == 'PAWN':
                return source, key
            if key:
                used[key] = func
    if 't' in used:
        raise ValueError('T è già assegnato. Integra PAWN con un altro tasto libero.')
    section = cfg[target]
    count = section.getint('entries')
    if any(key.startswith(f'entry{count+1}') for key in section):
        raise ValueError(f'Controlla la numerazione delle voci in [{target}].')
    nl = '\r\n' if '\r\n' in source else '\n'
    lines = source.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.strip() == f'[{target}]') + 1
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith('[')), len(lines))
    section_lines = lines[start:end]
    last_exit = section.get(f'entry{count}func') == 'EXIT'
    n = count if last_exit else count + 1
    insert_at = len(section_lines)
    for i, line in enumerate(section_lines):
        line = re.sub(r'^(\s*entries\s*=\s*)\d+', lambda m:m[1]+str(count+1), line, flags=re.I)
        if last_exit and re.match(rf'^\s*entry{count}[a-z]', line, re.I):
            insert_at = min(i, insert_at)
            line = re.sub(rf'^(\s*entry){count}', lambda m:m[1]+str(count+1), line, flags=re.I)
        section_lines[i] = line
    if insert_at and not section_lines[insert_at-1].endswith(nl):
        section_lines[insert_at-1] += nl
    block = [f'entry{n}title = The Pawn', f'entry{n}key   = t',
             f'entry{n}func  = PAWN', '', '']
    section_lines.insert(insert_at, nl.join(block))
    lines[start:end] = section_lines
    result = ''.join(lines)
    check = configparser.ConfigParser(interpolation=None)
    check.read_string(result)
    if check[target].getint('entries') != count+1 or check[target][f'entry{n}func'] != 'PAWN':
        raise ValueError('Impossibile aggiornare il menu in modo automatico.')
    return result, 't'


def chat_update(data):
    # Only update the exact upstream menu assertion for the two known builds.
    digest = hashlib.sha256(data).hexdigest()
    if digest not in (CHAT_HASH, 'dc5d179fb4f137ad6ba634680925ca193dde0cdd8acdab2ae360dece331a60ae'):
        return data
    old = 8 if digest == CHAT_HASH else 9
    first = f'self.assertEqual(len(entries), {old})'.encode()
    changed = (f'self.assertEqual(len(entries), {old+1})\n'
               "        self.assertEqual(entries['t'], 'PAWN')").encode()
    return data.replace(first, changed).replace(b", 'EXIT'}", b", 'PAWN', 'EXIT'}")


def install(bbs, standard=False, dry_run=False):
    bbs = Path(bbs).resolve()
    config = bbs / ('config.ini' if standard else 'omega.ini')
    target = bbs / 'plugins' / 'pawn'
    if not target.parent.is_dir() or not (bbs / 'common' / 'extensions.py').is_file():
        raise ValueError('Indica la directory di RetroBBS che contiene plugins e common.')
    original = config.read_bytes()
    updated, key = update_menu(original.decode('utf8'), standard)
    changes = {}
    if original != updated.encode('utf8'):
        changes[config] = updated.encode('utf8')
    chat = bbs / 'tests' / 'test_chat.py'
    if not standard and chat.is_file() and key == 't':
        old = chat.read_bytes()
        new = chat_update(old)
        if new != old:
            changes[chat] = new
    if (target.parent / 'pawn.py').exists():
        raise ValueError('Esiste già plugins/pawn.py. Verifica prima il conflitto.')
    if target.exists():
        for path in PLUGIN.rglob('*'):
            if not path.is_file() or '__pycache__' in path.parts or path.suffix in ('.so','.dll','.dylib'):
                continue
            existing = target / path.relative_to(PLUGIN)
            if not existing.is_file() or path.read_bytes() != existing.read_bytes():
                raise ValueError(f'File locale diverso o incompleto. Nessuna sovrascrittura di {existing}.')
    backups = {path:path.with_name(path.name + '.pre-pawn') for path in changes}
    for path in backups.values():
        if path.exists():
            raise ValueError(f'Backup già presente. Preservato {path}.')
    if not target.exists():
        print('Plugin', target)
    for path, backup in backups.items():
        print('Aggiornamento', path, '   Backup', backup)
    if not dry_run:
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=bbs) as temp:
                staging = Path(temp) / 'pawn'
                shutil.copytree(PLUGIN, staging, ignore=shutil.ignore_patterns('__pycache__', '*.pyc','*.so','*.dylib','*.dll'))
                staging.rename(target)
        for path, backup in backups.items():
            shutil.copy2(path, backup)
        for path, data in changes.items():
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
                out.write(data)
            shutil.copymode(path, out.name)
            os.replace(out.name, path)
    updated_cfg = configparser.ConfigParser(interpolation=None)
    updated_cfg.read_string(updated)
    _, hotkey = destination(updated_cfg, standard)
    print(('Simulazione' if dry_run else 'Configurato'), config.name,
          '  Tasti', (hotkey.upper() + ' > ' if hotkey else '') + key.upper())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Installa The Pawn nella BBS indicata.')
    parser.add_argument('bbs', type=Path)
    parser.add_argument('--standard', action='store_true', help='config.ini, menu Games (predefinito omega.ini)')
    parser.add_argument('--prova', action='store_true', help='Mostra le modifiche senza scrivere')
    args = parser.parse_args()
    try:
        install(args.bbs, args.standard, args.prova)
    except (OSError, ValueError, configparser.Error, KeyError) as err:
        parser.error(str(err))
