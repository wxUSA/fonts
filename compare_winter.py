#!/usr/bin/env python3
"""
Compare two Winter builds: what changed, and whether the 1's advance agrees everywhere.

Usage: python3 compare_winter.py OLD_DIR NEW_DIR

Reports glyphs whose outline, gvar, hmtx or HVAR mapping differ, changed tables,
and the 1's side bearings and advance (HVAR versus gvar) at the master locations.
"""

import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

LOCATIONS = [(o, w) for o in (14, 32) for w in (100, 400, 900)] + [(20, 600), (26, 250)]


def hvar_advance(font, name, location):
    """Advance width as browsers compute it, from hmtx plus HVAR."""
    from fontTools.varLib.models import normalizeLocation, piecewiseLinearMap
    axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in font['fvar'].axes}
    loc = normalizeLocation(location, axes)
    if 'avar' in font:
        for tag, mapping in font['avar'].segments.items():
            loc[tag] = piecewiseLinearMap(loc[tag], mapping)
    hvar = font['HVAR'].table
    index = hvar.AdvWidthMap.mapping[name]
    instancer = font['HVAR'].table.VarStore
    from fontTools.varLib.varStore import VarStoreInstancer
    delta = VarStoreInstancer(instancer, font['fvar'].axes, loc)[index]
    return font['hmtx'][name][0] + delta


def gvar_advance(font, name, location):
    """Advance width from gvar phantom points, as FreeType and instancers compute it."""
    from fontTools.varLib.models import normalizeLocation, piecewiseLinearMap, supportScalar
    axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in font['fvar'].axes}
    loc = normalizeLocation(location, axes)
    if 'avar' in font:
        for tag, mapping in font['avar'].segments.items():
            loc[tag] = piecewiseLinearMap(loc[tag], mapping)
    width = font['hmtx'][name][0]
    for variation in font['gvar'].variations.get(name, []):
        scalar = supportScalar(loc, variation.axes)
        left, right = variation.coordinates[-4], variation.coordinates[-3]
        width += scalar * ((right[0] if right else 0) - (left[0] if left else 0))
    return width


def report(old_dir, new_dir):
    for style in ('WinterVariable', 'WinterVariable-Italic'):
        old, new = TTFont(Path(old_dir) / f'{style}.ttf'), TTFont(Path(new_dir) / f'{style}.ttf')
        print(f'== {style}')
        changed = set()
        for name in old.getGlyphOrder():
            a, b = old['glyf'][name], new['glyf'][name]
            if a.compile(old['glyf']) != b.compile(new['glyf']) or old['hmtx'][name] != new['hmtx'][name]:
                changed.add(name)
            va, vb = old['gvar'].variations.get(name, []), new['gvar'].variations.get(name, [])
            if [(v.axes, v.coordinates) for v in va] != [(v.axes, v.coordinates) for v in vb]:
                changed.add(name)
            if old['HVAR'].table.AdvWidthMap.mapping[name] != new['HVAR'].table.AdvWidthMap.mapping[name]:
                changed.add(f'{name} (HVAR)')
        print('  glyphs changed:', sorted(changed))
        tables = [t for t in sorted(set(old.keys()) | set(new.keys()))
                  if t not in ('glyf', 'gvar', 'hmtx', 'HVAR', 'loca', 'GlyphOrder', 'head')
                  and old[t].compile(old) != new[t].compile(new)]
        print('  other tables changed:', tables)
        for label, font in (('old', old), ('new', new)):
            rows = []
            for opsz, wght in LOCATIONS:
                glyphs = font.getGlyphSet(location={'opsz': opsz, 'wght': wght}, normalized=False)
                pen = BoundsPen(glyphs)
                glyphs['one'].draw(pen)
                gvar_width = gvar_advance(font, 'one', {'opsz': opsz, 'wght': wght})
                html = hvar_advance(font, 'one', {'opsz': opsz, 'wght': wght})
                rows.append(f'{opsz}/{wght}: adv {html:.0f}' + ('' if abs(html - gvar_width) < 1 else f' (gvar {gvar_width:.0f})')
                            + f' L{pen.bounds[0]:.0f} R{html - pen.bounds[2]:.0f}')
            print(f'  {label} one: ' + ' | '.join(rows))
        print('  version:', old['name'].getDebugName(5), '->', new['name'].getDebugName(5))


if __name__ == '__main__':
    report(*sys.argv[1:3])
