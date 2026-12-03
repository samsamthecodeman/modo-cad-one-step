from pathlib import Path
import subprocess,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parent
script=root/'check_in_modo.py'
script.write_text('''#python
import lx,modo,json,sys,traceback,hashlib
sys.path.insert(0,''' + repr(str(root.parent/'CADOneStep/scripts'))+''')
import cad_one_step
r={}
try:
    cmd=lx.service.Command().Spawn(0,'mesh.cleanup')
    attrs=lx.object.Attributes(cmd)
    r['cleanup_args']=[(attrs.Name(i),attrs.TypeName(i)) for i in range(attrs.Count())]
    lx.eval('scene.new')
    lx.eval('tool.set prim.cube on')
    lx.eval('tool.apply')
    lx.eval('tool.set prim.cube off')
    scene=modo.Scene()
    existing=scene.items('mesh')[0]
    original=(len(existing.geometry.vertices),len(existing.geometry.polygons))
    imported=scene.addMesh('Imported test mesh')
    scene.select(imported,add=False)
    lx.eval('tool.set prim.cube on')
    lx.eval('tool.apply')
    lx.eval('tool.set prim.cube off')
    geo=imported.geometry
    geo.vertices.new((10.0,10.0,10.0))
    geo.polygons.new([v for v in geo.polygons[0].vertices])
    geo.setMeshEdits()
    r['before']=(len(imported.geometry.vertices),len(imported.geometry.polygons))
    cad_one_step.cleanup([imported])
    r['result']={'polygons':len(imported.geometry.polygons),'vertices':len(imported.geometry.vertices)}
    r['existing_untouched']=original==(len(existing.geometry.vertices),len(existing.geometry.polygons))
    assert r['existing_untouched']
    assert len(imported.geometry.polygons)==6
    assert len(imported.geometry.vertices)==8
    r['quads_preserved']=all(len(p.vertices)==4 for p in imported.geometry.polygons)
    assert r['quads_preserved']
    try: cad_one_step.import_cad('missing.invalid')
    except ValueError:r['invalid_input_rejected']=True
    else:raise AssertionError('Expected invalid input error')
    exec(compile(open('''+repr(str(root.parent/'CADOneStep/scripts/lxserv/cad_one_step_plugin.py'))+''',encoding='utf-8-sig').read(),'cad_one_step_plugin.py','exec'),dict(__file__='''+repr((root.parent/'CADOneStep/scripts/lxserv/cad_one_step_plugin.py').as_posix())+'''))
    r['registered']=lx.service.Command().Spawn(0,'cadOneStep.import').test()
    r['passed']=True
except:r['error']=traceback.format_exc()
with open('''+repr(str(root/'checks.json'))+''','w') as f:json.dump(r,f,indent=2)
lx.eval('!app.quit')
''',encoding='utf-8')
exe=Path('C:/Program Files/Modo17.1v1/modo/modo_cl.exe')
config=ET.Element('configuration')
ET.SubElement(config,'import').text=(exe.parent/'resrc').as_posix()
cfg=root/'checks.cfg';ET.ElementTree(config).write(cfg,encoding='utf-8',xml_declaration=True)
r=subprocess.run([str(exe),'-dbon:noconfig','-config:'+str(cfg)],input='@{'+str(script)+'}\n',capture_output=True,text=True,timeout=50,creationflags=subprocess.CREATE_NO_WINDOW)
print(r.stdout,r.stderr)
data=(root/'checks.json').read_text();print(data)
import json
assert json.loads(data).get('passed'), data
