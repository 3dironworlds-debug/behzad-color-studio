"""Optional actual Panda3D screenshots: menu, sample lobby and arena.

Run with the real graphics runtime and drivers. No simulated images.
Capture only the game's framebuffer; leave player preferences untouched.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from game.ui.language import set_language
from game.core.visual_check import capture_framebuffer, capture_and_check_arena

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('menu', 'lobby', 'arena')
LANGUAGES = ('en', 'fa')
MARKER = '\n## Live 3D game captures\n'


def capture(language, folder):
    set_language(language)
    from game.app import BehzadColorTerritory
    from PIL import ImageStat
    app = BehzadColorTerritory(level_path=ROOT / 'levels' / 'island01.json')
    try:
        def snap(name):
            for _ in range(3):
                app.graphicsEngine.renderFrame()
            image = capture_framebuffer(app)
            if max(ImageStat.Stat(image).stddev) < 8:
                raise RuntimeError(f'Blank framebuffer: {name}')
            image.save(folder / f'game-{name}-{language}.png')
        app.ui.build_menu()
        snap('menu')
        app.show_lobby()
        snap('lobby')
        app.begin_match()
        capture_and_check_arena(app, folder / f'game-arena-{language}.png')
    finally:
        app.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('language', choices=(*LANGUAGES, 'both'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.output is not None:
        if args.language == 'both':
            parser.error('--output requires one language')
        args.output.mkdir(parents=True, exist_ok=True)
        capture(args.language, args.output)
        return
    if args.language != 'both':
        parser.error('Use both to publish a complete gallery.')
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix='bct-game-capture-') as working:
        folder = Path(working)
        for lang in LANGUAGES:
            subprocess.run([sys.executable, '-m', 'tools.capture_game_screenshots',
                            lang, '--output', str(folder)], cwd=ROOT, check=True, timeout=180)
        paths = [folder / f'game-{name}-{lang}.png' for name in NAMES for lang in LANGUAGES]
        for path in paths:
            with Image.open(path) as image:
                image.verify()
        target = ROOT / 'assets' / 'screenshots'
        target.mkdir(exist_ok=True)
        for path in paths:
            (target / path.name).write_bytes(path.read_bytes())
        gallery = ROOT / 'doc' / 'SCREENSHOTS.md'
        text = gallery.read_text(encoding='utf-8').split(MARKER)[0].rstrip()
        section = ['Actual Panda3D framebuffer captures from the bundled example, not illustrations.',
                   'These images do not certify every GPU, gameplay rule or multiplayer scenario.']
        for name in NAMES:
            section.append(f'### {name.title()}')
            for lang in LANGUAGES:
                section.append(f'![{name} — {lang}](../assets/screenshots/game-{name}-{lang}.png)')
        with gallery.open('w', encoding='utf-8', newline='\n') as stream:
            stream.write(text + '\n' + MARKER + '\n' + '\n\n'.join(section) + '\n')
    print('Six actual Panda3D screenshots captured and gallery updated.')


if __name__ == '__main__':
    main()
