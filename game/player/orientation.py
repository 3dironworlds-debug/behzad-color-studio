"""Facing direction helpers shared by runtime and regression tests.

Panda3D heading=0 points a conventional character's +Y axis forward,
while our procedural robot's face, eyes and feet were modeled along -Y.
Keep the simulation/network heading intact; correct only the visual mesh.
"""
from __future__ import annotations

MODEL_FORWARD_OFFSET_DEG = 180.0


def model_heading(simulation_heading: float) -> float:
    """Turn a +Y-forward gameplay heading into the robot's -Y-front pose."""
    return (simulation_heading + MODEL_FORWARD_OFFSET_DEG) % 360.0


def glb_visual_heading(simulation_heading: float, forward_offset: float) -> float:
    """GLB-specific mount heading. The authored models face local -Y.

    Simulation uses Panda's heading convention, where +Y is heading zero,
    and gameplay heading -90 points toward +X.  Asset rotation changes ONLY
    mesh presentation, not physics, moves, ownership or LAN snapshots.
    """
    return (simulation_heading + forward_offset) % 360.0
