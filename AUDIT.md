# Distribution review

v1.0.1 · 26 December 2026

### Jolt installation correction

The standard [v0.13.0 release asset](https://github.com/godot-jolt/godot-jolt/releases/download/v0.13.0-stable/godot-jolt_v0.13.0-stable.zip)
is 26,935,876 bytes. The download URL and the
[GitHub asset API](https://api.github.com/repos/godot-jolt/godot-jolt/releases/assets/186165992)
returned identical bytes. The measured SHA-256 is
`6f23fe9137065ae75e29c934c857cfb3fb3c8b42b45884a4f3482ef69ce2b626`.
The upstream asset metadata supplied no digest. This value is a local
integrity check. The root of the archive contains `addons/godot-jolt/`.
All four selected files were byte-identical to the previously tested
installation, including both notices. The original archive digest below
remains accepted. A missing, unrecognized or ambiguous payload fails closed.
No new runtime dependency, binary or dataset is included in this release.
The optional uv setup tool and the downloaded interpreter are external.

### Source review retained from v1.0.0 · 25 December 2026

This release distributes standalone source, documentation and synthetic examples.
The new Gameplay controls adapt the developer's 1.2.1 Stable behavior.
The [reference comparison](STABLE_SOURCE.md) describes the implementation
and its limits. It also adds physics presets, parameter editing, render
timing in recordings and independent motion tests. The external pins
and third-party notices are unchanged from R5.

## Source license

The project's own source code is licensed under the GNU General Public
License as published by the Free Software Foundation, either version 3
of the License or (at your option) any later version.
[LICENSE](LICENSE) contains the complete GPLv3 text.
[GPL-3.0-or-later](https://spdx.org/licenses/GPL-3.0-or-later.html) is the
SPDX identifier. The program is provided without warranty under the terms
of that license.

The owner confirmed the rights to the project's own source, including
the adapted mathematical routines. This confirmation covers the standalone
project. It does not change third-party grants or the terms of any
separate product. Preserve the [third-party credits and license texts](THIRD_PARTY_NOTICES.md).

## Scope of the source distribution

- **External dependencies.** No engine, Jolt extension, Python interpreter,
  package source distribution, installed library, binary wheel or database
  is bundled. The dependency list and notices identify the separate
  installations needed to run this code. Generated caches, downloaded
  archives and local traces are outside the distribution.
- **Python integration.** The GPL-3.0-or-later grant includes the project's
  worker and integration code. The worker imports Spherogram, subclasses
  its layout classes in `router/layout.py` and calls private reconstruction
  code in `router/walk.py`. The three GPL dependencies permit later
  versions. [Apache-2.0 is compatible with GPLv3](https://www.apache.org/licenses/GPL-compatibility.html)
  in this direction. The pinned `packaging` also offers BSD-2-Clause.
- **Outputs.** Under [GPLv3 §2](https://opensource.org/license/gpl-3.0)
  the license covers program output only if that output constitutes a
  covered work. Submitted diagrams and data may carry separate rights.
- **Future bundles.** Anyone supplying copies of dependencies or compiled
  programs must separately address applicable notices, license texts and
  corresponding source obligations. See the component-specific checks
  below, particularly for native extensions and database tables.

## Included source

- The board, physics presets, release controller, Swap logic, projection
  checks, recording tools and synthetic test drivers are project source.
  No commercial project tree or build is included. The rope is made of
  engine capsule primitives and a custom shader.
  All other visuals use engine controls, solid colors and the default font.
  No fonts, music, images, recordings or external UI assets are packaged.
- The router adapts only the existing local mathematical routines for
  planar validation, knot moves, geometry, sampling, and layout. The
  owner confirmed the rights to these routines.
- The Windows entry point and JSON bridge are local source. The public
  history contains only the standalone project.

## Reusable mathematical test inputs

The sample PDs are generated on demand. example.json selects one of them.
The observer tests build small polygons and deliberately corrupted claims.
The experiment driver, verifier and sweep checks are local additions to the
independent 2026-12-14 baseline. No earlier Git history is included.
There is no inherited agent client or replay implementation in that tree.
No reference illustration, level, research dataset or third-party knot
table was copied. The odd examples 3, 5, 13 and odd sizes 17 through 63 use the
closure of the two-strand positive braid. For odd n and i from 0 through
n-1, reduce each entry
modulo 2n. Use (i+1, i+n+2, i+2, i+n+1) for even i and
(i+n+1, i+2, i+n+2, i+1) for odd i. The even examples 10 and 16 through 64
use the three-strand word (1, -2) repeated n/2 times. For multiples of six the
last pair is (1, 1) to keep the closure connected. The three walk example
files select these generated sources. Additional tests enumerate small
port pairings or build their inputs with local Spherogram moves.

The walk code calls Spherogram's link, strand, face, reversal and
simplification APIs directly, including private rebuild behavior.
The independent certificate reader uses only Python built-ins.
The walk adds no external package or asset.

**Independent usable fixture**  T(2,13) is supplied as a mathematical
construction using the integer 13 and the formula above. The numerical
test input can be recreated independently without a dataset license.
The local implementation is covered by the project license.
The router tests cross-check its signed diagram against braid construction.

## External dependencies

- Godot 4.3 stable x64 runs separately. [Godot license](https://godotengine.org/license/)
  identifies MIT. Retain applicable engine and third-party notices if
  distributing engine binaries or embedded resources.
- [Godot Jolt 0.13.0-stable](https://github.com/godot-jolt/godot-jolt/releases/tag/v0.13.0-stable)
  has MIT text in LICENSE.txt in the tested ZIP. THIRDPARTY.txt identifies
  Godot, godot-cpp, Jolt Physics and mimalloc. The local bootstrap extracts
  both notice files, godot-jolt.gdextension and only the Windows x64
  editor DLL. These files are ignored. The tested archive SHA-256 was
  `12d9582b5b1daca72337768720e40607a8fb165d568b9ca69ff976ee554e6bdc`.
  This is a local reproducibility check, not an upstream signature.
- Python 3.12 is external. The six pinned packages are reviewed below.

## Review on 2026-12-25

The exact local Jolt archive prefix was
`0c8f7d1a33b573bc6172d528cb8889efa071e1d0`. The ZIP notices identify MIT
terms for all five named components including the extension. Preserve both
texts. A packaged engine would need its matching third-party, font and Mono
notices as applicable. See [Godot compliance guidance](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html)
and the [Python 3.12 license inventory](https://docs.python.org/3.12/license.html).
Neither runtime is included.

All six installed direct and transitive pins matched requirements.txt.
All 722 hashed entries of their installed RECORD files matched locally.
Unhashed caches and RECORD itself were outside this test. This does not
authenticate an upstream wheel or settle rights to redistribute it.

| Package | Observed license | Remaining checks |
| --- | --- | --- |
| [Spherogram](https://github.com/3-manifolds/Spherogram#license) | GPL-2.0-or-later | Python API and subclasses of orthogonal routing classes, planarity and planarmap native code |
| [snappy_manifolds](https://pypi.org/project/snappy-manifolds/1.4/) | GPL-2.0-or-later | SQLite manifolds, more_manifolds, platonic_manifolds and ribbon_links data provenance |
| [knot_floer_homology](https://pypi.org/project/knot-floer-homology/1.2.2/) | GPL-2.0-or-later | Native hfk component and its sources |
| [NetworkX](https://pypi.org/project/networkx/3.6.1/) | BSD-3-Clause | Preserve copyright, conditions and disclaimer |
| [decorator](https://pypi.org/project/decorator/5.3.1/) | BSD-2-Clause | Preserve copyright, conditions and disclaimer |
| [packaging](https://pypi.org/project/packaging/26.2/) | Apache-2.0 OR BSD-2-Clause | Document the chosen dependency terms and carry notices if bundling |

### Checks against upstream source

- The [Spherogram 2.4.1 source archive](https://pypi.org/project/spherogram/2.4.1/#files)
  matched the SHA-256 published by PyPI,
  `9351a77308fee452421b914ae55f3cdaff805692b834777aa6a034a9a85bf970`.
  Its `links_base.py`, `orthogonal.py` and `simplify.py` matched the installed
  Python files line by line. The [release README](https://github.com/3-manifolds/Spherogram/tree/2.4.1_as_released#license)
  grants GPLv2 or later.
- The source archive's Planarity headers refer to a missing notice.
  The [matching Git tag](https://github.com/3-manifolds/Spherogram/blob/2.4.1_as_released/planarity_src/LICENSE.TXT)
  supplies Boyer's three-clause BSD terms. Retain that notice if bundling.
  Schaeffer's [PlanarMap README in the same tag](https://github.com/3-manifolds/Spherogram/blob/2.4.1_as_released/planarmap_src/src/README)
  describes usage without separate license terms. Confirm the origin and
  grant for the embedded C sources before redistributing the extension.
- PyPI lists wheels only for `knot_floer_homology` 1.2.2. Its
  [release tree](https://github.com/3-manifolds/knot_floer_homology/tree/1.2.2_as_released)
  contains ComputeHFKv2 and the Cython build script. The
  [snappy_manifolds 1.4 tree](https://github.com/3-manifolds/snappy_manifolds/tree/1.4_as_released)
  documents the input tables and database rebuild. This review did not
  reproduce binary builds or establish rights to each underlying table.

The three installed GPL packages lacked separate full license texts.
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) preserves the external
GPLv2 text alongside their GPL-2.0-or-later notices. The project's own
[LICENSE](LICENSE) is the unmodified GPLv3 text. Copies from
[GNU Coreutils](https://github.com/coreutils/coreutils/blob/master/COPYING),
[GNU Gnulib](https://github.com/coreutils/gnulib/blob/master/doc/COPYINGv3)
and [GNU Emacs](https://github.com/emacs-mirror/emacs/blob/master/COPYING)
matched byte for byte, with SHA-256
`3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986`.

The review compared the local Python files with Spherogram's installed
Python source. No run of four consecutive matching nonblank, noncomment
lines was found after trimming indentation. This narrow check cannot
establish authorship or rule out adaptations. The deterministic layout
overrides depend on Spherogram's implementation. Its upstream credits
remain in the notices file.

## Local data boundaries

The recording writer, viewer and export tools use Godot and the Python
standard library. They introduce no new dependencies, font or media files.
Synthetic tests are generated locally. There is no recorded session in
the source distribution.

Startup verifies a local ZIP and does not download packages. The app runs
the local layout worker and, on request, the recording exporter. Input is written briefly to an isolated per-process
request file under .godot and removed after the worker returns. Interruptions
can leave files behind. Experiment settings, raw traces, logs and test screenshots under .godot are local.
The launcher writes a temporary `override.cfg` while the game is running.
The ignored `physics_configs/` folder holds user-saved parameter drafts.
The ignored `recordings/` folder is independent of `.godot`. It contains
per-clip data and any requested exports and can outlive the engine cache.
These files can contain the submitted diagram, precise timestamps, pointer
coordinates, input history and experimental outcomes. Do not force-add
them to Git. Confirm appropriate consent before sharing research records.
Do not distribute a working directory, cache, logs, screenshots, runtime
environment or private test material. Review the committed file list and
history, then package tracked source only if approved. No network client,
telemetry, account, credentials, upload logic or service configuration is
part of the runtime.
