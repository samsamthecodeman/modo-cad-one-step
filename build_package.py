"""Build LPK, portable ZIP and source ZIP; preserve bundled dependency notices."""
from pathlib import Path
import hashlib
import importlib.metadata as metadata
import json
import shutil
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parent
KIT=ROOT/'CADOneStep'
VERSION='0.2.2'
LICENSES=KIT/'licenses';LICENSES.mkdir(exist_ok=True)
shutil.copyfile(ROOT/'vendor/sld2step/LICENSE',ROOT/'LICENSE')
shutil.copyfile(ROOT/'LICENSE',KIT/'LICENSE')
for name in ['gmsh','sldprt2xt','olefile','cadquery-ocp-novtk','cadquery-ocp-proxy','pyinstaller']:
    dist=metadata.distribution(name)
    for file in dist.files or []:
        if any(token in file.name.lower() for token in ['license','copying','notice','copyright']):
            source=Path(dist.locate_file(file))
            if source.is_file():
                destination=LICENSES/name/file.name
                destination.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(source,destination)
python_license=Path(sys.base_prefix)/'LICENSE.txt'
if python_license.is_file():shutil.copyfile(python_license,LICENSES/'Python-LICENSE.txt')
shutil.copyfile(ROOT/'vendor/sld2step/LICENSE',LICENSES/'sld2step-LICENSE.txt')
shutil.copyfile(ROOT/'THIRD_PARTY.md',KIT/'THIRD_PARTY.md')
shutil.copyfile(ROOT/'README.md',KIT/'README.md')
index=KIT/'index.cfg';tree=ET.parse(index);tree.getroot().set('version',VERSION);tree.write(index,encoding='utf-8',xml_declaration=True)
sourcezip=ROOT/('CADOneStep-'+VERSION+'-source.zip')
with ZipFile(sourcezip,'w',ZIP_DEFLATED) as archive:
    for pattern in ['README.md','LICENSE','THIRD_PARTY.md','requirements.txt','build-requirements.txt','*.spec','build*.py','engine/*.py','CADOneStep/*.cfg','CADOneStep/scripts/**/*.py','verification/verify*.py','verification/fetch_samples.py','verification/samples.json']:
        for p in ROOT.glob(pattern):
            if '__pycache__' not in p.parts:archive.write(p,p.relative_to(ROOT).as_posix())
    for p in (ROOT/'vendor/sld2step').rglob('*'):
        if p.is_file() and not any(part in ('.git','__pycache__','web','glbcheck','.github') for part in p.relative_to(ROOT/'vendor/sld2step').parts) and p.name!='CLAUDE.md' and (p.suffix in ('.py','.md','.txt','.tsv','.patch','.sh') or p.name=='LICENSE'):
            archive.write(p,p.relative_to(ROOT).as_posix())
    for package in ['sldprt2xt','olefile']:
        dist=metadata.distribution(package)
        for f in dist.files or []:
            source=Path(dist.locate_file(f))
            if source.is_file() and (source.suffix=='.py' or 'license' in source.name.lower()):
                archive.write(source,'dependency-source/'+package+'/'+str(f).replace('\\','/'))
    for p in LICENSES.rglob('*'):
        if p.is_file():archive.write(p,'licenses/'+p.relative_to(LICENSES).as_posix())
shutil.copyfile(sourcezip,KIT/'SOURCE.zip')
files=sorted(p for p in KIT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc')
package=ET.Element('package',version='801')
node=ET.SubElement(package,'kit',name='CADOneStep',restart='YES')
for p in files:
    relative=p.relative_to(ROOT).as_posix();ET.SubElement(node,'source',target=relative).text=relative
ET.SubElement(package,'message',button='OK').text='CAD One Step installed. Restart Modo, then run cadOneStep.open. SolidWorks support is experimental; see the included README.'
for suffix in ['lpk','zip']:
    path=ROOT/('CADOneStep-'+VERSION+'.'+suffix)
    with ZipFile(path,'w',ZIP_DEFLATED) as archive:
        if suffix=='lpk':archive.writestr('index.xml',ET.tostring(package,encoding='utf-8',xml_declaration=True))
        for p in files:archive.write(p,p.relative_to(ROOT).as_posix())
    print(path.name,round(path.stat().st_size/1e6,1),'MB')
manifest={p.relative_to(KIT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(ROOT/'package-sha256.json').write_text(json.dumps(manifest,indent=2))
print('Packaged',len(files),'files and source archive.')
