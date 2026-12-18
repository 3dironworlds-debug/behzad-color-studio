"""Safe Panda3D mesh instancing with an independent transform per instance.

Attaching the *same* GeomNode directly to a single parent repeatedly does not
create additional children: Panda3D returns the existing child path.  A unique
transform is required for each object even when the underlying mesh is shared.
This module intentionally has no Panda3D import so this invariant is testable.
"""
from __future__ import annotations


def attach_mesh_instance(parent, geom):
    """Return a unique transform NodePath containing shared, immutable geometry.

    Callers may set position/scale/color on the returned wrapper independently.
    The mesh is attached once beneath the wrapper, and can safely be reused.
    """
    instance = parent.attachNewNode('mesh-instance')
    instance.attachNewNode(geom)
    return instance
