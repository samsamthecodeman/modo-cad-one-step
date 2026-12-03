# Third-party components

CAD One Step's source is distributed under GNU AGPL version 3. License texts are in `licenses`; application and SolidWorks-reader sources are in `SOURCE.zip`. The compiled engine is a separate process from Modo. No CAD translation service, subscription or network request is used during conversion.

| Component | Pinned version | Source / license |
|---|---|---|
| sld2step | bb7674d7de80a7fbe6d3636c11cb7b38745dd8c7 | https://github.com/dsandall/sld2step/tree/bb7674d7de80a7fbe6d3636c11cb7b38745dd8c7 — AGPL-3.0 |
| sldprt2xt | 1.2.0 | https://pypi.org/project/sldprt2xt/1.2.0/ — AGPL-3.0 |
| Gmsh | 4.15.2 | https://gmsh.info/src/gmsh-4.15.2-source.tgz — GPL-2.0-or-later |
| CadQuery OCP bindings (no VTK) | 7.9.3.1.1 | https://github.com/CadQuery/OCP — Apache-2.0; includes Open CASCADE and associated libraries under their respective licenses |
| Open CASCADE Technology | 7.9.3 via the OCP wheel; Gmsh also bundles its own build | https://github.com/Open-Cascade-SAS/OCCT/tree/V7_9_3 — LGPL-2.1 with OCCT exception |
| olefile | 0.47 | https://github.com/decalage2/olefile/tree/v0.47 — BSD |
| Python | 3.13.4 | https://www.python.org/downloads/release/python-3134/ — PSF license |
| PyInstaller | 6.17.0 | https://github.com/pyinstaller/pyinstaller/tree/v6.17.0 — GPL with bootloader exception |

The package preserves available wheel license notices, including notices for Open CASCADE's bundled dependencies. Rebuild from `build.py`, the spec file, pinned requirements and the vendored reader source. No modifications were made to the vendored sld2step source or installed sldprt2xt source; stricter conversion validation is implemented in `engine/cad_worker.py`.

Test CAD models are downloaded only for verification and are excluded from the install package. Their provenance and pinned checksums are in the vendored reader's `samples/manifest.tsv`; the STEP screw example comes from Open CASCADE's public data repository. The user's CAD files are never uploaded.
