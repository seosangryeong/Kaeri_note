#!/usr/bin/env python3
"""Build one site that holds every project's notes.

    python3 build.py
    python3 -m http.server -d _site 8080

Each project's notes live in projects/<slug>/notes/*.md, its pictures in projects/<slug>/assets/.
The home page is home.md, each project gets its own folder on the site (projects/teraffe -> teraffe/),
the note list stays on the left and the project list sits on the right.

Each note starts with a small header:

    ---
    title: 자성체 탐지
    nav: 자성체 탐지                 (sidebar label, optional)
    date: 기록 2                     (shown above the title)
    ---

Besides normal Markdown (tables, lists, code), notes can use:

    !!! summary "한 줄 요약"          coloured box
    !!! issue "제목"                 problem / cause / fix card (consecutive
        **문제** ...                 cards are laid out side by side)
    !!! lesson "제목"                outlined box
    toc: true (in the header)        page table of contents from the ## and ### headings, in its own
                                     column left of the project list (folds to the top on narrow screens)
    ??? 원리: 제목                    fold-out explanation, closed by default
        (indented Markdown)

Pages are ordered by file name, or by GROUPS below. 00-index.md becomes index.html.
"""
from html import escape
from pathlib import Path
import hashlib
import re
import shutil

import markdown

ROOT = Path(__file__).resolve().parent
OUT = ROOT / '_site'
SITE_TITLE = 'KAERI 연구 노트'
REPO_URL = 'https://github.com/seosangryeong/Kaeri_note'
# 404.html is shown at any depth, so it links from the site root instead of relatively.
SITE_PATH = '/Kaeri_note/'
FONT = ('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/'
        'pretendardvariable-dynamic-subset.min.css')
CSS_VERSION = hashlib.md5((ROOT / 'styles.css').read_bytes()).hexdigest()[:8]
EXTENSIONS = ['tables', 'attr_list', 'admonition', 'fenced_code', 'sane_lists', 'toc', 'md_in_html']

# Order in the right-hand list (most recent first).
# slug = folder under projects/ and on the site, period = shown on the home page and the
# project's overview page here (replaces the date written in the project's 00-index.md).
PROJECTS = [
    {'slug': 'fr3', 'name': 'FR3 로봇팔',
     'period': '2026.09 – 진행 중'},
    {'slug': 'teraffe', 'name': 'Teraffe 고소작업로봇',
     'period': '2026.04 – 진행 중'},
    {'slug': 'piperobot', 'name': 'PipeRobot 배관 로봇',
     'period': '2024.12 – 2025.12'},
    {'slug': 'kanake', 'name': 'Kanake 뱀로봇',
     'period': '2024.03 – 2025.12'},
    {'slug': 'other', 'name': '기타 프로젝트',
     'period': '2023.06 – 2026.02', 'collection': True},
]

# Sidebar groups, in display order: (group name, note file names without .md). Only the group of the
# open page starts unfolded. A project that is not listed here keeps a flat list, and a note missing
# from its project's groups is listed below them.
GROUPS = {
    'teraffe': [
        ('개요', ['00-index', '00b-hardware-parts']),
        ('실제 로봇', ['06-real-hardware', '07-real-lift']),
        ('시뮬레이션 제어', ['01-sim-drive', '02-sim-leveling', '03-sim-supportarm-llm', '04-sim-panda',
                      '05-sim-valve', '10-mujoco-sim']),
        ('강화학습 · 주행과 계단', ['09-rl-navigation', '11-mujoco-rl', '12-mujoco-loco',
                           '12b-mujoco-loco-analysis', '12c-mujoco-new-robot', '13-mujoco-sim2sim']),
        ('강화학습 · 미로 길 찾기', ['12d-mujoco-nav', '12e-mujoco-nav-framework',
                            '12f-mujoco-nav-rl-methods']),
    ],
}


# ---------- Markdown ----------

def render(text):
    from markdown.extensions.toc import slugify_unicode
    return markdown.markdown(text, extensions=EXTENSIONS,
                             extension_configs={'toc': {'slugify': slugify_unicode}})


def page_toc(body):
    """Links to the h2 and h3 sections of a rendered note."""
    items = ''
    for level, anchor, inner in re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body, flags=re.S):
        label = re.sub(r'<[^>]+>', '', inner).strip()
        sub = ' class="sub"' if level == '3' else ''
        items += f'<li{sub}><a href="#{anchor}">{label}</a></li>'
    return f'<ol>{items}</ol>' if items else ''


def read_note(path):
    text = path.read_text(encoding='utf-8')
    meta = {}
    if text.startswith('---'):
        head, text = text[3:].split('\n---', 1)
        for line in head.strip().splitlines():
            key, _, value = line.partition(':')
            meta[key.strip()] = value.strip()
    return meta, text


def fold_outs(text):
    """'??? title' + indented block -> <details> (inner Markdown rendered)."""
    lines = text.split('\n')
    out, i = [], 0
    while i < len(lines):
        match = re.match(r'^\?\?\?\s+(.*)$', lines[i])
        if not match:
            out.append(lines[i])
            i += 1
            continue
        title, block = match.group(1), []
        i += 1
        while i < len(lines) and (lines[i].startswith('    ') or not lines[i].strip()):
            block.append(lines[i][4:])
            i += 1
        inner = render('\n'.join(block)).replace('\n\n', '\n')
        out += ['', f'<details class="explain"><summary>{escape(title)}</summary>'
                    f'<div class="body">{inner}</div></details>', '']
    return '\n'.join(out)


def html_name(stem):
    return 'index.html' if stem.endswith('index') else f'{stem}.html'


def polish(html):
    html = re.sub(r'href="([\w-]+)\.md(#[^"]*)?"',
                  lambda m: f'href="{html_name(m.group(1))}{m.group(2) or ""}"', html)
    html = html.replace('<table>', '<div class="table-wrap"><table>').replace('</table>', '</table></div>')
    html = re.sub(r'(<div class="admonition issue">.*?</div>)',
                  lambda m: re.sub(r'(<p><strong>[^<]*</strong>)\s+', r'\1', m.group(1)), html, flags=re.S)
    card = r'<div class="admonition issue">.*?</div>'
    return re.sub(rf'(?:{card}\s*)+',
                  lambda m: f'<div class="issues">{m.group(0)}</div>\n', html, flags=re.S)


# ---------- page frame ----------

# highlights the section currently on screen in the page table of contents
TOC_SCRIPT = """<script>
(() => {
  const links = [...document.querySelectorAll('.page-toc a')];
  const heads = links.map(a => document.getElementById(decodeURIComponent(a.hash.slice(1)))).filter(Boolean);
  if (!heads.length) return;
  const box = document.querySelector('.page-toc .sticky');
  const mark = () => {
    let cur = heads[0];
    for (const h of heads) if (h.getBoundingClientRect().top < 120) cur = h;
    links.forEach(a => {
      const on = decodeURIComponent(a.hash.slice(1)) === cur.id;
      if (on && !a.classList.contains('current') && box.clientHeight) {
        const top = a.getBoundingClientRect().top - box.getBoundingClientRect().top;
        if (top < 0 || top > box.clientHeight - 40) box.scrollTop += top - box.clientHeight / 2;
      }
      a.classList.toggle('current', on);
    });
  };
  document.addEventListener('scroll', mark, {passive: true});
  mark();
})();
</script>"""

PAGE_SCRIPT = """<script>
(() => {
  const side = document.querySelector('.side');
  const narrow = matchMedia('(max-width: 900px)');
  const fold = () => { if (side) side.open = !narrow.matches; };
  narrow.addEventListener('change', fold);
  fold();
  document.querySelectorAll('.content img').forEach(img => {
    if (img.closest('a, .gallery, .shots')) return;
    const link = document.createElement('a');
    link.href = img.src;
    link.target = '_blank';
    link.rel = 'noopener';
    link.className = 'zoom';
    link.title = '원본 크기로 보기';
    img.replaceWith(link);
    link.append(img);
  });
})();
</script>"""


def project_list(current, up):
    """Right-hand list of projects. `up` is '' on the home page, '../' inside a project."""
    home = ' class="current" aria-current="page"' if current is None else ''
    items = f'<li><a href="{up}index.html"{home}>전체 개요</a></li>'
    for p in PROJECTS:
        cur = ' class="current"' if p['slug'] == current else ''
        items += f'<li><a href="{up}{p["slug"]}/index.html"{cur}>{escape(p["name"])}</a></li>'
    return items


def page(*, title, description, body, left, current, up, when='', toc=''):
    full = SITE_TITLE if title == SITE_TITLE else f'{title} | {SITE_TITLE}'
    when = f'<p class="meta">{escape(when)}</p>' if when else ''
    projects = project_list(current, up)
    left_nav = (f'<nav class="sidebar" aria-label="기록 목록"><div class="sticky">'
                f'<details class="side" open><summary>기록 목록</summary><ol>{left}</ol></details>'
                f'</div></nav>') if left else ''
    layout = 'layout' if left else 'layout no-left'
    toc_side = toc_inline = toc_script = ''
    if toc:
        layout += ' has-toc'
        toc_side = (f'<nav class="page-toc" aria-label="이 페이지 목차"><div class="sticky">'
                    f'<p class="toc-title">이 페이지</p>{toc}</div></nav>')
        toc_inline = f'<details class="toc-inline"><summary>이 페이지 목차</summary>{toc}</details>'
        toc_script = TOC_SCRIPT
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{escape(description)}">
<title>{escape(full)}</title>
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{FONT}">
<link rel="stylesheet" href="{up}styles.css?v={CSS_VERSION}">
</head>
<body>
<header class="site-header"><div class="inner">
<a class="brand" href="{up}index.html">{SITE_TITLE}</a>
<a class="header-link" href="{REPO_URL}">GitHub</a>
</div>
<nav class="project-strip" aria-label="프로젝트"><ol>{projects}</ol></nav>
</header>
<div class="{layout}">
{left_nav}
<main class="content">
<header class="note-head">{when}<h1>{escape(title)}</h1></header>
{toc_inline}
{body}
</main>
{toc_side}
<nav class="projects" aria-label="프로젝트 목록"><div class="sticky">
<p class="projects-title">프로젝트</p><ol>{projects}</ol>
</div></nav>
</div>
<footer class="site-footer">seosangryeong · {SITE_TITLE}</footer>
{PAGE_SCRIPT}
{toc_script}
</body>
</html>
'''


def left_nav(notes, name, slug):
    items = {}
    for other, m, _ in notes:
        label = escape(m.get('nav', m['title']))
        current = ' class="current" aria-current="page"' if other == name else ''
        items[other] = f'<li><a href="{other}"{current}>{label}</a></li>'
    nav = ''
    for title, stems in GROUPS.get(slug, []):
        names = [html_name(stem) for stem in stems]
        unfold = ' open' if name in names else ''
        links = ''.join(items.pop(n) for n in names)
        nav += (f'<li><details class="group"{unfold}><summary>{escape(title)}</summary>'
                f'<ol>{links}</ol></details></li>')
    return nav + ''.join(items.values())


# ---------- build ----------

def load(project):
    folder = ROOT / 'projects' / project['slug']
    if not (folder / 'notes').is_dir():
        raise SystemExit(f'notes not found: {folder}/notes')
    notes = []
    for path in sorted((folder / 'notes').glob('*.md')):
        meta, text = read_note(path)
        notes.append((html_name(path.stem), meta, text))
    return folder, notes


def build_project(project, folder, notes):
    out = OUT / project['slug']
    (out / 'assets').mkdir(parents=True)
    for asset in (folder / 'assets').iterdir():
        if asset.is_file():
            shutil.copy(asset, out / 'assets' / asset.name)
    for name, meta, text in notes:
        body = polish(render(fold_outs(text)))
        title = meta['title']
        # A collection of unrelated projects: its period covers all of them, so don't show it on
        # the first project's page.
        on_index = name == 'index.html' and not project.get('collection')
        when = project['period'] if on_index else meta.get('date', '')
        toc = page_toc(body) if meta.get('toc', '').lower() == 'true' else ''
        (out / name).write_text(page(
            title=title, description=meta.get('description', title), body=body,
            left=left_nav(notes, name, project['slug']), current=project['slug'], up='../',
            when=when, toc=toc), encoding='utf-8')


def home():
    """Home page: research overview written in home.md. {{period:slug}} -> the project's period."""
    periods = {p['slug']: p['period'] for p in PROJECTS}
    text = re.sub(r'\{\{period:(\w+)\}\}', lambda m: periods[m.group(1)],
                  (ROOT / 'home.md').read_text(encoding='utf-8'))
    return page(title=SITE_TITLE, description='원자력 시설에서 사람 대신 일하는 로봇 연구 기록.',
                body=polish(render(text)), left='', current=None, up='')


def main():
    loaded = [(p, load(p)) for p in PROJECTS]
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / 'assets').mkdir(parents=True)
    shutil.copy(ROOT / 'styles.css', OUT / 'styles.css')
    for asset in (ROOT / 'assets').iterdir():
        shutil.copy(asset, OUT / 'assets' / asset.name)

    for project, (folder, notes) in loaded:
        build_project(project, folder, notes)
    (OUT / 'index.html').write_text(home(), encoding='utf-8')
    (OUT / '404.html').write_text(page(
        title='페이지를 찾을 수 없습니다', description='없는 페이지',
        body=f'<p>주소가 바뀌었거나 없는 페이지입니다. <a href="{SITE_PATH}index.html">처음 화면</a>에서 '
             '프로젝트를 고르세요.</p>',
        left='', current=None, up=SITE_PATH), encoding='utf-8')
    total = sum(len(n) for _, (_, n) in loaded)
    print(f'built {total} notes from {len(loaded)} projects -> {OUT.relative_to(ROOT)}/')


if __name__ == '__main__':
    main()
