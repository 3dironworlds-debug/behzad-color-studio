"""Stop streaming game audio deterministically before Panda3D tears down.

Safe to call on normal window close, an exception, or a failed smoke test.
"""
from __future__ import annotations


def stop_audio(music=None, effects=None, managers=()):
    """Best-effort, idempotent shutdown; never let audio errors block exit."""
    sounds = []
    if music is not None:
        sounds.append(music)
    sounds.extend(sound for sound in (effects or {}).values() if sound is not None)
    for sound in sounds:
        try:
            sound.stop()
        except Exception:
            pass
        try:
            sound.setLoop(False)
        except Exception:
            pass
    for manager in managers or ():
        if manager is None:
            continue
        try:
            manager.stopAllSounds()
        except Exception:
            pass


def silence_app(app):
    """Stop every sound and sound manager owned by this ShowBase instance."""
    managers = list(getattr(app, 'sfxManagerList', ()) or ())
    music_manager = getattr(app, 'musicManager', None)
    if music_manager is not None:
        managers.append(music_manager)
    stop_audio(getattr(app, 'music', None), getattr(app, 'effects', {}), managers)
