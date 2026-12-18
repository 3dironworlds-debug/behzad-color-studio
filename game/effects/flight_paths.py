"""Renderer-independent cinematic paths. Authoritative collision remains in Match.

All paths finish at the exact host-selected tile. Finite, smooth cubic Bezier
control points provide an ascent, a cruise arc and a steeper terminal dive.
No graphics library, frame timing or mutable random state is needed.
"""
from __future__ import annotations
from math import sqrt, isfinite


def _bezier(p0, p1, p2, p3, t):
    s = 1.0-t
    return tuple(s*s*s*p0[i] + 3*s*s*t*p1[i] + 3*s*t*t*p2[i] + t*t*t*p3[i] for i in range(3))


def _tangent(p0, p1, p2, p3, t):
    s = 1.0-t
    return tuple(3*s*s*(p1[i]-p0[i]) + 6*s*t*(p2[i]-p1[i]) +
                 3*t*t*(p3[i]-p2[i]) for i in range(3))


def missile_flight(target_x, target_y, progress, side=1):
    """World-space (position, unit heading) for a right-way-up Z-nosed rocket.

    Two mirrored launch corridors keep both teams visually distinct. The
    terminal tangent points down toward the painted tile, never away from it.
    """
    if not all(isfinite(float(v)) for v in (target_x,target_y,progress)):
        raise ValueError('Missile flight requires finite coordinates')
    t = max(0.,min(1.,float(progress)))
    side = 1 if side>=0 else -1
    x,y = float(target_x),float(target_y)
    p0=(x-10.0*side,y-4.2,3.0)
    p1=(x-8.5*side,y-3.0,16.0)
    p2=(x-2.1*side,y-1.0,17.5)
    p3=(x,y,0.73)
    pos=_bezier(p0,p1,p2,p3,t)
    slope=_tangent(p0,p1,p2,p3,t)
    magnitude=sqrt(sum(v*v for v in slope))
    direction=tuple(v/magnitude for v in slope) if magnitude>1e-8 else (0.,0.,-1.)
    return pos,direction


def jet_flight(target_x,target_y,progress,distance,height,index=0):
    """Fuselage is authored nose-first along local +X, so fly along world +X."""
    if not all(isfinite(float(v)) for v in (target_x,target_y,progress,distance,height)):
        raise ValueError('Jet flight requires finite coordinates')
    t=max(0.,min(1.,float(progress)))
    # Arrive directly over the host-resolved impact tile at t=1.
    return (float(target_x)-float(distance)*(1-t),float(target_y),
            float(height)+float(index)*.72 + .38*(1-(2*t-1)**2)),(1.,0.,0.)
