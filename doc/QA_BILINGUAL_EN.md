# Bilingual edition QA

Environment: Linux, Python 3.13.5, Pillow 12.3.0, NumPy 2.3.5, virtual Xvfb display. The original project targets Windows x64 / Python 3.12 and Pillow <12; those exact pinned runtime versions were not exercised here.

Baseline original suite: 695 tests passed. Updated suite: 701 tests in the original default Persian environment and 701 in the English environment; both passed with the live GUI flags. New tests cover selection, dynamic captions, original/English asset dimensions, original map persistence, template placeholders and opening eleven real Tk windows in both languages. Many existing tests check domain logic, resource structure, loopback networking or mocked packaging. The actual EXE was not built and no real GPU or two-computer LAN was tested. Panda3D installation was attempted but unavailable in the test environment. Existing original documentation describes prior test runs and is preserved as historical evidence, not independently reproduced here.

```bash
BCT_EXPORT_GUI_TEST=1 BCT_MATERIAL_GUI_TEST=1 BCT_PARTICLE_GUI_TEST=1 BCT_CHARACTER_GUI_TEST=1 BCT_PHYSICS_GUI_TEST=1 BCT_LOGIC_GUI_TEST=1 BCT_AI_GUI_TEST=1 BCT_CINEMATIC_GUI_TEST=1 BCT_OPT_GUI_TEST=1 BCT_BILINGUAL_GUI_TEST=1 xvfb-run -a python -m unittest discover -s tests -p 'test_*.py' -q
```

Repeat with `BCT_LANGUAGE=en`. To reproduce screenshots, run `python -m tools.capture_editor_screenshots en` or `fa` from the repository root on a visible desktop or a 1600x1000 Xvfb display. Capture uses the bundled sample maps, no game rendering, and does not save edited sample map titles. Preview charts and illustrations supplied in the original `doc/` are historical visuals, not new gameplay captures. Runtime localization coverage is not a guarantee that every error and user-entered string is translated; identifiers and technical logs remain intact. The code translation is presentation-only.
