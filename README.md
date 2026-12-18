# Behzad Color Studio & Color Territory

[فارسی](README.fa.md) · [Architecture](doc/ARCHITECTURE_EN.md) · [Screenshots](doc/SCREENSHOTS.md) · [Original Persian release history](doc/ORIGINAL_README_FA.md)

![Behzad Color Studio project banner](assets/social-preview.png)

**A bilingual, dedicated game-development studio and playable 3D territory-capture game**, built with Python, Tkinter and Panda3D. It combines human-directed game design, a custom map-authoring environment and GPT-assisted software implementation. It is not a general-purpose game engine or a Unity replacement.

Source release: **0.17.11.2 — bilingual and LAN maintenance** (development preview).

## See the editor

![English Studio map editor running with a sample map](assets/screenshots/studio-en.png)

![Real visual logic editor with the bundled showcase map](assets/screenshots/logic-en.png)

![Actual opponent AI and patrol editor](assets/screenshots/ai-en.png)

[Browse all 22 live Tk screenshots in English and Persian.](doc/SCREENSHOTS.md) The images show the real editor running on a virtual Linux display; 2D preview panels are approximate. They are **not** current GPU-rendered gameplay screenshots. The top banner combines project branding and an actual editor screenshot.

## Features

- 3D Color Territory game: local two-player, computer opponent and two-PC LAN gameplay. Claim arena tiles, compete for score or territory, and survive storm waves.
- Dedicated map editor: validated JSON maps, undo/redo, interactive 2D tools, direct Panda3D 3D authoring and previews, scene object transforms and layers.
- Environment editing: peripheral terrain sculpting, water shader parameters, material presets, particle effects and cinematic lighting.
- Character and animation tools: inspect and import compatible GLB models, adjust display and animation blending, use embedded skeletal clips.
- Game systems: power cooldowns, clickable HUD, timed grenades, bounded decorative-object physics, event/condition/action visual logic, AI behavior and patrol paths.
- Performance and export: optional decorative-object LOD, recorded frame timing analysis, selected-map Windows game exporter and PyInstaller-based standalone packaging.
- 18 bundled JSON maps, including focused feature showcases; code and original assets remain together.
- Persian and English display modes. The same map data, identifiers, game rules and LAN protocol are shared across languages.

## Run from source (Windows x64)

The supplied Windows build scripts require **64-bit CPython 3.12**. Install it with the Windows Python launcher and keep the source tree together. The original build checks remain enabled; they include model validation and real graphics smoke tests.

```powershell
# Standard Windows setup/source launch (Persian by default)
.\RUN_EDITOR_FA.bat
# English editor (selects English for the editor and child processes)
.\RUN_EDITOR_EN.bat
# After the project environment has been created:
.\RUN_GAME_EN.bat
.\RUN_GAME_FA.bat
```

For manual setup (no EXE compilation):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
.\.venv\Scripts\python.exe main.py --language en
.\.venv\Scripts\python.exe main.py --game --language fa
```

Switch languages from the Studio Language menu or game main menu. The Studio keeps the current map and undo history when changing languages, and its preference is saved outside the project. Both language launchers can also be used. The optional environment variable `BCT_LANGUAGE=en` is inherited by game, preview and 3D editor child processes; `--language fa|en` overrides it. Standalone exports accept the same flag. User-entered titles and map data retain their original text, and technical identifiers/logs may remain in English. Static Persian and English menu assets are kept separately. English uses LTR and the main Persian Studio layout is mirrored; specialized dialogs retain their established layouts. Actual Panda3D language coverage has not yet been verified.

F5 plays the current map; F6 previews it; F7 opens the 3D editor. Use the source editor's export dialog (Ctrl+E) to select maps and build a Windows executable. The actual Windows EXE build requires the full development dependencies (`requirements.txt`) and compatible graphics drivers. For LAN, use the same source version on both PCs and a trusted private local network; never expose its ports to the public Internet. The LAN transport does not provide a general-purpose authenticated encrypted multiplayer service.

## Architecture

| Directory | Purpose |
|---|---|
| `editor/` | Tkinter editor, 3D authoring, validated map document and specialized editors |
| `game/core/`, `game/territory/` | Rules, state, environment and Panda3D presentation |
| `game/ai/`, `game/logic/`, `game/physics/` | Opponent AI, visual graph logic and decorative physics |
| `game/network/` | Host-authoritative LAN transport and protocol |
| `game/ui/` | HUD, localization, raster text, textures and lobby |
| `assets/`, `levels/` | Original resources and example maps |
| `tools/`, `tests/` | Export, asset checks, regression tests and screenshot capture |

[English architecture notes](doc/ARCHITECTURE_EN.md) and [original Persian technical documentation](doc/ARCHITECTURE_FA.md) explain scope and design.

## Verification and limitations

The maintenance baseline ran 701 tests (691 passed, 10 GUI skips). The updated suite ran **714 tests successfully in each language, zero failures or skips** on Linux/Python 3.13.5 with a real Tk virtual display. New regressions cover locale persistence, mirrored editor layout, undo preservation, malformed LAN snapshots, role validation and loopback reconnects. Some Windows build tests use mocks; passing those tests does not establish that a real Windows EXE was produced. The Qt-free Tk editor was exercised directly; The actual Panda3D runtime was unavailable in the verification environment. Real 3D gameplay, GPU effects, real EXE compilation, two-device LAN and Windows layout remain pending. No GPU performance claim is made.

```bash
python -m unittest discover -s tests -p 'test_*.py' -q
```

For the full live Tk test run, see [current QA report](doc/QA_017112.md) and the CI workflow. This is a development preview; do not infer complete platform certification from the test count.

## About the creator & AI-assisted development

**Iron Crow — Unity Game Developer & AI-Assisted Project Engineer**

My primary specialization is game development in Unity. I engineered this project: its concept, requirements, intended workflows, game design, feature roadmap and overall direction. The coding and implementation were carried out with the assistance of OpenAI GPT models (ChatGPT), under my direction. The projects in my GitHub portfolio are AI-assisted creations.

**Project Engineering & Direction:** Iron Crow  
**Coding & Implementation Assistance:** OpenAI GPT / ChatGPT

Human Engineering × Artificial Intelligence

## License and contribution

Read [the source and asset rights notice](LICENSE-NOTICE.md) before redistribution. The owner must explicitly approve MIT for the code and confirm redistribution rights for all supplied assets, especially the character GLBs; their original licensing could not be independently verified. The code license does not grant rights to third-party assets or trademarks. The existing [MIT license](LICENSE) is retained for owner-licensed source code. See [CONTRIBUTING.md](CONTRIBUTING.md).
