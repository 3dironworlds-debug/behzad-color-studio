"""Deterministic grid-aware computer opponent for Color Territory.

No graphics or network dependency. The bot only supplies directions and
existing player-2 abilities; scoring, collision and cooldowns stay in Match.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from math import hypot
from game.ai.settings import AISettings

DIFFICULTIES = ('easy', 'normal', 'hard')
NEIGHBORS = ((0, 1), (1, 0), (0, -1), (-1, 0))


@dataclass(frozen=True)
class AIProfile:
    replan_seconds: float
    use_powers: bool
    chase_factor: float
    prefer_special: float


PROFILES = {
    'easy': AIProfile(.88, False, .20, .35),
    'normal': AIProfile(.48, True, .65, .95),
    'hard': AIProfile(.24, True, 1.2, 1.75),
}


class TerritoryBot:
    """Find shortest traversable paths and prefer strategically valuable tiles."""
    def __init__(self, difficulty='normal', player=2, settings: AISettings | None=None):
        if difficulty not in PROFILES or player not in (1, 2):
            raise ValueError('Invalid AI difficulty/player')
        self.player = player
        self.difficulty = difficulty
        self.settings = settings if settings is not None else AISettings()
        if not isinstance(self.settings,AISettings):raise ValueError('Invalid bot config')
        # The difficulty selector is unchanged for legacy maps. Authored profiles
        # override only deliberate map-local parameters and never player speed.
        base=PROFILES[difficulty]
        self.profile = (AIProfile(
            max(.1,min(3.,base.replan_seconds*self.settings.replan_seconds/.48)),
            self.settings.use_powers and base.use_powers,
            base.chase_factor*self.settings.chase_factor/.65,
            base.prefer_special*self.settings.prefer_special/.95)
            if self.settings.enabled else base)
        self.patrol_index=0
        self.timer = 0.0
        self.destination = None
        self.route = []
        self.visited = deque(maxlen=9)
        self.last_action = None

    @staticmethod
    def _walkable(match, cell):
        x,y = cell
        return (0 <= x < match.spec.width and 0 <= y < match.spec.height
                and cell not in match.blocked
                and not any((z['x'],z['y'])==cell for z in match.hazards))

    def _paths(self, match, origin):
        """Breadth-first shortest routes: cannot plan through walls or leave field."""
        routes = {origin: (origin,)}
        fringe = deque([origin])
        while fringe:
            here = fringe.popleft()
            for dx,dy in NEIGHBORS:
                nxt = (here[0]+dx, here[1]+dy)
                if nxt not in routes and self._walkable(match, nxt):
                    routes[nxt] = routes[here]+(nxt,)
                    fringe.append(nxt)
        return routes

    def _plan(self, match):
        actor = match.runners[self.player]
        start = match.world_cell(actor.x, actor.y)
        if start is None:
            self.route = []
            return
        paths = self._paths(match, start)
        enemy = 3-self.player
        mode=self.settings.behavior if self.settings.enabled else 'balanced'
        # Closed-loop author-defined waypoints, with obstacle-aware shortest path.
        if mode=='patrol' and self.settings.waypoints:
            points=self.settings.waypoints
            if start==points[self.patrol_index % len(points)]:
                self.patrol_index=(self.patrol_index+1)%len(points)
            dest=points[self.patrol_index % len(points)]
            if dest in paths and dest!=start:
                self.destination=dest
                self.route=list(paths[dest][1:])
                return
        opponent=match.runners[enemy]
        rival=match.world_cell(opponent.x,opponent.y)
        low_health=(self.settings.enabled and self.settings.retreat_health>0 and
                    match.health[self.player]<=self.settings.retreat_health)
        destinations = []
        for cell, path in paths.items():
            if cell == start:
                continue
            x,y = cell
            owner = match.owner[y][x]
            # Prefer enemy tiles, free territory, scoring zones, and unused gear.
            score = (2.5+self.profile.chase_factor if owner==enemy else
                     1.75 if owner==0 else -.85)
            if cell in match.bonus_cells and owner != self.player:
                score += 2.0
            special = match.interactive.get(cell)
            if special and match.pad_cooldown.get(cell, 0.0) <= 0:
                score += self.profile.prefer_special * (3.4 if special=='paint_fountain' else 1.6)
            if mode=='aggressive' and rival is not None:
                score += max(0.,8.-abs(x-rival[0])-abs(y-rival[1])) * .75
            elif mode=='defensive':
                home=match.spec.spawns[self.player-1]
                score += max(0.,8.-abs(x-home[0])-abs(y-home[1])) * .3
                if owner==enemy:score+=1.2
            if low_health and rival is not None:
                score+=min(12.,abs(x-rival[0])+abs(y-rival[1]))*1.15
                if owner==enemy:score-=2.
            if cell in self.visited:
                score -= 2.5
            # Path cost discourages aimless travel; shorter reachable goals win.
            score -= (len(path)-1) * (.20 if self.difficulty=='hard' else .30)
            destinations.append((score, -len(path), -y, -x, path))
        if destinations:
            best = max(destinations)
            self.destination = best[4][-1]
            self.route = list(best[4][1:])
        else:
            self.destination = None
            self.route = []

    def _next_action(self, match):
        if not self.profile.use_powers:
            return None
        actor = match.runners[self.player]
        loc = match.world_cell(actor.x, actor.y)
        if loc is None:
            return None
        cx,cy = loc
        if (match.spec.grenade.enabled and match.grenade_cooldown[self.player]<=0 and
            self.difficulty in ('normal','hard')):
            rival=match.runners[3-self.player]
            if hypot(actor.x-rival.x,actor.y-rival.y)<match.spec.tile_size*2.7:
                return 'grenade'
        nearby = [(x,y) for y in range(max(0,cy-2),min(match.spec.height,cy+3))
                  for x in range(max(0,cx-2),min(match.spec.width,cx+3))
                  if (x-cx)**2+(y-cy)**2<=4 and (x,y) not in match.blocked]
        targets = sum(match.owner[y][x] != self.player for x,y in nearby)
        if match.spec.color_bomb_enabled and match.bomb_cooldown[self.player] <= 0 and targets >= (5 if self.difficulty=='hard' else 7):
            return 'bomb'
        powers = match.spec.powers
        cds = match.power_cooldown[self.player]
        if self.difficulty=='hard' and cds['missile']<=0 and targets>=6:
            return 'missile'
        if self.difficulty=='hard' and cds['airstrike']<=0 and targets>=8:
            return 'airstrike'
        if self.difficulty in ('normal','hard') and cds['allies']<=0 and len(self.route)>=4:
            return 'allies'
        if powers.chain and cds['chain']<=0 and targets>=5:
            return 'chain'
        if powers.speed and cds['speed']<=0 and match.speed_left[self.player]<=0 and len(self.route)>=3:
            return 'speed'
        if powers.shield and cds['shield']<=0 and match.score[self.player]>match.score[3-self.player]+5 and targets>=2:
            return 'shield'
        if powers.spray and cds['spray']<=0 and targets>=4:
            return 'spray'
        return None

    def step(self, match, dt):
        """Return (movement direction, optional one-shot existing power)."""
        if not 0 <= dt <= .1:
            raise ValueError('AI tick must be a fixed step of <= 0.1 seconds')
        if match.finished or match.paused:
            return (0.,0.), None
        player = match.runners[self.player]
        cell = match.world_cell(player.x,player.y)
        if cell is None:
            return (0.,0.), None
        self.timer -= dt
        if self.timer <= 0 or not self.route or self.destination in match.blocked or any((z['x'],z['y'])==self.destination
            for z in match.hazards):
            self._plan(match)
            self.timer = self.profile.replan_seconds
        if not self.route:
            return (0.,0.), None
        # Move through tile centres to avoid cutting corners through obstacles.
        target = self.route[0]
        px,py = match.cell_center(*target)
        delta_x,delta_y = px-player.x,py-player.y
        if hypot(delta_x,delta_y) < .16:
            self.visited.append(target)
            self.route.pop(0)
            if not self.route:
                self.timer = 0
            return (0.,0.), self._next_action(match)
        # Cardinal direction keeps physics alignment with tile adjacency.
        if abs(delta_x)>abs(delta_y):
            movement = (1. if delta_x>0 else -1., 0.)
        else:
            movement = (0., 1. if delta_y>0 else -1.)
        action = self._next_action(match) if self.timer>=self.profile.replan_seconds-dt-.0001 else None
        return movement, action
