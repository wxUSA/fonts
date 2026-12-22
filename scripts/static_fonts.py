#!/usr/bin/env python3
"""
Cut static TTFs from the brand variable fonts, one file per named instance.

Usage: python3 -I scripts/static_fonts.py [OUT_DIR]

OUT_DIR: (optional) output folder, default dist/static.
Reads the built variable TTFs in dist/, so run the Winter and Flash builds first.
Family names drop "Variable" so the files install as Flash and Winter, with
Regular, Italic, Bold and Bold Italic linked for office apps. Winter is pinned
at its 14 pt optical size, the text cut. Install on Linux by copying the folder
to ~/.local/share/fonts/ and running fc-cache -f.
"""

import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'dist'
SOURCES = ['FlashVariable.ttf', 'WinterVariable.ttf', 'WinterVariable-Italic.ttf']


def set_names(font, family, style):
    """Write name records and style bits for one static face."""
    italic = 'Italic' in style
    weight = style.replace('Italic', '').strip() or 'Regular'
    bold = weight == 'Bold'
    ribbi = weight in ('Regular', 'Bold')
    ps = f'{family}-{style.replace(" ", "")}'
    full = f'{family} {style}'
    version = font['name'].getDebugName(5) or 'Version 1.000'
    name = font['name']
    for nid in (1, 2, 3, 4, 6, 16, 17, 21, 22, 25):
        name.removeNames(nameID=nid)
    records = {
        1: family if ribbi else f'{family} {weight}',
        2: style if ribbi else ('Italic' if italic else 'Regular'),
        3: f'{ps};{version}',
        4: full,
        6: ps,
    }
    if not ribbi:
        records[16] = family
        records[17] = style
    for nid, text in records.items():
        name.setName(text, nid, 3, 1, 0x409)
        name.setName(text, nid, 1, 0, 0)
    os2 = font['OS/2']
    os2.fsSelection &= ~0b1100001
    os2.fsSelection |= (1 if italic else 0) | (0b100000 if bold else 0)
    if not italic and not bold:
        os2.fsSelection |= 0b1000000
    font['head'].macStyle = (1 if bold else 0) | (2 if italic else 0)
    if 'STAT' in font:
        del font['STAT']
    return ps


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'dist' / 'static'
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for src in SOURCES:
        names = TTFont(SRC / src)['name']
        for inst in TTFont(SRC / src)['fvar'].instances:
            style = names.getDebugName(inst.subfamilyNameID)
            font = TTFont(SRC / src)
            font.flavor = None
            static = instantiateVariableFont(font, dict(inst.coordinates))
            family = 'Flash' if src.startswith('Flash') else 'Winter'
            ps = set_names(static, family, style)
            static.save(out / f'{ps}.ttf')
            print(f'{ps}.ttf  ({style})')
            count += 1
    print(f'{count} fonts in {out}')


if __name__ == '__main__':
    main()
