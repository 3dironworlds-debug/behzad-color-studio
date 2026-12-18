# Architecture — bilingual portfolio edition

This is a dedicated editor and game, not a general-purpose engine. The following map describes the existing source at 0.17.11.1; the original detailed Persian architecture and release notes remain in this directory.

## Data and simulation

`editor/model.py` owns the editable JSON level document, validation, undo/redo and save. `game/core/state.py` loads the validated arena and owns match state. Game rules, AI, territory, and bounded settings are designed to operate without the 3D renderer. The game uses a fixed 1/60 simulation step and separates visual interpolation from authoritative state. `game/network/protocol.py` serializes maps and snapshots; host-side state remains authoritative, with guest input handled by the LAN session.

## Authoring

`editor/studio.py` is the Tk map editor and launches owned preview/game child processes. `editor/scene3d.py` is the Panda3D perspective editing surface, operating on the same JSON data. Specialized Tk windows edit terrain, materials, particles, characters, physics, visual logic, AI, cinematics and performance. Several preview panels use approximate 2D imagery; real 3D inspection requires Panda3D. Decorative terrain and object transformations do not redefine arena collisions. Physics settings govern dedicated decorative bodies, not general player physics. Visual logic is a bounded event/condition/action graph, not unrestricted scripting.

## Presentation and localization

`game/ui/english_catalog.py` holds explicit display translations; `language.py` selects the display language from `BCT_LANGUAGE` or command-line options. Tk raster labels and native dialog titles translate at presentation boundaries. Panda3D label calls translate before texture creation. Text-bearing static game UI PNGs have a separate `assets/ui/en/` set; power icons and source Persian resources are unchanged. Existing project data, map titles as stored, GLB data, rule identifiers and LAN packets are not rewritten when language changes. The language is selected before window construction, and child processes inherit it. User-entered strings are not machine-translated; the catalog provides known display terminology only. Native text widgets may have platform-dependent Persian shaping.

## Export and verification

`tools/game_export.py` stages a selected-map payload and `release_game.py` is its game-only entry point. `tools/windows_builder.py` validates source, builds and checks staged executables. The original GPU checks are not removed. Unit tests validate logic and resource contracts, and selected tests instantiate Tk on a display. Actual GPU/rendering and EXE checks must run on a Windows system with dependencies and compatible hardware. A mocked packaging test is not a compiled binary.
