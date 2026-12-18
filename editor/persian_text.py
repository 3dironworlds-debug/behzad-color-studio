"""Stable Persian/Arabic UI shaping for Pillow's BASIC font layout.

The packaged Windows build must not rely on an optional libraqm/FriBiDi DLL.
Only the *display glyph sequence* is transformed; text saved in projects stays
normal Unicode logical order. This is a small dependency-free renderer for
short single-line RTL UI labels, not an implementation of Unicode UAX #9.
"""
from __future__ import annotations
import unicodedata as ud

_FORM_TAGS = ('isolated', 'final', 'initial', 'medial')


def _presentation_forms():
    forms = {}
    for number in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFF00)):
        char = chr(number)
        decomposition = ud.decomposition(char).split()
        if (len(decomposition) == 2 and decomposition[0].startswith('<')
                and decomposition[0][1:-1] in _FORM_TAGS):
            base = chr(int(decomposition[1], 16))
            forms.setdefault(base, {})[decomposition[0][1:-1]] = char
    return forms


FORMS = _presentation_forms()
JOIN_CONTROL = {'\u200c', '\u200d'}
LAM_ALEF = {
    '\u0622': ('\ufef5','\ufef6'), # maddah
    '\u0623': ('\ufef7','\ufef8'), # hamza above
    '\u0625': ('\ufef9','\ufefa'), # hamza below
    '\u0627': ('\ufefb','\ufefc'), # plain alef
}
MIRROR = str.maketrans('()[]{}<>«»', ')(][}{><»«')


def _joins(a: str, b: str) -> bool:
    """a precedes b in logical Arabic text: connect a's left to b's right."""
    return ('initial' in FORMS.get(a, {})
            and 'final' in FORMS.get(b, {}))


def _shape(text: str) -> str:
    # Map every letter to the correct joining form, preserving ZWNJ boundaries.
    chars = list(text)
    result = []
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch in JOIN_CONTROL:
            i += 1
            continue
        prev = chars[i-1] if i > 0 else ''
        nxt = chars[i+1] if i+1 < len(chars) else ''
        prev_connected = _joins(prev, ch)
        next_connected = _joins(ch, nxt)
        if ch == '\u0644' and nxt in LAM_ALEF:
            # The lam-alef ligature is necessary in BASIC glyph layout.
            result.append(LAM_ALEF[nxt][1 if prev_connected else 0])
            i += 2
            continue
        form = ('medial' if prev_connected and next_connected
                else 'final' if prev_connected
                else 'initial' if next_connected else 'isolated')
        result.append(FORMS.get(ch, {}).get(form, ch))
        i += 1
    return ''.join(result)


def _strong_dir(ch: str) -> str | None:
    category = ud.bidirectional(ch)
    if category in ('R', 'AL'):
        return 'R'
    if category in ('L', 'EN', 'AN'):
        return 'L'
    return None


def _visual_line(line: str) -> str:
    if not any(_strong_dir(c) == 'R' for c in line):
        return line
    shaped = _shape(line)
    # Treat combining accents as part of the preceding glyph.
    units = []
    for ch in shaped:
        if ud.combining(ch) and units:
            units[-1] += ch
        else:
            units.append(ch)
    dirs = [_strong_dir(s[0]) for s in units]
    for index, d in enumerate(dirs):
        if d is not None:
            continue
        before = next((v for v in dirs[:index][::-1] if v), None)
        after = next((v for v in dirs[index+1:] if v), None)
        dirs[index] = before if before == after and before else 'R'
    # Reverse RTL runs, not the characters of embedded English/numbers.
    runs = []
    for glyph, direction in zip(units, dirs):
        if not runs or runs[-1][0] != direction:
            runs.append((direction, [glyph]))
        else:
            runs[-1][1].append(glyph)
    fragments = []
    for direction, glyphs in reversed(runs):
        if direction == 'R':
            fragments.append(''.join(s.translate(MIRROR) for s in reversed(glyphs)))
        else:
            fragments.append(''.join(glyphs))
    return ''.join(fragments)


def display_text(text: str) -> str:
    """Visual-order glyphs for PIL BASIC. Do not feed this to an RAQM font."""
    return '\n'.join(_visual_line(line) for line in str(text).split('\n'))
