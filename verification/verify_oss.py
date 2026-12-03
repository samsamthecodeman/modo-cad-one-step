from pathlib import Path
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parent.parent
PYTHON=ROOT/'.venv/Scripts/python.exe'
FROZEN='--frozen' in sys.argv
if FROZEN:sys.argv.remove('--frozen')
WORK=ROOT/('verification/oss-frozen-results' if FROZEN else 'verification/oss-results')
WORK.mkdir(exist_ok=True)
CASES=[('step',ROOT/'verification/screw.step'),('cube',ROOT/'verification/oss-samples/parts/C00_cube_10mm.SLDPRT'),('hole',ROOT/'verification/oss-samples/parts/C04_cube_hole_5mm.SLDPRT'),('assembly',ROOT/'verification/oss-samples/asm-pickering120/Pickering120.SLDASM'),('unsupported',ROOT/'verification/solid.SLDPRT')]
results=[]
for name,source in CASES:
    if len(sys.argv)>1 and name not in sys.argv[1:]:continue
    folder=WORK/name;folder.mkdir(exist_ok=True)
    job={'source':str(source.resolve()),'output':str(folder/'mesh.json'),'status':str(folder/'status.json'),'density':16,'planar_ngons':True}
    jobfile=folder/'job.json';jobfile.write_text(json.dumps(job))
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    with (folder/'worker.log').open('w',encoding='utf-8') as log:
        command=([str(ROOT/'CADOneStep/engine/CADOneStepEngine.exe')] if FROZEN else [str(PYTHON),str(ROOT/'engine/cad_worker.py')])+[str(jobfile)]
        process=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=150,creationflags=subprocess.CREATE_NO_WINDOW)
    status=json.loads((folder/'status.json').read_text()) if (folder/'status.json').exists() else {'state':'failed','error':'No status; exit '+str(process.returncode)}
    assert hashlib.sha256(source.read_bytes()).hexdigest()==digest
    if name=='unsupported':
        assert status['state']=='failed' and not (folder/'mesh.json').exists(), status
        print(name,'correctly rejected:',status['error'][:220],flush=True)
        results.append({'case':name,'rejected':True});continue
    if status['state']!='complete':
        print(name,json.dumps(status),flush=True)
        results.append({'case':name,'failed':status});continue
    model=json.loads((folder/'mesh.json').read_text())
    assert model['units']=='meters' and model['triangles']==0
    for part in model['parts']:
        assert part['polygons'] and all(len(f)>=4 for f in part['polygons'])
        verts=part['vertices']; signed=0
        from collections import Counter
        edges=Counter()
        for face in part['polygons']:
            for a,b in zip(face,face[1:]+face[:1]):edges[(a,b)]+=1
            a=verts[face[0]]
            for i in range(1,len(face)-1):
                b,c=verts[face[i]],verts[face[i+1]]
                signed+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6
        if part['solid']:
            assert all(edges[(b,a)]==n for (a,b),n in edges.items()),'Inconsistent outward winding'
            assert signed>0,(name,'negative volume',signed)
            cad=part['cad_volume_m3']
            assert abs(signed-cad)/cad<0.05,(name,'volume mismatch',signed,cad)
    if name=='cube':
        vertices=model['parts'][0]['vertices']
        for axis in range(3):assert abs(max(v[axis] for v in vertices)-min(v[axis] for v in vertices)-0.01)<1e-7
    summary={'case':name,'parts':len(model['parts']),'quads':model['quads'],'ngons':model['ngons'],'triangles':model['triangles'],'seconds':model['seconds']}
    print(json.dumps(summary),flush=True);results.append(summary)
(WORK/'summary.json').write_text(json.dumps(results,indent=2))
if any('failed' in r for r in results):raise SystemExit(1)
