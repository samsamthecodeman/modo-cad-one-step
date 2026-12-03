"""Native Modo 17.1 adapter for the bundled offline CAD mesher. AGPL-3.0-or-later."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import lx
import modo

KIT = Path(__file__).resolve().parent.parent


class ImportCancelled(Exception):
    pass


def quote(value):
    value = str(value)
    if any(c in value for c in '{}\r\n\x00'):
        raise ValueError('Unsupported command text')
    return '{' + value + '}'


def initialize():
    for name, kind, label, default in [('density', 'integer', 'Mesh Density (6-100)', 24),
                                        ('ngons', 'boolean', 'Planar Faces as N-gons', 1)]:
        full = 'cadOneStep.' + name
        if not lx.eval('query scriptsysservice userValue.isDefined ? ' + full):
            lx.eval('user.defNew ' + full + ' ' + kind + ' config')
            lx.eval('user.def ' + full + ' username ' + quote(label))
            lx.eval('user.value ' + full + ' ' + str(default))


def choose_file():
    lx.eval('dialog.setup fileOpen')
    lx.eval('dialog.title {Import CAD as Quad/NGon Meshes}')
    # The save-extension argument is required even for an open-file dialog.
    lx.eval('dialog.fileTypeCustom cad {CAD Models} {*.step;*.stp;*.sldprt;*.sldasm} ""')
    try:
        lx.eval('dialog.open')
    except RuntimeError as error:
        if str(error) in ('bad result: RENDER_ABORTING', 'bad result: ABORT'):
            raise ImportCancelled('CAD file selection cancelled') from None
        raise
    return lx.eval('dialog.result ?')


class Progress:
    def __init__(self, title, count=100):
        self.monitor = None
        if not lx.eval('query platformservice isheadless ?'):
            self.monitor = lx.object.Monitor(lx.service.StdDialog().MonitorAllocate(title))
            self.monitor.Initialize(count)

    def step(self, n=0):
        if self.monitor is not None:
            try:
                self.monitor.Increment(n)
            except RuntimeError:
                raise ImportCancelled('CAD import cancelled')

    def close(self):
        if self.monitor is not None:
            lx.service.StdDialog().MonitorRelease()
            self.monitor = None


def run_engine(filename, density, ngons):
    executable = KIT / 'engine' / 'CADOneStepEngine.exe'
    if not executable.is_file():
        raise RuntimeError('The bundled CAD engine is missing. Install the complete CAD One Step kit.')
    directory = Path(tempfile.mkdtemp(prefix='cad_one_step_'))
    output, status = directory / 'mesh.json', directory / 'status.json'
    job = {'source': str(filename), 'output': str(output), 'status': str(status),
           'density': int(density), 'planar_ngons': bool(ngons)}
    jobfile = directory / 'job.json'
    jobfile.write_text(json.dumps(job), encoding='utf-8')
    process, success = None, False
    progress = Progress('Reading CAD and generating Quad/NGon meshes ...')
    try:
        environment = dict(os.environ)
        environment.pop('PYTHONHOME', None)
        environment.pop('PYTHONPATH', None)
        with (directory / 'engine.log').open('wb') as log:
            process = subprocess.Popen([str(executable), str(jobfile)], shell=False, stdout=log,
                                       stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                       env=environment, cwd=str(directory))
            deadline = time.monotonic() + 300
            while process.poll() is None:
                progress.step(0)
                if time.monotonic() > deadline:
                    raise RuntimeError('CAD conversion exceeded five minutes. Reduce density or split the assembly.')
                time.sleep(0.1)
        data = json.loads(status.read_text(encoding='utf-8')) if status.exists() else {}
        if process.returncode or data.get('state') != 'complete' or not output.is_file():
            raise RuntimeError(data.get('error', 'The CAD engine exited without a complete model'))
        model = json.loads(output.read_text(encoding='utf-8'))
        success = True
        return model
    except ImportCancelled:
        raise
    except Exception as error:
        raise RuntimeError(str(error) + '\nConversion log: ' + str(directory / 'engine.log'))
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        progress.close()
        if success:
            shutil.rmtree(directory)


def validate_model(model):
    if model.get('units') != 'meters' or model.get('triangles') != 0:
        raise ValueError('CAD engine returned an unexpected unit or topology')
    parts = model.get('parts')
    if not isinstance(parts, list) or not parts:
        raise ValueError('CAD engine returned no meshes')
    if sum(len(p.get('vertices', [])) for p in parts) > 1000000 or sum(len(p.get('polygons', [])) for p in parts) > 1000000:
        raise ValueError('The converted model exceeds one million vertices or polygons')
    for part in parts:
        vertices, polygons = part.get('vertices'), part.get('polygons')
        if not vertices or not polygons:
            raise ValueError('An imported CAD body is empty')
        if any(len(v) != 3 or any(not isinstance(x, (int, float)) or not math.isfinite(x) for x in v) for v in vertices):
            raise ValueError('Invalid vertex coordinates')
        for face in polygons:
            if len(face) < 4 or len(set(face)) != len(face):
                raise ValueError('A CAD polygon is not a valid quad or n-gon')
            if any(not isinstance(i, int) or not 0 <= i < len(vertices) for i in face):
                raise ValueError('Invalid CAD polygon vertex index')


def cleanup(meshes):
    for mesh in meshes:
        modo.Scene().select(mesh, add=False)
        lx.eval('select.type polygon')
        lx.eval('select.drop polygon')
        lx.eval('select.type vertex')
        lx.eval('select.drop vertex')
        lx.eval('select.type item')
        # Explicit options preserve colinear boundaries, normals and separate shells.
        lx.eval('!mesh.cleanup true true true true false false false false true false false false')
    lx.eval('select.type item')
    modo.Scene().select(meshes, add=False)


def import_cad(filename, density=None, ngons=None):
    filename = Path(filename).resolve()
    if not filename.is_file() or filename.suffix.lower() not in ('.step', '.stp', '.sldprt', '.sldasm'):
        raise ValueError('Choose an existing STEP, SolidWorks part or assembly file')
    initialize()
    if density is None:
        density = int(lx.eval('user.value cadOneStep.density ?'))
    if ngons is None:
        ngons = bool(lx.eval('user.value cadOneStep.ngons ?'))
    if not 6 <= int(density) <= 100:
        raise ValueError('Mesh density must be between 6 and 100')
    # Complete and validate conversion before creating anything in the scene.
    model = run_engine(filename, density, ngons)
    validate_model(model)
    scene = modo.Scene()
    previous = list(scene.selected)
    created, meshes = [], []
    count = sum(len(p['vertices']) + len(p['polygons']) for p in model['parts'])
    progress = Progress('Creating editable CAD meshes ...', count)
    try:
        group = scene.addItem('groupLocator', filename.stem)
        created.append(group)
        for part in model['parts']:
            mesh = scene.addMesh(str(part.get('name') or filename.stem))
            created.append(mesh)
            meshes.append(mesh)
            mesh.setParent(group)
            geo = mesh.geometry
            vertices = []
            for i, position in enumerate(part['vertices'], 1):
                vertices.append(geo.vertices.new(tuple(position)))
                if i % 256 == 0:
                    progress.step(256)
            progress.step(len(vertices) % 256)
            for i, face in enumerate(part['polygons'], 1):
                geo.polygons.new([vertices[index] for index in face])
                if i % 256 == 0:
                    progress.step(256)
            progress.step(len(part['polygons']) % 256)
            geo.setMeshEdits()
        cleanup(meshes)
        quads = ngons_count = 0
        for mesh in meshes:
            for polygon in mesh.geometry.polygons:
                n = len(polygon.vertices)
                if n < 4:
                    raise RuntimeError('Modo changed an imported polygon to unsupported topology')
                quads += n == 4
                ngons_count += n > 4
        return {'meshes': len(meshes), 'polygons': quads + ngons_count, 'quads': quads, 'ngons': ngons_count,
                'cad_remaining': 0, 'topology': 'Quad/NGon', 'group': group.id}
    except BaseException:
        # Only this command's new items are removed, in child-before-parent order.
        for item in reversed(created):
            scene.removeItems(item)
        scene.select(previous, add=False)
        raise
    finally:
        progress.close()


import_step = import_cad
