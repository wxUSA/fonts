# Flash

Heading face for Katabatic Weather. Built from [Sofia Sans](https://github.com/lettersoup/Sofia-Sans) 4.101 Variable (`../Sofia/`) with these changes:

- Sharp corners: the tiny corner radii become sharp corners. Accent marks keep their shapes.
- Closed `4` by default; the open 4 stays available as `cv02`, as in Inter.
- One-story `g` by default, drawn by the Sofia designers as the Bulgarian Cyrillic de. Two-story `g` on `ss02`, the original eared `g` on `cv10`.
- Slashed zero on the `zero` feature.
- Scaled to Winter's cap height, with Winter's ascent and descent, so the two share line boxes.
- Hinting removed; family renamed to Flash.

Axis: `wght` 1 to 1000. Upright only.

- Files: `../dist/FlashVariable.{ttf,woff,woff2}`
- Build: `scripts/build_flash.sh [release]`, after Winter. Glyph changes are in `scripts/flash_cut.py`.
- Specimen: `preview-Flash.html`
- Alternate: `python3 scripts/build_flash.py --straight --out <dir>` also squares the flared stem feet, as Sofia Straight.

License: SIL Open Font License 1.1, see `LICENSE.txt`. Copyright The Sofia Sans Project Authors; modifications by Katabatic Weather.
