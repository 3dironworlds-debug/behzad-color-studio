# 0.17.11.2 — bilingual and LAN maintenance (pre-release)

- Persist the language outside the repository; switch from the editor and game menu.
- Mirror the main Persian editor and preserve the map and undo history on switching.
- Harden LAN framing, message roles, reconnect handling and atomic snapshot validation without changing the protocol version.
- Refresh the 22 live bilingual editor captures and add an optional real game capture tool.
- Baseline: 691 passed, 10 skipped. Updated full virtual-display runs: 714 passed in each language; no failures or skips. Real Panda3D, Windows EXE and two-PC LAN remain unverified.

# 0.17.11.1 — bilingual portfolio edition (pre-release)

- Preserve original 0.17.11.1 source, 18 maps, GLBs, power icons and the Windows Unicode export fix.
- Add an explicit English display catalog, language selection, translated raster/native captions and 34 English menu/HUD textures.
- Add English/Persian launchers for Studio, game, 3D editor and character preview. Keep saved data and LAN identifiers intact.
- Add 22 real Tk screenshots, English and Persian repository documentation, localization tests and CI setup.
- Original tests: 695 passed. Updated suite: 701 passed in each of the two language environments with Tk/Xvfb. Real Panda3D rendering, Windows EXE and two-device LAN remain unverified.
- Public release requires confirmation of source and asset redistribution rights; see LICENSE-NOTICE.md.
