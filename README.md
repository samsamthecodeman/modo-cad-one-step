# CAD One Step 0.2.0

[Download the Modo kit](https://github.com/samsamthecodeman/modo-cad-one-step/releases/latest/download/CADOneStep-0.2.0.lpk) · [Portable ZIP](https://github.com/samsamthecodeman/modo-cad-one-step/releases/latest/download/CADOneStep-0.2.0.zip) · [Source ZIP](https://github.com/samsamthecodeman/modo-cad-one-step/releases/latest/download/CADOneStep-0.2.0-source.zip)

Free, offline CAD import for **Modo 17.1 on Windows x64**. Uses a bundled Open CASCADE/Gmsh engine and an experimental open-source SolidWorks reader. No Modo 801, Python installation, paid CAD plug-in, subscription or cloud conversion is required.

**SolidWorks support is experimental, not a universal replacement for a commercial CAD translator.** Supported files produce Quad/NGon meshes; unsupported or incomplete reconstruction is rejected. The mesh layout differs from the 801 importer's proprietary tessellation.

## Install and use

1. Drag **CADOneStep-0.2.0.lpk** onto Modo and restart when prompted.
2. Execute `cadOneStep.open` in Modo's command entry.
3. Click **Import CAD and Clean...** and select `.step`, `.stp`, `.sldprt` or `.sldasm`.

For a shortcut, bind `cadOneStep.import` in Modo's Input Editor. It opens the file picker and runs the complete workflow. An optional filename argument also works: `cadOneStep.import {C:/Models/part.step}`.

**Mesh Density** defaults to 24; increase it for finer curved surfaces or reduce it for larger files. Valid range: 6–100. **Planar Faces as N-gons** combines simple planar patches into n-gons. Turn it off to keep all output polygons as quads. Planar patches containing holes stay meshed so the holes are preserved.

The ZIP offers manual installation: copy its `CADOneStep` folder into `%APPDATA%\Luxology\Kits`. The path should end in `Kits\CADOneStep\index.cfg`. Install the entire folder, including `engine`; installed size is approximately 270 MB.

## Result and cleanup

The tool creates a group named after the source file with editable mesh items for the CAD bodies. It meshes the CAD surfaces into quads, optionally combines planar patches into n-gons, then runs explicit mesh cleanup. It never imports procedural CAD source items into Modo, so no leftover CAD items are created. Existing scene items are outside its cleanup scope.

Cleanup removes floating vertices, one/two-point polygons, duplicate polygon vertices and duplicate polygons with matching tags. It preserves colinear boundary vertices, separate shells and polygon tags; it does not force-weld parts together. Actual hidden/internal CAD geometry is retained rather than treated as leftover source items.

Coordinates are converted to meters; source axes and component placement are preserved. Assemblies become separate, positioned mesh bodies under one group, with transforms baked into vertices. Materials, feature histories and the original instance hierarchy are not imported.

Conversion completes before the scene is changed. Known reconstruction errors, missing assembly components, invalid solids, non-quad meshing, nonmanifold solids, inconsistent winding and excessive volume error cause failure. New meshes are rolled back if creation or cleanup fails. The command supports one-step Undo. It does not save your scene or change source CAD files.

## SolidWorks limitations

The reader reconstructs saved B-Rep data; it cannot rebuild the SolidWorks feature tree. Complex blends or other unsupported geometry can fail, even when a commercial importer can open the file. No triangle/display-mesh fallback is used. It is not validated against every SolidWorks version or model.

For assemblies, keep all referenced parts and subassemblies in the assembly folder or its subfolders. Missing or ambiguously named components, embedded virtual components, cyclic references and requested configurations without stored geometry are rejected. Suppressed components are omitted; hidden unsuppressed components are included. The tool does not substitute differently sized fasteners or alternate configurations.

Each conversion has a five-minute limit and one-million-vertex/polygon limits. If a model exceeds them, reduce density or split the assembly. Failed conversion logs are retained at the temporary path shown in the error message. Successful conversion temporary files are removed.

## Verification

Tested in the actual installed **Modo 17.1v1**, both the native GUI and command-line host, using the bundled Windows executable:

| Sample | Meshes | Quads | N-gons | Triangles |
|---|---:|---:|---:|---:|
| Open CASCADE STEP screw | 1 | 6,276 | 4 | 0 |
| SolidWorks cube with through-hole | 1 | 1,384 | 4 | 0 |
| SolidWorks relay assembly | 5 | 96 | 49 | 0 |
| SolidWorks torus, engine test | 1 | 3,225 | 0 | 0 |

Counts above use density 16. The 10 mm cube retained its physical size. Tests checked solid closure, outward winding, mesh volume within 5% of CAD volume, preserved holes, unchanged existing geometry, cleanup of a duplicate polygon and floating vertex, rollback after cleanup failure, one-step Undo, and simulated cancellation during conversion and mesh creation. A difficult blended part and an assembly with missing components were correctly rejected. The native panel and a full STEP import also executed successfully in a separate GUI process. Clicking the GUI Cancel button has not been manually verified; cancellation was simulated through the same control path.

Run `python verification/verify.py` for cleanup checks, `python verification/verify_oss.py --frozen` for the bundled engine, and `python verification/verify_native_oss.py` for Modo integration. Test CAD samples are not included in the install package; run `python verification/fetch_samples.py` to download and verify the pinned public fixtures. Local reports are under `verification/oss-frozen-results` and `verification/native-oss`.

## Source and build

`SOURCE.zip` and license notices are included in the kit. The separate `CADOneStep-0.2.0-source.zip` contains application source, vendored reader source and build scripts. See **THIRD_PARTY.md** for versions, licenses and dependency source links.

Rebuild on Windows x64 using Python 3.13.4: `python build.py`. A first build downloads the pinned dependencies; the finished application runs offline. Source changes to the worker require rebuilding the engine before packaging. Nothing in the development process installs this kit into your current Modo configuration automatically.
