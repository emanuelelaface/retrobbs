"""Compila il modulo facoltativo C99 solo sulla macchina di destinazione."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from plugins.pawn.processor import LIBNAME

if __name__ == '__main__':
    dest = Path(__file__).resolve().parent / 'plugins' / 'pawn'
    compiler = shutil.which(os.environ.get('CC','cc')) or shutil.which('gcc')
    if not compiler:
        sys.exit('Nessun compilatore C trovato. Puoi usare la versione Python.')
    flags = ['-dynamiclib'] if sys.platform == 'darwin' else ['-shared']
    if os.name != 'nt':
        flags.append('-fPIC')
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        binary = Path(tmp)/LIBNAME
        subprocess.run([compiler,'-std=c99','-O2',*flags,str(dest/'cpu.c'),'-o',str(binary)],
                       check=True)
        os.replace(binary, dest/LIBNAME)
    print('Creato', dest/LIBNAME)
