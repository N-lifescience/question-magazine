#!/usr/bin/env python3
"""학생 원고 문단이 기사 글에 한 글자도 바뀌지 않고 들어갔는지 본다.

    python3 check_unchanged.py 원고.txt 기사글.txt

원고는 한 줄이 한 문단이다(extract_text.py로 뽑은 글). 20자 미만인 줄과 칸 이름만 있는 줄은 건너뛴다.
문단 앞 번호(1 , 1., 1), (1), ①), 칸 이름(내가 겪은 일 등), ★, **는 magazine.js와 같은 규칙으로 떼고,
공백을 하나로 모은 뒤 기사 글에 그대로 있는지 본다. 바뀐 문단이 하나라도 있으면 종료 코드 1.

원고 쪽에서는 더 뗀다(학생 원고에만 나오는 꼴).
- 1단계 프롬프트 꼬리표: [3/10 흔히 하는 말]
- 쌍점 없는 칸 이름: 1. 내가 겪은 일★ 지난…, 1 내가 겪은 일 지난…, 내가 겪은 일★ 지난…

원고의 (출처: …)와 기사 글의 [1]처럼 출처 표기만 다른 문단은, 두 쪽에서 출처 괄호와 [숫자]를 떼고 같으면
'출처 표기만 다름'으로 따로 센다(바뀜이 아니다).
"""
import argparse
import difflib
import re
import sys
import unicodedata

# magazine.js의 ROLES, ROLE_RE, cleanText와 같은 규칙
ROLES = '내가 겪은 일|겪은 일|그래서 생긴 질문|질문|흔히 하는 말|원리|과정|근거|예외|내 경험 다시 보기|경험 다시 보기|생활 속 적용|남은 궁금증'
ROLE_RE = re.compile(r'^(?:\((?:' + ROLES + r')\)\s*[:：-]?|(?:' + ROLES + r')\s*★?\s*[:：-])\s*')
NUMBER_RE = re.compile(r'^(?:\(\d+\)|\[\d+\]|\d+[.)](?!\d)|[①-⑳])\s*|^\d+\s+')
LABEL_ONLY_RE = re.compile(r'^(?:\(?(?:' + ROLES + r')\)?\s*[:：-]?)$')
# 원고 쪽에만 쓰는 규칙
PROMPT_TAG_RE = re.compile(r'^\[\s*\d+\s*/\s*\d+[^\]]*\]\s*')
STAR_ROLE_RE = re.compile(r'^(?:' + ROLES + r')\s*★\s*')
BARE_ROLE_RE = re.compile(r'^(?:' + ROLES + r')\s+')
CITE_NUMBER_RE = re.compile(r'\[\d+(?:\s*[,\-–~]\s*\d+)*\]')
CITE_MARK_RE = re.compile(r'(?:출처|참고)\s*[:：]\s*')  # match(text, pos)로만 쓴다(^는 pos에서 맞지 않는다)
MIN_CHARS = 20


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


def fail(message, code=2):
    print(f'오류: {message}', file=sys.stderr)
    sys.exit(code)


def undecorate(text):
    return text.replace('*', '').replace('★', '').strip()


def clean(text):
    text = undecorate(unicodedata.normalize('NFC', text))
    text = NUMBER_RE.sub('', text, count=1)
    text = ROLE_RE.sub('', text, count=1)
    text = re.sub(r'^\[[^\]\d]+\]\s*', '', text, count=1)
    return text.strip()


def clean_manuscript(text):
    """원고 문단 머리를 뗀다. magazine.js 규칙에 더해 프롬프트 꼬리표와 쌍점 없는 칸 이름도 뗀다."""
    text = unicodedata.normalize('NFC', text).replace('*', '').strip()
    text = PROMPT_TAG_RE.sub('', text, count=1)
    numbered = NUMBER_RE.match(text)
    if numbered:
        text = text[numbered.end():]
    labeled = ROLE_RE.match(text)
    if labeled:
        text = text[labeled.end():]
    elif STAR_ROLE_RE.match(text):
        text = STAR_ROLE_RE.sub('', text, count=1)
    elif numbered and BARE_ROLE_RE.match(text):
        # 번호 바로 뒤의 칸 이름만 뗀다(「질문을 다시…」처럼 칸 이름으로 시작하는 문장은 그대로).
        text = BARE_ROLE_RE.sub('', text, count=1)
    text = text.replace('★', '').strip()
    text = re.sub(r'^\[[^\]\d]+\]\s*', '', text, count=1)
    return text.strip()


def drop_citations(text):
    """(출처: …), [출처: …], (참고: …)를 괄호 짝을 맞춰 떼고 [1], [1, 2] 같은 출처 번호도 뗀다(비교에만 쓴다)."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch in '([' and CITE_MARK_RE.match(text, i + 1):
            stack, end = [ch], CITE_MARK_RE.match(text, i + 1).end()
            while end < len(text) and stack:
                if text[end] in '([':
                    stack.append(text[end])
                elif (text[end] == ')' and stack[-1] == '(') or (text[end] == ']' and stack[-1] == '['):
                    stack.pop()
                end += 1
            if not stack:
                i = end
                continue
        out.append(ch)
        i += 1
    text = CITE_NUMBER_RE.sub('', ''.join(out))
    text = squash(text)
    return re.sub(r'\s+([.,!?」』”’)])', r'\1', text)


def squash(text):
    return re.sub(r'\s+', ' ', text).strip()


def read_lines(path):
    try:
        raw = open(path, 'rb').read()
    except FileNotFoundError:
        fail(f'파일이 없습니다: {path}')
    for encoding in ('utf-8-sig', 'cp949'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode('utf-8', 'replace')
    return unicodedata.normalize('NFC', text).replace('\r\n', '\n').replace('\r', '\n').split('\n')


def show_diff(original, closest):
    """다른 곳만 앞뒤 8자와 함께 보여 준다."""
    matcher = difflib.SequenceMatcher(None, original, closest, autojunk=False)
    parts = []
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == 'equal':
            continue
        before = original[max(0, a1 - 8):a1]
        after = original[a2:a2 + 8]
        old, new = original[a1:a2] or '(없음)', closest[b1:b2] or '(없음)'
        word = {'replace': '바뀜', 'delete': '빠짐', 'insert': '더해짐'}[tag]
        parts.append(f'  - {word}: …{before}[{old} → {new}]{after}…')
    return parts[:8] + (['  - (다른 곳이 더 있습니다)'] if len(parts) > 8 else [])


def main():
    parser = Parser(prog='check_unchanged.py', description='학생 원고 문단이 기사 글에 그대로 들어갔는지 대조합니다.')
    parser.add_argument('manuscript', metavar='원고.txt', help='학생 원고(한 줄 = 한 문단)')
    parser.add_argument('article', metavar='기사글.txt', help='magazine.js에 넣은 기사 글')
    args = parser.parse_args()

    article_lines = [squash(clean(line)) for line in read_lines(args.article)]
    article_lines = [line for line in article_lines if line]
    joined = ' '.join(article_lines)
    bare_lines = [drop_citations(line) for line in article_lines]
    bare_joined = ' '.join(bare_lines)
    same = changed = skipped = cited = 0
    out = []
    for number, raw in enumerate(read_lines(args.manuscript), 1):
        text = squash(clean_manuscript(raw))
        if len(text) < MIN_CHARS or LABEL_ONLY_RE.match(text):
            skipped += 1 if raw.strip() else 0
            continue
        if any(text in line for line in article_lines):
            same += 1
            continue
        if text in joined:
            same += 1
            out.append(f'알림: 원고 {number}번째 줄은 글자는 같지만 기사 글에서 두 줄 이상으로 나뉘었습니다.')
            continue
        bare = drop_citations(text)
        if bare and (any(bare in line for line in bare_lines) or bare in bare_joined):
            cited += 1
            out.append(f'출처 표기만 다름: 원고 {number}번째 줄 「{text[:30]}…」 (글은 같고 (출처: …)나 [숫자] 표기만 다릅니다. 출처 목록에 그 자료가 있는지 보세요.)')
            continue
        changed += 1
        best = max(article_lines, key=lambda line: difflib.SequenceMatcher(None, text, line, autojunk=False).ratio(), default='')
        ratio = difflib.SequenceMatcher(None, text, best, autojunk=False).ratio() if best else 0
        out.append(f'바뀜: 원고 {number}번째 줄 「{text[:30]}…」')
        if ratio < 0.5:
            out.append('  - 기사 글에서 비슷한 줄을 찾지 못했습니다(빠졌을 수 있습니다).')
        else:
            # 99.5% 넘게 같아도 바뀐 줄이니 100%로 반올림해 보이지 않게 한다.
            shown = f'{ratio:.0%}' if ratio < 0.995 else f'{min(ratio, 0.999):.1%}'
            out.append(f'  - 가장 비슷한 기사 글 줄(같은 정도 {shown}): 「{best[:30]}…」')
            out += show_diff(text, best)
    if skipped:
        out.append(f'건너뜀: 20자 미만이거나 칸 이름만 있는 줄 {skipped}개')
    if out:
        print('\n'.join(out))
    print(f'같음 {same} / 출처 표기만 다름 {cited} / 바뀜 {changed}')
    sys.exit(1 if changed else 0)


if __name__ == '__main__':
    main()
