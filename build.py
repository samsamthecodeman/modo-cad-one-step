"""Build the portable engine and native kit from the pinned local environment."""
from pathlib import Path
import subprocess
import shutil
import sys
ROOT=Path(__file__).resolve().parent
venv=ROOT/'.venv/Scripts/python.exe'
if not venv.is_file():
    subprocess.run([sys.executable,'-m','venv',str(ROOT/'.venv')],check=True)
    subprocess.run([str(venv),'-m','pip','install','-r',str(ROOT/'build-requirements.txt')],check=True)
subprocess.run([str(venv),'-m','PyInstaller','--noconfirm','--distpath',str(ROOT/'build-runtime'),
                '--workpath',str(ROOT/'.build/pyinstaller'),str(ROOT/'CADOneStepEngine.spec')],check=True)
shutil.copytree(ROOT/'build-runtime/CADOneStepEngine',ROOT/'CADOneStep/engine',dirs_exist_ok=True)
subprocess.run([str(venv),str(ROOT/'build_package.py')],check=True)
