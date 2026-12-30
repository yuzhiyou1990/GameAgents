# Third-Party Software

GameAgents integrates with third-party Python packages, command-line tools, and
hosted services. They are not relicensed by this repository and remain subject
to their own terms.

Core Python dependencies include FastAPI, Uvicorn, NumPy, SciPy, PyYAML, and
qrcode. Optional integrations include boto3, Volcengine TOS, Alibaba Cloud OSS,
and Tencent Cloud COS SDKs.

The built-in GameAgents engine bundles Pi Coding Agent (`@earendil-works/pi-coding-agent`,
MIT, https://github.com/earendil-works/pi) together with its npm dependencies (MIT,
Apache-2.0, BSD, ISC and similar permissive licenses), pinned in `vendor/pi/package.json`
and `vendor/pi/package-lock.json`; each package declares its license in its
`package.json` (with a LICENSE file where the package ships one) under
`vendor/pi/node_modules`. The desktop app runs it with Electron's own Node.

External tools and services may include FFmpeg, Claude, Codex, OpenRouter,
Volcengine ModelArk, BytePlus ModelArk, ComfyUI, and compatible object
storage services. Installing or configuring an integration does not grant model,
content, trademark, or service rights. Review the applicable upstream license
and service terms before use or redistribution.

The model viewer bundles Three.js 0.180.0 (MIT), including its core,
WebGL renderer and OrbitControls. Copyright notice and license are retained in
`apps/web/static/vendor/three/LICENSE`. OrbitControls' package import is changed
to a relative local import. Upstream: https://github.com/mrdoob/three.js/tree/r180.
The Reference Files page's GLB viewer bundles these unmodified Three.js r180 addons
(MIT, same license file): `addons/loaders/GLTFLoader.js`, `addons/loaders/DRACOLoader.js`,
`addons/utils/BufferGeometryUtils.js` and `addons/environments/RoomEnvironment.js`.
They come with two decoders from the same Three.js release:
`addons/libs/meshopt_decoder.module.js` (meshoptimizer 0.22, MIT, Copyright © 2016-2024
Arseny Kapoulkine; the license header is kept in the file) and the glTF build of the
Draco WebAssembly decoder `addons/libs/draco/gltf/` (Google Draco, Apache License 2.0,
https://github.com/google/draco; see `addons/libs/draco/README.md`).

The WebUI theme (`apps/web/static/va-theme.css`) bundles the Latin subsets of three variable fonts, unmodified.
Two are taken from the Fontsource npm packages `@fontsource-variable/inter-tight@5.3.1` and
`@fontsource-variable/jetbrains-mono@5.3.1`: Inter Tight (Copyright 2022 The Inter Project Authors,
https://github.com/rsms/inter-tight) as `fonts/inter-tight-latin-wght-normal.woff2` and JetBrains Mono (Copyright 2020
The JetBrains Mono Project Authors, https://github.com/JetBrains/JetBrainsMono) as
`fonts/jetbrains-mono-latin-wght-normal.woff2`. The third is Jura (Copyright 2019 The Jura Project Authors,
https://github.com/ossobuffo/jura) as `fonts/jura-latin-wght-normal.woff2`, taken from the Fontsource CDN
(`jura:vf@latest`, downloaded 2026-12-09). All three are under the SIL Open Font License 1.1. The license texts are
kept in `apps/web/static/fonts/OFL-InterTight.txt`, `OFL-JetBrainsMono.txt` and `OFL-Jura.txt`. The theme also bundles
Noto Emoji (Copyright 2013 Google LLC, https://github.com/googlefonts/noto-emoji), the monochrome emoji font,
unmodified, as `fonts/noto-emoji-400-normal.woff2` from the Fontsource npm package `@fontsource/noto-emoji@5.3.3`,
under the SIL Open Font License 1.1 (`apps/web/static/fonts/OFL-NotoEmoji.txt`).

World generation calls the hosted World Labs Marble API (https://docs.worldlabs.ai/api) with the user's own API key.

The web game toolchain ships two game libraries, copied into a project only when its engine needs them:
Phaser 3 (MIT, Copyright © Richard Davey, Phaser Studio Inc.; version, source and hash in
`modules/game/vendor/phaser/VERSION.json`, license in `LICENSE.md` beside it) and Three.js 0.170.0 (MIT;
`build/three.module.js` and `examples/jsm` without the Draco, Basis, Rhino3dm and Ammo decoders) in
`modules/game/vendor/three/`, license retained there. The licenses are copied into the game together with the library.

Code-composed music and sound effects use the audio tools of Lemo-Opuscar
(https://github.com/lemomo-ai/lemo-opuscar, MIT, Copyright (c) 2026 LemoLab), at the commit recorded in
`modules/codeaudio/lib/upstream.json`: `modules/codeaudio/lib/core/audio/`. `sampler.py` carries two marked patches: a
configurable sample-library folder with optional automatic download, and a SciPy fallback when `soxr` is missing. The
license is retained in `modules/codeaudio/lib/LICENSE.lemo-opuscar`. Sample libraries (VSCO 2 CE, VCSL, FreePats,
Karoryfer: CC0; Salamander Grand Piano: CC BY 3.0; MuldjordKit: CC BY 4.0) are not bundled: they are downloaded on demand
from the Lemo-Opuscar release assets and verified by SHA-256. The instruments a piece uses are listed in the
`.credits.json` file next to it.

The game style library (`apps/web/static/styles/style_library.json`) follows the 37 visual styles of Game Art Style
(https://gameartstyle.loopyhop.com/, consulted 2026-12-29): the choice of styles, their names and families, and the
reference games come from that gallery, and each entry links to its page in `source`. The style prompts were written for
GameAgents. The cover pictures are original drawings made for GameAgents; no gallery images or game screenshots are
included. Game titles are trademarks of their owners and are named only as visual references.

The optional HunyuanWorld world-generation channel (the worker lives in the separate
repository https://github.com/AgenticsWorld/VideoAgents-hunyuan-rpc, deployed by the
user on their own GPU host) drives Tencent HunyuanWorld-1.0
(https://github.com/Tencent-Hunyuan/HunyuanWorld-1.0), which is subject to the
TENCENT HUNYUANWORLD-1.0 COMMUNITY LICENSE AGREEMENT: the license does not apply in
the EU, UK and South Korea, and products or services with more than 1 million MAU
must obtain a separate commercial license from Tencent. This repository neither
bundles nor redistributes the model weights; the user deploys and operates them.
SPZ export uses a clean-room encoder written against the public format
(nianticlabs/spz, MIT).
