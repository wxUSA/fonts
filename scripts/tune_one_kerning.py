#!/usr/bin/env python3
"""
Measure kerning before Winter's 1 and print KERN_ADJUSTMENTS for process_fonts.py.

Usage: python3 tune_one_kerning.py WINTER_DIR

At each master, the gap from each left glyph to the 1 is matched to its gap
before the 2, which has the same flat foot on the baseline. Gaps are between
outline bounding boxes, as shaped by HarfBuzz. The printed values add what is
measured to the current KERN_ADJUSTMENTS, so build, tune, paste and rebuild
until every change reads zero. Needs hb-shape (harfbuzz utils).
"""

import subprocess
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

LEFT = {'period': '.', 'comma': ',', 'ellipsis': '…', 'A': 'A', 'backslash': '\\'}
REFERENCE = ('one', '1', 'two', '2')
LOCATIONS = [(o, w) for o in (14, 32) for w in (100, 400, 900)]
STEMS = {'WinterVariable': 'InterVariable', 'WinterVariable-Italic': 'InterVariable-Italic'}


def gap(path, font, text, opsz, wght):
    """Space between the first two glyphs' bounding boxes, in font units."""
    out = subprocess.run(['hb-shape', f'--variations=opsz={opsz},wght={wght}', '--no-clusters', str(path), f'--text={text}'],
                         capture_output=True, text=True, check=True).stdout.strip().strip('[]')
    glyphs = font.getGlyphSet(location={'opsz': opsz, 'wght': wght}, normalized=False)
    x, boxes = 0, []
    for item in out.split('|')[:2]:
        name, _, rest = item.partition('+')
        name, _, offset = name.partition('@')
        dx = int(offset.split(',')[0]) if offset else 0
        pen = BoundsPen(glyphs)
        glyphs[name].draw(pen)
        boxes.append((x + dx + pen.bounds[0], x + dx + pen.bounds[2]))
        x += int(rest)
    return boxes[1][0] - boxes[0][1]


def tune(folder):
    from process_fonts import KERN_ADJUSTMENTS
    print('KERN_ADJUSTMENTS = {')
    for stem, source in STEMS.items():
        path = Path(folder) / f'{stem}.ttf'
        font = TTFont(path)
        current = KERN_ADJUSTMENTS.get(source, {})
        print(f"    '{source}': {{")
        for name, char in LEFT.items():
            values, notes = {}, []
            for opsz, wght in LOCATIONS:
                one = gap(path, font, char + REFERENCE[1], opsz, wght)
                two = gap(path, font, char + REFERENCE[3], opsz, wght)
                before = current.get((name, 'one'), {}).get((opsz, wght), 0)
                values[(opsz, wght)] = before + round(two - one)
                notes.append(f'{opsz}/{wght} {one:.0f}->{two:.0f}')
            print(f"        # {char}1 gap now vs {char}2: {', '.join(notes)}")
            print(f"        ('{name}', 'one'): {values},")
        print('    },')
    print('}')


if __name__ == '__main__':
    tune(sys.argv[1])
