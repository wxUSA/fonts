#!/usr/bin/env python3
"""
Before and after study of Winter's 1, rendered to test/winter-one-spacing.pdf.

Usage: python3 test/one_spacing_study.py [GIT_REF]

GIT_REF: (optional) commit holding the "before" Winter files, default HEAD~1.
The "after" files are the ones in dist/. Samples print from fixed-weight
instances, since Chrome embeds variable fonts in PDFs as Type 3, which many
viewers draw badly. A second check loads the real WOFF2 files in Chrome, which
also runs them through its font sanitizer.

CHROME: (optional) browser binary, default google-chrome
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.varLib.instancer import instantiateVariableFont  # noqa: E402

from tune_one_kerning import gap  # noqa: E402

OUT = ROOT / 'test' / 'winter-one-spacing.pdf'
CHROME = os.environ.get('CHROME', 'google-chrome')
STYLES = {'upright': 'WinterVariable', 'italic': 'WinterVariable-Italic'}

# label, style, opsz, wght, size in px
ROWS = (
    ('Text 14 · Regular', 'upright', 14, 400, 30),
    ('Text 14 · Bold', 'upright', 14, 700, 30),
    ('Display 32 · Thin', 'upright', 32, 100, 44),
    ('Display 32 · Regular', 'upright', 32, 400, 44),
    ('Display 32 · Bold', 'upright', 32, 700, 44),
    ('Display 32 · Black', 'upright', 32, 900, 44),
    ('Italic · Semibold', 'italic', 32, 600, 44),
)
SAMPLE = '1.1 · 11.1° · −11 · 1,111 · A1 · …1 · 2.2'
CONTEXT = 'Gusts 41 mph · 1.1 in rain · 31.1°F'
PAIRS = ('1.1', '2.2', 'A1', 'A2', '1,111')


def checkout(ref, folder):
    """Write the Winter TTFs from a git commit into a folder; builds before v5.0.2 lived in Winter/."""
    for stem in STYLES.values():
        for place in ('dist', 'Winter'):
            shown = subprocess.run(['git', 'show', f'{ref}:{place}/{stem}.ttf'], cwd=ROOT, capture_output=True)
            if shown.returncode == 0:
                (folder / f'{stem}.ttf').write_bytes(shown.stdout)
                break
        else:
            sys.exit(f'{ref} has no {stem}.ttf in dist/ or Winter/')


def instance(source, opsz, wght, target):
    if not target.exists():
        static = instantiateVariableFont(TTFont(source), {'opsz': opsz, 'wght': wght})
        static.save(target)
    return target


def gaps(path, opsz, wght):
    """Gaps per 1000 em around the period and before the 1, as HarfBuzz shapes them."""
    font = TTFont(path)
    scale = 1000 / font['head'].unitsPerEm
    return {
        '1 then .': gap(path, font, '1.', opsz, wght) * scale,
        '. then 1': gap(path, font, '.1', opsz, wght) * scale,
        '2 then .': gap(path, font, '2.', opsz, wght) * scale,
        '. then 2': gap(path, font, '.2', opsz, wght) * scale,
        'A then 1': gap(path, font, 'A1', opsz, wght) * scale,
        'A then 2': gap(path, font, 'A2', opsz, wght) * scale,
    }


def page(before, after, work):
    faces, rows = [], []
    for i, (label, style, opsz, wght, size) in enumerate(ROWS):
        for side, folder in (('b', before), ('a', after)):
            ttf = folder / f'{STYLES[style]}.ttf'
            static = instance(ttf, opsz, wght, work / f'{side}-{style}-{opsz}-{wght}.ttf')
            faces.append(f"@font-face{{font-family:'{side}{i}';src:url('{static.as_uri()}')}}")
        italic = ' font-style:italic;' if style == 'italic' else ''
        rows.append(
            f'<tr><th>{label}</th>'
            f'<td style="font-family:b{i};font-size:{size}px">{SAMPLE}</td>'
            f'<td style="font-family:a{i};font-size:{size}px">{SAMPLE}</td></tr>'
            f'<tr class="ctx"><th></th>'
            f'<td style="font-family:b{i}">{CONTEXT}</td><td style="font-family:a{i}">{CONTEXT}</td></tr>')

    table = ['<tr><th>Location</th><th>Build</th>'
             + ''.join(f'<th>{k}</th>' for k in gaps(after / 'WinterVariable.ttf', 14, 400)) + '</tr>']
    for opsz, wght in ((14, 400), (14, 700), (32, 400), (32, 700), (32, 900)):
        for name, folder in (('before', before), ('after', after)):
            values = gaps(folder / 'WinterVariable.ttf', opsz, wght)
            cells = ''.join(f'<td class="{"bad" if v < 0 else ""}">{v:.0f}</td>' for v in values.values())
            table.append(f'<tr class="{name}"><th>{opsz} / {wght}</th><td>{name}</td>{cells}</tr>')

    return f'''<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
{''.join(faces)}
@page {{ size: 17in 11in; margin: 0; }}
body {{ margin: 0; font-family: sans-serif; color: #0f172a; }}
section {{ width: 17in; height: 11in; padding: 0.55in 0.7in; box-sizing: border-box; page-break-after: always; }}
h1 {{ font-size: 34px; margin: 0 0 6px; }}
p.lede {{ font-size: 15px; color: #475569; margin: 0 0 22px; max-width: 1150px; line-height: 1.45; }}
table {{ border-collapse: collapse; width: 100%; }}
th {{ text-align: left; font-size: 12px; color: #64748b; font-weight: 600; padding: 6px 10px 6px 0; white-space: nowrap; }}
td {{ padding: 6px 24px 2px 0; white-space: nowrap; }}
.samples td {{ width: 45%; }}
.ctx td {{ font-size: 18px; padding-bottom: 14px; border-bottom: 1px solid #e2e8f0; }}
.head th {{ font-size: 14px; color: #0f172a; }}
.gaps td, .gaps th {{ font-size: 15px; padding: 7px 14px; border-bottom: 1px solid #e2e8f0; }}
.gaps tr.after td {{ font-weight: 700; }}
.bad {{ color: #dc3545; }}
</style></head><body>
<section>
<h1>Winter's 1: before and after</h1>
<p class="lede">The 1 is the tabular shape in a proportional width. Before, browsers took its width from
Inter's narrow 1, and kerning built for that 1 still pulled punctuation and A against it. After, the width
tables agree, the 1 tightens at display sizes like the other figures, and pairs before it match the 2.</p>
<table class="samples"><tr class="head"><th></th><th>Before</th><th>After</th></tr>{''.join(rows)}</table>
</section>
<section>
<h1>Measured gaps</h1>
<p class="lede">Space between outline bounding boxes, per 1000 em, upright, as shaped by HarfBuzz. After the fix
the 1 lines up with the 2, which has the same flat foot. Red marks overlap.</p>
<table class="gaps">{''.join(table)}</table>
</section>
</body></html>'''


def load_check(folder, work):
    """Load the real WOFF2 files in Chrome; a font its sanitizer rejects fails to load."""
    html = work / 'load.html'
    faces = ''.join(f"@font-face{{font-family:'{stem}';src:url('{(folder / f'{stem}.woff2').as_uri()}')}}"
                    for stem in STYLES.values())
    html.write_text(f'''<!DOCTYPE html><html><head><style>{faces}</style></head><body>
<span style="font-family:WinterVariable">1.1</span><span style="font-family:'WinterVariable-Italic'">1.1</span>
<pre id="out"></pre><script>
Promise.allSettled([...document.fonts].map(f => f.load())).then(r =>
    document.getElementById('out').textContent = JSON.stringify(r.map(x => x.status)));
</script></body></html>''', encoding='utf-8')
    dom = subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={work / "profile"}',
                          '--allow-file-access-from-files', '--virtual-time-budget=5000', '--dump-dom', html.as_uri()],
                         capture_output=True, text=True, check=True).stdout
    status = json.loads(dom.split('<pre id="out">')[1].split('</pre>')[0])
    return status


def main():
    ref = sys.argv[1] if len(sys.argv) > 1 else 'HEAD~1'
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        before = work / 'before'
        before.mkdir()
        checkout(ref, before)
        status = load_check(ROOT / 'dist', work)
        print('Chrome WOFF2 load:', status)
        if any(s != 'fulfilled' for s in status):
            sys.exit('a WOFF2 file failed to load in Chrome')
        html = work / 'study.html'
        html.write_text(page(before, ROOT / 'dist', work), encoding='utf-8')
        subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={work / "profile"}',
                        '--allow-file-access-from-files', '--no-pdf-header-footer', '--virtual-time-budget=10000',
                        f'--print-to-pdf={OUT}', html.as_uri()], capture_output=True, check=True)
    print(OUT)


if __name__ == '__main__':
    main()
