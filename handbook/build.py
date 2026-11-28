#!/usr/bin/env python3
"""「질문 잡지 만들기 교사용 수첩」 HTML을 만든다(파이썬 표준 라이브러리만 쓴다).

    python3 handbook/build.py            # handbook/dist/handbook.html

읽는 차례: handbook/intro.md(있으면), SKILL.md의 원칙 넷과 단계 지도와 기본 꼭지,
stages/w00…w13, templates/prompts.md, forms.md, plan.md, reference/layout.md, case-2026.md,
handbook/install.md(있으면, 스킬 받는 곳).
PDF는 크롬 인쇄(A4, 배경 그래픽 켜기)나 Playwright page.pdf({ preferCSSPageSize: true, printBackground: true })로 뽑는다.
"""
import html
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / 'skill' / 'question-magazine'
HERE = ROOT / 'handbook'
OUT = HERE / 'dist' / 'handbook.html'

ACCENT = '#1F5F8B'
SKILL_SECTIONS = [('##', '바꾸지 않는 원칙 넷'), ('##', '단계 지도'), ('###', '기본 꼭지')]
# 사람이 읽는 수첩에는 맞지 않는 AI에게 하는 말(SKILL.md)
SKIP_PARAGRAPHS = ('네가 ',)
BOX_BREAK_LINES = 24     # 인쇄 줄로 어림해 이보다 긴 상자는 쪽에서 나뉘어도 된다(한 줄 46자 안팎)
TABLE_BREAK_ROWS = 12    # 이보다 긴 표는 쪽에서 나뉘어도 된다
SHORT_LIST_ITEMS = 6     # 이 이하인 목록은 쪽에서 나누지 않는다


class Chapter:
    def __init__(self, key, title, text, group, shift=0, kicker=''):
        self.key, self.title, self.text, self.group, self.shift, self.kicker = key, title, text, group, shift, kicker
        self.subtitles = []


def read(path):
    return unicodedata.normalize('NFC', path.read_text(encoding='utf-8'))


def split_title(text):
    """맨 앞 '# 제목' 줄을 떼어 (제목, 나머지)로 돌려준다."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip():
            match = re.match(r'^#\s+(.*)$', line)
            if match:
                return match.group(1).strip(), '\n'.join(lines[index + 1:])
            break
    return '', text


def skill_excerpt(text):
    """SKILL.md에서 정한 절만 꺼내 ##로 맞춘다."""
    lines = text.splitlines()
    parts = []
    for marks, title in SKILL_SECTIONS:
        start = next((i for i, line in enumerate(lines) if re.match(rf'^{marks}\s+{re.escape(title)}\s*$', line)), None)
        if start is None:
            print(f'알림: SKILL.md에서 「{title}」 절을 찾지 못했습니다.', file=sys.stderr)
            continue
        level = len(marks)
        end = len(lines)
        for i in range(start + 1, len(lines)):
            match = re.match(r'^(#{1,6})\s', lines[i])
            if match and len(match.group(1)) <= level:
                end = i
                break
        body = lines[start + 1:end]
        shift = level - 2
        body = [re.sub(r'^(#{2,6})(\s)', lambda m: '#' * max(2, len(m.group(1)) - shift) + m.group(2), line) for line in body]
        body = [line for line in body if not line.startswith(SKIP_PARAGRAPHS)]
        parts.append('## ' + title + '\n' + '\n'.join(body))
    return '\n\n'.join(parts)


def collect():
    chapters = []
    intro = HERE / 'intro.md'
    if intro.exists():
        title, body = split_title(read(intro))
        chapters.append(Chapter('intro', title or '이 수첩을 쓰는 법', body, '들어가며'))
    chapters.append(Chapter('skill', '원칙과 단계 지도', skill_excerpt(read(SKILL / 'SKILL.md')), '들어가며'))
    stage_files = sorted(SKILL.glob('stages/w*.md'), key=lambda p: int(re.match(r'w(\d+)', p.name).group(1)))
    for path in stage_files:
        title, body = split_title(read(path))
        chapters.append(Chapter(path.stem, title, body, '주차별 진행', kicker='주차별 진행'))
    extras = [('templates/prompts.md', None), ('templates/forms.md', None), ('templates/plan.md', '운영 계획서 틀'),
              ('reference/layout.md', None), ('reference/case-2026.md', None)]
    for rel, override in extras:
        path = SKILL / rel
        if not path.exists():
            print(f'알림: {rel}이 없어 건너뜁니다.', file=sys.stderr)
            continue
        text = read(path)
        if override:
            # 계획서 틀은 파일 제목 자체가 틀의 일부다. 한 단계씩 내려 그대로 싣는다.
            chapters.append(Chapter(Path(rel).stem, override, text, '자료', shift=1, kicker='자료'))
        else:
            title, body = split_title(text)
            chapters.append(Chapter(Path(rel).stem, title, body, '자료', kicker='자료'))
    outro = HERE / 'install.md'
    if outro.exists():
        title, body = split_title(read(outro))
        chapters.append(Chapter('outro', title or '스킬 받는 곳', body, '자료'))
    return chapters


# ---------- 경로 글자를 수첩 쪽 제목으로 ----------

def short_title(title):
    return re.sub(r'\s*\(.*$', '', title).strip()


def path_map(chapters):
    mapping = {}
    by_key = {chapter.key: chapter for chapter in chapters}
    for chapter in chapters:
        if chapter.key.startswith('w'):
            mapping[f'stages/{chapter.key}.md'] = (short_title(chapter.title), chapter.key)
    names = {'templates/prompts.md': 'prompts', 'templates/forms.md': 'forms', 'templates/plan.md': 'plan',
             'reference/layout.md': 'layout', 'reference/case-2026.md': 'case-2026'}
    for rel, key in names.items():
        if key in by_key:
            label = '사례' if key == 'case-2026' else short_title(by_key[key].title)
            mapping[rel] = (label, key)
    mapping['SKILL.md'] = ('원칙과 단계 지도', 'skill')
    return mapping


# ---------- 글 안 꾸밈 ----------

def inline(text, paths):
    out = []
    for index, part in enumerate(re.split(r'(`[^`]+`)', text)):
        if index % 2:
            code = part[1:-1]
            if code in paths:
                label, key = paths[code]
                out.append(f'<a class="ref" href="#ch-{key}">「{html.escape(label)}」</a>')
            elif re.fullmatch(r'(?:scripts|assets)/[\w.-]+', code):
                out.append(f'<code>{html.escape(code.split("/", 1)[1])}</code>')
            else:
                out.append(f'<code>{html.escape(code)}</code>')
            continue
        piece = html.escape(part, quote=False)
        # 수첩에는 SKILL.md의 '말투' 절이 없다. 같은 규칙이 든 「조판과 인쇄」의 '편집부 글'로 보낸다.
        piece = re.sub(r"SKILL\.md의 '말투' 규칙", lambda m: '<a class="ref" href="#ch-layout">「조판과 인쇄」</a>의 \'편집부 글\' 규칙', piece)
        piece = re.sub(r'SKILL\.md', lambda m: f'<a class="ref" href="#ch-skill">「{paths["SKILL.md"][0]}」</a>', piece)
        piece = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', piece)
        piece = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2">\1</a>', piece)
        out.append(piece)
    return ''.join(out)


def split_row(line):
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|') and not line.endswith('\\|'):
        line = line[:-1]
    cells, buffer, in_code = [], '', False
    for i, ch in enumerate(line):
        if ch == '`':
            in_code = not in_code
        if ch == '|' and not in_code and (i == 0 or line[i - 1] != '\\'):
            cells.append(buffer)
            buffer = ''
        else:
            buffer += ch
    cells.append(buffer)
    return [cell.strip().replace('\\|', '|') for cell in cells]


# ---------- 블록 ----------

LIST_RE = re.compile(r'^(\s*)([-*]|\d+\.)\s+(.*)$')


def render_table(rows, paths):
    head, body = rows[0], rows[1:]
    stage_column = [i for i, cell in enumerate(head) if cell == '파일'
                    and body and all(re.fullmatch(r'`stages/[\w-]+\.md`', row[i] if i < len(row) else '') for row in body)]
    for i in stage_column:
        head = head[:i] + ['수첩 쪽'] + head[i + 1:]
    long = ' long' if len(body) > TABLE_BREAK_ROWS else ''
    out = [f'<div class="table-wrap{long}"><table>', '<thead><tr>']
    out += [f'<th>{inline(cell, paths)}</th>' for cell in head]
    out.append('</tr></thead><tbody>')
    for row in body:
        row = row + [''] * (len(head) - len(row))
        out.append('<tr>' + ''.join(f'<td>{inline(cell, paths)}</td>' for cell in row[:len(head)]) + '</tr>')
    out.append('</tbody></table></div>')
    return '\n'.join(out)


def render_box(lines, lang):
    text = '\n'.join(lines)
    printed = sum(max(1, -(-len(line) // 46)) for line in lines)
    long = ' long' if printed > BOX_BREAK_LINES else ''
    if lang in ('sh', 'bash', 'shell', 'zsh'):
        return (f'<figure class="box command{long}"><figcaption>명령</figcaption>'
                f'<pre>{html.escape(text)}</pre></figure>')
    return (f'<figure class="box copy{long}"><figcaption>복사해 쓰는 글</figcaption>'
            f'<pre>{html.escape(text)}</pre></figure>')


def render_list(items, paths):
    """items: [(들여쓰기, 표지, 글, [이어지는 줄])]. 한 단계 들여쓰기까지 받는다."""
    base = items[0][0]
    short = sum(1 for item in items if item[0] <= base) <= SHORT_LIST_ITEMS
    out, stack = [], []          # stack: (ol/ul, 단계)
    for indent, marker, text, extra in items:
        level = 1 if indent > base else 0
        kind = 'ol' if marker[0].isdigit() else 'ul'
        while stack and (stack[-1][1] > level or (stack[-1][1] == level and stack[-1][0] != kind)):
            out.append(f'</li></{stack.pop()[0]}>')
        if stack and stack[-1][1] == level:
            out.append('</li>')
        else:
            start = int(marker[:-1]) if kind == 'ol' else 1
            attrs = (f' start="{start}"' if start != 1 else '') + (' class="short"' if short and level == 0 else '')
            out.append(f'<{kind}{attrs}>')
            stack.append((kind, level))
        body = inline(text, paths) + ''.join('<br>' + inline(line, paths) for line in extra)
        out.append(f'<li>{body}')
    while stack:
        out.append(f'</li></{stack.pop()[0]}>')
    return ''.join(out)


def render_blocks(text, paths, shift, chapter):
    lines = text.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        fence = re.match(r'^\s*```\s*([\w-]*)', line)
        if fence:
            lang, body = fence.group(1), []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith('```'):
                body.append(lines[i])
                i += 1
            i += 1
            out.append(render_box(body, lang))
            continue
        heading = re.match(r'^(#{1,6})\s+(.*)$', stripped)
        if heading:
            level = min(4, len(heading.group(1)) + shift)
            level = max(2, level)
            title = heading.group(2).strip()
            if level == 2 and re.match(r'^\d+주', title):
                chapter.subtitles.append(title)
            out.append(f'<h{level}>{inline(title, paths)}</h{level}>')
            i += 1
            continue
        if re.fullmatch(r'-{3,}|\*{3,}', stripped):
            out.append('<hr>')
            i += 1
            continue
        if stripped.startswith('|') and i + 1 < len(lines) and re.match(r'^\s*\|?\s*:?-{3,}', lines[i + 1]):
            rows = [split_row(lines[i])]
            i += 2
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(split_row(lines[i]))
                i += 1
            out.append(render_table(rows, paths))
            continue
        if stripped.startswith('>'):
            quote = []
            while i < len(lines) and lines[i].strip().startswith('>'):
                quote.append(re.sub(r'^\s*>\s?', '', lines[i]))
                i += 1
            out.append('<blockquote><p>' + '<br>'.join(inline(q, paths) for q in quote if q.strip()) + '</p></blockquote>')
            continue
        if LIST_RE.match(line):
            items = []
            while i < len(lines):
                current = lines[i]
                match = LIST_RE.match(current)
                if match:
                    items.append((len(match.group(1)), match.group(2), match.group(3), []))
                    i += 1
                    continue
                if current.strip() and current[:1] in (' ', '\t') and items:
                    items[-1][3].append(current.strip())
                    i += 1
                    continue
                if not current.strip():
                    # 빈 줄 뒤에 같은 목록이 이어지면 한 목록으로 둔다
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and LIST_RE.match(lines[j]) and len(LIST_RE.match(lines[j]).group(1)) >= items[0][0] \
                            and (LIST_RE.match(lines[j]).group(2)[0].isdigit() == items[0][1][0].isdigit()):
                        i = j
                        continue
                break
            out.append(render_list(items, paths))
            continue
        para = []
        while i < len(lines):
            current = lines[i]
            s = current.strip()
            if not s or LIST_RE.match(current) or s.startswith(('|', '>', '```', '#')) or re.fullmatch(r'-{3,}', s):
                break
            para.append(s)
            i += 1
        if not para:
            para.append(stripped)
            i += 1
        out.append('<p>' + '<br>'.join(inline(p, paths) for p in para) + '</p>')
    return '\n'.join(out)


# ---------- 쪽 ----------

CSS = """
:root {
  --accent: %(accent)s;
  --ink: #1d1f21;
  --muted: #5b6168;
  --line: #d5d9de;
  --paper: #ffffff;
  --box: #f1f3f5;
  --sans: 'Pretendard', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
  --serif: 'Noto Serif KR', 'AppleMyungjo', 'Batang', serif;
  --mono: Menlo, Consolas, 'Pretendard', monospace;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%%; }
body {
  margin: 0; background: #e9ecef; color: var(--ink);
  font-family: var(--serif); font-size: 10.5pt; line-height: 1.7;
  word-break: keep-all; overflow-wrap: anywhere;
}
main { max-width: 46rem; margin: 0 auto; padding: 0 16px 48px; }
section.chapter, section.toc, section.cover {
  background: var(--paper); margin: 24px 0 0; padding: 32px clamp(16px, 5vw, 48px);
}
h1, h2, h3, h4, figcaption, th, td, .kicker, .toc, .cover { font-family: var(--sans); }
h1 { font-size: 22pt; line-height: 1.3; font-weight: 800; margin: 0 0 18pt; color: var(--ink); text-wrap: balance; }
h2 { font-size: 14pt; line-height: 1.4; font-weight: 700; margin: 22pt 0 8pt; color: var(--accent); text-wrap: balance;
     padding-top: 6pt; border-top: 1.5pt solid var(--accent); }
h3 { font-size: 11.5pt; line-height: 1.45; font-weight: 700; margin: 16pt 0 6pt; text-wrap: balance; }
h4 { font-size: 10.5pt; font-weight: 700; margin: 12pt 0 4pt; }
.kicker { font-size: 9pt; font-weight: 700; letter-spacing: 0.08em; color: var(--accent); margin: 0 0 4pt; }
p { margin: 0 0 8pt; text-wrap: pretty; orphans: 2; widows: 2; }
strong { font-family: var(--sans); font-weight: 700; }
a { color: inherit; text-decoration: none; }
a.ref { color: var(--accent); font-family: var(--sans); font-weight: 600; }
code { font-family: var(--mono); font-size: 0.86em;
       background: var(--box); padding: 0.05em 0.3em; border-radius: 2px; overflow-wrap: anywhere; }
ul, ol { margin: 0 0 8pt; padding-left: 1.4em; }
li { margin: 0 0 3pt; }
li > ul, li > ol { margin: 3pt 0 0; }
hr { border: 0; border-top: 1px solid var(--line); margin: 18pt 0; }
hr:has(+ h2) { display: none; }
blockquote { margin: 0 0 10pt; padding: 6pt 12pt; border-left: 3pt solid var(--line); color: #33383d; }
blockquote p { margin: 0; }
.table-wrap { margin: 6pt 0 12pt; overflow-x: auto; }
table { border-collapse: collapse; width: 100%%; font-size: 9pt; line-height: 1.55; }
th, td { border: 0.75pt solid var(--line); padding: 4pt 6pt; vertical-align: top; text-align: left; overflow-wrap: break-word; }
th { background: var(--box); font-weight: 700; }
td code { font-size: 0.92em; }
figure.box { margin: 8pt 0 12pt; }
figure.box figcaption { font-size: 8pt; font-weight: 700; color: var(--accent); margin: 0 0 3pt; letter-spacing: 0.04em; }
figure.box pre { margin: 0; padding: 8pt 12pt; background: var(--box); border-left: 3.5pt solid var(--accent);
                 white-space: pre-wrap; word-break: keep-all; overflow-wrap: anywhere; }
figure.copy pre { font-family: var(--serif); font-size: 10pt; line-height: 1.65; }
figure.command pre { font-family: var(--mono); font-size: 8.5pt; line-height: 1.55; }

/* 표지 */
section.cover { display: flex; flex-direction: column; min-height: 70vh; padding-top: 48px; padding-bottom: 48px; }
.cover .label { font-size: 11pt; font-weight: 700; color: var(--accent); letter-spacing: 0.12em; margin: 0 0 14pt; }
.cover .rule { height: 5pt; background: var(--accent); width: 64pt; margin: 0 0 22pt; }
.cover h1 { font-size: clamp(30pt, 9vw, 54pt); line-height: 1.12; font-weight: 800; margin: 0 0 18pt; letter-spacing: -0.01em; }
.cover .sub { font-size: 13pt; line-height: 1.5; font-weight: 500; margin: 0; color: #33383d; }
.cover .motto { margin-top: auto; padding-top: 40pt; font-size: 15pt; line-height: 1.5; font-weight: 700; color: var(--accent); }
.cover .by { margin: 18pt 0 0; font-size: 10pt; line-height: 1.7; color: var(--muted); font-weight: 500; }

/* 차례 */
.toc h1 { margin-bottom: 14pt; }
.toc .group { font-size: 9pt; font-weight: 700; color: var(--accent); letter-spacing: 0.08em; margin: 14pt 0 4pt; }
.toc ol { list-style: none; padding: 0; margin: 0; }
.toc li { margin: 0; padding: 4pt 0; border-bottom: 0.75pt solid var(--line); font-size: 11pt; font-weight: 600; }
.toc li .subs { display: block; font-size: 9pt; font-weight: 400; color: var(--muted); margin-top: 1pt; }

@media print {
  @page { size: A4; margin: 18mm 16mm 20mm;
          @bottom-center { content: counter(page); font-family: 'Pretendard', sans-serif; font-size: 9pt; color: #5b6168; } }
  @page cover { margin: 0; @bottom-center { content: none; } }
  body { background: none; }
  main { max-width: none; padding: 0; margin: 0; }
  section.chapter, section.toc { margin: 0; padding: 0; break-before: page; }
  section.cover { page: cover; break-after: page; margin: 0; height: 297mm; min-height: 0; padding: 34mm 24mm 30mm; }
  .cover h1 { font-size: 50pt; }
  h1, h2, h3, h4, figcaption { break-after: avoid; }
  table, figure.box, blockquote, .table-wrap, ul.short, ol.short { break-inside: avoid; }
  p:has(+ figure.box), p:has(+ .table-wrap), p:has(+ ul), p:has(+ ol), p:has(+ blockquote) { break-after: avoid; }
  .table-wrap.long, .table-wrap.long table, figure.box.long { break-inside: auto; }
  tr { break-inside: avoid; }
  .table-wrap { overflow: visible; }
  a.ref { color: var(--accent); }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
""" % {'accent': ACCENT}

FONTS = (
    '<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n'
    # 고정 굵기 글꼴만 쓴다. 가변 글꼴(구글 폰트의 Noto Serif KR)은 크롬 PDF에서 Type 3로 들어간다.
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">\n'
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/noto-serif-kr@5.2.9/400.css">\n'
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/noto-serif-kr@5.2.9/700.css">'
)


def cover():
    return """<section class="cover" id="cover">
<p class="label">교사용 수첩</p>
<div class="rule"></div>
<h1>질문 잡지 만들기</h1>
<p class="sub">학생 기자와 한 학기에 만드는<br>학교 질문 잡지</p>
<p class="motto">답은 AI가 내놓아도,<br>질문은 우리가 던집니다.</p>
<p class="by">천안쌍용고등학교 조성주<br>「쌍용의 질문」 창간호를 만들며<br>2026. 12.</p>
</section>"""


def toc(chapters):
    out = ['<section class="toc" id="toc">', '<h1>차례</h1>']
    group = None
    for chapter in chapters:
        if chapter.group != group:
            if group is not None:
                out.append('</ol>')
            group = chapter.group
            out.append(f'<p class="group">{html.escape(group)}</p><ol>')
        subs = ''
        if len(chapter.subtitles) > 1:
            subs = '<span class="subs">' + ', '.join(html.escape(short_title(s)) for s in chapter.subtitles) + '</span>'
        out.append(f'<li><a href="#ch-{chapter.key}">{html.escape(chapter.title)}</a>{subs}</li>')
    out += ['</ol>', '</section>']
    return '\n'.join(out)


def build():
    chapters = collect()
    paths = path_map(chapters)
    bodies = []
    for chapter in chapters:
        body = render_blocks(chapter.text, paths, chapter.shift, chapter)
        kicker = f'<p class="kicker">{html.escape(chapter.kicker)}</p>' if chapter.kicker else ''
        bodies.append(f'<section class="chapter" id="ch-{chapter.key}">\n{kicker}<h1>{inline(chapter.title, paths)}</h1>\n{body}\n</section>')
    page = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>질문 잡지 만들기 교사용 수첩</title>
{FONTS}
<style>{CSS}</style>
</head>
<body>
<main>
{cover()}
{toc(chapters)}
{chr(10).join(bodies)}
</main>
</body>
</html>
"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding='utf-8')
    print(f'수첩 HTML을 만들었습니다: {OUT.relative_to(ROOT)} (장 {len(chapters)}개)')


if __name__ == '__main__':
    build()
