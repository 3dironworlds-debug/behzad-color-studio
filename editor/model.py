"""File-backed level editor domain model; no GUI or Panda3D dependency."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import replace
from game.core.decor import (DecorTransform, SceneLayer, DEFAULT_LAYER, parse_layers)
from game.territory.terrain import TerrainSettings, sculpt, resize_terrain
from game.territory.material_settings import MaterialLibrary
from game.effects.particle_settings import ParticleLibrary
from game.physics.world import PhysicsSettings
from game.logic.graph import VisualGraph
from game.ai.settings import AISettings
from game.territory.cinematic_settings import CinematicSettings
from dataclasses import dataclass, field
import json
from pathlib import Path
from game.core.state import ArenaSpec
from game.territory.water_settings import WaterSettings
from game.territory.scene_settings import SceneSettings
from game.core.powers import PowerSettings
from game.core.modes import MatchRules
from game.core.grenade import GrenadeSettings

ALLOWED_OBJECTS = ('crystal', 'column', 'crate')
from game.core.interactions import INTERACTIVE_KINDS


def safe_project_name(name: str) -> str:
    result = ''.join(c if c.isascii() and (c.isalnum() or c in '_-') else '_' for c in name.strip())
    result = result.strip('_')[:52]
    if not result:
        raise ValueError('Project name must contain a letter or number.')
    return result


@dataclass
class LevelDocument:
    data: dict = field(default_factory=dict)
    path: Path | None = None
    dirty: bool = False
    _undo: list[dict] = field(default_factory=list, repr=False)
    _redo: list[dict] = field(default_factory=list, repr=False)

    @classmethod
    def blank(cls, width: int = 14, height: int = 10, title: str = 'نقشه جدید') -> 'LevelDocument':
        doc = cls(dict(id='custom_level', title=title, width=width, height=height,
                       tile_size=1.9, duration=180, player_speed=6.2,
                       spawns=[[1, height // 2], [width-2, height // 2]],
                       blocked=[], objects=[], bonus_cells=[], interactive_cells=[], theme='sky_island',
                       water_enabled=True,particles_enabled=True,color_bomb_enabled=True,
                       water_settings=WaterSettings().to_dict(),scene_settings=SceneSettings().to_dict(),cinematic_settings=CinematicSettings().to_dict(),powers=PowerSettings().to_dict(),match_rules=MatchRules().to_dict(),
                       grenade=GrenadeSettings().to_dict(),terrain=TerrainSettings().to_dict(),
                       materials=MaterialLibrary().to_dict(),
                       particle_profiles=ParticleLibrary().to_dict(),
                       physics=PhysicsSettings().to_dict(),
                       visual_logic=VisualGraph().to_dict(),
                       ai_settings=AISettings().to_dict()))
        doc.validate()
        return doc

    @classmethod
    def load(cls, path: str | Path) -> 'LevelDocument':
        p = Path(path).resolve()
        data = json.loads(p.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('The map must contain a JSON object.')
        data.setdefault('objects', [])
        data.setdefault('bonus_cells', [])
        data.setdefault('interactive_cells', [])
        data.setdefault('powers', PowerSettings().to_dict())
        data.setdefault('match_rules', MatchRules().to_dict())
        data.setdefault('grenade', GrenadeSettings().to_dict())
        data.setdefault('scene_settings', SceneSettings().to_dict())
        data.setdefault('cinematic_settings', CinematicSettings().to_dict())
        doc = cls(data, p)
        doc.validate()
        return doc

    def validate(self):
        # The same validated theme key is stored in the editor and used by the game.
        ArenaSpec.from_dict(self.data)
        w, h = int(self.data['width']), int(self.data['height'])
        objs = self.data.get('objects', [])
        if not isinstance(objs, list) or len(objs) > w*h:
            raise ValueError('Too many decorative objects.')
        seen = set()
        for obj in objs:
            if not isinstance(obj, dict):
                raise ValueError('Object must be a dictionary.')
            x,y,kind = obj.get('x'), obj.get('y'), obj.get('kind')
            if not isinstance(x,int) or not isinstance(y,int) or kind not in ALLOWED_OBJECTS:
                raise ValueError('Invalid decorative object.')
            if not (0 <= x < w and 0 <= y < h) or (x,y) in seen:
                raise ValueError('Duplicate or out-of-range decoration.')
            seen.add((x,y))
        return True

    def _commit(self, candidate: dict) -> bool:
        if candidate == self.data:
            return False
        LevelDocument(candidate).validate()
        self._undo.append(deepcopy(self.data))
        self._undo = self._undo[-100:]
        self._redo.clear()
        self.data = candidate
        self.dirty = True
        return True

    def paint(self, x: int, y: int, tool: str, layer: str = DEFAULT_LAYER) -> bool:
        w,h = self.data['width'], self.data['height']
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError('Cell out of range.')
        data = deepcopy(self.data)
        blocked = {tuple(p) for p in data['blocked']}
        spawns = [tuple(p) for p in data['spawns']]
        decorations = {(obj['x'],obj['y']):deepcopy(obj) for obj in data.get('objects', [])}
        layers={item.name:item for item in parse_layers(data.get('scene_layers'))}
        bonuses = {tuple(p) for p in data.get('bonus_cells', [])}
        interactives = {(p['x'],p['y']):p['kind'] for p in data.get('interactive_cells', [])}
        target=(x,y)
        if tool in ('block','erase') and target in decorations:
            if layers[decorations[target].get('layer',DEFAULT_LAYER)].locked:
                raise ValueError('Cannot change a locked decoration')
        if tool == 'block':
            if target in spawns:
                raise ValueError('Move the spawn point before blocking this cell.')
            blocked.add(target)
            decorations.pop(target, None)
            bonuses.discard(target)
            interactives.pop(target,None)
        elif tool == 'erase':
            blocked.discard(target)
            decorations.pop(target,None)
            bonuses.discard(target)
            interactives.pop(target,None)
        elif tool in ('spawn_blue','spawn_orange'):
            if target in blocked:
                raise ValueError('A player cannot spawn on a blocked cell.')
            which = 0 if tool == 'spawn_blue' else 1
            if target == spawns[1-which]:
                raise ValueError('Players require different spawn positions.')
            spawns[which]=target
            bonuses.discard(target)
            interactives.pop(target,None)
        elif tool in ALLOWED_OBJECTS:
            if target in blocked:
                raise ValueError('Cannot place decoration on a blocked tile.')
            if layer not in layers or layers[layer].locked:
                raise ValueError('Target layer is missing or locked')
            previous=decorations.get(target)
            if previous and layers[previous.get('layer', DEFAULT_LAYER)].locked:
                raise ValueError('Cannot replace a locked decoration')
            decorations[target]=DecorTransform(layer=layer).to_object(x,y,tool)
            interactives.pop(target,None)
        elif tool in INTERACTIVE_KINDS:
            if target in blocked or target in spawns or target in bonuses or target in decorations:
                raise ValueError('Interactive tile needs a clear playable cell')
            if interactives.get(target)==tool:
                interactives.pop(target,None)
            else:
                interactives[target]=tool
        elif tool == 'bonus':
            if target in blocked or target in spawns:
                raise ValueError('Bonus cannot be placed on a wall or spawn')
            if target in interactives:raise ValueError('Remove interactive object first')
            if target in bonuses:bonuses.remove(target)
            else:bonuses.add(target)
        elif tool == 'clear_decor':
            previous=decorations.get(target)
            if previous and layers[previous.get('layer',DEFAULT_LAYER)].locked:
                raise ValueError('Cannot remove a locked decoration')
            decorations.pop(target,None)
        else:
            raise ValueError('Unknown tool: '+tool)
        data['interactive_cells']=[dict(x=x,y=y,kind=kind) for (x,y),kind in sorted(interactives.items())]
        data['bonus_cells']=[list(p) for p in sorted(bonuses)]
        data['blocked']=[list(p) for p in sorted(blocked)]
        data['spawns']=[list(p) for p in spawns]
        data['objects']=[dict(decorations[p]) for p in sorted(decorations)]
        # A new wall may cover a previously authored waypoint. Remove that point
        # atomically, and disable empty patrols rather than making the map unusable.
        if 'ai_settings' in data:
            ai=deepcopy(data['ai_settings'])
            ai['waypoints']=[p for p in ai.get('waypoints',[]) if tuple(p) not in blocked]
            if ai.get('enabled') and ai.get('behavior')=='patrol' and not ai['waypoints']:
                ai['enabled']=False
            data['ai_settings']=ai
        return self._commit(data)

    def terrain_brush(self, x: int, y: int, tool: str, radius: int = 1,
                      strength: float = .65) -> bool:
        """One exterior-only brush stroke; same undo stack as scene objects."""
        data=deepcopy(self.data)
        prior=TerrainSettings.from_dict(data.get('terrain'),data['width'],data['height'])
        data['terrain']=sculpt(prior,data['width'],data['height'],x,y,tool,
                               radius=radius,strength=strength).to_dict()
        return self._commit(data)

    def set_terrain_enabled(self, enabled: bool) -> bool:
        if type(enabled) is not bool:raise ValueError('Terrain flag must be Boolean')
        data=deepcopy(self.data)
        prior=TerrainSettings.from_dict(data.get('terrain'),data['width'],data['height'])
        data['terrain']=TerrainSettings(enabled,prior.cells).to_dict()
        return self._commit(data)

    def set_material(self, slot: str, style: dict | None) -> bool:
        """Undoable, validated per-map surface material edit; no asset paths."""
        data=deepcopy(self.data)
        previous=MaterialLibrary.from_dict(data.get('materials'))
        data['materials']=previous.with_style(slot,style).to_dict()
        return self._commit(data)

    def set_particle_profile(self, slot: str, style: dict | None) -> bool:
        """Validate and commit one visual-only particle profile, with Undo/Redo."""
        data=deepcopy(self.data)
        library=ParticleLibrary.from_dict(data.get('particle_profiles'))
        data['particle_profiles']=library.with_style(slot,style).to_dict()
        return self._commit(data)

    def set_physics(self, settings: dict) -> bool:
        """Atomic, undoable authoring for validated map-local physics bodies."""
        data=deepcopy(self.data)
        data['physics']=PhysicsSettings.from_dict(settings,data['width'],data['height'],
                    tuple(tuple(p) for p in data.get('blocked',[])),
                    tuple(tuple(p) for p in data['spawns'])).to_dict()
        return self._commit(data)

    def set_cinematic_settings(self, settings: dict) -> bool:
        """Validated visual-only scene authoring, with atomic undo/redo."""
        data=deepcopy(self.data)
        data['cinematic_settings']=CinematicSettings.from_dict(settings).to_dict()
        return self._commit(data)

    def set_ai_settings(self, settings: dict) -> bool:
        """Validated and undoable AI authoring; map rules and multiplayer unchanged."""
        data=deepcopy(self.data)
        data['ai_settings']=AISettings.from_dict(settings,data['width'],data['height'],
                                                data.get('blocked',[])).to_dict()
        return self._commit(data)

    def set_visual_logic(self, graph: dict) -> bool:
        """Commit an entire validated graph atomically with normal Undo/Redo."""
        data=deepcopy(self.data)
        data['visual_logic']=VisualGraph.from_dict(graph).to_dict()
        return self._commit(data)

    def _decor(self, x: int, y: int):
        for obj in self.data.get('objects', []):
            if (obj['x'],obj['y']) == (x,y):
                return obj
        raise ValueError('No decoration at selected cell')

    def _unlocked(self, obj):
        layers={l.name:l for l in parse_layers(self.data.get('scene_layers'))}
        if layers[obj.get('layer',DEFAULT_LAYER)].locked:
            raise ValueError('Selected decoration is on a locked layer')
        return layers

    def set_decoration(self, x: int, y: int, *, offset=None, yaw=None, scale=None, layer=None):
        """One validated, undoable/atomic transform operation (not per-frame writes)."""
        current=self._decor(x,y)
        layers=self._unlocked(current)
        old=DecorTransform.from_object(current,tile_size=self.data['tile_size'],layer_names=layers)
        new=replace(old,**{k:v for k,v in dict(offset=offset,yaw=yaw,scale=scale,layer=layer).items()
                           if v is not None})
        new.validate(tile_size=self.data['tile_size'],layer_names=layers)
        if layers[new.layer].locked:
            raise ValueError('Cannot assign to a locked layer')
        data=deepcopy(self.data)
        for i,obj in enumerate(data['objects']):
            if (obj['x'],obj['y']) == (x,y):
                data['objects'][i]=new.to_object(x,y,obj['kind'])
                break
        return self._commit(data)

    def move_decoration(self, source_x, source_y, target_x, target_y):
        """Move the tile ownership anchor, preserving per-object visual metadata."""
        original=self._decor(source_x,source_y)
        self._unlocked(original)
        w,h=self.data['width'],self.data['height']
        if not (0<=target_x<w and 0<=target_y<h):
            raise ValueError('Move target outside arena')
        if (target_x,target_y) in (tuple(p) for p in self.data['blocked']):
            raise ValueError('Cannot move decoration onto obstacle')
        if any((o['x'],o['y'])==(target_x,target_y) for o in self.data['objects']
               if (o['x'],o['y'])!=(source_x,source_y)):
            raise ValueError('Target has a decoration')
        if any((p['x'],p['y'])==(target_x,target_y) for p in self.data.get('interactive_cells',[])):
            raise ValueError('Target has an interactive tile')
        data=deepcopy(self.data)
        for obj in data['objects']:
            if (obj['x'],obj['y'])==(source_x,source_y):
                obj['x'],obj['y']=target_x,target_y
        return self._commit(data)

    def add_layer(self, name):
        layers=list(parse_layers(self.data.get('scene_layers')))
        new=SceneLayer.from_dict(dict(name=name))
        if len(layers)>=12 or any(l.name==new.name for l in layers):
            raise ValueError('Scene layer already exists or layer limit reached')
        data=deepcopy(self.data)
        data['scene_layers']=[l.to_dict() for l in (*layers,new)]
        return self._commit(data)

    def set_layer(self, name, *, visible=None, locked=None, rename=None):
        layers=list(parse_layers(self.data.get('scene_layers')))
        if name not in [l.name for l in layers]:
            raise ValueError('Unknown scene layer')
        values={}
        for flag, v in (('visible',visible),('locked',locked)):
            if v is not None:
                if type(v) is not bool:raise ValueError('Layer flag must be Boolean')
                values[flag]=v
        if rename is not None:
            if name==DEFAULT_LAYER and rename!=DEFAULT_LAYER:
                raise ValueError('Default layer cannot be renamed')
            checked=SceneLayer.from_dict(dict(name=rename))
            if rename!=name and any(l.name==checked.name for l in layers):
                raise ValueError('Scene layer already exists')
            values['name']=checked.name
        data=deepcopy(self.data)
        data['scene_layers']=[replace(l,**values).to_dict() if l.name==name else l.to_dict()
                              for l in layers]
        if rename is not None:
            for o in data.get('objects',[]):
                if o.get('layer',DEFAULT_LAYER)==name:
                    if rename==DEFAULT_LAYER:o.pop('layer',None)
                    else:o['layer']=rename
        return self._commit(data)

    def remove_layer(self, name):
        layers=list(parse_layers(self.data.get('scene_layers')))
        if len(layers)==1 or name==DEFAULT_LAYER:
            raise ValueError('Default/last layer cannot be removed')
        if any(obj.get('layer',DEFAULT_LAYER)==name for obj in self.data['objects']):
            raise ValueError('Reassign objects before removing their layer')
        data=deepcopy(self.data)
        data['scene_layers']=[l.to_dict() for l in layers if l.name!=name]
        return self._commit(data)

    def update_properties(self, **properties) -> bool:
        valid={'title','width','height','duration','tile_size','player_speed','theme',
               'water_enabled','particles_enabled','color_bomb_enabled','water_settings','scene_settings','powers','bonus_cells','interactive_cells','match_rules','grenade'}
        if set(properties)-valid:
            raise ValueError('Unsupported property.')
        for flag in ('water_enabled','particles_enabled','color_bomb_enabled'):
            if flag in properties and type(properties[flag]) is not bool:
                raise ValueError(f'{flag} must be a boolean')
        data=deepcopy(self.data)
        data.update(properties)
        if 'width' in properties or 'height' in properties:
            data['terrain']=resize_terrain(data.get('terrain'),int(self.data['width']),
                                           int(self.data['height']),int(data['width']),int(data['height']))
            w,h = int(data['width']),int(data['height'])
            data['blocked']=[p for p in data['blocked'] if p[0] < w and p[1] < h]
            data['objects']=[o for o in data.get('objects',[]) if o['x'] < w and o['y'] < h]
            spawn=[list(p) for p in data['spawns']]
            if any(p[0] >= w or p[1] >= h for p in spawn) or spawn[0]==spawn[1]:
                spawn=[[1,h//2],[w-2,h//2]]
            data['spawns']=spawn
            data['blocked']=[p for p in data['blocked'] if p not in spawn]
            data['bonus_cells']=[p for p in data.get('bonus_cells',[]) if p[0]<w and p[1]<h and p not in spawn and p not in data['blocked']]
            excluded={tuple(p) for p in data['blocked']} | {tuple(p) for p in spawn}
            excluded|={tuple(p) for p in data['bonus_cells']}
            excluded|={(o['x'],o['y']) for o in data.get('objects',[])}
            data['interactive_cells']=[p for p in data.get('interactive_cells',[])
                if p['x']<w and p['y']<h and (p['x'],p['y']) not in excluded]
            if 'ai_settings' in data:
                ai=deepcopy(data['ai_settings'])
                ai['waypoints']=[p for p in ai.get('waypoints',[])
                                 if p[0]<w and p[1]<h and tuple(p) not in set(map(tuple,data['blocked']))]
                if ai.get('enabled') and ai.get('behavior')=='patrol' and not ai['waypoints']:
                    ai['enabled']=False
                data['ai_settings']=ai
        return self._commit(data)

    def undo(self) -> bool:
        if not self._undo: return False
        self._redo.append(deepcopy(self.data))
        self.data=self._undo.pop()
        self.dirty=True
        return True

    def redo(self) -> bool:
        if not self._redo: return False
        self._undo.append(deepcopy(self.data))
        self.data=self._redo.pop()
        self.dirty=True
        return True

    def save(self, path: str | Path | None = None) -> Path:
        target=Path(path).resolve() if path else self.path
        if target is None:
            raise ValueError('Choose a save location.')
        self.validate()
        target.parent.mkdir(parents=True,exist_ok=True)
        payload=json.dumps(self.data,ensure_ascii=False,indent=2)+'\n'
        temp=target.with_suffix(target.suffix+'.tmp')
        temp.write_text(payload,encoding='utf-8')
        temp.replace(target)
        self.path=target
        self.dirty=False
        return target
