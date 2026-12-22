# Changelog

Assets releases are published to the S3 bucket; the tag on each commit matches the release. See [README.md](README.md) for the layout.

## v5.0.3, 2026-12-21

### Fixed: Winter features skipped the frozen alternates

Freezing `cv03 cv04 cv05 cv08` pointed cmap at the open 6 and 9, the tailed l and the serifed I, but every other lookup still keyed on the original glyphs. The build now adds each alternate wherever its original is a lookup input; 1,373 entries per face. GPOS is unchanged, since Inter kerns the alternates as glyphs of their own.

- **Tabular figures.** With `tnum`, 6 and 9 kept proportional widths and a different glyph build, so `1739` rendered with an uneven 9 in Firefox and columns drifted. All ten digits are now tabular.
- **Superscripts, subscripts and fractions.** `sups`, `subs`, `sinf`, `numr`, `dnom` and `frac` now reach 6, 9 and l. Fractions with a 6 or 9, such as `1/9`, did not format before.

### Added: static TTFs

`scripts/static_fonts.py` cuts every named instance of Winter and Flash into `dist/static/`, 27 files, named for desktop and office apps. Moved here from the brand repo's tools.

### Added: Flash

Heading face built from Sofia Sans 4.101, moved here from the brand work where it was drawn up as "Sofia Cut". Details in [Flash/README.md](Flash/README.md).

- **Sharp corners.** Tiny corner radii become sharp corners, so the `a` tail and stem joints read the same everywhere. Turns sharper than 125° are left alone, as are accent marks, so comma accents such as `ș ț ď ľ` keep their tails.
- **Closed 4.** Redrawn at every master; at thin weights the stem moves left so the counter still peaks below the top. The open 4 stays on `cv02`. Kerning after the closed 4 is removed, since it was drawn for the open top.
- **One-story g.** From Sofia's Bulgarian de, spaced and kerned like `q`. Two-story on `ss02`, including `ğ ġ ģ`; the eared original on `cv10`.
- **Slashed zero** on the `zero` feature, kerned like the zero.
- **Winter metrics.** Scaled to Winter's cap height of 0.728 em with Winter's ascent and descent; Windows clipping bounds cover the heaviest weight.
- **Clean tables.** Hinting removed, HVAR rebuilt from the edited outlines, family renamed, original copyright kept.

### Changed

- Built fonts live in `dist/`, tools in `scripts/`; `Winter/` and `Flash/` hold notes and licenses, `Inter/` and `Sofia/` the untouched sources.
- New specimen pages, `Winter/preview-Winter.html` and `Flash/preview-Flash.html`, with light and dark modes.
- Removed the Interludes and Inter SemiBold test fonts and the older study pages.

## v5.0.2, 2026-12-12

Fixes the spacing around Winter's `1`, which crowded periods and commas in `1.1` and collided with `A` at bold display sizes.

- **Width tables agree.** The `1` copied its outline from `one.tf` but kept Inter's narrow-1 entry in `HVAR`, the table browsers read widths from. At display sizes it was up to 200 units narrower than its outline needed, so its ink ran past its own advance at thin weights.
- **Spaced like a proportional figure.** The tabular shape kept one width at every weight and optical size. The `1` now takes the average change in side bearings of the other proportional figures, so it tightens at display sizes with them. At the default location nothing changes: width 1242.
- **Side bearings match the outline.** hmtx said 222 while the outline started at 225 upright and 133 italic, so renderers that trust hmtx shifted the italic 1. The extra width is now split in the tabular 1's own left-to-right balance.
- **Kerning before the 1.** Inter kerns `.` `,` `…` `A` `\` toward its narrow, footless 1. A separate lookup now eases those pairs so each matches the gap before a `2`, which has the same flat foot. Inter's kerning classes are untouched, since `one.ss01` shares them.
- **One glyph object per glyph.** `one` and `one.tf` used to share an outline object in memory; they are now copied.
- **Build recorded.** The build script holds the real command. The script defaults now match it: width 1242 and features cv03, cv04, cv05 and cv08.

Before and after: [test/winter-one-spacing.pdf](test/winter-one-spacing.pdf), from `python3 test/one_spacing_study.py`.

### Rebuild

```sh
scripts/build_winter.sh v5.0.2
python3 scripts/compare_winter.py <old dir> dist    # only one, GDEF, GPOS and name should change
python3 scripts/tune_one_kerning.py dist            # every gap should read equal; paste and rebuild if not
python3 test/one_spacing_study.py                   # before and after PDF, plus a Chrome load check
```

### Known leftovers

- Letters before the 1 (`a1`, `L1`, `h1`) sit about 2 to 3 percent of an em tighter than before a 2, from Inter's class kerning. Fine in practice; tune with `scripts/tune_one_kerning.py` if wanted.
- `_1` and `j1` overlap as boxes only; the glyphs sit at different heights.
- Not yet checked in Safari on macOS or Windows DirectWrite.
