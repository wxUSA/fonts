"""
Glyph changes that turn Sofia Sans into Flash, applied to all three weight masters.

Used by build_flash.py, which then fits the metrics to Winter and names the font.

one-story g: the default; two-story on ss02, the original eared g on cv10
closed 4: the default; the open 4 stays available as cv02, as in Inter
slashed 0: new, available as the zero feature
crisp: every tiny corner radius becomes a sharp corner
straight: flared stem feet become straight (optional)

Sofia Sans is SIL OFL 1.1 with no Reserved Font Name.
"""

import copy
import math

from fontTools.otlLib import builder as otl
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates, flagOnCurve, flagOverlapSimple
from fontTools.ttLib.tables.ttProgram import Program
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.iup import iup_delta

RADIUS = 24     # longest leg of a corner radius, font units
FLARE = 34      # widest stem flare to straighten, font units
MAX_TURN = 125  # sharper turns are tips, not corner radii
FOURS = ('four', 'four.tf', 'four.dnom')
APEX_DROP = 0.07    # counter peak sits at least this far below the top, as a share of height


class Outline:
    """A simple glyph with its coordinates at the default and at each master."""

    def __init__(self, font, name):
        glyph = font['glyf'][name]
        coords, ends, flags = glyph.getCoordinates(font['glyf'])
        width, lsb = font['hmtx'][name]
        left = getattr(glyph, 'xMin', 0) - lsb
        phantom = [(left, 0), (left + width, 0), (0, 0), (0, 0)]
        base = [tuple(p) for p in coords] + phantom
        self.ends = list(ends)
        self.on = [f & flagOnCurve for f in flags]
        self.axes = []
        self.masters = [base]
        for variation in font['gvar'].variations.get(name, []):
            deltas = list(variation.coordinates)
            if None in deltas:
                deltas = iup_delta(deltas, base, self.ends)
            self.axes.append(variation.axes)
            self.masters.append([(x + dx, y + dy) for (x, y), (dx, dy) in zip(base, deltas)])

    def contours(self):
        start = 0
        for end in self.ends:
            yield list(range(start, end + 1))
            start = end + 1

    def write(self, font, name):
        """Store this outline under a glyph name, creating its variations."""
        base = self.masters[0]
        points = base[:-4]
        glyph = Glyph()
        glyph.numberOfContours = len(self.ends)
        glyph.endPtsOfContours = list(self.ends)
        glyph.coordinates = GlyphCoordinates([(round(x), round(y)) for x, y in points])
        glyph.flags = bytearray(flagOnCurve if on else 0 for on in self.on)
        glyph.flags[0] |= flagOverlapSimple
        glyph.program = Program()
        glyph.program.fromBytecode(b'')
        font['glyf'][name] = glyph
        glyph.recalcBounds(font['glyf'])
        left, right = base[-4][0], base[-3][0]
        font['hmtx'][name] = (round(right - left), round(glyph.xMin - left))
        font['gvar'].variations[name] = [
            TupleVariation(axes, [(round(x) - round(bx), round(y) - round(by))
                                  for (x, y), (bx, by) in zip(master, base)])
            for axes, master in zip(self.axes, self.masters[1:])
        ]


def corners(outline):
    """
    Find short curves that only soften a corner, with one or two control points.

    Turns past MAX_TURN are tips, such as a comma tail, and sharpening them would
    throw the point far outside the shape, as would any near-parallel master.
    """
    found = []
    base = outline.masters[0]
    for contour in outline.contours():
        size = len(contour)
        for i in range(size):
            for length in (3, 4):
                run = [contour[(i + n) % size] for n in range(length)]
                ends_on = outline.on[run[0]] and outline.on[run[-1]]
                if not ends_on or any(outline.on[p] for p in run[1:-1]):
                    continue
                legs = [(base[q][0] - base[p][0], base[q][1] - base[p][1]) for p, q in zip(run, run[1:])]
                sizes = [math.hypot(*leg) for leg in legs]
                if max(sizes) > RADIUS or min(sizes[0], sizes[-1]) == 0:
                    continue
                first, last = legs[0], legs[-1]
                cosine = (first[0] * last[0] + first[1] * last[1]) / (sizes[0] * sizes[-1])
                if not math.cos(math.radians(MAX_TURN)) < cosine < math.cos(math.radians(25)):
                    continue
                if all(reach(master, run) <= 1.5 * RADIUS for master in outline.masters):
                    found.append(tuple(run))
    return found


def sharp_point(master, run):
    """Where the corner would be with no radius."""
    if len(run) == 3:
        return master[run[1]]
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = (master[p] for p in run)
    cross = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
    if abs(cross) < 1e-6:
        return ((bx + cx) / 2, (by + cy) / 2)
    t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / cross
    return (ax + t * (bx - ax), ay + t * (by - ay))


def reach(master, run):
    """How far the sharp point lands from the farthest point it replaces."""
    x, y = sharp_point(master, run)
    return max(math.hypot(x - master[p][0], y - master[p][1]) for p in run)


def is_mark(font, name):
    """Accent marks keep their shapes; their tails read as radii but are not."""
    classes = font['GDEF'].table.GlyphClassDef.classDefs
    return classes.get(name) == 3 or name.startswith('caron.alt')


def crisp(outline, found):
    """Collapse each corner radius onto its sharp point."""
    for master in outline.masters:
        for run, point in [(run, sharp_point(master, run)) for run in found]:
            for p in run:
                master[p] = point


def straighten(outline, found):
    """Square off stems that flare just before a corner."""
    base = outline.masters[0]
    triple_at = {i: t for t in found for i in t}
    moves = []
    for contour in outline.contours():
        size = len(contour)
        for k in range(size):
            i, j = contour[k], contour[(k + 1) % size]
            if not (outline.on[i] and outline.on[j]):
                continue
            if abs(base[i][0] - base[j][0]) > 1 or abs(base[i][1] - base[j][1]) < 60:
                continue
            for start, step, end, other in ((k, -1, i, j), ((k + 1) % size, 1, j, i)):
                away = 1 if base[end][1] > base[other][1] else -1
                walked = []
                for n in range(1, 9):
                    p = contour[(start + step * n) % size]
                    if abs(base[p][0] - base[end][0]) > FLARE or (base[p][1] - base[end][1]) * away < -1:
                        break
                    if p in triple_at:
                        corner = triple_at[p]
                        if all(abs(base[q][0] - base[end][0]) <= FLARE for q in corner):
                            moves.append((end, walked + list(corner)))
                        break
                    walked.append(p)
    for master in outline.masters:
        for end, points in moves:
            for p in points:
                master[p] = (master[end][0], master[p][1])


def x_on(a, b, y):
    return a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])


def closed_four(outline, tabular=False):
    """
    Redraw an open four as a closed one, measured from each master.

    The counter must peak below the top of the figure. Where the diagonal would
    only meet the stem above that, as in thin weights, the stem moves left until
    they meet. The diagonal keeps its angle and an even width at every weight.
    """
    shift = 1 if len(outline.on) == 36 else 0
    regular = outline.masters[0]
    regular_overhang = max(x for x, _ in regular[:-4]) - regular[24 + shift][0]
    masters = []
    for m in outline.masters:
        diag_low, diag_high = m[9], m[10]
        inner_high, inner_low = m[15 + shift], m[16 + shift]
        stem_left = m[17 + shift][0]
        stem_right = m[24 + shift][0]
        body = m[:-4]
        left = min(x for x, _ in body)
        right = max(x for x, _ in body)
        base_y = min(y for _, y in body)
        top = m[12][1]
        bar_low, bar_high = m[3][1], inner_low[1]
        nudge = 0

        phantom = m[-4:]
        limit = top - APEX_DROP * (top - base_y)
        move = stem_left - x_on(inner_low, inner_high, limit)
        if move > 0:
            stem_left -= move
            stem_right -= move
            # keep the crossbar overhang of the regular weight
            overhang = min(right - (stem_right + move), regular_overhang)
            trim = right - (stem_right + overhang)
            right -= trim
            if tabular:
                nudge = trim / 2
            else:
                # proportional figures give the space back instead
                phantom = [phantom[0], (phantom[1][0] - trim, phantom[1][1]), *phantom[2:]]

        top_left = x_on(diag_low, diag_high, top)
        outer = [(stem_left, base_y), (stem_left, bar_low), (left, bar_low), (left, diag_low[1]),
                 (top_left, top), (stem_right, top), (stem_right, bar_high), (right, bar_high),
                 (right, bar_low), (stem_right, bar_low), (stem_right, base_y)]
        along = (stem_left - inner_low[0]) / (inner_high[0] - inner_low[0])
        apex = inner_low[1] + along * (inner_high[1] - inner_low[1])
        counter = [(x_on(inner_low, inner_high, bar_high), bar_high), (stem_left, bar_high), (stem_left, apex)]
        masters.append([(x + nudge, y) for x, y in outer + counter] + phantom)

    outline.masters = masters
    outline.ends = [10, 13]
    outline.on = [1] * 14


def slashed(outline):
    """Add a diagonal bar across the counter of a zero."""
    counter = list(range(outline.ends[0] + 1, outline.ends[1] + 1))
    masters = []
    for m in outline.masters:
        xs = [m[i][0] for i in counter]
        ys = [m[i][1] for i in counter]
        outer_left = min(x for x, _ in m[:outline.ends[0] + 1])
        weight = 0.75 * (min(xs) - outer_left)
        low = min(ys) + 0.14 * (max(ys) - min(ys))
        high = max(ys) - 0.14 * (max(ys) - min(ys))
        x0, x1 = min(xs) - 8, max(xs) + 8
        bar = [(x0, low), (x1 - weight, high), (x1, high), (x0 + weight, low)]
        masters.append(m[:-4] + bar + m[-4:])
    outline.masters = masters
    outline.ends = outline.ends + [outline.ends[-1] + 4]
    outline.on = outline.on + [1] * 4


def add_glyph(font, name):
    order = font.getGlyphOrder() + [name]
    font.setGlyphOrder(order)
    font['glyf'].glyphOrder = order


def add_feature(font, tag, mapping):
    """Append a single substitution feature to the existing GSUB table."""
    table = font['GSUB'].table
    font.getReverseGlyphMap(rebuild=True)
    lookup = otl.buildLookup([otl.buildSingleSubstSubtable(mapping)])
    table.LookupList.Lookup.append(lookup)
    table.LookupList.LookupCount = len(table.LookupList.Lookup)

    record = otTables.FeatureRecord()
    record.FeatureTag = tag
    record.Feature = otTables.Feature()
    record.Feature.FeatureParams = None
    record.Feature.LookupListIndex = [table.LookupList.LookupCount - 1]
    record.Feature.LookupCount = 1

    # the feature list stays sorted by tag, so remap every language system
    records = table.FeatureList.FeatureRecord
    ordered = sorted(records + [record], key=lambda r: r.FeatureTag)
    moved = {old: ordered.index(r) for old, r in enumerate(records)}
    added = ordered.index(record)
    for script in table.ScriptList.ScriptRecord:
        systems = [script.Script.DefaultLangSys] + [r.LangSys for r in script.Script.LangSysRecord]
        for system in filter(None, systems):
            system.FeatureIndex = sorted([moved[i] for i in system.FeatureIndex] + [added])
            system.FeatureCount = len(system.FeatureIndex)
    table.FeatureList.FeatureRecord = ordered
    table.FeatureList.FeatureCount = len(ordered)


def pair_subtables(font):
    for lookup in font['GPOS'].table.LookupList.Lookup:
        for subtable in lookup.SubTable:
            subtable = getattr(subtable, 'ExtSubTable', subtable)
            if subtable.__class__.__name__ == 'PairPos':
                yield subtable


def clone_kerning(font, new, old):
    """Give a new glyph the same pair kerning as an existing one, on both sides."""
    # new glyphs sort last, so appending keeps coverage in glyph order
    for table in pair_subtables(font):
        covered = table.Coverage.glyphs
        if table.Format == 1:
            if old in covered:
                table.PairSet.append(copy.deepcopy(table.PairSet[covered.index(old)]))
                table.PairSetCount += 1
                covered.append(new)
            for pairs in table.PairSet:
                extra = [copy.deepcopy(r) for r in pairs.PairValueRecord if r.SecondGlyph == old]
                for record in extra:
                    record.SecondGlyph = new
                pairs.PairValueRecord.extend(extra)
                pairs.PairValueCount = len(pairs.PairValueRecord)
            continue
        if old in covered:
            covered.append(new)
            if old in table.ClassDef1.classDefs:
                table.ClassDef1.classDefs[new] = table.ClassDef1.classDefs[old]
        if old in table.ClassDef2.classDefs:
            table.ClassDef2.classDefs[new] = table.ClassDef2.classDefs[old]


def sort_kerning(font):
    """Coverage and pair records must stay in glyph order."""
    for table in pair_subtables(font):
        covered = table.Coverage.glyphs
        if table.Format == 1:
            ordered = sorted(zip(covered, table.PairSet), key=lambda item: font.getGlyphID(item[0]))
            table.PairSet = [pairs for _, pairs in ordered]
            for pairs in table.PairSet:
                pairs.PairValueRecord.sort(key=lambda r: font.getGlyphID(r.SecondGlyph))
        covered.sort(key=font.getGlyphID)


def drop_kerning(font, name):
    """Remove every pair adjustment involving the glyph, on both sides."""
    drop_kerning_after(font, name)
    for table in pair_subtables(font):
        if table.Format == 1:
            for pairs in table.PairSet:
                pairs.PairValueRecord = [r for r in pairs.PairValueRecord if r.SecondGlyph != name]
                pairs.PairValueCount = len(pairs.PairValueRecord)
        else:
            table.ClassDef2.classDefs.pop(name, None)


def single_story_g(font):
    """
    Make the one-story g the default, so headings match Winter.

    Sofia draws it as the Bulgarian form of Cyrillic de. The two-story g stays
    on ss02, and the original with its ear moves to cv10.
    """
    glyf = font['glyf']
    accented = [name for name in font.getGlyphOrder()
                if glyf[name].isComposite() and glyf[name].components[0].glyphName == 'g.ss02']

    eared = Outline(font, 'g')
    add_glyph(font, 'g.eared')
    eared.write(font, 'g.eared')
    clone_kerning(font, 'g.eared', 'g')

    story = Outline(font, 'uni0434')
    story.write(font, 'g')
    # same sides as q: round on the left, straight stem on the right
    drop_kerning(font, 'g')
    clone_kerning(font, 'g', 'q')

    double = Outline(font, 'g.ss02')
    shifts = []
    for new, old in zip(story.masters, double.masters):
        xs_new, xs_old = [x for x, _ in new[:-4]], [x for x, _ in old[:-4]]
        shifts.append((min(xs_new) + max(xs_new) - min(xs_old) - max(xs_old)) / 2)

    # keep two-story accented forms for ss02, so a word never mixes both shapes
    classes = font['GDEF'].table.GlyphClassDef.classDefs
    two_story = {name: f'{name}.ss02' for name in accented}
    for name, copied in two_story.items():
        add_glyph(font, copied)
        glyf[copied] = copy.deepcopy(glyf[name])
        font['hmtx'][copied] = font['hmtx'][name]
        font['gvar'].variations[copied] = copy.deepcopy(font['gvar'].variations[name])
        if name in classes:
            classes[copied] = classes[name]
        clone_kerning(font, copied, name)
    extend_feature(font, 'ss02', two_story)

    for name in accented:
        drop_kerning(font, name)
        clone_kerning(font, name, 'g')
        glyph = glyf[name]
        glyph.components[0].glyphName = 'g'
        for accent in glyph.components[1:]:
            accent.x += round(shifts[0])
        count = len(glyph.components)
        for variation, shift, master in zip(font['gvar'].variations[name], shifts[1:], story.masters[1:]):
            coords = list(variation.coordinates)
            for i in range(1, count):
                x, y = coords[i] or (0, 0)
                coords[i] = (x + round(shift - shifts[0]), y)
            # the advance follows the new g at every weight
            coords[count:] = [(round(mx - bx), round(my - by))
                              for (mx, my), (bx, by) in zip(master[-4:], story.masters[0][-4:])]
            variation.coordinates = coords
        glyph.recalcBounds(glyf)
        font['hmtx'][name] = (font['hmtx']['g'][0], glyph.xMin)

    sort_kerning(font)
    add_feature(font, 'cv10', {'g': 'g.eared'})


def extend_feature(font, tag, mapping):
    """Add substitutions to the lookup behind an existing feature."""
    table = font['GSUB'].table
    font.getReverseGlyphMap(rebuild=True)
    record = next(r for r in table.FeatureList.FeatureRecord if r.FeatureTag == tag)
    subtable = table.LookupList.Lookup[record.Feature.LookupListIndex[0]].SubTable[0]
    getattr(subtable, 'ExtSubTable', subtable).mapping.update(mapping)


def drop_kerning_after(font, name):
    """Remove every pair adjustment in which the glyph comes first."""
    for table in pair_subtables(font):
        covered = table.Coverage.glyphs
        if name not in covered:
            continue
        if table.Format == 1:
            del table.PairSet[covered.index(name)]
            table.PairSetCount -= 1
        else:
            table.ClassDef1.classDefs.pop(name, None)
        covered.remove(name)


def build(source, target, straight=False):
    """Write one cut of Sofia Sans."""
    font = TTFont(source, lazy=False)
    font.ensureDecompiled()
    glyf = font['glyf']

    open_fours = {name: Outline(font, name) for name in ('four', 'four.tf')}
    zeros = {name: Outline(font, name) for name in ('zero', 'zero.tf')}

    for name in list(font.getGlyphOrder()):
        glyph = glyf[name]
        if glyph.isComposite() or glyph.numberOfContours < 1:
            continue
        outline = Outline(font, name)
        if name in FOURS:
            closed_four(outline, tabular=name == 'four.tf')
        elif is_mark(font, name):
            continue
        else:
            found = corners(outline)
            crisp(outline, found)
            if straight:
                straighten(outline, found)
        outline.write(font, name)

    extras = {}
    for name, outline in open_fours.items():
        found = corners(outline)
        crisp(outline, found)
        extras[f'{name}.open'] = outline
    for name, outline in zeros.items():
        slashed(outline)
        extras[f'{name}.slash'] = outline
    for name, outline in extras.items():
        add_glyph(font, name)
        outline.write(font, name)

    add_feature(font, 'cv02', {'four': 'four.open', 'four.tf': 'four.tf.open'})
    add_feature(font, 'zero', {'zero': 'zero.slash', 'zero.tf': 'zero.tf.slash'})
    for new, old in (('four.open', 'four'), ('zero.slash', 'zero')):
        clone_kerning(font, new, old)
    # pairs after the four were drawn for its open top; the closed one needs none
    drop_kerning_after(font, 'four')
    single_story_g(font)
    # advance widths still vary through gvar; HVAR would not cover the new glyphs
    if 'HVAR' in font:
        del font['HVAR']
    font.save(target)
