"""Offline CAD-to-Quad/NGon worker. AGPL-3.0-or-later; see LICENSE."""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import asdict
import argparse
import json
import math
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import time
import traceback

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT / 'vendor' / 'sld2step'))
MAX_VERTICES = 1000000
MAX_POLYGONS = 1000000


def reject_report(rep):
    """Upstream allows partial output; do not publish that as a valid import."""
    reasons = list(rep.errors) + list(rep.warnings)
    if not rep.bodies:
        reasons.append('No bodies reconstructed')
    for body in rep.bodies:
        reasons.extend(body.get('face_errors', []))
        if not body.get('valid'):
            reasons.append('Invalid reconstructed body')
        if body.get('body_type') == 1 and body.get('solids', 0) < 1:
            reasons.append('A solid was not reconstructed as a solid')
        if not body.get('faces'):
            reasons.append('A body contains no supported faces')
    reasons.extend('Geometry check failed: ' + k for k, v in rep.geom_checks.items() if v.get('bad'))
    if reasons:
        raise ValueError('Unsupported or incomplete SolidWorks geometry: ' + '; '.join(reasons)[:1800])


def solidworks_to_step(src, target):
    import sld2step
    import sldasm2step
    from sldload import load_transmits
    reports = []
    original = sld2step.convert_nodes

    def audited(nodes, name='part'):
        shape, rep = original(nodes, name)
        reject_report(rep)
        reports.append(asdict(rep))
        return shape, rep

    # AssemblyBuilder calls this hook for every referenced part.
    sld2step.convert_nodes = audited
    try:
        if src.suffix.lower() == '.sldprt':
            from OCP.BRep import BRep_Builder
            from OCP.TopoDS import TopoDS_Compound
            transmits = load_transmits(src)
            if not transmits:
                raise ValueError('No supported saved SolidWorks B-Rep found')
            shapes = [audited(nodes, src.stem)[0] for _, _, nodes in transmits]
            compound = TopoDS_Compound()
            builder = BRep_Builder()
            builder.MakeCompound(compound)
            for shape in shapes:
                builder.Add(compound, shape)
            sld2step.write_step(compound, target, src.stem)
            return {'parts': reports}

        class Resolver:
            def __init__(self):
                self.files = defaultdict(list)
                for p in src.parent.rglob('*'):
                    if p.is_file() and p.suffix.lower() in ('.sldprt', '.sldasm'):
                        self.files[p.stem.upper()].append(p)

            def resolve(self, winpath, doctype):
                name = PureWindowsPath(winpath).stem.upper()
                ext = '.sldprt' if doctype == 'PART' else '.sldasm'
                choices = [p for p in self.files.get(name, []) if p.suffix.lower() == ext]
                if not choices:
                    choices = [p for key, values in self.files.items()
                               if key.startswith(name + '_') and key[len(name) + 1:].isdigit()
                               for p in values if p.suffix.lower() == ext]
                if len(choices) > 1:
                    raise ValueError('Ambiguous assembly component: ' + winpath)
                return choices[0] if choices else None

        resolver = Resolver()
        visited, stack = set(), set()

        def preflight(path, configuration=None):
            import xml.etree.ElementTree as ET
            from sldprt2xt.container import open_container
            from sldload import load_all, select_config, stored_config_ids
            key = (str(path.resolve()), configuration)
            if key in stack:
                raise ValueError('Assembly reference cycle: ' + path.name)
            if key in visited:
                return
            stack.add(key)
            blob = next((b for b in open_container(path).blobs if b.name == 'swXmlContents/COMPINSTANCETREE'), None)
            if blob is None:
                raise ValueError('Unsupported assembly tree: ' + path.name)
            root = ET.fromstring(blob.data.decode('utf-8'))
            ns = sldasm2step.NS
            configurations = list(root.iter(ns + 'swConfiguration'))
            pick = next((c for c in configurations if configuration and c.get('swName') == configuration), None)
            if configuration and pick is None:
                raise ValueError('Assembly configuration is not stored: ' + configuration)
            if pick is None:
                pick = next((c for c in configurations if c.get('swMostRecentConfiguration') == 'YES'), None)
            if pick is None or not any(m.get('id') == pick.get('swModelRef') for m in root.iter(ns + 'swModel')):
                raise ValueError('Cannot identify the active assembly configuration')
            refs = sldasm2step.read_tree(path, configuration)
            if not refs:
                raise ValueError('Assembly contains no supported component references')
            for ref in refs:
                if ref.suppressed:
                    continue
                if ref.virtual:
                    raise ValueError('Embedded virtual component is unsupported: ' + ref.name)
                if ref.doctype not in ('PART', 'ASSEMBLY'):
                    raise ValueError('Unsupported component type: ' + str(ref.doctype))
                part = resolver.resolve(ref.path, ref.doctype)
                if part is None:
                    raise ValueError('Missing component: ' + ref.path + '. Keep referenced files under the assembly folder.')
                if ref.doctype == 'ASSEMBLY':
                    preflight(part, ref.config or None)
                else:
                    configs, every = load_all(part)
                    selected = select_config(every, configs, ref.config or None)
                    stored = [configs.names.get(i) for i in stored_config_ids(selected)]
                    if ref.config and ref.config not in stored:
                        raise ValueError('Part configuration is not stored: ' + part.name + ' [' + ref.config + ']')
            stack.remove(key)
            visited.add(key)

        preflight(src)
        rep = sldasm2step.AsmReport(src.name)
        builder = sldasm2step.AssemblyBuilder(resolver, rep, include_hidden=True, gen_fasteners=False)
        builder.assembly_label(src)
        if rep.parts_failed or rep.unresolved or rep.config_mismatch or rep.excluded or rep.generated:
            raise ValueError('Incomplete assembly: ' + json.dumps(asdict(rep), default=str)[:2000])
        if not rep.instances or not rep.parts_converted or not reports:
            raise ValueError('Assembly produced no supported part geometry')
        builder.write(target)
        return {'assembly': asdict(rep), 'parts': reports}
    finally:
        sld2step.convert_nodes = original


def boundary_ring(polygons):
    counts = Counter(tuple(sorted((a, b))) for f in polygons for a, b in zip(f, f[1:] + f[:1]))
    edges = [(a, b) for f in polygons for a, b in zip(f, f[1:] + f[:1]) if counts[tuple(sorted((a, b)))] == 1]
    if any(n not in (1, 2) for n in counts.values()) or not edges:
        return None
    following, incoming = {}, Counter()
    for a, b in edges:
        if a in following:
            return None
        following[a] = b
        incoming[b] += 1
    if set(following) != set(incoming) or any(n != 1 for n in incoming.values()):
        return None
    start = edges[0][0]
    ring, current = [start], following[start]
    while current != start and len(ring) <= len(edges):
        ring.append(current)
        current = following[current]
    # Several rings indicate a hole: keep quads instead of filling it.
    return ring if current == start and len(ring) == len(edges) and 4 <= len(ring) <= 512 else None


def mesh_step(src, density=24, planar_ngons=True):
    import gmsh
    gmsh.initialize(['cad-one-step', '-nopopup'], readConfigFiles=False)
    try:
        gmsh.option.setNumber('General.Terminal', 1)
        gmsh.option.setString('Geometry.OCCTargetUnit', 'M')
        gmsh.model.occ.importShapes(str(src), highestDimOnly=False)
        gmsh.model.occ.synchronize()
        surfaces = gmsh.model.getEntities(2)
        if not surfaces:
            raise ValueError('File has no supported CAD surfaces')
        bounds = gmsh.model.getBoundingBox(-1, -1)
        diagonal = math.sqrt(sum((bounds[i + 3] - bounds[i]) ** 2 for i in range(3)))
        if not math.isfinite(diagonal) or diagonal <= 1e-12:
            raise ValueError('Invalid CAD bounds or units')
        gmsh.option.setNumber('Mesh.MeshSizeMax', diagonal / density)
        gmsh.option.setNumber('Mesh.MeshSizeMin', diagonal / (density * 20))
        gmsh.option.setNumber('Mesh.MeshSizeFromCurvature', 32)
        gmsh.option.setNumber('Mesh.MinimumCircleNodes', 16)
        gmsh.option.setNumber('Mesh.Algorithm', 8)
        gmsh.option.setNumber('Mesh.RecombineAll', 1)
        gmsh.option.setNumber('Mesh.RecombinationAlgorithm', 1)
        gmsh.model.mesh.generate(2)
        if 2 in gmsh.model.mesh.getElements(2)[0]:
            gmsh.option.setNumber('Mesh.SubdivisionAlgorithm', 1)
            gmsh.model.mesh.refine()
        node_tags, coords, _ = gmsh.model.mesh.getNodes()
        if len(node_tags) > MAX_VERTICES:
            raise ValueError('More than one million vertices. Reduce density or split the assembly.')
        coordinates = {int(tag): [float(v) for v in coords[i * 3:i * 3 + 3]] for i, tag in enumerate(node_tags)}
        if any(not math.isfinite(x) for point in coordinates.values() for x in point):
            raise ValueError('Mesher produced nonfinite coordinates')
        per_surface, all_tags = {}, []
        for _, surface in surfaces:
            types, element_tags, connectivity = gmsh.model.mesh.getElements(2, surface)
            faces = []
            for kind, ids, nodes in zip(types, element_tags, connectivity):
                if kind != 3:
                    raise ValueError('Mesher did not produce exclusively four-sided surface elements')
                all_tags.extend(int(t) for t in ids)
                faces.extend([[int(n) for n in nodes[i:i + 4]] for i in range(0, len(nodes), 4)])
            if not faces:
                raise ValueError('Mesher omitted CAD surface ' + str(surface))
            if any(len(set(f)) != 4 for f in faces):
                raise ValueError('Degenerate quadrangle')
            per_surface[surface] = faces
        if sum(map(len, per_surface.values())) > MAX_POLYGONS:
            raise ValueError('More than one million polygons. Reduce density.')
        qualities = gmsh.model.mesh.getElementQualities(all_tags, 'minSJ')
        if any(not math.isfinite(q) or q <= 0 for q in qualities):
            raise ValueError('Mesher produced an inverted or collapsed quadrangle')
        groups, used_surfaces = [], set()
        for _, volume in gmsh.model.getEntities(3):
            signed = [tag for dimension, tag in gmsh.model.getBoundary([(3, volume)], oriented=True) if dimension == 2]
            groups.append((gmsh.model.getEntityName(3, volume) or 'Body_' + str(volume), signed, volume))
            used_surfaces.update(abs(t) for t in signed)
        remaining = {tag for _, tag in surfaces if tag not in used_surfaces}
        curve_faces = defaultdict(set)
        for tag in remaining:
            for _, curve in gmsh.model.getBoundary([(2, tag)], oriented=False):
                curve_faces[curve].add(tag)
        while remaining:
            seed = min(remaining)
            pending, connected = [seed], set()
            while pending:
                face = pending.pop()
                if face in connected:
                    continue
                connected.add(face)
                for _, curve in gmsh.model.getBoundary([(2, face)], oriented=False):
                    pending.extend(curve_faces[curve] - connected)
            remaining -= connected
            groups.append((gmsh.model.getEntityName(2, seed) or 'Surface_' + str(seed), sorted(connected), None))
        parts = []
        for name, signed_surfaces, volume in groups:
            polygons = []
            for signed_surface in signed_surfaces:
                surface = abs(signed_surface)
                quads = per_surface[surface]
                ring = boundary_ring(quads) if planar_ngons and gmsh.model.getType(2, surface) == 'Plane' else None
                polygons.extend([ring] if ring is not None else quads)
            edges = Counter(tuple(sorted((a, b))) for f in polygons for a, b in zip(f, f[1:] + f[:1]))
            if volume is not None and any(n != 2 for n in edges.values()):
                raise ValueError('Output is not watertight for solid: ' + name)
            directed = Counter((a, b) for f in polygons for a, b in zip(f, f[1:] + f[:1]))
            if any(n > 2 for n in edges.values()):
                raise ValueError('Nonmanifold output for ' + name)
            if volume is not None and any(directed[(b, a)] != n for (a, b), n in directed.items()):
                raise ValueError('Inconsistent surface orientation for ' + name)
            if volume is not None:
                used = {n for f in polygons for n in f}
                center = [sum(coordinates[n][i] for n in used) / len(used) for i in range(3)]
                signed_volume = 0.0
                for f in polygons:
                    a = [coordinates[f[0]][i] - center[i] for i in range(3)]
                    for k in range(1, len(f) - 1):
                        b = [coordinates[f[k]][i] - center[i] for i in range(3)]
                        c = [coordinates[f[k + 1]][i] - center[i] for i in range(3)]
                        signed_volume += (a[0]*(b[1]*c[2]-b[2]*c[1]) + a[1]*(b[2]*c[0]-b[0]*c[2]) + a[2]*(b[0]*c[1]-b[1]*c[0])) / 6
                mass = gmsh.model.occ.getMass(3, volume)
                if not math.isfinite(mass) or mass <= 0 or signed_volume <= 0 or abs(signed_volume - mass) / mass > 0.05:
                    raise ValueError('Mesh volume differs from CAD by more than 5%, or orientation is invalid. Increase density: ' + name)
            indices = sorted({n for face in polygons for n in face})
            lookup = {tag: i for i, tag in enumerate(indices)}
            parts.append({'name': name, 'vertices': [coordinates[tag] for tag in indices],
                          'polygons': [[lookup[tag] for tag in f] for f in polygons],
                          'solid': volume is not None,
                          'cad_volume_m3': gmsh.model.occ.getMass(3, volume) if volume is not None else None})
        if not parts:
            raise ValueError('No polygon meshes generated')
        return {'parts': parts, 'units': 'meters', 'source_diagonal_m': diagonal,
                'mesher': 'Open CASCADE / Gmsh', 'min_scaled_jacobian': min(qualities),
                'quads': sum(len(f) == 4 for p in parts for f in p['polygons']),
                'ngons': sum(len(f) > 4 for p in parts for f in p['polygons']), 'triangles': 0}
    finally:
        gmsh.finalize()


def run(job):
    source, output = Path(job['source']).resolve(), Path(job['output']).resolve()
    if not source.is_file() or source.suffix.lower() not in ('.step', '.stp', '.sldprt', '.sldasm'):
        raise ValueError('Choose a STEP or SolidWorks part/assembly file')
    density = int(job.get('density', 24))
    if not 6 <= density <= 100:
        raise ValueError('Mesh density must be between 6 and 100')
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='cad_oss_') as temporary:
        cad, report = source, None
        if source.suffix.lower() in ('.sldprt', '.sldasm'):
            cad = Path(temporary) / 'reconstructed.step'
            report = solidworks_to_step(source, cad)
        model = mesh_step(cad, density, bool(job.get('planar_ngons', True)))
        model.update(source=str(source), solidworks_report=report, seconds=time.monotonic() - started)
        output.write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
        return {k: v for k, v in model.items() if k not in ('parts', 'solidworks_report')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job')
    args = parser.parse_args()
    job = json.loads(Path(args.job).read_text(encoding='utf-8-sig'))
    try:
        result = run(job)
        status = {'state': 'complete', 'result': result}
        code = 0
    except Exception as error:
        status = {'state': 'failed', 'error': str(error), 'traceback': traceback.format_exc()}
        code = 1
    Path(job['status']).write_text(json.dumps(status, indent=2), encoding='utf-8')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
