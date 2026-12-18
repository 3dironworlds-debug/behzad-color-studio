"""Bounded data-only node graph for the Color Territory match (no eval/exec).

The graph is validated on map load, editor commit, and LAN level receipt.  It is
executed only from the authoritative Match simulation; clients receive the
resulting state in ordinary host snapshots.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import deque
import math
import re

EVENTS = ('on_start', 'on_capture', 'on_grenade', 'on_time')
CONDITIONS = ('team_blue', 'team_orange', 'health_below', 'score_at_least', 'time_after')
ACTIONS = ('heal', 'shield', 'speed', 'claim_neighbors')
ALL_KINDS = EVENTS + CONDITIONS + ACTIONS
MAX_NODES = 32
MAX_LINKS = 48

NAMES = {
    'on_start': 'شروع مسابقه', 'on_capture': 'تصرف خانه',
    'on_grenade': 'انفجار بمب', 'on_time': 'زمان تعیین‌شده',
    'team_blue': 'اگر بازیکن آبی', 'team_orange': 'اگر بازیکن نارنجی',
    'health_below': 'اگر جان کمتر از', 'score_at_least': 'اگر امتیاز حداقل',
    'time_after': 'اگر زمان گذشته از', 'heal': 'بازیابی جان',
    'shield': 'فعال‌کردن سپر', 'speed': 'افزایش سرعت',
    'claim_neighbors': 'رنگ‌کردن همسایه‌ها',
}

@dataclass(frozen=True)
class GraphNode:
    id: str
    kind: str
    x: int = 0
    y: int = 0
    value: float = 0.0
    team: int = 0  # 0 means event owner; 1/2 are explicit teams

    @classmethod
    def from_dict(cls, value: dict) -> 'GraphNode':
        if not isinstance(value, dict) or set(value) - {'id','kind','x','y','value','team'}:
            raise ValueError('Invalid visual-logic node keys')
        node_id = value.get('id')
        kind = value.get('kind')
        if not isinstance(node_id, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,23}',node_id):
            raise ValueError('Invalid node identifier')
        if kind not in ALL_KINDS:raise ValueError('Unknown visual-logic node type')
        x, y = value.get('x', 0), value.get('y', 0)
        if type(x) is not int or type(y) is not int or not (0 <= x <= 2200 and 0 <= y <= 1800):
            raise ValueError('Node position out of bounds')
        number = value.get('value',0)
        if type(number) not in (int,float) or not math.isfinite(number):
            raise ValueError('Invalid visual-logic node parameter')
        number=float(number)
        team=value.get('team',0)
        if type(team) is not int or team not in (0,1,2):
            raise ValueError('Invalid graph team selector')
        if kind in ('on_time','time_after') and not (0.0 <= number <= 1800.):
            raise ValueError('Graph time out of bounds')
        if kind in ('health_below','score_at_least') and not (0.0 <= number <= 1600.):
            raise ValueError('Graph threshold out of bounds')
        if kind == 'heal' and not (1 <= number <= 100):
            raise ValueError('Heal must be between 1 and 100')
        if kind in ('shield','speed') and not (.1 <= number <= 20):
            raise ValueError('Ability duration must be between 0.1 and 20')
        if kind == 'claim_neighbors' and number not in (0.,1.):
            raise ValueError('Claim-neighbors radius must be 1')
        if kind in ('team_blue','team_orange','on_start','on_capture','on_grenade') and number != 0:
            raise ValueError('Unexpected node parameter')
        if kind in EVENTS + CONDITIONS and team != 0:
            raise ValueError('Team override allowed only for actions')
        return cls(node_id,kind,x,y,number,team)

    def to_dict(self) -> dict:
        return dict(id=self.id,kind=self.kind,x=self.x,y=self.y,value=self.value,team=self.team)

@dataclass(frozen=True)
class VisualGraph:
    enabled: bool = False
    nodes: tuple[GraphNode,...] = ()
    links: tuple[tuple[str,str],...] = ()

    @classmethod
    def from_dict(cls, source: dict | None) -> 'VisualGraph':
        if source is None:return cls()
        if not isinstance(source,dict) or set(source) != {'version','enabled','nodes','links'}:
            raise ValueError('Visual logic requires version, enabled, nodes, links')
        if type(source['version']) is not int or source['version'] != 1 or type(source['enabled']) is not bool:
            raise ValueError('Unsupported graph version or flag')
        raw_nodes,raw_links=source['nodes'],source['links']
        if not isinstance(raw_nodes,list) or len(raw_nodes)>MAX_NODES:
            raise ValueError('Too many visual-logic nodes')
        if not isinstance(raw_links,list) or len(raw_links)>MAX_LINKS:
            raise ValueError('Too many visual-logic connections')
        nodes=tuple(GraphNode.from_dict(item) for item in raw_nodes)
        by_id={node.id:node for node in nodes}
        if len(by_id)!=len(nodes):raise ValueError('Duplicate graph node ID')
        links=[]
        for link in raw_links:
            if not isinstance(link,dict) or set(link) != {'from','to'}:
                raise ValueError('Invalid graph connection')
            a,b=link['from'],link['to']
            if not isinstance(a,str) or not isinstance(b,str):
                raise ValueError('Graph connection IDs must be strings')
            if a not in by_id or b not in by_id or a==b:
                raise ValueError('Unknown or self-referencing connection')
            if by_id[b].kind in EVENTS:
                raise ValueError('Event nodes cannot receive connections')
            if len(links)>=MAX_LINKS or (a,b) in links:
                raise ValueError('Duplicate or excessive graph links')
            links.append((a,b))
        # Topological cycle detection. No loop, arbitrary code, or recursion.
        outgoing={name:[] for name in by_id}
        indegree={name:0 for name in by_id}
        for a,b in links:
            outgoing[a].append(b);indegree[b]+=1
        ready=deque(name for name in by_id if indegree[name]==0)
        consumed=0
        while ready:
            name=ready.popleft();consumed+=1
            for child in outgoing[name]:
                indegree[child]-=1
                if indegree[child]==0:ready.append(child)
        if consumed!=len(nodes):raise ValueError('Cycle detected in visual logic')
        return cls(source['enabled'],nodes,tuple(links))

    def to_dict(self) -> dict:
        return dict(version=1,enabled=self.enabled,
                    nodes=[n.to_dict() for n in self.nodes],
                    links=[{'from':a,'to':b} for a,b in self.links])

    def dispatch(self, match, event: str, *, player: int = 0, cell=None) -> int:
        """Run each reachable action at most once per event (hard bounded graph).

        Side effects use existing Match invariants; graph-created captures are
        deliberately not recursively dispatched in the same tick.
        """
        if not self.enabled or event not in EVENTS or match.finished:return 0
        nodes={node.id:node for node in self.nodes}
        outgoing={node.id:[] for node in self.nodes}
        for src,dst in self.links:outgoing[src].append(dst)
        queue=deque()
        for node in self.nodes:
            if node.kind!=event:continue
            if event=='on_time' and not match.elapsed+1e-9>=node.value:continue
            if event=='on_time':
                if node.id in match.graph_fired:continue
                match.graph_fired.add(node.id)
            queue.extend(outgoing[node.id])
        visited=set();actions=0
        while queue and len(visited)<MAX_NODES:
            nid=queue.popleft()
            if nid in visited:continue
            visited.add(nid)
            node=nodes[nid]
            who=node.team if node.team else player
            yes=True
            if node.kind=='team_blue':yes=player==1
            elif node.kind=='team_orange':yes=player==2
            elif node.kind=='health_below':yes=who in (1,2) and match.health[who]<node.value
            elif node.kind=='score_at_least':yes=who in (1,2) and match.score[who]>=node.value
            elif node.kind=='time_after':yes=match.elapsed>=node.value
            elif node.kind=='heal':
                if who in (1,2):
                    match.health[who]=min(match.spec.grenade.max_health, match.health[who]+int(node.value));actions+=1
            elif node.kind=='shield':
                if who in (1,2):match.shield_left[who]=max(match.shield_left[who],node.value);actions+=1
            elif node.kind=='speed':
                if who in (1,2):match.speed_left[who]=max(match.speed_left[who],node.value);actions+=1
            elif node.kind=='claim_neighbors':
                if who in (1,2) and cell is not None:
                    x,y=cell
                    for xx,yy in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                        if 0<=xx<match.spec.width and 0<=yy<match.spec.height:
                            match._claim(xx,yy,who)
                    actions+=1
            if yes:queue.extend(outgoing[nid])
        return actions
