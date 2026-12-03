"""Run the no-filename command route in Modo's GUI with a controlled picker.

All setup commands execute in the real host. Only the modal dialog.open/result
are substituted so success, cancellation and setup failure are unattended.
"""
from pathlib import Path
import json
import subprocess
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent.parent
WORK=ROOT/'.build/file-dialog-regression';WORK.mkdir(parents=True,exist_ok=True)
exe=Path('C:/Program Files/Modo17.1v1/modo/modo.exe')
config=ET.Element('configuration')
ET.SubElement(config,'import').text=(exe.parent/'resrc').as_posix()
ET.SubElement(config,'import').text=ROOT.as_posix()
cfg=WORK/'config.cfg';ET.ElementTree(config).write(cfg,encoding='utf-8',xml_declaration=True)
script=WORK/'check.py';result=WORK/'result.json'
source=r'''#python
import json,sys,traceback
from pathlib import Path
import lx,modo
root=Path(__ROOT__)
sys.path.insert(0,str(root/'CADOneStep/scripts'))
import cad_one_step as core
native_eval=lx.eval
r={}
mode='select'
custom_calls=[]
messages=[]
opened=[]
fixture=root/'verification/oss-samples/parts/C00_cube_10mm.SLDPRT'
def controlled_eval(command):
    if command.startswith('dialog.fileTypeCustom '):
        custom_calls.append(command)
        if mode=='setup_error':
            raise RuntimeError('Simulated file type setup error')
        # Suppress error dialogs; the actual Modo parser validates all arguments.
        return native_eval('!'+command)
    if command=='dialog.open':
        opened.append(mode)
        if mode=='cancel':
            raise RuntimeError('bad result: RENDER_ABORTING')
        return None
    if command=='dialog.result ?':return str(fixture)
    if command.startswith('dialog.msg '):messages.append(command)
    return native_eval(command)
try:
    native_eval('scene.new')
    scene=modo.Scene()
    before={i.id for i in scene.items()}
    lx.eval=controlled_eval
    native_eval('!cadOneStep.import')
    added=[i for i in scene.items() if i.id not in before]
    meshes=[i for i in added if i.type=='mesh']
    assert len(meshes)==1 and len(meshes[0].geometry.polygons)>0
    assert custom_calls and custom_calls[-1].endswith(' ""')
    assert all(len(p.vertices)>=4 for p in meshes[0].geometry.polygons)
    r['file_picker_setup_accepted_by_modo']=True
    r['button_route_imported_mesh']=True
    r['custom_file_type_command']=custom_calls[-1]
    before={i.id for i in scene.items()}
    mode='cancel';messages.clear()
    try:native_eval('!cadOneStep.import')
    except RuntimeError:pass
    assert opened[-1]=='cancel' and not messages
    assert {i.id for i in scene.items()}==before
    r['cancel_keeps_scene_unchanged']=True
    mode='setup_error';messages.clear()
    failed=False
    try:native_eval('!cadOneStep.import')
    except RuntimeError:failed=True
    assert failed and any('Simulated file type setup error' in m for m in messages)
    assert {i.id for i in scene.items()}==before
    r['setup_errors_are_reported']=True
    r['passed']=True
except:r['error']=traceback.format_exc()
finally:lx.eval=native_eval
with open(__RESULT__,'w') as stream:json.dump(r,stream,indent=2)
native_eval('!app.quit')
'''
script.write_text(source.replace('__ROOT__',repr(str(ROOT))).replace('__RESULT__',repr(str(result))),encoding='utf-8')
startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=subprocess.SW_HIDE
process=subprocess.Popen([str(exe),'-dbon:noconfig','-config:'+str(cfg),'-cmd:@{'+str(script)+'}'],startupinfo=startup)
try:
    process.wait(timeout=75)
    data=json.loads(result.read_text());print(json.dumps(data,indent=2))
    assert data.get('passed'),data
finally:
    if process.poll() is None:
        process.terminate();process.wait(timeout=10)
