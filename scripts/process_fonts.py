#!/usr/bin/env python3
"""
Process TrueType font files with fontfreeze to apply OpenType features
and convert to multiple web font formats.

This script:
1. Takes *.ttf font files from input directory
2. (Optional) Selectively freezes specific glyphs with feature variants using fontTools
3. Applies global OpenType features (cv05, cv08, etc.) using pyftfeatfreeze
4. Optionally renames the font family using regex-style replacement
5. (Optional) Updates font metadata (Designer, Vendor)
6. Generates TTF output
7. Converts to WOFF and WOFF2 formats using fonttools

Requirements:
    pip install fonttools brotli pyftfeatfreeze

Usage:
    python process_fonts.py [OPTIONS]

Options:
    -i, --input DIR           Input directory containing *.ttf files (default: current dir)
    -o, --output DIR          Output directory (default: ./processed)
    -r, --rename OLD/NEW      Rename font family (e.g., 'Inter/Winter')
    --designer NAME           Set designer name in font metadata
    --vendor NAME             Set vendor/manufacturer name in font metadata
    --release TAG             Add an assets release label to the version string (e.g., 'v5.0.2')
    --freeze-features LIST    Override global features (e.g., 'cv05,cv08')
    --freeze-glyphs LIST      Override selective glyph freezing
                              Format: glyph:feature[:width[:lsb]]
                              - 'one:tnum' = use tnum glyph with tnum metrics
                              - 'one:tnum:false' = use tnum glyph with original metrics
                              - 'one:tnum:1080' = custom width 1080, side bearings in the tnum balance
                              - 'one:tnum:1080:96' = custom width 1080, outline moved to LSB 96

Winter build: see scripts/build_winter.sh
    -h, --help                Show help message

Examples:
    python process_fonts.py -i fonts/ -o output/
    python process_fonts.py -i fonts/ -o output/ --rename "Inter/Winter"
    python process_fonts.py -i fonts/ -o output/ --designer "Your Name" --vendor "Your Company"
    python process_fonts.py -i fonts/ -o output/ --freeze-features "cv05,cv08,ss01"
    python process_fonts.py -i fonts/ -o output/ --freeze-glyphs "one:tnum:1080:96,zero:tnum"

Configuration:
    Edit the SELECTIVE_GLYPH_FREEZING and GLOBAL_FEATURES lists below to customize
    which glyphs and features are frozen.
"""

import os
import sys
import subprocess
import glob
import argparse
import copy
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables.otBase import ValueRecord
from fontTools.varLib.models import VariationModel
from fontTools.varLib.varStore import OnlineVarStoreBuilder

# ============================================================================
# CONFIGURATION
# ============================================================================

# Selective glyph freezing: Replace specific glyphs with their feature variants
# Format: (glyph_name, feature_tag, copy_metrics, custom_width, custom_lsb)
#   glyph_name: e.g., 'one', 'zero'
#   feature_tag: e.g., 'tnum' (tabular numbers), 'onum' (oldstyle numbers)
#   copy_metrics: True to copy width from variant, False to keep original width
#   custom_width: (optional) specific width value to use
#   custom_lsb: (optional) specific left side bearing to use
# Common glyph names: zero, one, two, three, four, five, six, seven, eight, nine
# Common features: tnum (tabular numbers), onum (oldstyle numbers), etc.
# To find metrics, run: python3 scripts/inspect_glyph_widths.py <font.ttf> one
SELECTIVE_GLYPH_FREEZING = [
    # tabular 1 shape at width 1242; with no LSB given, its side bearings keep the tabular balance
    ('one', 'tnum', True, 1242),
    # ('zero', 'tnum', True),            # Make "0" tabular with full width
]

# Global feature freezing: Apply these features to all glyphs
# Common features: cv01-cv99 (character variants), ss01-ss20 (stylistic sets), etc.
# Inter: cv03 open six, cv04 open nine, cv05 tailed l, cv08 serifed capital I
GLOBAL_FEATURES = ['cv03', 'cv04', 'cv05', 'cv08']

# Proportional spacing for frozen tabular shapes in variable fonts.
# Tabular glyphs keep one width at every weight and optical size, while proportional
# figures tighten for display sizes. Each glyph listed here takes, at every master,
# the average change in side bearings of its reference glyphs.
PROPORTIONAL_SPACING = {
    'one': ['zero', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'],
}

# Extra pair kerning, per source file stem, in font units at master locations (opsz, wght).
# Inter kerns punctuation and A toward its narrow 1; these ease that for the wider 1.
# Generate with: python3 scripts/tune_one_kerning.py <built Winter dir>
KERN_ADJUSTMENTS = {
    'InterVariable': {
        # .1 gap now vs .2: 14/100 414->414, 14/400 314->314, 14/900 246->246, 32/100 238->238, 32/400 195->195, 32/900 124->124
        ('period', 'one'): {(14, 100): 159, (14, 400): 154, (14, 900): 143, (32, 100): 138, (32, 400): 164, (32, 900): 207},
        # ,1 gap now vs ,2: 14/100 426->426, 14/400 322->322, 14/900 254->254, 32/100 244->244, 32/400 219->219, 32/900 133->133
        ('comma', 'one'): {(14, 100): 159, (14, 400): 154, (14, 900): 143, (32, 100): 138, (32, 400): 164, (32, 900): 207},
        # …1 gap now vs …2: 14/100 414->414, 14/400 314->314, 14/900 246->246, 32/100 238->238, 32/400 195->195, 32/900 124->124
        ('ellipsis', 'one'): {(14, 100): 159, (14, 400): 154, (14, 900): 143, (32, 100): 138, (32, 400): 164, (32, 900): 207},
        # A1 gap now vs A2: 14/100 256->256, 14/400 206->206, 14/900 116->116, 32/100 112->112, 32/400 105->105, 32/900 60->60
        ('A', 'one'): {(14, 100): 51, (14, 400): 46, (14, 900): 81, (32, 100): 126, (32, 400): 114, (32, 900): 207},
        # \1 gap now vs \2: 14/100 205->256, 14/400 154->200, 14/900 1->82, 32/100 -32->94, 32/400 -15->99, 32/900 -151->56
        ('backslash', 'one'): {(14, 100): 51, (14, 400): 46, (14, 900): 81, (32, 100): 126, (32, 400): 114, (32, 900): 207},
    },
    'InterVariable-Italic': {
        # .1 gap now vs .2: 14/100 407->407, 14/400 294->294, 14/900 245->245, 32/100 231->231, 32/400 172->172, 32/900 107->107
        ('period', 'one'): {(14, 100): 149, (14, 400): 135, (14, 900): 127, (32, 100): 101, (32, 400): 129, (32, 900): 174},
        # ,1 gap now vs ,2: 14/100 402->402, 14/400 285->285, 14/900 243->243, 32/100 218->218, 32/400 180->180, 32/900 102->102
        ('comma', 'one'): {(14, 100): 149, (14, 400): 135, (14, 900): 127, (32, 100): 101, (32, 400): 129, (32, 900): 174},
        # …1 gap now vs …2: 14/100 407->407, 14/400 294->294, 14/900 245->245, 32/100 231->231, 32/400 172->172, 32/900 107->107
        ('ellipsis', 'one'): {(14, 100): 149, (14, 400): 135, (14, 900): 127, (32, 100): 101, (32, 400): 129, (32, 900): 174},
        # A1 gap now vs A2: 14/100 257->257, 14/400 206->206, 14/900 145->145, 32/100 112->112, 32/400 100->100, 32/900 74->74
        ('A', 'one'): {(14, 100): 41, (14, 400): 27, (14, 900): 65, (32, 100): 89, (32, 400): 79, (32, 900): 174},
        # \1 gap now vs \2: 14/100 253->294, 14/400 212->239, 14/900 85->150, 32/100 42->131, 32/400 52->131, 32/900 -67->107
        ('backslash', 'one'): {(14, 100): 41, (14, 400): 27, (14, 900): 65, (32, 100): 89, (32, 400): 79, (32, 900): 174},
    },
}

# ============================================================================
# GLYPH MANIPULATION FUNCTIONS
# ============================================================================

def find_substitution_glyph(font, base_glyph, feature_tag):
    """
    Find what glyph a base glyph substitutes to for a given feature.

    Args:
        font: TTFont object
        base_glyph: Base glyph name (e.g., 'one')
        feature_tag: OpenType feature tag (e.g., 'tnum')

    Returns:
        The substitute glyph name or None if not found.
    """
    if 'GSUB' not in font:
        return None

    gsub = font['GSUB']

    if not hasattr(gsub.table, 'FeatureList'):
        return None

    for feature_record in gsub.table.FeatureList.FeatureRecord:
        if feature_record.FeatureTag == feature_tag:
            feature = feature_record.Feature

            for lookup_index in feature.LookupListIndex:
                lookup = gsub.table.LookupList.Lookup[lookup_index]

                # Type 1 = Single substitution
                if lookup.LookupType == 1:
                    for subtable in lookup.SubTable:
                        if hasattr(subtable, 'mapping') and base_glyph in subtable.mapping:
                            return subtable.mapping[base_glyph]

    return None

def copy_glyph_data(font, source_glyph, target_glyph, copy_metrics=True, custom_width=None, custom_lsb=None):
    """
    Copy glyph outline and optionally metrics from source to target.
    For variable fonts, also copies variation data (gvar) and advance width variation (HVAR).

    The outline is moved so its left edge sits at the chosen left side bearing. Renderers
    disagree on whether they trust hmtx or the outline, so the two must match.

    Args:
        font: TTFont object
        source_glyph: Source glyph name
        target_glyph: Target glyph name
        copy_metrics: If True, copy width and side bearings; if False, keep original metrics
        custom_width: If specified, set this as the advance width (overrides copy_metrics)
        custom_lsb: If specified, set this as the left side bearing. If omitted with a
                    custom width, the width change is split between both sides in the
                    same proportion as the source glyph's side bearings.
    """
    glyf = font.get('glyf')
    hmtx = font['hmtx']

    if glyf and source_glyph in glyf.glyphs and target_glyph in glyf.glyphs:
        # Copy outline; a deep copy, so later edits do not change the source glyph too
        glyf.glyphs[target_glyph] = copy.deepcopy(glyf[source_glyph])

    # Copy variation data for variable fonts
    if 'gvar' in font:
        gvar = font['gvar']
        if hasattr(gvar, 'variations') and source_glyph in gvar.variations:
            gvar.variations[target_glyph] = copy.deepcopy(gvar.variations[source_glyph])

    # Browsers take advance widths from HVAR, not gvar, so it must follow the new outline
    if 'HVAR' in font:
        hvar = font['HVAR'].table
        for var_map in (hvar.AdvWidthMap, hvar.LsbMap, hvar.RsbMap):
            if var_map and source_glyph in var_map.mapping:
                var_map.mapping[target_glyph] = var_map.mapping[source_glyph]

    # Handle metrics based on settings
    if source_glyph in hmtx.metrics and target_glyph in hmtx.metrics:
        source_width, source_lsb = hmtx.metrics[source_glyph]

        if custom_width is not None or custom_lsb is not None:
            final_width = custom_width if custom_width is not None else source_width
            if custom_lsb is not None:
                final_lsb = custom_lsb
            else:
                # keep the source's balance of left and right side bearings
                source_rsb = source_width - (source_lsb + ink_width(font, target_glyph))
                share = source_lsb / (source_lsb + source_rsb)
                final_lsb = round(source_lsb + (final_width - source_width) * share)
        elif copy_metrics:
            final_width, final_lsb = source_width, source_lsb
        else:
            # keep original metrics
            return

        move_outline(font, target_glyph, final_lsb)
        hmtx.metrics[target_glyph] = (final_width, final_lsb)


def ink_width(font, glyph_name):
    """Width of a glyph's outline at the default location."""
    glyph = font['glyf'][glyph_name]
    glyph.recalcBounds(font['glyf'])
    return glyph.xMax - glyph.xMin


def move_outline(font, glyph_name, lsb):
    """
    Shift a simple glyph sideways so its outline starts at the given side bearing.

    gvar stores relative deltas, so they need no change.
    """
    glyf = font['glyf']
    glyph = glyf[glyph_name]
    if glyph.isComposite() or glyph.numberOfContours < 1:
        return
    glyph.recalcBounds(glyf)
    shift = lsb - glyph.xMin
    if shift:
        glyph.coordinates.translate((shift, 0))
        glyph.recalcBounds(glyf)

def master_locations(font):
    """Every combination of axis minimum, default and maximum, in user units."""
    from itertools import product
    axes = font['fvar'].axes
    values = [sorted({a.minValue, a.defaultValue, a.maxValue}) for a in axes]
    return [dict(zip([a.axisTag for a in axes], combo)) for combo in product(*values)]


def normalized(font, location):
    """Normalize a master location; masters sit at -1, 0 or 1 on each axis."""
    result = {}
    for axis in font['fvar'].axes:
        value = location[axis.axisTag]
        if value < axis.defaultValue:
            result[axis.axisTag] = -1.0
        elif value > axis.defaultValue:
            result[axis.axisTag] = 1.0
    return result


def merge_var_store(store, new_store):
    """
    Append a new variation store's rows to an existing one, reusing matching regions.

    Returns:
        Offset to add to the new store's outer indices
    """
    regions = store.VarRegionList.Region
    keys = [tuple((r.StartCoord, r.PeakCoord, r.EndCoord) for r in region.VarRegionAxis) for region in regions]
    region_map = []
    for region in new_store.VarRegionList.Region:
        key = tuple((r.StartCoord, r.PeakCoord, r.EndCoord) for r in region.VarRegionAxis)
        if key not in keys:
            regions.append(region)
            keys.append(key)
        region_map.append(keys.index(key))
    store.VarRegionList.RegionCount = len(regions)
    outer_base = len(store.VarData)
    for data in new_store.VarData:
        data.VarRegionIndex = [region_map[i] for i in data.VarRegionIndex]
        data.VarRegionCount = len(data.VarRegionIndex)
        store.VarData.append(data)
    store.VarDataCount = len(store.VarData)
    return outer_base


def space_proportionally(font, glyph_name, references):
    """
    Make a frozen tabular glyph space like the proportional figures around it.

    At each master the glyph's total side bearing changes by the average change of
    the references, split left and right in its default proportion. The default
    location is untouched. gvar gains tuples that move the outline and advance;
    HVAR gets a matching advance row.

    Returns:
        {location: (advance, lsb, rsb)} at each master, for reporting
    """
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib.tables.TupleVariation import TupleVariation

    locations = master_locations(font)
    axes = [a.axisTag for a in font['fvar'].axes]

    def bearings(glyphs, name):
        pen = BoundsPen(glyphs)
        glyphs[name].draw(pen)
        x0, _, x1, _ = pen.bounds
        return glyphs[name].width, x0, glyphs[name].width - x1

    measured = []
    for location in locations:
        glyphs = font.getGlyphSet(location=location, normalized=False)
        target = bearings(glyphs, glyph_name)
        totals = [sum(bearings(glyphs, ref)[1:]) for ref in references]
        measured.append((target, sum(totals) / len(totals)))

    default_index = next(i for i, loc in enumerate(locations) if not normalized(font, loc))
    (width0, lsb0, rsb0), ref_total0 = measured[default_index]
    share = lsb0 / (lsb0 + rsb0)

    shifts, growth, advances, result = [], [], [], {}
    for location, ((width, lsb, rsb), ref_total) in zip(locations, measured):
        total = lsb0 + rsb0 + (ref_total - ref_total0)
        new_lsb = total * share
        ink = width - lsb - rsb
        shifts.append(new_lsb - lsb)
        growth.append(ink + total - width)
        advances.append(ink + total)
        result[tuple(location.values())] = (round(ink + total), round(new_lsb), round(total - new_lsb))

    model = VariationModel([normalized(font, loc) for loc in locations], axes)
    shift_deltas = model.getDeltas(shifts)
    growth_deltas = model.getDeltas(growth)
    glyph = font['glyf'][glyph_name]
    points = len(glyph.coordinates)
    tuples = font['gvar'].variations.setdefault(glyph_name, [])
    for support, dx, dw in zip(model.supports[1:], shift_deltas[1:], growth_deltas[1:]):
        if round(dx) == 0 and round(dw) == 0:
            continue
        coords = [(round(dx), 0)] * points + [(0, 0), (round(dw), 0), (0, 0), (0, 0)]
        tuples.append(TupleVariation(dict(support), coords))

    # HVAR gets the same advances as the gvar tuples; glyph sets read widths from HVAR
    builder = OnlineVarStoreBuilder(axes)
    builder.setModel(model)
    _, index = builder.storeMasters(advances)
    hvar = font['HVAR'].table
    outer = merge_var_store(hvar.VarStore, builder.finish()) + (index >> 16)
    hvar.AdvWidthMap.mapping[glyph_name] = (outer << 16) | (index & 0xFFFF)
    return result


def apply_kern_adjustments(font, adjustments):
    """
    Add pair kerning on top of the font's own, in a lookup of its own.

    A separate lookup leaves Inter's kerning classes alone; they group glyphs
    such as 'one' and 'one.ss01', which a class edit would change together.

    Args:
        font: TTFont object
        adjustments: {(left, right): {(opsz, wght): units}}; locations must be axis
                     minimums, defaults or maximums, where the masters sit

    Returns:
        Number of pairs added
    """
    if not adjustments:
        return 0
    axes = font['fvar'].axes
    tags = [axis.axisTag for axis in axes]

    def normalize(location):
        user = dict(zip(tags, location))
        for axis in axes:
            if user[axis.axisTag] not in (axis.minValue, axis.defaultValue, axis.maxValue):
                raise ValueError(f'{axis.axisTag}={user[axis.axisTag]} is not a master location')
        return normalized(font, user)

    builder = OnlineVarStoreBuilder(tags)
    records = {}
    for (left, right), by_location in adjustments.items():
        model = VariationModel([normalize(location) for location in by_location], tags)
        builder.setModel(model)
        default, index = builder.storeMasters(list(by_location.values()))
        records.setdefault(left, []).append((right, default, (index >> 16, index & 0xFFFF)))
    outer_base = merge_var_store(font['GDEF'].table.VarStore, builder.finish())

    order = font.getReverseGlyphMap()
    subtable = otTables.PairPos()
    subtable.Format = 1
    subtable.ValueFormat1 = 0x0004 | 0x0040    # XAdvance, XAdvDevice
    subtable.ValueFormat2 = 0
    subtable.Coverage = otTables.Coverage()
    subtable.Coverage.glyphs = sorted(records, key=order.get)
    subtable.PairSet = []
    for left in subtable.Coverage.glyphs:
        pair_set = otTables.PairSet()
        pair_set.PairValueRecord = []
        for right, default, (outer, inner) in sorted(records[left], key=lambda r: order[r[0]]):
            device = otTables.Device()
            device.DeltaFormat = 0x8000    # VariationIndex
            device.StartSize, device.EndSize = outer_base + outer, inner
            value = ValueRecord()
            value.XAdvance, value.XAdvDevice = default, device
            record = otTables.PairValueRecord()
            record.SecondGlyph, record.Value1 = right, value
            pair_set.PairValueRecord.append(record)
        pair_set.PairValueCount = len(pair_set.PairValueRecord)
        subtable.PairSet.append(pair_set)
    subtable.PairSetCount = len(subtable.PairSet)

    gpos = font['GPOS'].table
    lookup = otTables.Lookup()
    lookup.LookupType, lookup.LookupFlag = 2, 0
    lookup.SubTable, lookup.SubTableCount = [subtable], 1
    gpos.LookupList.Lookup.append(lookup)
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)
    added = gpos.LookupList.LookupCount - 1
    for record in gpos.FeatureList.FeatureRecord:
        if record.FeatureTag == 'kern':
            record.Feature.LookupListIndex.append(added)
            record.Feature.LookupCount = len(record.Feature.LookupListIndex)
    return sum(len(pairs) for pairs in records.values())


def apply_selective_glyph_freezing(font_path, glyph_substitutions, kern_adjustments=None):
    """
    Replace specific glyphs with their feature variants.

    Args:
        font_path: Path to TTF file (will be modified in place)
        glyph_substitutions: List of (glyph_name, feature_tag, copy_metrics, custom_width, custom_lsb) tuples
                            copy_metrics, custom_width, and custom_lsb are optional
        kern_adjustments: (optional) extra pair kerning, see KERN_ADJUSTMENTS

    Returns:
        Number of successful substitutions
    """
    if not glyph_substitutions:
        return 0

    font = TTFont(font_path)
    successful = 0

    for item in glyph_substitutions:
        # Handle 2, 3, 4, or 5-tuple formats for backward compatibility
        if len(item) == 2:
            glyph_name, feature_tag = item
            copy_metrics = True
            custom_width = None
            custom_lsb = None
        elif len(item) == 3:
            glyph_name, feature_tag, copy_metrics = item
            custom_width = None
            custom_lsb = None
        elif len(item) == 4:
            glyph_name, feature_tag, copy_metrics, custom_width = item
            custom_lsb = None
        else:
            glyph_name, feature_tag, copy_metrics, custom_width, custom_lsb = item

        substitute_glyph = find_substitution_glyph(font, glyph_name, feature_tag)

        if substitute_glyph:
            copy_glyph_data(font, substitute_glyph, glyph_name,
                          copy_metrics=copy_metrics, custom_width=custom_width, custom_lsb=custom_lsb)

            # Create descriptive note about what was done
            if custom_width is not None or custom_lsb is not None:
                parts = []
                if custom_width is not None:
                    parts.append(f"width: {custom_width}")
                if custom_lsb is not None:
                    parts.append(f"lsb: {custom_lsb}")
                metrics_note = f" (custom {', '.join(parts)})"
            elif not copy_metrics:
                metrics_note = " (shape only)"
            else:
                metrics_note = ""

            print(f"    ✓ Froze '{glyph_name}' with {feature_tag} variant ('{substitute_glyph}'){metrics_note}")
            successful += 1
        else:
            print(f"    ⚠ Could not find {feature_tag} variant for '{glyph_name}'")

    if successful > 0 and 'gvar' in font:
        for glyph_name, references in PROPORTIONAL_SPACING.items():
            if glyph_name in [item[0] for item in glyph_substitutions]:
                spacing = space_proportionally(font, glyph_name, references)
                low, high = min(s[0] for s in spacing.values()), max(s[0] for s in spacing.values())
                print(f"    ✓ Spaced '{glyph_name}' like proportional figures (advance {low} to {high})")

    if successful > 0 and kern_adjustments:
        pairs = apply_kern_adjustments(font, kern_adjustments)
        print(f"    ✓ Added {pairs} kerning pair adjustment(s)")

    if successful > 0:
        font.save(font_path)

    return successful

def update_font_metadata(font_path, designer=None, vendor=None, release=None):
    """
    Update font metadata fields (Designer, Vendor, release label).

    Args:
        font_path: Path to TTF file (will be modified in place)
        designer: Designer name to set
        vendor: Vendor name to set
        release: Release label appended to the version string, e.g. 'v5.0.2'

    Returns:
        True if any metadata was updated
    """
    if not designer and not vendor and not release:
        return False

    font = TTFont(font_path)
    updated = False

    if release and 'name' in font:
        for record in font['name'].names:
            if record.nameID == 5:
                record.string = f"{record.toUnicode()};assets {release}"
                updated = True
        print(f"    ✓ Updated version string with release {release}")

    # The 'name' table contains various metadata
    if 'name' not in font:
        print(f"    ⚠ Font has no 'name' table")
        return False

    name_table = font['name']

    # Name IDs (per OpenType spec):
    # 8 = Manufacturer (Vendor)
    # 9 = Designer
    # We need to update across all platform/encoding combinations

    if vendor:
        # Update nameID 8 (Manufacturer/Vendor)
        for record in name_table.names:
            if record.nameID == 8:
                record.string = vendor if isinstance(vendor, bytes) else vendor.encode(record.getEncoding())
                updated = True

        # If no existing records, add new ones for common platforms
        if not any(record.nameID == 8 for record in name_table.names):
            name_table.setName(vendor, 8, 3, 1, 0x409)  # Windows, Unicode BMP, English US
            name_table.setName(vendor, 8, 1, 0, 0)      # Mac, Roman, English
            updated = True

        print(f"    ✓ Updated Vendor: {vendor}")

    if designer:
        # Update nameID 9 (Designer)
        for record in name_table.names:
            if record.nameID == 9:
                record.string = designer if isinstance(designer, bytes) else designer.encode(record.getEncoding())
                updated = True

        # If no existing records, add new ones
        if not any(record.nameID == 9 for record in name_table.names):
            name_table.setName(designer, 9, 3, 1, 0x409)  # Windows, Unicode BMP, English US
            name_table.setName(designer, 9, 1, 0, 0)      # Mac, Roman, English
            updated = True

        print(f"    ✓ Updated Designer: {designer}")

    if updated:
        font.save(font_path)

    return updated

# ============================================================================
# DEPENDENCY CHECKS
# ============================================================================

def check_dependencies():
    """Check if required tools are installed."""
    try:
        import fontTools
        print("✓ fonttools installed")
    except ImportError:
        print("✗ fonttools not found. Install with: pip install fonttools")
        return False
    
    try:
        import brotli
        print("✓ brotli installed")
    except ImportError:
        print("✗ brotli not found. Install with: pip install brotli")
        return False
    
    try:
        result = subprocess.run(['pyftfeatfreeze', '--help'], 
                              capture_output=True, text=True)
        print("✓ pyftfeatfreeze installed")
    except FileNotFoundError:
        print("✗ pyftfeatfreeze not found. Install with: pip install pyftfeatfreeze")
        return False
    
    return True

def freeze_features(input_font, output_font, features, rename_from=None, rename_to=None):
    """
    Apply OpenType features to font using pyftfeatfreeze.
    
    Args:
        input_font: Path to input TTF file
        output_font: Path to output TTF file
        features: List of OpenType feature tags to freeze (e.g., ['cv05', 'cv08'])
        rename_from: Optional old font family name to replace
        rename_to: Optional new font family name
    """
    feature_string = ','.join(features)
    
    cmd = [
        'pyftfeatfreeze',
        '-f', feature_string,
    ]
    
    # Add rename option if specified
    if rename_from and rename_to:
        cmd.extend(['-R', f'{rename_from}/{rename_to}'])
        print(f"  Freezing features: {feature_string}, renaming {rename_from} -> {rename_to}")
    else:
        print(f"  Freezing features: {feature_string}")
    
    cmd.extend([input_font, output_font])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"  ✗ Error: {result.stderr}")
        return False
    
    print(f"  ✓ Created: {output_font}")
    return True

def freeze_map(font, features):
    """Base to alternate glyph pairs from the single substitutions of the frozen features."""
    gsub = font['GSUB'].table
    pairs = {}
    for record in gsub.FeatureList.FeatureRecord:
        if record.FeatureTag not in features:
            continue
        for index in record.Feature.LookupListIndex:
            for sub in gsub.LookupList.Lookup[index].SubTable:
                sub = getattr(sub, 'ExtSubTable', sub)
                pairs.update(getattr(sub, 'mapping', None) or {})
    return pairs


def extend_frozen_lookups(font_path, features):
    """
    Teach GSUB about the alternates a feature freeze put in cmap.

    pyftfeatfreeze points cmap at the alternate (nine to nine.ss01) but leaves every
    other lookup keyed on the base glyph, so tnum, sups, frac and the rest skip it.
    Wherever a frozen base glyph is a lookup input, its alternate is added too, and
    outputs go through the same freeze (nine.tf becomes nine.tf.ss01). GPOS is left
    alone: Inter kerns the alternates as glyphs of their own.

    Returns the number of entries added.
    """
    font = TTFont(font_path)
    fz = freeze_map(font, features)
    if not fz:
        return 0
    order = {name: i for i, name in enumerate(font.getGlyphOrder())}
    out = lambda g: fz.get(g, g)  # noqa: E731
    added = 0

    def with_alts(glyphs):
        """Copy of a glyph list with every frozen base swapped for its alternate."""
        return [fz.get(g, g) for g in glyphs]

    def extend_coverage(cov):
        nonlocal added
        if cov is None:
            return
        have = set(cov.glyphs)
        new = [fz[g] for g in cov.glyphs if g in fz and fz[g] not in have]
        if new:
            cov.glyphs = sorted(cov.glyphs + new, key=order.get)
            added += len(new)

    def extend_classdef(cd):
        nonlocal added
        if cd is None:
            return
        for g, cls in list(cd.classDefs.items()):
            if g in fz and fz[g] not in cd.classDefs:
                cd.classDefs[fz[g]] = cls
                added += 1

    for lookup in font['GSUB'].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            kind = lookup.LookupType
            if kind == 7:
                sub, kind = sub.ExtSubTable, sub.ExtSubTable.LookupType
            if kind == 1:
                for base, target in list(sub.mapping.items()):
                    alt = fz.get(base)
                    if alt and alt not in sub.mapping and out(target) != alt:
                        sub.mapping[alt] = out(target)
                        added += 1
            elif kind == 2:
                for base, seq in list(sub.mapping.items()):
                    alt = fz.get(base)
                    if alt and alt not in sub.mapping:
                        sub.mapping[alt] = with_alts(seq)
                        added += 1
            elif kind == 3:
                for base, alts in list(sub.alternates.items()):
                    alt = fz.get(base)
                    if alt and alt not in sub.alternates:
                        sub.alternates[alt] = [g for g in with_alts(alts) if g != alt] or alts
                        added += 1
            elif kind == 4:
                for first, ligs in list(sub.ligatures.items()):
                    for lig in list(ligs):
                        seq = [first] + lig.Component
                        frozen_seq = with_alts(seq)
                        if frozen_seq == seq:
                            continue
                        target = sub.ligatures.setdefault(frozen_seq[0], [])
                        if any(x.Component == frozen_seq[1:] for x in target):
                            continue
                        copy_lig = copy.deepcopy(lig)
                        copy_lig.Component = frozen_seq[1:]
                        copy_lig.LigGlyph = out(lig.LigGlyph)
                        copy_lig.CompCount = len(frozen_seq)
                        # longest first, as the ligature lookup tries them in order
                        target.append(copy_lig)
                        target.sort(key=lambda x: -len(x.Component))
                        added += 1
            elif kind == 6 and sub.Format == 3:
                for cov in sub.BacktrackCoverage + sub.InputCoverage + sub.LookAheadCoverage:
                    extend_coverage(cov)
            elif kind == 6 and sub.Format == 2:
                extend_coverage(sub.Coverage)
                for cd in (sub.BacktrackClassDef, sub.InputClassDef, sub.LookAheadClassDef):
                    extend_classdef(cd)
            elif kind == 6 and sub.Format == 1:
                sets = dict(zip(sub.Coverage.glyphs, sub.ChainSubRuleSet))
                for glyph, ruleset in list(sets.items()):
                    for rule in list(ruleset.ChainSubRule if ruleset else []):
                        parts = (rule.Backtrack, rule.Input, rule.LookAhead)
                        if all(with_alts(p) == p for p in parts):
                            continue
                        dup = copy.deepcopy(rule)
                        dup.Backtrack, dup.Input, dup.LookAhead = (with_alts(p) for p in parts)
                        ruleset.ChainSubRule.append(dup)
                        ruleset.ChainSubRuleCount = len(ruleset.ChainSubRule)
                        added += 1
                for glyph, ruleset in list(sets.items()):
                    alt = fz.get(glyph)
                    if alt and alt not in sets:
                        sets[alt] = copy.deepcopy(ruleset)
                        added += 1
                glyphs = sorted(sets, key=order.get)
                sub.Coverage.glyphs = glyphs
                sub.ChainSubRuleSet = [sets[g] for g in glyphs]
                sub.ChainSubRuleSetCount = len(glyphs)

    font.save(font_path)
    return added


def convert_to_woff(ttf_path, woff_path):
    """Convert TTF to WOFF using fonttools."""
    from fontTools.ttLib import TTFont
    
    font = TTFont(ttf_path)
    font.flavor = 'woff'
    font.save(woff_path)
    print(f"  ✓ Created: {woff_path}")

def convert_to_woff2(ttf_path, woff2_path):
    """Convert TTF to WOFF2 using fonttools."""
    from fontTools.ttLib import TTFont
    
    font = TTFont(ttf_path)
    font.flavor = 'woff2'
    font.save(woff2_path)
    print(f"  ✓ Created: {woff2_path}")

def process_fonts(input_dir, output_dir, features, glyph_substitutions=None, rename_from=None, rename_to=None, designer=None, vendor=None, release=None):
    """
    Process all *.ttf fonts in input directory.

    Args:
        input_dir: Directory containing *.ttf files
        output_dir: Directory to save processed fonts
        features: List of OpenType features to apply globally
        glyph_substitutions: List of (glyph_name, feature_tag) tuples for selective freezing
        rename_from: Optional old font family name to replace
        rename_to: Optional new font family name
        designer: Optional designer name to set in font metadata
        vendor: Optional vendor name to set in font metadata
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)

    # Create output directory if it doesn't exist
    output_path.mkdir(parents=True, exist_ok=True)

    # Find all TTF files
    ttf_files = sorted(input_path.glob('*.ttf'))

    if not ttf_files:
        print(f"No *.ttf files found in {input_dir}")
        return

    print(f"\nFound {len(ttf_files)} font file(s) to process\n")

    for ttf_file in ttf_files:
        print(f"Processing: {ttf_file.name}")

        # Generate output filename - replace old name with new name if provided
        if rename_from and rename_to:
            base_name = ttf_file.stem.replace(rename_from, rename_to)
        else:
            base_name = ttf_file.stem

        # Output paths
        ttf_output = output_path / f"{base_name}.ttf"
        woff_output = output_path / f"{base_name}.woff"
        woff2_output = output_path / f"{base_name}.woff2"

        # Step 0: Apply selective glyph freezing (before global features)
        if glyph_substitutions:
            # First copy the file to output location
            import shutil
            shutil.copy2(str(ttf_file), str(ttf_output))

            print(f"  Applying selective glyph freezing...")
            count = apply_selective_glyph_freezing(str(ttf_output), glyph_substitutions,
                                                   KERN_ADJUSTMENTS.get(ttf_file.stem))
            if count > 0:
                print(f"  ✓ Successfully froze {count} glyph(s)")

            # Use the modified file as input for next step
            input_for_features = str(ttf_output)
        else:
            input_for_features = str(ttf_file)

        # Step 0.5: Update font metadata (if requested)
        if designer or vendor or release:
            # If we haven't copied yet, copy now
            if input_for_features == str(ttf_file):
                import shutil
                shutil.copy2(str(ttf_file), str(ttf_output))
                input_for_features = str(ttf_output)

            print(f"  Updating font metadata...")
            update_font_metadata(input_for_features, designer=designer, vendor=vendor, release=release)

        # Step 1: Freeze global OpenType features (and optionally rename)
        if features:
            if not freeze_features(input_for_features, str(ttf_output), features, rename_from, rename_to):
                print(f"  ✗ Feature freezing failed, Skipping web font generation for {ttf_file.name}")
                continue
            count = extend_frozen_lookups(str(ttf_output), set(features))
            print(f"  ✓ Added {count} GSUB entries for the frozen alternates")
        elif not glyph_substitutions:
            # No features and no glyph substitutions, just copy with optional rename
            import shutil
            shutil.copy2(str(ttf_file), str(ttf_output))
            if rename_from and rename_to:
                print(f"  Note: Renaming requires feature freezing step")

        # Step 2: Convert to WOFF
        try:
            convert_to_woff(str(ttf_output), str(woff_output))
        except Exception as e:
            print(f"  ✗ WOFF conversion failed: {e}")

        # Step 3: Convert to WOFF2
        try:
            convert_to_woff2(str(ttf_output), str(woff2_output))
        except Exception as e:
            print(f"  ✗ WOFF2 conversion failed: {e}")

        print()

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Process TrueType font files with OpenType feature freezing and format conversion',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s -i fonts/ -o output/
  %(prog)s -i fonts/ -o output/ --rename "Inter/Winter"
  %(prog)s -i fonts/ -o output/ --designer "Your Name" --vendor "Your Company"
  %(prog)s -i fonts/ -o output/ --freeze-features "cv05,cv08,ss01"
  %(prog)s -i fonts/ -o output/ --freeze-glyphs "one:tnum:1080:96,zero:tnum:600"
  %(prog)s --input ./fonts --output ./processed --rename "OldFont/NewFont" --designer "Jane Doe"

Configuration:
  Edit SELECTIVE_GLYPH_FREEZING and GLOBAL_FEATURES in the script to set defaults.
  Use --freeze-features and --freeze-glyphs to override these defaults.

Common Features:
  • cv01-cv99: Character variants
  • ss01-ss20: Stylistic sets
  • tnum: Tabular numbers
  • onum: Oldstyle numbers
        """
    )

    parser.add_argument(
        '-i', '--input',
        default='.',
        help='Input directory containing *.ttf files (default: current directory)'
    )

    parser.add_argument(
        '-o', '--output',
        default='./processed',
        help='Output directory for processed fonts (default: ./processed)'
    )

    parser.add_argument(
        '-r', '--rename',
        metavar='OLD/NEW',
        help='Rename font family (format: OldName/NewName, e.g., "Inter/Winter")'
    )

    parser.add_argument(
        '--designer',
        metavar='NAME',
        help='Set designer name in font metadata'
    )

    parser.add_argument(
        '--vendor',
        metavar='NAME',
        help='Set vendor/manufacturer name in font metadata'
    )

    parser.add_argument(
        '--release',
        metavar='TAG',
        help='Assets release label added to the font version string (e.g., "v5.0.2")'
    )

    parser.add_argument(
        '-f', '--freeze-features',
        metavar='FEATURES',
        help='Comma-separated list of OpenType features to freeze globally (e.g., "cv05,cv08,ss01"). Overrides GLOBAL_FEATURES.'
    )

    parser.add_argument(
        '-g', '--freeze-glyphs',
        metavar='GLYPHS',
        help='Comma-separated list of glyph:feature[:width[:lsb]] for selective freezing. '
             'Examples: "one:tnum:1080:96" (custom width and LSB), "one:tnum:1080" (custom width only), '
             '"one:tnum:false" (shape only), "zero:tnum" (full metrics). '
             'Overrides SELECTIVE_GLYPH_FREEZING.'
    )

    args = parser.parse_args()

    print("=" * 70)
    print("Font Processor with OpenType Feature Freezing")
    print("=" * 70)
    print()

    # Check dependencies
    print("Checking dependencies...")
    if not check_dependencies():
        print("\nPlease install missing dependencies and try again.")
        sys.exit(1)

    print()

    # Parse rename option (format: OldName/NewName)
    rename_from = None
    rename_to = None
    if args.rename:
        if '/' in args.rename:
            parts = args.rename.split('/', 1)
            rename_from = parts[0]
            rename_to = parts[1]
        else:
            print(f"Error: Invalid rename format '{args.rename}'. Expected 'OldName/NewName'")
            sys.exit(1)

    # Parse freeze-features option (comma-separated list)
    features = GLOBAL_FEATURES
    if args.freeze_features:
        features = [f.strip() for f in args.freeze_features.split(',') if f.strip()]
        if not features:
            print("Error: --freeze-features provided but no valid features found")
            sys.exit(1)

    # Parse freeze-glyphs option (comma-separated glyph:feature[:width[:lsb]] tuples)
    glyph_substitutions = SELECTIVE_GLYPH_FREEZING
    if args.freeze_glyphs:
        glyph_substitutions = []
        for item in args.freeze_glyphs.split(','):
            item = item.strip()
            if ':' not in item:
                print(f"Error: Invalid glyph:feature[:width[:lsb]] format '{item}'. Expected format like 'one:tnum' or 'one:tnum:1080:96'")
                sys.exit(1)
            parts = item.split(':')
            if len(parts) < 2 or len(parts) > 4:
                print(f"Error: Invalid glyph:feature[:width[:lsb]] format '{item}'. Expected 2-4 parts")
                sys.exit(1)

            glyph = parts[0].strip()
            feature = parts[1].strip()
            copy_metrics = True  # default
            custom_width = None  # default
            custom_lsb = None    # default

            if len(parts) >= 3:
                third_param = parts[2].strip()

                # Try to parse as a number (custom width)
                try:
                    custom_width = int(third_param)
                    copy_metrics = True  # When using custom width, we're modifying metrics
                except ValueError:
                    # Not a number, treat as boolean
                    metrics_str = third_param.lower()
                    if metrics_str in ('false', 'no', '0'):
                        copy_metrics = False
                    elif metrics_str in ('true', 'yes', '1'):
                        copy_metrics = True
                    else:
                        print(f"Error: Invalid metrics value '{parts[2]}'. Use 'true', 'false', or a number for custom width")
                        sys.exit(1)

            if len(parts) == 4:
                # Fourth parameter is custom LSB
                try:
                    custom_lsb = int(parts[3].strip())
                except ValueError:
                    print(f"Error: Invalid LSB value '{parts[3]}'. Must be a number")
                    sys.exit(1)

            if glyph and feature:
                if custom_width is not None or custom_lsb is not None:
                    glyph_substitutions.append((glyph, feature, copy_metrics, custom_width, custom_lsb))
                else:
                    glyph_substitutions.append((glyph, feature, copy_metrics))
            else:
                print(f"Error: Invalid glyph:feature[:width[:lsb]] format '{item}'. Glyph and feature must be non-empty")
                sys.exit(1)

    print(f"Input directory:  {args.input}")
    print(f"Output directory: {args.output}")
    print()

    # Display configuration
    if glyph_substitutions:
        source = "(from --freeze-glyphs)" if args.freeze_glyphs else "(from config)"
        print(f"Selective glyph freezing {source}:")
        for item in glyph_substitutions:
            # Handle 2, 3, 4, or 5-tuple formats
            if len(item) == 2:
                glyph, feature = item
                metrics_info = "with metrics"
            elif len(item) == 3:
                glyph, feature, copy_metrics = item
                metrics_info = "with metrics" if copy_metrics else "shape only"
            elif len(item) == 4:
                glyph, feature, copy_metrics, custom_width = item
                metrics_info = f"custom width: {custom_width}"
            else:
                glyph, feature, copy_metrics, custom_width, custom_lsb = item
                parts = []
                if custom_width is not None:
                    parts.append(f"width: {custom_width}")
                if custom_lsb is not None:
                    parts.append(f"lsb: {custom_lsb}")
                metrics_info = f"custom {', '.join(parts)}" if parts else "with metrics"
            print(f"  • '{glyph}' with {feature} ({metrics_info})")
    else:
        print("Selective glyph freezing: (none)")
    print()

    if features:
        source = "(from --freeze-features)" if args.freeze_features else "(from config)"
        print(f"Global features to freeze {source}: {', '.join(features)}")
    else:
        print("Global features to freeze: (none)")
    print()

    if rename_from and rename_to:
        print(f"Font rename: {rename_from} -> {rename_to}")
    else:
        print(f"Font rename: (no rename)")
    print()

    if args.designer:
        print(f"Designer: {args.designer}")
    if args.vendor:
        print(f"Vendor: {args.vendor}")
    if args.designer or args.vendor:
        print()

    # Process fonts
    process_fonts(
        args.input,
        args.output,
        features,
        glyph_substitutions,
        rename_from,
        rename_to,
        designer=args.designer,
        release=args.release,
        vendor=args.vendor
    )

    print("=" * 70)
    print("Processing complete!")
    print("=" * 70)
    print()
    print("Tips:")
    print("  • Edit SELECTIVE_GLYPH_FREEZING to freeze specific characters with features")
    print("  • Edit GLOBAL_FEATURES to change which features are applied to all glyphs")
    print("  • Common glyph names: zero, one, two, three, four, five, six, seven, eight, nine")
    print("  • Common features: tnum, onum, cv01-cv99, ss01-ss20")
    print()

if __name__ == '__main__':
    main()
