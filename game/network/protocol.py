"""Small, versioned, bounded LAN protocol: guest sends input; host owns world."""
from __future__ import annotations
from dataclasses import asdict
from game.core.powers import ABILITIES,COOLDOWNS
from game.core.decor import DecorTransform
import json
import math

MAGIC='BCT-LAN'
VERSION=3
MAX_FRAME=262144
PORT=39240
DISCOVERY_PORT=39241


def encode(message):
    if not isinstance(message,dict) or not isinstance(message.get('type'),str):
        raise ValueError('Invalid protocol message')
    packed=json.dumps(message,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')+b'\n'
    if len(packed)>MAX_FRAME:raise ValueError('Network payload is too large')
    return packed


def _unique_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate LAN object key')
        result[key]=value
    return result


def _finite_float(value):
    number=float(value)
    if not math.isfinite(number):raise ValueError('Non-finite LAN number')
    return number


def _reject_constant(value):
    raise ValueError('Invalid LAN numeric constant')


def decode(line):
    if len(line)>MAX_FRAME:raise ValueError('Oversize LAN frame')
    try:
        # Cap container depth before invoking the JSON decoder, even on
        # Python builds with a higher native JSON recursion limit.
        text=line.decode('utf-8') if isinstance(line,(bytes,bytearray)) else line
        depth=0;quoted=False;escaped=False
        for char in text:
            if quoted:
                if escaped:escaped=False
                elif char=='\\':escaped=True
                elif char=='"':quoted=False
            elif char=='"':quoted=True
            elif char in '[{':
                depth+=1
                if depth>64:raise ValueError('LAN frame nesting limit exceeded')
            elif char in ']}':depth-=1
        # Refuse ambiguous duplicate fields, NaN, Infinity, and float overflow.
        result=json.loads(text,object_pairs_hook=_unique_pairs,
                          parse_constant=_reject_constant,parse_float=_finite_float)
    except (RecursionError,OverflowError,UnicodeError) as exc:
        raise ValueError('Malformed LAN frame') from exc
    if not isinstance(result,dict) or not isinstance(result.get('type'),str):
        raise ValueError('Invalid LAN frame')
    return result


def _mapping(value):
    if not isinstance(value,dict):raise ValueError('Expected network object')
    return value


def _player_value(mapping, player, default=None):
    mapping=_mapping(mapping)
    if player in mapping and str(player) in mapping:
        raise ValueError('Duplicate player key')
    return mapping.get(str(player),mapping.get(player,default))


def _number(value, minimum, maximum):
    if type(value) not in (int,float):raise ValueError('Invalid network number type')
    try:number=float(value)
    except OverflowError as exc:raise ValueError('Network number out of range') from exc
    if not math.isfinite(number) or not minimum<=number<=maximum:
        raise ValueError('Network number out of range')
    return number


def level_data(spec):
    # Only validated ArenaSpec fields are carried; no host-side file paths.
    src=asdict(spec)
    src['blocked']=[list(p) for p in spec.blocked]
    src['spawns']=[list(p) for p in spec.spawns]
    src.pop('object_visuals', None)  # Internal derived field; metadata travels inside objects.
    src['scene_layers']=[layer.to_dict() for layer in spec.scene_layers]
    src['terrain']=spec.terrain.to_dict()  # JSON-safe list; asdict preserves tuple otherwise.
    src['materials']=spec.materials.to_dict()  # Only vetted IDs/values, never filesystem paths.
    src['particle_profiles']=spec.particle_profiles.to_dict()  # Bounded, visual-only particle settings.
    src['physics']=spec.physics.to_dict()  # Bounded, map-only authoritative prop physics.
    src['visual_logic']=spec.visual_logic.to_dict()  # Validated bounded graph, never source code.
    src['ai_settings']=spec.ai_settings.to_dict()  # Only map-authoring data; AI runs in solo mode.
    src['cinematic_settings']=spec.cinematic_settings.to_dict()  # Visual-only, validated map settings.
    src['objects']=[(spec.object_visuals[i] if spec.object_visuals else
                     DecorTransform()
                    ).to_object(x,y,kind)
                    for i,(x,y,kind) in enumerate(spec.objects)]
    src['interactive_cells']=[dict(x=x,y=y,kind=kind) for x,y,kind in spec.interactive_cells]
    return src


def input_message(dx,dy,bomb=False,ability=None,grenade=False):
    dx=float(dx);dy=float(dy)
    if not math.isfinite(dx) or not math.isfinite(dy):raise ValueError('Invalid direction')
    if ability is not None and ability not in ABILITIES:raise ValueError('Invalid ability')
    return {'type':'input','dx':max(-1.,min(1.,dx)),
            'dy':max(-1.,min(1.,dy)),'bomb':bool(bomb),'ability':ability,
            'grenade':bool(grenade)}


def validated_input(message):
    if message.get('type')!='input':raise ValueError('Expected input')
    a,b=message.get('dx',0),message.get('dy',0)
    if type(a) not in (float,int) or type(b) not in (float,int):
        raise ValueError('Invalid direction types')
    a=_number(a,-1.,1.);b=_number(b,-1.,1.)
    bomb=message.get('bomb',False)
    if type(bomb) is not bool:raise ValueError('Invalid bomb flag')
    return a,b,bomb


def validated_grenade_input(message):
    """Only the one-shot throw command crosses LAN; never accept client HP or fuse."""
    value=message.get('grenade',False)
    if type(value) is not bool:raise ValueError('Invalid grenade flag')
    return value


def validated_ability_input(message):
    """Optional one-shot ability field; guest never controls cooldown or scores."""
    ability=message.get('ability')
    if ability is None:return None
    if not isinstance(ability,str) or ability not in ABILITIES:
        raise ValueError('Unknown ability input')
    return ability


def apply_snapshot(match,snap,*,apply_players=True):
    """Guest-only: replace state with host snapshot after dimensions validation."""
    from game.core.state import Match
    if not isinstance(match,Match):raise TypeError('match required')
    try:
        return _validated_snapshot(match,snap,apply_players=apply_players)
    except (KeyError,TypeError,AttributeError,IndexError,OverflowError,RecursionError) as exc:
        raise ValueError('Malformed host snapshot') from exc


def _validated_snapshot(match,snap,*,apply_players):
    snap=_mapping(snap)
    owners=snap['owners'];width=match.spec.width;height=match.spec.height
    if not isinstance(owners,list) or len(owners)!=height or any(
            not isinstance(row,list) or len(row)!=width or any(type(o)!=int or o not in (0,1,2) for o in row)
            for row in owners):
        raise ValueError('Network terrain dimensions or owners invalid')
    if any(owners[y][x]!=0 for x,y in match.blocked):
        raise ValueError('Blocked tiles cannot be owned')
    positions=_mapping(snap['players'])
    normalized={}
    for i in (1,2):
        data=_mapping(_player_value(positions,i))
        x=_number(data['x'],-width*match.spec.tile_size,width*match.spec.tile_size)
        y=_number(data['y'],-height*match.spec.tile_size,height*match.spec.tile_size)
        heading=_number(data['heading'],-1e9,1e9)
        normalized[i]=(x,y,heading)
    scores=[sum((2 if match.spec.powers.double_score and (x,y) in match.bonus_cells else 1)
                for y,row in enumerate(owners) for x,v in enumerate(row) if v==i) for i in (1,2)]
    for player in (1,2):
        score=_player_value(snap['scores'],player)
        if type(score) is not int or score!=scores[player-1]:
            raise ValueError('Network score mismatch')
    elapsed=_number(snap['elapsed'],0,match.spec.duration+.1)
    finished=snap['finished']
    if type(finished) is not bool:raise ValueError('Invalid match finished flag')
    # Validate network combat state before changing client world.
    from game.core.grenade import GrenadeSettings
    settings=match.spec.grenade
    health={};grenade_cooldown={}
    for player in (1,2):
        raw=_player_value(snap.get('health',{}),player,settings.max_health)
        if type(raw) is not int or not 0<=raw<=settings.max_health:
            raise ValueError('Invalid network health')
        health[player]=raw
        cool=_player_value(snap.get('grenade_cooldown',{}),player,0.)
        if type(cool) not in (float,int) or not math.isfinite(cool) or not 0<=cool<=settings.cooldown+.01:
            raise ValueError('Invalid network grenade cooldown')
        grenade_cooldown[player]=float(cool)
    packed=snap.get('grenades',[])
    if not isinstance(packed,list) or len(packed)>4:raise ValueError('Invalid network grenade list')
    grenades=[];ids=set()
    for entry in packed:
        if not isinstance(entry,dict):raise ValueError('Invalid network grenade')
        if set(entry)!={'id','owner','x','y','origin_x','origin_y','remaining','fuse'}:
            raise ValueError('Invalid grenade fields')
        gid=entry['id'];owner=entry['owner']
        if type(gid) is not int or gid<1 or gid in ids or owner not in (1,2) or type(owner) is not int:
            raise ValueError('Invalid network grenade id/owner')
        ids.add(gid)
        for key in ('x','y','origin_x','origin_y'):
            value=entry[key]
            if type(value) not in (int,float) or not math.isfinite(value):raise ValueError('Invalid grenade coordinates')
            if abs(value)>max(width,height)*match.spec.tile_size:raise ValueError('Network grenade off arena')
        remaining,fuse=entry['remaining'],entry['fuse']
        if (type(remaining) not in (int,float) or type(fuse) not in (int,float) or
                not math.isfinite(remaining) or not math.isfinite(fuse) or
                not 0<=remaining<=settings.fuse+.01 or not 0<fuse<=settings.fuse+.01):
            raise ValueError('Invalid network grenade timer')
        grenades.append(dict(entry))
    # Only bounded, declarative active power events may travel from the host.
    power_events=snap.get('special_events',[])
    if not isinstance(power_events,list) or len(power_events)>18:
        raise ValueError('Invalid airborne power event count')
    safe_events=[];seen_event_ids=set()
    for event in power_events:
        if not isinstance(event,dict) or set(event)!={'id','kind','owner','x','y','delay','duration','index','steps'}:
            raise ValueError('Invalid airborne power event fields')
        eid=event['id'];kind=event['kind'];owner=event['owner']
        x=event['x'];y=event['y'];idx=event['index'];steps=event['steps']
        if (type(eid) is not int or not 1<=eid<=100000000 or eid in seen_event_ids or
            kind not in ('airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot') or type(owner) is not int or owner not in (1,2)
            or type(x) is not int or type(y) is not int or not 0<=x<width or not 0<=y<height
            or (x,y) in match.blocked or type(idx) is not int or not 0<=idx<=2
            or type(steps) is not int or not 0<=steps<=8):
            raise ValueError('Invalid airborne power event')
        for timer in ('delay','duration'):
            val=event[timer]
            if type(val) not in (float,int) or not math.isfinite(val) or not 0<=val<=6.5:
                raise ValueError('Invalid airborne event timer')
        if event['delay']>event['duration']+.001:raise ValueError('Power timer reversed')
        seen_event_ids.add(eid);safe_events.append(dict(event))
    # Check physics payload before mutating any client state. Legacy maps have none.
    physics_states=match.physics.validated_snapshot(snap.get('physics',[]))
    fired=snap.get('graph_fired',[])
    valid_timer_ids={node.id for node in match.spec.visual_logic.nodes if node.kind=='on_time'}
    if (not isinstance(fired,list) or len(fired)>len(valid_timer_ids) or
        any(not isinstance(n,str) for n in fired) or len(fired)!=len(set(fired)) or
        not set(fired).issubset(valid_timer_ids)):
        raise ValueError('Invalid host visual-logic trigger state')
    # 0.9 survival warnings are host-authoritative; guests never roll RNG.
    wave=snap.get('wave_number',0)
    if type(wave) is not int or not 0<=wave<=10000:
        raise ValueError('Invalid survival wave number')
    hazards=snap.get('hazards',[])
    if not isinstance(hazards,list) or len(hazards)>24:
        raise ValueError('Invalid hazard count')
    new_hazards=[]
    occupied=set()
    for zone in hazards:
        if not isinstance(zone,dict):raise ValueError('Invalid hazard object')
        x,y=zone.get('x'),zone.get('y')
        delay,ttl=zone.get('delay'),zone.get('ttl')
        if (type(x) is not int or type(y) is not int or
            not (0<=x<width and 0<=y<height) or (x,y) in match.blocked or
            (x,y) in occupied or type(delay) not in (float,int) or
            type(ttl) not in (float,int) or not math.isfinite(float(delay)) or
            not math.isfinite(float(ttl)) or not 0<=delay<=.81 or not 0<ttl<=2.41 or
            type(zone.get('hit')) is not bool):
            raise ValueError('Invalid hazard zone')
        occupied.add((x,y))
        new_hazards.append({'x':x,'y':y,'delay':float(delay),'ttl':float(ttl),'hit':zone['hit']})
    if match.spec.match_rules.victory_mode!='survival' and new_hazards:
        raise ValueError('Hazards outside survival mode')
    reason=snap.get('finish_reason')
    if reason not in (None,'timed','time','territory','score','survival','health'):
        raise ValueError('Unknown result reason')
    winner=snap.get('winner')
    if winner is not None and (type(winner) is not int or winner not in (0,1,2)):
        raise ValueError('Invalid match result')
    # Bound all untrusted ability timers and traps before accepting the snapshot.
    new_powers={}
    new_effects={}
    for name in ('shield_left','speed_left','slow_left','frozen_left','emp_left'):
        values={}
        for i in (1,2):
            value=_number(_player_value(snap.get(name,{}),i,0.),0.,20.)
            values[i]=value
        new_effects[name]=values
    for i in (1,2):
        values={}
        payload=_player_value(snap.get('power_cooldown',{}),i,{})
        if not isinstance(payload,dict):raise ValueError('Invalid cooldown data')
        for key in ABILITIES:
            value=_number(payload.get(key,0.),0.,COOLDOWNS[key]+.01)
            values[key]=value
        new_powers[i]=values
    traps=snap.get('traps',[])
    if not isinstance(traps,list) or len(traps)>6:raise ValueError('Invalid traps list')
    validated_traps=[]
    for trap in traps:
        if not isinstance(trap,dict):raise ValueError('Invalid trap')
        x,y,owner=trap.get('x'),trap.get('y'),trap.get('owner')
        ttl=_number(trap.get('ttl',0),0.,36.)
        if (type(x) is not int or type(y) is not int or type(owner) is not int
            or owner not in (1,2) or not 0<=x<width or not 0<=y<height
            or (x,y) in match.blocked or not math.isfinite(ttl) or not 0<ttl<=36):
            raise ValueError('Invalid trap')
        validated_traps.append(dict(x=x,y=y,owner=owner,ttl=ttl))
    from game.core.interactions import INTERACTIVE_COOLDOWNS
    pads=snap.get('pad_cooldown',{})
    if not isinstance(pads,dict) or len(pads)>48:
        raise ValueError('Invalid interactive cooldown state')
    known={f'{x},{y}' for x,y in match.interactive}
    if set(pads)-known:
        raise ValueError('Unexpected interactive cooldown cells')
    updated={}
    for cell,kind in match.interactive.items():
        updated[cell]=_number(pads.get(f'{cell[0]},{cell[1]}',0.),0.,INTERACTIVE_COOLDOWNS[kind]+.01)
    bombs={i:min(22.,_number(_player_value(snap.get('bomb_cooldown',{}),i,0.),0.,22.01)) for i in (1,2)}
    # Commit only after every field and all physics bodies have been validated.
    match.owner=[row[:] for row in owners]
    match.score={1:scores[0],2:scores[1]}
    match.elapsed=min(elapsed,match.spec.duration)
    match.finished=finished
    match.hazards=new_hazards
    match.wave_number=wave
    match.finish_reason=reason
    match.winner=winner
    match.power_cooldown=new_powers
    for name,values in new_effects.items():setattr(match,name,values)
    match.traps=validated_traps
    match.pad_cooldown=updated
    match.physics.apply_validated_snapshot(physics_states)
    match.graph_fired=set(fired)
    match.health=health
    match.grenades=grenades
    match.special_events=safe_events
    match.grenade_cooldown=grenade_cooldown
    match.bomb_cooldown=bombs
    for i in (1,2):
        if apply_players:
            match.runners[i].x,match.runners[i].y,match.runners[i].heading=normalized[i]
    return normalized


class SmoothPlayers:
    """Render-time smoothing only; snapshots remain the source of truth."""
    def __init__(self):self.targets={}
    def ingest(self,positions): self.targets=dict(positions)
    def update(self,match,dt):
        factor=1-math.exp(-min(.1,max(0.,dt))*13.)
        for i,target in self.targets.items():
            actor=match.runners[i]
            actor.moving=abs(target[0]-actor.x)+abs(target[1]-actor.y)>.008
            actor.x+=(target[0]-actor.x)*factor
            actor.y+=(target[1]-actor.y)*factor
            delta=(target[2]-actor.heading+180.)%360.-180.
            actor.heading+=delta*factor
