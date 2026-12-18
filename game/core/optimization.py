"""Hardware-local visual optimization, scene diagnostics and CPU/frame profiling.

LODs affect only static, noninteractive map decorations. They never modify
Match, physics, the network protocol, the team GLBs or capture tiles.
GPU utilization, VRAM usage and GPU render time are deliberately *not* inferred
from frame durations or CPU timings.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import json
import math
import uuid


@dataclass(frozen=True)
class OptimizationSettings:
    lod_enabled: bool = False  # Old releases preserve their exact visuals.
    lod_near_distance: float = 60.0
    profile_cpu: bool = True

    @classmethod
    def from_dict(cls, data):
        if data is None:
            data = {}
        if type(data) is not dict:
            raise ValueError('Optimization settings must be an object')
        defaults = cls()
        allowed = {'lod_enabled', 'lod_near_distance', 'profile_cpu'}
        if set(data) - allowed:
            raise ValueError('Unknown optimization option')
        for field in ('lod_enabled', 'profile_cpu'):
            if field in data and type(data[field]) is not bool:
                raise ValueError('Optimization toggle must be boolean: ' + field)
        distance = data.get('lod_near_distance', defaults.lod_near_distance)
        if type(distance) not in (int, float) or not math.isfinite(distance) or not 20 <= distance <= 220:
            raise ValueError('LOD distance must be a finite number from 20 to 220')
        return cls(data.get('lod_enabled', defaults.lod_enabled), float(distance),
                   data.get('profile_cpu', defaults.profile_cpu))

    def to_dict(self):
        return {'lod_enabled': self.lod_enabled, 'lod_near_distance': self.lod_near_distance,
                'profile_cpu': self.profile_cpu}


def save_optimization(path: str | Path, config: dict, settings: OptimizationSettings) -> Path:
    """Atomic on-disk config update preserving unrelated audio/graphics values."""
    target = Path(path)
    if type(config) is not dict or not isinstance(settings, OptimizationSettings):
        raise ValueError('Invalid game configuration')
    # Validate all changes *before* touching the target file.
    checked = OptimizationSettings.from_dict(settings.to_dict())
    updated = dict(config, optimization=checked.to_dict())
    content = json.dumps(updated, ensure_ascii=False, indent=2) + '\n'
    temp = target.with_name(target.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temp.open('x', encoding='utf-8') as stream:
            stream.write(content)
            stream.flush()
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


class CpuLoopSampler:
    """Actual Python game task wall time. Not entire CPU time or GPU time."""
    def __init__(self, limit=3600):
        if type(limit) is not int or not 60 <= limit <= 14400:
            raise ValueError('Invalid profile capacity')
        self._ms = deque(maxlen=limit)
        self.enabled = False

    def start(self):
        self._ms.clear()
        self.enabled = True

    def stop(self):
        self.enabled = False

    def add(self, seconds):
        if self.enabled and type(seconds) in (int,float) and math.isfinite(seconds) and 0 <= seconds <= 1:
            self._ms.append(seconds * 1000)

    def summary(self):
        data = sorted(self._ms)
        if not data:
            return {'samples': 0, 'mean_ms': None, 'p95_ms': None, 'max_ms': None}
        return {'samples': len(data), 'mean_ms': round(sum(data) / len(data), 3),
                'p95_ms': round(data[math.ceil(len(data)*.95)-1],3),
                'max_ms': round(data[-1],3)}


def _safe_driver_string(gsg, method):
    if gsg is None:
        return None
    fn = getattr(gsg, method, None)
    if not callable(fn):
        return None
    try:
        value = str(fn()).strip()
    except (RuntimeError, TypeError, ValueError, AttributeError):
        return None
    # Only fixed-size driver labels, never usernames, full filesystem paths etc.
    return value[:120] if value else None


def gpu_identity(app):
    """Actual renderer identity if a GSG exists; unavailable counters remain null."""
    window = getattr(app, 'win', None)
    try:
        gsg = window.getGsg() if window is not None else None
    except (RuntimeError, TypeError, AttributeError):
        gsg = None
    return {'renderer': _safe_driver_string(gsg, 'getDriverRenderer'),
            'vendor': _safe_driver_string(gsg, 'getDriverVendor'),
            'driver_version': _safe_driver_string(gsg, 'getDriverVersion'),
            'gpu_render_ms': None, 'gpu_utilization_percent': None,
            'vram_usage_mb': None,
            'note': 'GPU timing, utilization and VRAM consumption require external driver/vendor instrumentation; frame FPS is not GPU utilization.'}


def scene_geometry_summary(world):
    """Count actual Panda GeomNodes and triangles *on demand*, not each frame.

    Scene graph count is not a measurement of GPU draw calls. The proxy/near
    subgraphs of LODs may both be present in this structural count.
    """
    root = getattr(world,'root',None) if world is not None else None
    if root is None:
        return {'geom_nodes': None, 'triangles_in_scene_graph': None,
                'note': 'Scene not started'}
    nodes = root.findAllMatches('**/+GeomNode')
    count, triangles = 0, 0
    for node in nodes:
        count += 1
        geom_node = node.node()
        for i in range(geom_node.getNumGeoms()):
            geom = geom_node.getGeom(i)
            for j in range(geom.getNumPrimitives()):
                primitive = geom.getPrimitive(j)
                # getNumPrimitives reflects source geometry, not visible GPU work.
                triangles += int(primitive.getNumPrimitives())
    return {'geom_nodes':count, 'triangles_in_scene_graph':triangles,
            'note':'Scene graph geometry only; not measured draw calls or on-screen triangles'}


def runtime_diagnostics(app, cpu_sampler):
    return {'format':'BCT-DIAGNOSTICS-1', 'gpu':gpu_identity(app),
            'cpu_game_loop':cpu_sampler.summary(),
            'scene_geometry':scene_geometry_summary(getattr(app, 'world', None)),
            'optimization': OptimizationSettings.from_dict(
                getattr(app, 'game_settings',{}).get('optimization',{})).to_dict()}


def read_performance_report(path):
    """Read a recorded, finite FPS report for offline display. No invented samples."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if type(data) is not dict or data.get('format')!='BCT-FPS-1':
        raise ValueError('Only BCT-FPS-1 reports can be opened')
    if type(data.get('frames')) is not int or not 0 <= data['frames'] <= 14400:
        raise ValueError('Invalid measured frame count')
    for key in ('avg_fps','low_1pct_fps','p95_frame_ms','max_frame_ms'):
        value = data.get(key)
        if value is not None and (type(value) not in (int,float) or not math.isfinite(value) or value<=0):
            raise ValueError('Invalid measured value: '+key)
    if data['frames'] and any(data.get(k) is None for k in ('avg_fps','low_1pct_fps','p95_frame_ms')):
        raise ValueError('Incomplete recorded frame report')
    diag = data.get('diagnostics')
    if diag is not None and (type(diag) is not dict or diag.get('format')!='BCT-DIAGNOSTICS-1'):
        raise ValueError('Invalid diagnostic extension')
    return data
