#!/usr/bin/env python3
"""
Build Flash from Sofia Sans (Sofia/) into dist/ as TTF, WOFF and WOFF2.

Usage: python3 scripts/build_flash.py [--release TAG] [--out DIR] [--straight]

Flash is the Katabatic heading face. The glyph changes are in flash_cut.py. This
script then scales the font to Winter's cap height, adopts Winter's vertical
metrics so the two share line boxes, strips hinting that no longer fits, rebuilds
HVAR and renames the family. Winter must be built first (dist/WinterVariable.ttf).

--straight: also square the flared stem feet, as the alternate "Sofia Straight"
Needs fontTools and brotli.
"""

import argparse
import sys
import tempfile
from pathlib import Path

# isolated mode leaves the script folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fontTools.pens.boundsPen import BoundsPen  # noqa: E402
from fontTools.ttLib import TTFont, newTable  # noqa: E402
from fontTools.ttLib.scaleUpem import scale_upem  # noqa: E402
from fontTools.ttLib.tables import otTables  # noqa: E402
from fontTools.ttLib.tables.ttProgram import Program  # noqa: E402
from fontTools.varLib import builder  # noqa: E402
from fontTools.varLib.instancer import instantiateVariableFont  # noqa: E402
from fontTools.varLib.varStore import OnlineVarStoreBuilder  # noqa: E402

import flash_cut  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'Sofia' / 'SofiaSans[wght].ttf'
WINTER = ROOT / 'dist' / 'WinterVariable.ttf'
DIST = ROOT / 'dist'
VENDOR = 'modified by Katabatic Weather'
VERSION = '1.000'


def top_of(font, char):
    """Height of a glyph at the default instance, in font units."""
    glyphs = font.getGlyphSet()
    pen = BoundsPen(glyphs)
    glyphs[font.getBestCmap()[ord(char)]].draw(pen)
    return pen.bounds[3]


def winter_metrics(path=WINTER):
    """Winter's cap height, ascent and descent, in em units."""
    font = TTFont(path)
    upm = font['head'].unitsPerEm
    hhea = font['hhea']
    return {'cap': top_of(font, 'H') / upm, 'ascent': hhea.ascent / upm, 'descent': -hhea.descent / upm}


def strip_hinting(font):
    """Drop TrueType hinting, which no longer fits edited or rescaled outlines."""
    for tag in ('fpgm', 'prep', 'cvt ', 'cvar', 'hdmx', 'LTSH', 'VDMX'):
        if tag in font:
            del font[tag]
    glyf = font['glyf']
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        if glyph.isComposite() or glyph.numberOfContours > 0:
            glyph.program = Program()
            glyph.program.fromBytecode(b'')
            if glyph.isComposite():
                for component in glyph.components:
                    component.flags &= ~0x0100    # WE_HAVE_INSTRUCTIONS
                del glyph.program
    gasp = font['gasp'] = newTable('gasp')
    gasp.version = 1
    gasp.gaspRange = {0xFFFF: 0x000F}


def extremes(font):
    """Highest and lowest outline points across the whole weight axis."""
    axis = font['fvar'].axes[0]
    tops, bottoms = [], []
    for weight in (axis.minValue, axis.defaultValue, axis.maxValue):
        static = instantiateVariableFont(font, {axis.axisTag: weight})
        glyf = static['glyf']
        for name in static.getGlyphOrder():
            glyph = glyf[name]
            glyph.recalcBounds(glyf)
            tops.append(getattr(glyph, 'yMax', 0))
            bottoms.append(getattr(glyph, 'yMin', 0))
    return max(tops), min(bottoms)


def match_winter(font, winter):
    """Scale to Winter's cap height and adopt its ascent and descent."""
    upm = font['head'].unitsPerEm
    scale = winter['cap'] / (top_of(font, 'H') / upm)
    # relabel the em, then rescale every coordinate back to the original em
    font['head'].unitsPerEm = round(upm / scale)
    scale_upem(font, upm)

    ascent, descent = round(winter['ascent'] * upm), round(winter['descent'] * upm)
    hhea, os2 = font['hhea'], font['OS/2']
    hhea.ascent, hhea.descent, hhea.lineGap = ascent, -descent, 0
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = ascent, -descent, 0
    # Windows clips to these, so they cover the heaviest weight, not just the default
    top, bottom = extremes(font)
    os2.usWinAscent, os2.usWinDescent = max(ascent, top), max(descent, -bottom)
    os2.version = max(os2.version, 4)
    os2.fsSelection |= 1 << 7    # USE_TYPO_METRICS
    if 'MVAR' in font:
        del font['MVAR']


def add_hvar(font):
    """Rebuild advance width variations from the gvar phantom points."""
    gvar = font['gvar']
    order = font.getGlyphOrder()
    store = OnlineVarStoreBuilder([axis.axisTag for axis in font['fvar'].axes])
    indices = []
    for name in order:
        variations = gvar.variations.get(name, [])
        deltas = [0]
        for variation in variations:
            left, right = variation.coordinates[-4], variation.coordinates[-3]
            deltas.append((right[0] if right else 0) - (left[0] if left else 0))
        store.setSupports([{}] + [variation.axes for variation in variations])
        indices.append(store.storeDeltas(deltas))
    var_store = store.finish()
    moved = var_store.optimize()

    hvar = font['HVAR'] = newTable('HVAR')
    hvar.table = otTables.HVAR()
    hvar.table.Version = 0x00010000
    hvar.table.VarStore = var_store
    hvar.table.AdvWidthMap = builder.buildVarIdxMap([moved[i] for i in indices], order)
    hvar.table.LsbMap = hvar.table.RsbMap = None


def rename(font, family, release=None):
    """Give the cut its own family name; the copyright and license records stay."""
    postscript = family.replace(' ', '')
    version = f'Version {VERSION}' + (f';assets {release}' if release else '')
    values = {
        1: family,
        3: f'{VERSION};KB;{postscript}-Regular',
        4: f'{family} Regular',
        5: version,
        6: f'{postscript}-Regular',
        25: postscript,
    }
    for record in font['name'].names:
        if record.nameID in values:
            record.string = values[record.nameID]
        elif record.nameID == 9 and VENDOR not in record.toUnicode():
            record.string = f'{record.toUnicode()}, {VENDOR}'


def build(stem, family, straight=False, out=DIST, release=None, source=SOURCE, winter=WINTER):
    """Build one cut and save it as TTF, WOFF and WOFF2. Returns the TTF path."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    metrics = winter_metrics(winter)
    with tempfile.TemporaryDirectory() as work:
        raw = Path(work) / 'raw.ttf'
        flash_cut.build(source, raw, straight=straight)
        font = TTFont(raw, lazy=False)
        font.ensureDecompiled()
        strip_hinting(font)
        match_winter(font, metrics)
        add_hvar(font)
        rename(font, family, release)
        for flavor, suffix in ((None, 'ttf'), ('woff', 'woff'), ('woff2', 'woff2')):
            font.flavor = flavor
            font.save(out / f'{stem}.{suffix}')
    return out / f'{stem}.ttf'


def main():
    parser = argparse.ArgumentParser(description='Build Flash from Sofia Sans')
    parser.add_argument('--release', metavar='TAG', help='assets release label for the version string, e.g. v5.0.3')
    parser.add_argument('--out', default=str(DIST), help='output directory (default: dist)')
    parser.add_argument('--straight', action='store_true', help='build the Sofia Straight alternate instead')
    args = parser.parse_args()
    if not WINTER.exists():
        sys.exit(f'{WINTER} is missing; run scripts/build_winter.sh first')
    stem, family = ('SofiaStraightVariable', 'Sofia Straight') if args.straight else ('FlashVariable', 'Flash')
    path = build(stem, family, args.straight, args.out, args.release)
    sizes = ', '.join(f'{s} {path.with_suffix("." + s).stat().st_size // 1024} KB' for s in ('ttf', 'woff', 'woff2'))
    print(f'{family}: {sizes}')


if __name__ == '__main__':
    main()
