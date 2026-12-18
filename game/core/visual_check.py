"""Runtime QA for the Windows build: verify a real rendered arena, not just objects.

Pillow is already a runtime dependency; Panda3D is imported only by the caller.
"""
from __future__ import annotations
from pathlib import Path


def arena_pixel_coverage(image) -> float:
    """Approximate the visibly rendered share of the gameplay viewport.

    Ignore score panels and lower controls.  A nearly single-color screenshot
    indicates an absent/hidden 3D world, as observed in the R4 Windows report.
    """
    from PIL import Image
    rgb = image.convert('RGB')
    w, h = rgb.size
    center = rgb.crop((int(w*.15), int(h*.23), int(w*.85), int(h*.82)))
    center = center.resize((90, 60), Image.Resampling.BILINEAR)
    bg = (24, 33, 69)  # game/app.py setBackgroundColor(.095, .13, .27)
    raw = center.tobytes()
    painted = sum(
        1 for offset in range(0, len(raw), 3)
        if max(abs(raw[offset+i] - bg[i]) for i in range(3)) > 24
    )
    return painted / (len(raw) // 3)


def capture_framebuffer(app):
    """Get a top-down RGB image of the actual Panda3D framebuffer."""
    from PIL import Image
    if app.win is None:
        raise AssertionError('Panda3D graphics window does not exist')
    texture=app.win.getScreenshot()
    if texture is None:
        raise AssertionError('GPU screenshot unavailable')
    width,height=texture.getXSize(),texture.getYSize()
    if width<100 or height<100:
        raise AssertionError(f'Invalid GPU screenshot size: {width}x{height}')
    pixels=bytes(texture.getRamImageAs('RGB'))
    if len(pixels)!=width*height*3:
        raise AssertionError('Invalid GPU screenshot image byte count')
    return Image.frombytes('RGB',(width,height),pixels).transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def white_ocean_detected(image) -> bool:
    """Regression for the all-white ocean from the user's Windows screenshot.

    The game smoke view has open ocean at both lateral midpoints and beneath
    the arena.  We deliberately examine these fixed open-water patches rather
    than the whole screenshot: the colored game board previously made the
    general '3D coverage' check pass even with white water everywhere.
    """
    rgb=image.convert('RGB')
    width,height=rgb.size
    probes=((.10,.52),(.90,.52),(.50,.83))
    white=0
    for rel_x,rel_y in probes:
        x=int(width*rel_x);y=int(height*rel_y)
        pixel=rgb.getpixel((x,y))
        if all(channel>=244 for channel in pixel):
            white+=1
    return white>=2


def capture_and_check_arena(app, destination: Path) -> float:
    """Render two completed frames, capture with Panda3D, decode via Pillow.

    Raise rather than publishing a broken EXE if scene is virtually blank.
    Always retain the captured PNG for diagnostics on the Windows system.
    """
    from PIL import Image
    if app.win is None:
        raise AssertionError('Panda3D graphics window does not exist')
    app.graphicsEngine.renderFrame()
    app.graphicsEngine.renderFrame()
    image=capture_framebuffer(app)
    # Shader.make may return a Shader before the graphics driver compiles it.
    # In 0.5.0, a reserved GLSL keyword caused the surrounding ocean to draw
    # WHITE, despite the general arena coverage check passing.
    water=getattr(getattr(app.world,'environment',None),'water',None)
    if water is not None and water.enabled and white_ocean_detected(image):
        if not water.force_cpu_fallback(
                'GPU visual smoke test found an all-white ocean'):
            raise AssertionError('Ocean surface appears completely white; not a usable build')
        for _ in range(3):
            app.graphicsEngine.renderFrame()
        image=capture_framebuffer(app)
    if water is not None and water.enabled and white_ocean_detected(image):
        raise AssertionError('Ocean still white after fallback to CPU water')
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, format='PNG')
    coverage = arena_pixel_coverage(image)
    if coverage < .16:
        raise AssertionError(
            f'Game world appears empty: 3D scene coverage {coverage:.1%}; '
            f'please inspect {destination}')
    return coverage
