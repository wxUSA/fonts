# Changelog

Winter is Inter Variable with the tabular 1 shape frozen into the default `1`, and cv03, cv04, cv05 and cv08 frozen. Assets releases are published to the S3 bucket; the tag on each commit matches the release.

## v5.0.2, 2026-12-12

Fixes the spacing around the `1`, which crowded periods and commas in `1.1` and collided with `A` at bold display sizes.

- **Width tables agree.** The `1` copied its outline from `one.tf` but kept Inter's narrow-1 entry in `HVAR`, the table browsers read widths from. At display sizes it was up to 200 units narrower than its outline needed, so its ink ran past its own advance at thin weights.
- **Spaced like a proportional figure.** The tabular shape kept one width at every weight and optical size. The `1` now takes the average change in side bearings of the other proportional figures, so it tightens at display sizes with them. At the default location nothing changes: width 1242.
- **Side bearings match the outline.** hmtx said 222 while the outline started at 225 upright and 133 italic, so renderers that trust hmtx shifted the italic 1. The extra width is now split in the tabular 1's own left-to-right balance.
- **Kerning before the 1.** Inter kerns `.` `,` `…` `A` `\` toward its narrow, footless 1. A separate lookup now eases those pairs so each matches the gap before a `2`, which has the same flat foot. Inter's kerning classes are untouched, since `one.ss01` shares them.
- **One glyph object per glyph.** `one` and `one.tf` used to share an outline object in memory; they are now copied.
- **Build recorded.** `scripts/build_winter.sh` holds the real command. The script defaults now match it: width 1242 and features cv03, cv04, cv05 and cv08.

Before and after: [test/winter-one-spacing.pdf](test/winter-one-spacing.pdf), from `python3 test/one_spacing_study.py`.

### Rebuild

```sh
scripts/build_winter.sh v5.0.2
python3 scripts/compare_winter.py <old dir> dist       # only one, GDEF, GPOS and name should change
python3 scripts/tune_one_kerning.py dist             # every gap should read equal; paste and rebuild if not
python3 test/one_spacing_study.py                    # before and after PDF, plus a Chrome load check
```

### Known leftovers

- Letters before the 1 (`a1`, `L1`, `h1`) sit about 2 to 3 percent of an em tighter than before a 2, from Inter's class kerning. Fine in practice; tune with `scripts/tune_one_kerning.py` if wanted.
- `_1` and `j1` overlap as boxes only; the glyphs sit at different heights.
- Not yet checked in Safari on macOS or Windows DirectWrite.
