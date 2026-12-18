"""0.4.0 water / particle / local lobby regression tests (no GPU needed)."""
import json
import math
import tempfile
import unittest
from pathlib import Path

from game.territory.water import wave_height,wave_color
from game.effects.presets import fx_budget,fade,particle_velocity
from game.ui.lobby import LobbySelection,DURATIONS
from editor.model import LevelDocument
from game.core.state import ArenaSpec


class WaveTests(unittest.TestCase):
    def test_wave_is_bounded_for_large_world_and_time(self):
        for t in (0,0.01,1,60,300):
            for x in (-220,-15,0,4,60,300):
                for y in (-120,0,10,200):
                    height=wave_height(x,y,t)
                    self.assertLessEqual(abs(height),.231)

    def test_water_palette_is_valid_and_has_two_distinct_styles(self):
        sky=wave_color(.05,False,1,2,3)
        neon=wave_color(.05,True,1,2,3)
        self.assertNotEqual(sky,neon)
        for palette in [sky,neon]:
            self.assertEqual(len(palette),4)
            self.assertTrue(all(0<=v<=1 for v in palette))

    def test_wave_is_deterministic(self):
        self.assertEqual(wave_height(3,8,4),wave_height(3,8,4))


class ParticleTests(unittest.TestCase):
    def test_budget_limits_are_fixed(self):
        for quality in ('balanced','high','unknown'):
            budget=fx_budget(quality)
            self.assertLessEqual(budget.sprites,330)
            self.assertLessEqual(budget.explosion_count,65)
            self.assertGreaterEqual(budget.sprites,budget.explosion_count)

    def test_particle_fades_completely(self):
        self.assertEqual(fade(0,1),1)
        self.assertEqual(fade(1,1),0)
        self.assertEqual(fade(2,1),0)
        self.assertGreater(fade(.3,1),fade(.7,1))
        with self.assertRaises(ValueError):fade(0,0)

    def test_velocity_validated(self):
        x,y,z=particle_velocity(math.pi/2,3,2)
        self.assertAlmostEqual(x,0,places=5)
        self.assertAlmostEqual(y,3)
        self.assertEqual(z,2)
        with self.assertRaises(ValueError):particle_velocity(0,-1,0)


class EditorAndLobbyTests(unittest.TestCase):
    def test_new_map_has_water_and_particles(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.data['water_enabled'])
        self.assertTrue(doc.data['particles_enabled'])

    def test_toggle_effects_save_reload_and_undo(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.update_properties(water_enabled=False,particles_enabled=False))
        self.assertFalse(doc.data['water_enabled'])
        self.assertTrue(doc.undo())
        self.assertTrue(doc.data['water_enabled'])
        self.assertTrue(doc.redo())
        self.assertFalse(doc.data['particles_enabled'])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'effects.json'
            doc.save(path)
            copy=LevelDocument.load(path)
            self.assertFalse(copy.data['particles_enabled'])
            self.assertFalse(copy.data['water_enabled'])

    def test_effect_flag_must_be_boolean(self):
        doc=LevelDocument.blank()
        with self.assertRaises(ValueError):doc.update_properties(water_enabled='yes')
        with self.assertRaises(ValueError):doc.update_properties(particles_enabled=1)

    def test_legacy_maps_default_to_fx_enabled(self):
        doc=LevelDocument.blank()
        data=doc.data.copy()
        data.pop('water_enabled');data.pop('particles_enabled')
        spec=ArenaSpec.from_dict(data)
        self.assertTrue(spec.water_enabled)
        self.assertTrue(spec.particles_enabled)

    def test_all_shipped_maps_parse(self):
        for f in (Path(__file__).resolve().parents[1]/'levels').glob('*.json'):
            doc=LevelDocument.load(f)
            self.assertIn('water_enabled',doc.data)
            self.assertTrue(doc.validate())

    def test_lobby_map_discovery_and_wrap(self):
        l=LobbySelection.discover()
        self.assertGreaterEqual(len(l.maps),3)
        first=l.level_path
        l.cycle(-1);l.cycle(1)
        self.assertEqual(l.level_path,first)
        self.assertEqual(l.mode,'local_two_players')

    def test_lobby_duration_cycles_valid_presets(self):
        l=LobbySelection.discover()
        for _ in range(8):
            self.assertIn(l.duration,DURATIONS)
            l.adjust_duration(1)
        for _ in range(8):
            self.assertIn(l.duration,DURATIONS)
            l.adjust_duration(-1)

    def test_lobby_accepts_packaged_map_basename(self):
        lobby=LobbySelection.discover('neon_city.json')
        self.assertEqual(len(lobby.maps),1)
        self.assertEqual(Path(lobby.level_path).name,'neon_city.json')

    def test_lobby_custom_level_only(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'custom.json'
            LevelDocument.blank(title='مرحله خودم').save(f)
            lobby=LobbySelection.discover(f)
            self.assertEqual(len(lobby.maps),1)
            self.assertEqual(lobby.level_name,'مرحله خودم')


if __name__=='__main__':unittest.main()
