# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_delvewheel_libs_directory
root=Path(SPECPATH)
datas,binaries=collect_delvewheel_libs_directory('OCP',libdir_name='cadquery_ocp_novtk.libs')
for p in (root/'vendor/sld2step').glob('*.py'):
    datas.append((str(p),'vendor/sld2step'))
datas.append((str(root/'vendor/sld2step/LICENSE'),'vendor/sld2step'))
datas.append((str(root/'engine/cad_worker.py'),'engine'))
a=Analysis([str(root/'engine/cad_worker.py')],pathex=[str(root/'vendor/sld2step')],
           binaries=binaries,datas=datas,
           hiddenimports=collect_submodules('OCP')+collect_submodules('sldprt2xt'),
           excludes=['tkinter','numpy','matplotlib','IPython','pytest'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='CADOneStepEngine',debug=False,
        strip=False,upx=False,console=True)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='CADOneStepEngine')
