"""Bounded authoritative physics for Color Territory's decorative breakables.

Only physical props are simulated here: they do not block player movement,
change capture tiles, damage characters or change match rules. The host steps
this system on Match.tick, and guests receive validated snapshots. No Panda3D
import is needed for these deterministic calculations.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from math import exp, hypot, isfinite, sqrt

MAX_BODIES = 16
KINDS = ('crate', 'sphere')
FLOOR = .62


def finite_number(value, minimum, maximum, name):
    if type(value) not in (int, float) or not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError('Invalid physics ' + name)
    return float(value)


@dataclass(frozen=True)
class BodySpec:
    col: int
    row: int
    kind: str = 'crate'
    height: float = 2.4
    mass: float = 1.0
    bounce: float = .38
    destructible: bool = True
    vx: float = 0.0
    vy: float = 0.0

    def validate(self, width, height, blocked, spawns):
        if type(self.col) is not int or type(self.row) is not int or not (0 <= self.col < width and 0 <= self.row < height):
            raise ValueError('Physics body outside arena')
        if (self.col, self.row) in blocked or (self.col, self.row) in spawns:
            raise ValueError('Physics body overlaps obstacle or spawn')
        if self.kind not in KINDS:
            raise ValueError('Unknown physics body shape')
        for value, lo, hi, name in ((self.height, .8, 6., 'height'), (self.mass, .2, 12., 'mass'),
                                   (self.bounce, 0., .9, 'bounce'), (self.vx, -6., 6., 'vx'),
                                   (self.vy, -6., 6., 'vy')):
            finite_number(value, lo, hi, name)
        if type(self.destructible) is not bool:
            raise ValueError('Invalid destructible flag')

    def to_dict(self):
        return dict(x=self.col, y=self.row, kind=self.kind, height=self.height,
                    mass=self.mass, bounce=self.bounce, destructible=self.destructible,
                    vx=self.vx, vy=self.vy)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) - {'x','y','kind','height','mass','bounce','destructible','vx','vy'}:
            raise ValueError('Invalid physics body data')
        return cls(data.get('x'), data.get('y'), data.get('kind','crate'),
                   data.get('height',2.4), data.get('mass',1.), data.get('bounce',.38),
                   data.get('destructible',True), data.get('vx',0.), data.get('vy',0.))


@dataclass(frozen=True)
class PhysicsSettings:
    enabled: bool = False
    gravity: float = 9.8
    drag: float = .16
    bodies: tuple[BodySpec, ...] = field(default_factory=tuple)

    def validate(self, width, height, blocked=(), spawns=()):
        if type(self.enabled) is not bool:
            raise ValueError('Physics enabled must be Boolean')
        finite_number(self.gravity, 1., 25., 'gravity')
        finite_number(self.drag, 0., 3., 'drag')
        if len(self.bodies) > MAX_BODIES:
            raise ValueError('Too many physics bodies')
        seen = set()
        for body in self.bodies:
            if not isinstance(body, BodySpec):
                raise ValueError('Invalid physics body')
            body.validate(width, height, blocked, spawns)
            cell = (body.col, body.row)
            if cell in seen:
                raise ValueError('Duplicate physics body')
            seen.add(cell)

    def to_dict(self):
        return {'enabled': self.enabled, 'gravity': self.gravity, 'drag': self.drag,
                'bodies': [b.to_dict() for b in self.bodies]}

    @classmethod
    def from_dict(cls, data, width, height, blocked=(), spawns=()):
        if data is None:
            result = cls()
        else:
            if not isinstance(data, dict) or set(data) - {'enabled','gravity','drag','bodies'}:
                raise ValueError('Invalid physics settings')
            raw = data.get('bodies', [])
            if not isinstance(raw,list) or len(raw)>MAX_BODIES:
                raise ValueError('Invalid physics body list')
            result = cls(data.get('enabled',False),data.get('gravity',9.8),
                         data.get('drag',.16),tuple(BodySpec.from_dict(b) for b in raw))
        result.validate(width,height,blocked,spawns)
        return result


@dataclass
class BodyState:
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float = 0.
    broken: bool = False


class PhysicsWorld:
    """Fixed-step host simulation of small spheres/crates and controlled impacts."""
    def __init__(self, spec):
        self.settings = spec.physics
        self.tile = spec.tile_size
        self.width, self.height = spec.width, spec.height
        self.blocked = tuple(spec.blocked)
        self.bodies = [BodyState((b.col-(spec.width-1)/2)*self.tile,
                                 (b.row-(spec.height-1)/2)*self.tile,
                                 b.height, b.vx, b.vy)
                       for b in self.settings.bodies] if self.settings.enabled else []
        self.shattered = []  # visual-only one-shot body indices from the latest blast

    def blast(self, x, y, radius):
        """Explosion impulse from the authoritative grenade; bounded and predictable."""
        self.shattered.clear()
        if not self.settings.enabled:return
        for i,(cfg,b) in enumerate(zip(self.settings.bodies,self.bodies)):
            if b.broken:continue
            dx,dy=b.x-x,b.y-y
            distance=hypot(dx,dy)
            if distance>radius:continue
            proximity=max(0.,1.-distance/max(radius,1e-6))
            if cfg.destructible and proximity>=.62:
                b.broken=True
                b.vx=b.vy=b.vz=0.
                self.shattered.append(i)
                continue
            # A stable direction for a grenade centered exactly on a prop.
            ux,uy=(dx/distance,dy/distance) if distance>1e-8 else (1.,0.)
            magnitude=(4.+7.*proximity)/cfg.mass
            b.vx=max(-18.,min(18.,b.vx+ux*magnitude))
            b.vy=max(-18.,min(18.,b.vy+uy*magnitude))
            b.vz=min(18.,b.vz+(3.+5.*proximity)/cfg.mass)

    def step(self, dt):
        finite_number(dt,0.,.1,'time step')
        if not self.settings.enabled or dt==0:return
        for cfg,b in zip(self.settings.bodies,self.bodies):
            if b.broken:continue
            r=.37 if cfg.kind=='crate' else .36
            b.vz=max(-24.,b.vz-self.settings.gravity*dt)
            damping=exp(-self.settings.drag*dt)
            b.vx*=damping;b.vy*=damping
            prev_x,prev_y,prev_z=b.x,b.y,b.z
            b.x+=b.vx*dt;b.y+=b.vy*dt;b.z+=b.vz*dt
            if b.z < FLOOR+r:
                b.z=FLOOR+r
                if b.vz<0:
                    b.vz=-b.vz*cfg.bounce if abs(b.vz)>.35 else 0.
                b.vx*=max(0.,1.-2.2*dt)
                b.vy*=max(0.,1.-2.2*dt)
            half_x=self.width*self.tile/2-r
            half_y=self.height*self.tile/2-r
            if b.x < -half_x or b.x > half_x:
                b.x=max(-half_x,min(half_x,b.x));b.vx=-b.vx*cfg.bounce
            if b.y < -half_y or b.y > half_y:
                b.y=max(-half_y,min(half_y,b.y));b.vy=-b.vy*cfg.bounce
            # Fixed map obstacles are static box colliders; a prop never moves them.
            for col,row in self.blocked:
                cx=(col-(self.width-1)/2)*self.tile
                cy=(row-(self.height-1)/2)*self.tile
                hx=hy=self.tile/2
                nx=max(cx-hx,min(b.x,cx+hx));ny=max(cy-hy,min(b.y,cy+hy))
                dx,dy=b.x-nx,b.y-ny
                if dx*dx+dy*dy>=r*r:continue
                obstacle_top=1.8
                if prev_z>=obstacle_top+r and b.z<=obstacle_top+r and b.vz<0:
                    b.z=obstacle_top+r
                    b.vz=-b.vz*cfg.bounce
                    continue
                if b.z>obstacle_top+r:continue
                # Resolve using *previous* position, not nearest point after
                # penetration. Otherwise a prop can teleport through a wall.
                if prev_x<=cx-hx-r+1e-5:
                    b.x=cx-hx-r;b.vx=-abs(b.vx)*cfg.bounce
                elif prev_x>=cx+hx+r-1e-5:
                    b.x=cx+hx+r;b.vx=abs(b.vx)*cfg.bounce
                elif prev_y<=cy-hy-r+1e-5:
                    b.y=cy-hy-r;b.vy=-abs(b.vy)*cfg.bounce
                elif prev_y>=cy+hy+r-1e-5:
                    b.y=cy+hy+r;b.vy=abs(b.vy)*cfg.bounce
                elif abs(dx)>abs(dy) and abs(dx)>1e-9:
                    b.x=nx+(r if dx>0 else -r);b.vx=-b.vx*cfg.bounce
                elif abs(dy)>1e-9:
                    b.y=ny+(r if dy>0 else -r);b.vy=-b.vy*cfg.bounce
                else:
                    b.x=cx+hx+r;b.vx=abs(b.vx)*cfg.bounce
        # Approximate sphere/sphere contacts for all bounded moving props.
        for i,a in enumerate(self.bodies):
            if a.broken:continue
            for j in range(i+1,len(self.bodies)):
                b=self.bodies[j]
                if b.broken:continue
                dx,dy,dz=b.x-a.x,b.y-a.y,b.z-a.z
                d2=dx*dx+dy*dy+dz*dz
                radius=.73
                if d2>=radius*radius:continue
                d=sqrt(d2)
                nx,ny,nz=(dx/d,dy/d,dz/d) if d>1e-8 else (1.,0.,0.)
                overlap=radius-d
                ca,cb=self.settings.bodies[i],self.settings.bodies[j]
                inv_a,inv_b=1./ca.mass,1./cb.mass
                wa=inv_a/(inv_a+inv_b);wb=1.-wa
                a.x-=nx*overlap*wa;a.y-=ny*overlap*wa;a.z-=nz*overlap*wa
                b.x+=nx*overlap*wb;b.y+=ny*overlap*wb;b.z+=nz*overlap*wb
                relative=(b.vx-a.vx)*nx+(b.vy-a.vy)*ny+(b.vz-a.vz)*nz
                if relative<0:
                    impulse=-(1.+min(ca.bounce,cb.bounce))*relative/(inv_a+inv_b)
                    a.vx-=impulse*inv_a*nx;a.vy-=impulse*inv_a*ny;a.vz-=impulse*inv_a*nz
                    b.vx+=impulse*inv_b*nx;b.vy+=impulse*inv_b*ny;b.vz+=impulse*inv_b*nz

    def snapshot(self):
        return [{'x':b.x,'y':b.y,'z':b.z,'vx':b.vx,'vy':b.vy,'vz':b.vz,'broken':b.broken}
                for b in self.bodies]

    def validated_snapshot(self, data):
        """Validate all guest-visible physics states BEFORE changing the world."""
        if not isinstance(data,list) or len(data)!=len(self.bodies):
            raise ValueError('Invalid network physics count')
        parsed=[]
        limit=max(self.width,self.height)*self.tile+2.
        for item in data:
            if not isinstance(item,dict) or set(item)!={'x','y','z','vx','vy','vz','broken'}:
                raise ValueError('Invalid network physics body')
            coords=[finite_number(item[k],-limit,limit,k) for k in ('x','y')]
            z=finite_number(item['z'],0.,20.,'z')
            vel=[finite_number(item[k],-26.,26.,k) for k in ('vx','vy','vz')]
            if type(item['broken']) is not bool:
                raise ValueError('Invalid broken flag')
            parsed.append(BodyState(*coords,z,*vel,item['broken']))
        return parsed

    def apply_validated_snapshot(self, states):
        self.bodies=states


def ballistic_arc(origin, target, progress, duration=.4, gravity=60.):
    """Exact launch-to-landing trajectory for the existing timed paint grenade.

    A decorative projectile follows constant-acceleration vertical motion;
    landing cell, fuse, capture and damage remain authoritative in Match.
    """
    progress=finite_number(progress,0.,1.,'flight progress')
    duration=finite_number(duration,.05,2.,'flight duration')
    gravity=finite_number(gravity,1.,100.,'projectile gravity')
    if len(origin)!=3 or len(target)!=3:
        raise ValueError('Invalid projectile endpoints')
    for value in (*origin,*target):
        finite_number(value,-500.,500.,'projectile coordinate')
    time=progress*duration
    velocity=(target[2]-origin[2]+.5*gravity*duration*duration)/duration
    return (origin[0]+(target[0]-origin[0])*progress,
            origin[1]+(target[1]-origin[1])*progress,
            origin[2]+velocity*time-.5*gravity*time*time)
