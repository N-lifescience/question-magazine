#!/usr/bin/env python3
"""원고 폴더와 명단으로 제출 현황표를 만든다(표준 라이브러리만 쓴다).

    python3 roster.py <원고 폴더> roster.csv --stage 1차
    python3 roster.py <원고 폴더> roster.csv          # 학생 × 단계 표

파일 이름 규칙: 학번 이름 단계(월일).확장자   예: 10101 홍길동 1차(0415).hwpx
roster.csv 칸: 학번,이름,팀 (머리줄 있음). 명단은 선생님 컴퓨터에만 둔다.

- 내려받기 꼬리 「 (1)」, 「(2)」, 「 복사본」은 떼고 읽는다.
- .gdoc, .gsheet 같은 구글 바로가기는 '냄(구글 문서: 내려받아 docx로)'로 적는다(글자가 없어 대조할 수 없다).
- 단계 칸이 「1차 원고」, 「1차원고」, 「1차 수정본」처럼 규칙의 단계를 품으면 그 단계로 본다. 처음 보는 단계 이름은
  '규칙 밖 단계 이름' 목록에 따로 적는다.
- 규칙에 안 맞는 이름이라도 명단의 학번이나 이름과 단계가 보이면 그 학생 옆에 '냄?(이름 규칙 틀림: 파일명)'으로 적고
  '안 낸 사람'에서 뺀다.
"""
import argparse
import csv
import os
import re
import sys
import unicodedata

STAGES = ['주제', '첫문장', '1차', '확인표', '2차', '그림1', '그림2', '기자의말', '최종']
# 긴 이름부터 찾는다(「그림1」이 「1」보다 먼저).
KNOWN_STAGES = sorted(STAGES, key=len, reverse=True)
NAME_RE = re.compile(r'^(\d{4,6})\s+(\S+)\s+([^()（）]+?)\s*[(（]\s*(\d{4})\s*[)）]\.([A-Za-z0-9]+)$')
# 내려받기, 복사할 때 붙는 꼬리: " (1)", "(2)", " 복사본", " 복사본 2", "의 사본", " copy"
TAIL_RE = re.compile(r'(?:\s*[(（]\s*\d{1,3}\s*[)）]|\s*(?:의\s*)?(?:복사본|사본)(?:\s*\d{1,3})?|\s+copy(?:\s*\d{1,3})?)+$', re.I)
HEAD_RE = re.compile(r'^(?:사본\s*-\s*|copy of\s+)', re.I)
# 구글 드라이브 바로가기 파일: 글자가 없고 주소만 들어 있다.
GOOGLE = {'gdoc': ('구글 문서', 'docx'), 'gsheet': ('구글 시트', 'xlsx'), 'gslides': ('구글 프레젠테이션', 'pptx'),
          'gdraw': ('구글 그림', 'png'), 'gform': ('구글 설문지', 'xlsx'), 'gjam': ('구글 잼보드', 'pdf'), 'gsite': ('구글 사이트', 'pdf')}
IGNORE = {'.ds_store', 'thumbs.db', 'desktop.ini', 'icon\r'}
RULE = '규칙: 학번 이름 단계(월일).확장자   예: 10101 홍길동 1차(0415).hwpx'


class Formatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, prefix or '사용법: ')


class Parser(argparse.ArgumentParser):
    ERRORS = [(r'the following arguments are required: (.*)', r'\1 인자가 필요합니다'),
              (r'unrecognized arguments: (.*)', r'모르는 인자: \1'),
              (r'argument (\S+): expected one argument', r'\1 뒤에 값이 하나 필요합니다')]

    def __init__(self, **kw):
        super().__init__(add_help=False, formatter_class=Formatter, **kw)
        self._positionals.title = '인자'
        self._optionals.title = '옵션'
        self.add_argument('-h', '--help', action='help', help='이 도움말을 보여 줍니다')

    def error(self, message):
        for pattern, repl in self.ERRORS:
            message = re.sub(pattern, repl, message)
        self.print_usage(sys.stderr)
        self.exit(2, f'오류: {message}\n')


def fail(message, code=1):
    print(f'오류: {message}', file=sys.stderr)
    sys.exit(code)


def nfc(text):
    return unicodedata.normalize('NFC', text)


def stage_key(text):
    return nfc(text).replace(' ', '')


def canonical(text):
    """단계 이름을 규칙의 단계로 맞춘다. 「1차 원고」, 「1차원고」, 「1차 수정본」 → 1차. 처음 보는 이름은 그대로(known=False)."""
    key = stage_key(text)
    if key in STAGES:
        return key, True
    for stage in KNOWN_STAGES:
        if stage in key:
            return stage, True
    return key, False


def read_roster(path):
    try:
        with open(path, encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.reader(handle))
    except FileNotFoundError:
        fail(f'명단 파일이 없습니다: {path}')
    except UnicodeDecodeError:
        with open(path, encoding='cp949', newline='') as handle:
            rows = list(csv.reader(handle))
    if not rows:
        fail(f'명단이 비어 있습니다: {path}')
    head = [nfc(cell).strip() for cell in rows[0]]
    try:
        columns = [head.index(name) for name in ('학번', '이름')]
    except ValueError:
        fail('roster.csv 첫 줄은 「학번,이름,팀」이어야 합니다.')
    team = head.index('팀') if '팀' in head else None
    students = {}
    for row in rows[1:]:
        if not row or not any(cell.strip() for cell in row):
            continue
        sid, name = (nfc(row[i]).strip() if i < len(row) else '' for i in columns)
        if sid:
            students[sid] = {'학번': sid, '이름': name, '팀': nfc(row[team]).strip() if team is not None and team < len(row) else ''}
    return students


def match_name(name):
    """규칙에 맞으면 (학번, 이름, 단계, 월일, 확장자). 내려받기 꼬리와 「사본 - 」 머리는 떼고 다시 본다."""
    stem, dot, ext = name.rpartition('.')
    if not dot:
        return None
    for candidate in (name, HEAD_RE.sub('', TAIL_RE.sub('', stem)).strip() + '.' + ext):
        match = NAME_RE.match(candidate)
        if match:
            mmdd = match.group(4)
            if 1 <= int(mmdd[:2]) <= 12 and 1 <= int(mmdd[2:]) <= 31:
                return match.groups()
    return None


def scan(folder):
    good, bad = [], []
    for base, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != '__pycache__')
        for file in sorted(files):
            name = nfc(file)
            if name.startswith('.') or name.startswith('~$') or name.lower() in IGNORE:
                continue
            rel = nfc(os.path.relpath(os.path.join(base, file), folder))
            groups = match_name(name)
            if not groups:
                bad.append({'파일': rel, '이름': name})
                continue
            sid, who, stage, mmdd, ext = groups
            key, known = canonical(stage)
            notes = []
            if ext.lower() in GOOGLE:
                kind, target = GOOGLE[ext.lower()]
                notes.append(f'냄({kind}: 내려받아 {target}로)')
            if known and stage_key(stage) != key:
                notes.append(f'단계 「{stage.strip()}」')
            good.append({'학번': sid, '이름': who, '단계': key, '단계원문': stage_key(stage), '아는단계': known, '월일': mmdd,
                         '날짜': f'{int(mmdd[:2])}/{int(mmdd[2:])}', '파일': rel, '비고': notes, '추정': False})
    return good, bad


def guess(item, students, stages):
    """규칙에 안 맞는 파일 이름에서 명단의 학번(먼저)이나 이름, 단계를 찾는다. 확실하지 않으니 '냄?'으로만 쓴다."""
    text = item['이름']
    sids = [sid for sid in re.findall(r'(?<!\d)\d{4,6}(?!\d)', text) if sid in students]
    if sids:
        sid = sids[0]
    else:
        found = [sid for sid, student in students.items() if len(student['이름']) >= 2 and student['이름'] in text]
        longest = max((len(students[sid]['이름']) for sid in found), default=0)
        found = [sid for sid in found if len(students[sid]['이름']) == longest]
        if len(found) != 1:
            return None
        sid = found[0]
    compact = stage_key(text)
    stage = next((s for s in stages if s in compact), None)
    if not stage:
        return None
    date = re.search(r'[(（]\s*(\d{3,4})\s*[)）]', text)
    mmdd = date.group(1).zfill(4) if date else ''
    label = f'{int(mmdd[:2])}/{int(mmdd[2:])}' if mmdd and 1 <= int(mmdd[:2]) <= 12 and 1 <= int(mmdd[2:]) <= 31 else ''
    return {'학번': sid, '이름': students[sid]['이름'], '단계': stage, '월일': mmdd or '0000', '날짜': label, '파일': item['파일'],
            '비고': [f"냄?(이름 규칙 틀림: {item['이름']})"], '추정': True}


def row(cells):
    return '| ' + ' | '.join(str(cell).replace('|', '\\|') for cell in cells) + ' |'


def table(head, rows):
    if not rows:
        return ['(없음)']
    return [row(head), '|' + '---|' * len(head)] + [row(cells) for cells in rows]


def by_student(files):
    grouped = {}
    for item in files:
        grouped.setdefault((item['학번'], item['단계']), []).append(item)
    for items in grouped.values():
        items.sort(key=lambda item: (item['월일'], item['파일']))
    return grouped


def note_of(items):
    last = items[-1]
    notes = list(last['비고'])
    if len(items) > 1:
        notes.insert(0, f'{len(items)}개 중 가장 늦은 것')
    return '; '.join(notes)


def report(students, files, bad, stage):
    lines = []
    known = [item for item in files if item['학번'] in students]
    unknown = [item for item in files if item['학번'] not in students]
    mismatch = [item for item in known if students[item['학번']]['이름'] and item['이름'] != students[item['학번']]['이름']]
    order = sorted(students)
    want = canonical(stage)[0] if stage else None
    raw_want = stage_key(stage) if stage else None

    def wanted(item):
        return item['단계'] == want or raw_want in item['단계원문']

    if stage:
        counted = [item for item in known if wanted(item)]
        strange = [item for item in files if not item['아는단계'] and not wanted(item)]
        stages = [want] + ([raw_want] if raw_want != want else [])
    else:
        counted = [item for item in known if item['아는단계']]
        strange = [item for item in files if not item['아는단계']]
        stages = KNOWN_STAGES
    grouped = by_student(counted)
    # 규칙에 안 맞는 파일은 아직 낸 것이 없는 학생·단계에만 '냄?'으로 채운다.
    guessed = {}
    for item in bad:
        hit = guess(item, students, stages)
        if hit and stage:
            hit['단계'] = want
        if hit:
            who = f"{hit['학번']} {hit['이름']} {hit['단계']}"
            if (hit['학번'], hit['단계']) in grouped:
                item['학생'] = f'{who} 파일로 보임(규칙에 맞는 파일이 따로 있음)'
            else:
                item['학생'] = f'{who}로 봄(냄?)'
                guessed.setdefault((hit['학번'], hit['단계']), []).append(hit)
    for items in guessed.values():
        items.sort(key=lambda item: (item['월일'], item['파일']))

    if stage:
        lines += [f'## 제출 현황: {stage}', '']
        handed, missing, unsure = [], [], 0
        for sid in order:
            items = grouped.get((sid, want)) or guessed.get((sid, want))
            if items:
                unsure += items[-1]['추정']
                handed.append([sid, students[sid]['이름'], items[-1]['파일'], items[-1]['날짜'], note_of(items)])
            else:
                missing.append([sid, students[sid]['이름'], students[sid]['팀']])
        head = f'### 낸 사람 {len(handed)}명' + (f" (이름 규칙이 틀려 '냄?'으로 센 {unsure}명 포함)" if unsure else '')
        lines += [head, ''] + table(['학번', '이름', '파일', '날짜', '비고'], handed)
        lines += ['', f'### 안 낸 사람 {len(missing)}명', ''] + table(['학번', '이름', '팀'], missing)
    else:
        present = {key[1] for key in list(grouped) + list(guessed)}
        found = [s for s in STAGES if s in present]
        lines += ['## 제출 현황: 학생 × 단계', '']
        rows = []
        for sid in order:
            cells = [sid, students[sid]['이름'], students[sid]['팀']]
            for s in found:
                items = grouped.get((sid, s)) or guessed.get((sid, s))
                if not items:
                    cells.append('')
                    continue
                # 예: 4/14 (2개) / 4/14 냄?(이름 규칙 틀림: …) / 4/14 냄(구글 문서: …) / 4/14 (단계 「1차 원고」)
                notes = [note if note.startswith('냄') else f'({note})' for note in items[-1]['비고']]
                parts = [items[-1]['날짜'], f'({len(items)}개)' if len(items) > 1 else ''] + notes
                cells.append(' '.join(part for part in parts if part))
            rows.append(cells)
        lines += table(['학번', '이름', '팀'] + found, rows) if found else ['(규칙에 맞는 파일이 없습니다)']
        missing = {s: sum(1 for sid in order if (sid, s) not in grouped and (sid, s) not in guessed) for s in found}

    lines += ['', f'### 규칙에 안 맞는 파일 이름 {len(bad)}개', '']
    lines += [f"- {item['파일']}" + (f"  → {item['학생']}" if item.get('학생') else '') for item in bad] or ['(없음)']
    if bad:
        lines += ['', RULE]
    if strange:
        lines += ['', f'### 규칙 밖 단계 이름 {len(strange)}개', '']
        lines += [f"- 「{item['단계원문']}」: {item['파일']}" for item in strange]
        lines += ['', '단계: ' + ', '.join(STAGES) + ' 가운데 하나를 파일 이름에 넣어 주세요.']
    lines += ['', f'### 명단에 없는 학번 {len(unknown)}개', ''] + table(['학번', '이름', '파일'], [[i['학번'], i['이름'], i['파일']] for i in unknown])
    if mismatch:
        lines += ['', f'### 명단과 이름이 다른 파일 {len(mismatch)}개', '']
        lines += table(['학번', '명단 이름', '파일 이름', '파일'], [[i['학번'], students[i['학번']]['이름'], i['이름'], i['파일']] for i in mismatch])
    lines.append('')
    if stage:
        lines.append(f'안 낸 사람: {len(missing)}명 / 명단 {len(order)}명')
    elif missing:
        lines.append('안 낸 사람: ' + ', '.join(f'{s} {n}명' for s, n in missing.items()) + f' / 명단 {len(order)}명')
    else:
        lines.append(f'안 낸 사람: 낸 파일이 없어 셀 수 없습니다 / 명단 {len(order)}명')
    return '\n'.join(lines) + '\n'


def main():
    parser = Parser(prog='roster.py', description='원고 폴더(하위 폴더까지)와 roster.csv로 제출 현황표(마크다운)를 만듭니다.')
    parser.add_argument('folder', metavar='원고폴더', help='학생 원고가 든 폴더')
    parser.add_argument('roster', metavar='roster.csv', help='명단 CSV(학번,이름,팀)')
    parser.add_argument('--stage', metavar='단계', help='이 단계만 봅니다(예: 1차, 첫문장, 2차)')
    args = parser.parse_args()
    if not os.path.isdir(args.folder):
        fail(f'원고 폴더가 없습니다: {args.folder}')
    students = read_roster(args.roster)
    files, bad = scan(args.folder)
    sys.stdout.write(report(students, files, bad, args.stage))


if __name__ == '__main__':
    main()
