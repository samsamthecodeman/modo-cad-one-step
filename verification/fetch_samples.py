"""Fetch only the public, checksum-pinned CAD fixtures used by the tests."""
from pathlib import Path
import hashlib
import json
import urllib.parse
import urllib.request
ROOT=Path(__file__).resolve().parent.parent
fixtures=json.loads((ROOT/'verification/samples.json').read_text())
for line in (ROOT/'vendor/sld2step/samples/manifest.tsv').read_text().splitlines():
    repo_ref,source,destination,digest=line.split('\t')
    if destination not in ('parts/C00_cube_10mm.SLDPRT','parts/C04_cube_hole_5mm.SLDPRT','parts/C15_torus.SLDPRT') and not destination.startswith('asm-pickering120/'):
        continue
    repo,revision=repo_ref.split('@')
    fixtures.append({'path':'oss-samples/'+destination,'url':'https://raw.githubusercontent.com/'+repo+'/'+revision+'/'+urllib.parse.quote(source),'sha256':digest})
for item in fixtures:
    destination=ROOT/'verification'/item['path']
    if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest()==item['sha256']:
        print('Verified',item['path']);continue
    data=urllib.request.urlopen(item['url'],timeout=30).read()
    if hashlib.sha256(data).hexdigest()!=item['sha256']:
        raise RuntimeError('Fixture checksum mismatch: '+item['path'])
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_bytes(data)
    print('Downloaded',item['path'])
