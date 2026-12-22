# Katabatic fonts

Open fonts used by Katabatic Weather, with the untouched originals they are built from.

| Folder | What |
| --- | --- |
| `Inter/` | Inter 4.001, as released |
| `Sofia/` | Sofia Sans 4.101, as released |
| `Winter/` | Notes, license and specimen page for Winter, built from Inter |
| `Flash/` | Notes, license and specimen page for Flash, built from Sofia Sans |
| `dist/` | Built fonts: TTF, WOFF and WOFF2; static TTFs per weight in `dist/static/` |
| `scripts/` | Build and check tools |
| `test/` | Studies |

## Fonts

- **Winter**: body, interface and data. Inter with a wider, footed `1` and frozen character variants. See [Winter/README.md](Winter/README.md).
- **Flash**: headings. Sofia Sans with sharp corners, a closed `4` and a one-story `g`, fitted to Winter's metrics. See [Flash/README.md](Flash/README.md).

## Build

```sh
scripts/build_winter.sh v5.0.3    # Inter -> dist/Winter*
scripts/build_flash.sh v5.0.3     # Sofia Sans -> dist/Flash*, needs Winter first
python3 -I scripts/static_fonts.py  # dist/*Variable.ttf -> dist/static, one TTF per weight
```

The static TTFs are for desktop and office apps, which only pair Regular with Bold: Regular, Italic, Bold and Bold Italic link as one family, other weights carry typographic family names. Winter is cut at its 14 pt optical size. On Linux, copy `dist/static/` to `~/.local/share/fonts/katabatic/` and run `fc-cache -f`.

The release label is optional; it is added to each font's version string. Needs Python 3 with `fonttools`, `brotli` and `pyftfeatfreeze`. The study and tuning scripts also use `hb-shape` from HarfBuzz and Chrome.

Each face has a specimen page, `Winter/preview-Winter.html` and `Flash/preview-Flash.html`. Open one in a browser; it loads the fonts from `dist/`, so it always shows the latest build.

## License

All fonts here are under the SIL Open Font License 1.1. Each folder carries its license: `Inter/LICENSE.txt`, `Sofia/OFL.txt`, `Winter/LICENSE.txt`, `Flash/LICENSE.txt`. Changes are listed in [CHANGELOG.md](CHANGELOG.md).
