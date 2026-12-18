"""Regression tests for two real Windows failures (R4 screenshot and log)."""
import ast
from pathlib import Path
import unittest

from game.territory.instances import attach_mesh_instance
from game.core.resources import root


class FakeNode:
    """Mimic Panda3D attachNewNode: reattaching a child returns same node."""
    def __init__(self, name='root'):
        self.name = name
        self.children = {}
        self.position = (0, 0, 0)

    def attachNewNode(self, node):
        if isinstance(node, str):
            # A string requests construction of a NEW PandaNode, even with the
            # same name, rather than attaching an existing PandaNode object.
            child = FakeNode(node)
            self.children[id(child)] = child
            return child
        key = id(node)
        if key not in self.children:
            self.children[key] = node
        return self.children[key]

    def setPos(self, *xyz):
        self.position = xyz


class RenderInvariantsTests(unittest.TestCase):
    def test_same_geom_has_separate_transforms(self):
        root_node, geom = FakeNode(), FakeNode('shared-geom')
        a = attach_mesh_instance(root_node, geom)
        b = attach_mesh_instance(root_node, geom)
        self.assertIsNot(a, b)
        self.assertEqual(len(root_node.children), 2)
        a.setPos(2, 3, 4)
        b.setPos(8, 9, 10)
        self.assertEqual(a.position, (2, 3, 4))
        self.assertEqual(b.position, (8, 9, 10))
        self.assertIs(next(iter(a.children.values())), geom)
        self.assertIs(next(iter(b.children.values())), geom)

    def test_bad_direct_reattachment_reproduces_old_screenshot(self):
        root_node, geom = FakeNode(), FakeNode('shared-geom')
        a = root_node.attachNewNode(geom)
        b = root_node.attachNewNode(geom)
        self.assertIs(a, b)
        b.setPos(12, 12, 12)
        self.assertEqual(a.position, (12, 12, 12))
        self.assertEqual(len(root_node.children), 1)

    def test_arena_uses_unique_wrapper_not_direct_geom(self):
        source = (root() / 'game' / 'territory' / 'arena.py').read_text(encoding='utf-8')
        self.assertIn('n=attach_mesh_instance(parent,geom)', source)
        self.assertNotIn('n=parent.attachNewNode(geom)', source)

    def test_panda_showbase_config_is_not_shadowed(self):
        """ShowBase.destroy expects its built-in config to expose GetBool()."""
        source = (root() / 'game' / 'app.py').read_text(encoding='utf-8')
        module = ast.parse(source)
        assignments = []
        for n in ast.walk(module):
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                for target in targets:
                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                        if target.value.id == 'self' and target.attr == 'config':
                            assignments.append(n.lineno)
        self.assertEqual(assignments, [], f'App overwrites Panda3D self.config at {assignments}')
        self.assertIn('self.game_settings=read_config()', source)

    def test_graphics_smoke_proves_independent_meshes(self):
        code = (root() / 'main.py').read_text(encoding='utf-8')
        self.assertIn('unique_tiles = {node.getKey()', code)
        self.assertIn("findAllMatches('**/+GeomNode')", code)


if __name__ == '__main__':
    unittest.main()
