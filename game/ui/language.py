"""Presentation-only language selection, inherited by child processes.
Persian is the original default. Select English before constructing a UI.
"""
from __future__ import annotations
import os
import re
from game.ui.english_catalog import ENGLISH

ENV = 'BCT_LANGUAGE'

def language():
    return 'en' if os.environ.get(ENV, '').lower() == 'en' else 'fa'

def set_language(value):
    if value not in ('fa', 'en'):
        raise ValueError('Language must be fa or en')
    os.environ[ENV] = value

_FIELDS = re.compile(r'\{(\d+)\}')

def _compile_template(key, value):
    parts = _FIELDS.split(key)
    names = parts[1::2]
    pattern = ''.join(re.escape(part) if i % 2 == 0 else '(?P<f' + part + '>.*?)'
                      for i, part in enumerate(parts))
    return re.compile(pattern, re.DOTALL), value, names

_TEMPLATES = tuple(_compile_template(k,ENGLISH[k]) for k in sorted(
    (key for key in ENGLISH if _FIELDS.search(key)),
    key=lambda key: len(_FIELDS.sub("", key)), reverse=True))
# Match the longest original phrase first. Never run replacement on generated English.
# This also handles original code that concatenates localized captions with numbers.
_PHRASES = re.compile('|'.join(re.escape(k) for k in sorted((s for s in ENGLISH if not _FIELDS.search(s)), key=len, reverse=True)))
_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')

def _english(text):
    if text in ENGLISH and not _FIELDS.search(text):
        return ENGLISH[text]
    for pattern, output, fields in _TEMPLATES:
        match = pattern.fullmatch(text)
        if match:
            return _FIELDS.sub(lambda m: _english(match.group('f'+m.group(1))), output)
    return _PHRASES.sub(lambda m: ENGLISH[m.group()], text).translate(_DIGITS)

def tr(value):
    """Translate a display value; callers must not use this for saved map data."""
    if not isinstance(value, str) or language() == 'fa':
        return value
    if not re.search('[\u0600-\u06ff]', value):
        return value
    return _english(value)

def localized_ui_parts(parts):
    """Only text-bearing static UI assets have an English variant."""
    if language() == 'en' and len(parts) == 2 and parts[0] == 'ui':
        name = parts[1]
        if name.startswith(('btn_', 'panel_', 'text_')) or name in ('about.png', 'help.png'):
            return ('ui', 'en', name)
    return tuple(parts)
