"""Regression: Panda3D Fog.setColor accepts a color object or RGB, not RGBA positional args.

The original 0.7.0 crashed during ArenaVisual._lights before the board was drawn:
TypeError: set_color() takes 2 or 4 arguments (5 given).
These tests execute the *actual* _lights method AST against a strict API double,
without needing a GPU.  The full frozen EXE is still tested by Windows builder.
"""
from __future__ import annotations
import ast
from pathlib import Path
import unittest
from game.territory.scene_settings import SceneSettings
from game.territory.themes import THEMES

ROOT = Path(__file__).resolve().parents[1]

class Vec4Double(tuple):
    def __new__(cls, *components):
        if len(components) != 4:
            raise TypeError('Vec4 requires 4 components')
        return super().__new__(cls, components)

class LightDouble:
    def __init__(self, name):
        self.name = name
    def setColor(self, color):
        assert len(color) == 4

class FogDouble:
    MExponential = 'exp'
    def __init__(self, name):
        self.name = name
        self.color = None
        self.density = None
    def setColor(self, *args):
        # Strictly model Panda3D's overloads: one RGBA object or THREE RGB values.
        if len(args) == 1 and isinstance(args[0], Vec4Double):
            self.color = tuple(args[0])
        elif len(args) == 3 and all(isinstance(c, (float, int)) for c in args):
            self.color = (*args, 1.0)
        else:
            raise TypeError('set_color() takes 2 or 4 arguments (5 given)')
    def setMode(self, mode):
        if mode != self.MExponential:
            raise AssertionError('Wrong fog mode')
    def setExpDensity(self, density):
        self.density = density

class NodeDouble:
    def __init__(self):
        self.fog = None
        self.lights = []
    def attachNewNode(self, obj):
        self.lights.append(obj)
        return self
    def setHpr(self, *angles):
        pass
    def setLight(self, node):
        pass
    def setFog(self, fog):
        self.fog = fog


def harness():
    source = (ROOT / 'game' / 'territory' / 'arena.py').read_text(encoding='utf-8')
    module = ast.parse(source)
    visual = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'ArenaVisual')
    lights = next(n for n in visual.body if isinstance(n, ast.FunctionDef) and n.name == '_lights')
    miniature = ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(
        name='VisualHarness', bases=[], keywords=[], body=[lights],
        decorator_list=[])], type_ignores=[]))
    globals_ = dict(AmbientLight=LightDouble, DirectionalLight=LightDouble,
                    Fog=FogDouble, Vec4=Vec4Double)
    exec(compile(miniature, str(ROOT / 'game' / 'territory' / 'arena.py'), 'exec'), globals_)
    return globals_['VisualHarness']

class FogColorRegression(unittest.TestCase):
    def test_enabled_fog_does_not_crash_with_all_scene_palettes(self):
        visual = harness()
        for theme in THEMES.values():
            for density in (.002, .006, .03):
                with self.subTest(theme=theme.key, density=density):
                    renderer = visual()
                    renderer.theme = theme
                    renderer.root = NodeDouble()
                    renderer.spec = type('Spec', (), {'scene_settings': SceneSettings(fog_density=density)})()
                    renderer._lights()
                    self.assertIsNotNone(renderer.root.fog)
                    self.assertEqual(renderer.root.fog.color, (*theme.sky[2], 1.0))
                    self.assertEqual(renderer.root.fog.density, density)
                    self.assertEqual(len(renderer.scene_lights), 3)

    def test_disabled_fog_leaves_no_fog_attached(self):
        renderer = harness()()
        renderer.theme = THEMES['neon_city']
        renderer.root = NodeDouble()
        renderer.spec = type('Spec', (), {'scene_settings': SceneSettings(fog_density=0)})()
        renderer._lights()
        self.assertIsNone(renderer.root.fog)
        self.assertEqual(len(renderer.scene_lights), 3)

    def test_windows_release_validates_storm_arena_with_fog(self):
        builder = (ROOT / 'tools' / 'windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('storm_arena.json', builder)
        self.assertIn('smoke_test_storm_theme(log)', builder)

if __name__ == '__main__':
    unittest.main()
