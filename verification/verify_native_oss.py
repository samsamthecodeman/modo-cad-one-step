"""Exercise the bundled kit inside disposable Modo 17.1 scenes."""
from pathlib import Path
import json
import subprocess
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent.parent
WORK=ROOT/'verification/native-oss';WORK.mkdir(exist_ok=True)
exe=Path('C:/Program Files/Modo17.1v1/modo/modo_cl.exe')
config=ET.Element('configuration')
ET.SubElement(config,'import').text=(exe.parent/'resrc').as_posix()
ET.SubElement(config,'import').text=ROOT.as_posix()
cfg=WORK/'config.cfg';ET.ElementTree(config).write(cfg,encoding='utf-8',xml_declaration=True)
script=WORK/'check.py'
script.write_text('''#python
import lx,modo,sys,json,hashlib,traceback
from pathlib import Path
sys.path.insert(0,'''+repr(str(ROOT/'CADOneStep/scripts'))+''')
import cad_one_step as core
root=Path('''+repr(str(ROOT))+''')
r={}
def snapshot(mesh):
    return hashlib.sha256(repr(([tuple(v.position) for v in mesh.geometry.vertices],[[v.index for v in p.vertices] for p in mesh.geometry.polygons])).encode()).hexdigest()
try:
    r['registered']=lx.service.Command().Spawn(0,'cadOneStep.import').test()
    r['panel_registered']=lx.service.Command().Spawn(0,'cadOneStep.open').test()
    lx.eval('scene.new')
    lx.eval('tool.set prim.cube on');lx.eval('tool.apply');lx.eval('tool.set prim.cube off')
    scene=modo.Scene();existing=scene.items('mesh')[0];original=snapshot(existing)
    r['cases']=[]
    for name,relative in [('step','verification/screw.step'),('part','verification/oss-samples/parts/C04_cube_hole_5mm.SLDPRT'),('assembly','verification/oss-samples/asm-pickering120/Pickering120.SLDASM')]:
        before={i.id for i in scene.items()}
        result=core.import_cad(root/relative,density=16,ngons=True)
        added=[i for i in scene.items() if i.id not in before]
        meshes=[i for i in added if i.type=='mesh']
        assert len(meshes)==result['meshes']
        assert not any(i.type in ('triSurf','cad.item','camera','sunLight') for i in added)
        assert all(len(p.vertices)>=4 for m in meshes for p in m.geometry.polygons)
        assert snapshot(existing)==original
        r['cases'].append(dict(case=name,**result))
    before={i.id for i in scene.items()}
    try:core.import_cad(root/'verification/solid.SLDPRT',density=16)
    except RuntimeError as e:r['unsupported_rejected']=str(e).startswith('Unsupported or incomplete SolidWorks')
    else:raise AssertionError('Unsupported CAD incorrectly accepted')
    assert {i.id for i in scene.items()}==before
    assert r['unsupported_rejected']
    original_cleanup=core.cleanup
    def fail_cleanup(meshes):raise RuntimeError('Injected cleanup failure')
    core.cleanup=fail_cleanup
    try:core.import_cad(root/'verification/oss-samples/parts/C00_cube_10mm.SLDPRT',density=12)
    except RuntimeError as e:assert str(e)=='Injected cleanup failure'
    else:raise AssertionError('Expected cleanup failure')
    finally:core.cleanup=original_cleanup
    assert {i.id for i in scene.items()}==before
    assert snapshot(existing)==original
    r['rollback_verified']=True
    # The public command executes the full pipeline, not just the Python API.
    lx.eval('cadOneStep.import '+core.quote(root/'verification/oss-samples/parts/C00_cube_10mm.SLDPRT'))
    assert snapshot(existing)==original
    r['native_command_executed']=True
    before={i.id for i in scene.items()}
    tracked=[]
    original_popen=core.subprocess.Popen
    original_progress=core.Progress
    def tracking_popen(*args,**kwargs):
        p=original_popen(*args,**kwargs);tracked.append(p);return p
    class CancelProgress:
        def __init__(self,*args,**kwargs):pass
        def step(self,n=0):raise core.ImportCancelled('Simulated cancel')
        def close(self):pass
    core.subprocess.Popen=tracking_popen;core.Progress=CancelProgress
    try:core.import_cad(root/'verification/screw.step')
    except core.ImportCancelled:pass
    else:raise AssertionError('Cancellation did not stop conversion')
    finally:core.subprocess.Popen=original_popen;core.Progress=original_progress
    assert tracked and all(p.poll() is not None for p in tracked)
    assert {i.id for i in scene.items()}==before
    r['worker_cancel_verified']=True
    class CreatingCancelProgress:
        def __init__(self,title,*args,**kwargs):self.cancel=title.startswith('Creating')
        def step(self,n=0):
            if self.cancel:raise core.ImportCancelled('Simulated mesh creation cancel')
        def close(self):pass
    core.Progress=CreatingCancelProgress
    try:core.import_cad(root/'verification/screw.step',density=16)
    except core.ImportCancelled:pass
    else:raise AssertionError('Mesh creation cancellation failed')
    finally:core.Progress=original_progress
    assert {i.id for i in scene.items()}==before
    assert snapshot(existing)==original
    r['creation_cancel_verified']=True
    r['passed']=True
except:r['error']=traceback.format_exc()
with open('''+repr(str(WORK/'result.json'))+''','w') as stream:json.dump(r,stream,indent=2)
lx.eval('!app.quit')
''',encoding='utf-8')
with (WORK/'modo.log').open('w',encoding='utf-8') as log:
    p=subprocess.run([str(exe),'-dbon:noconfig','-config:'+str(cfg)],input='@{'+str(script)+'}\n',text=True,stdout=log,stderr=subprocess.STDOUT,timeout=150,creationflags=subprocess.CREATE_NO_WINDOW)
result=json.loads((WORK/'result.json').read_text());print(json.dumps(result,indent=2))
assert result.get('passed'),result
