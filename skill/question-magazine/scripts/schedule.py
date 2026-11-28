#!/usr/bin/env python3
"""질문 잡지 16주 일정표를 만든다(표준 라이브러리만 쓴다).

    python3 schedule.py magazine.json
    python3 schedule.py magazine.json --md 일정표.md --csv 일정표.csv

magazine.json에서 읽는 키
    첫모임    YYYY-MM-DD. 이 날을 1주로 놓고 앞으로 센다.
    발주일    YYYY-MM-DD. 첫모임이 없을 때만 쓴다. 발주일이나 그 앞의 가장 가까운 모임 날을 15주로 놓고 거꾸로 센다.
    모임요일  월~금(첫모임이 있으면 없어도 된다)
    건너뛸주  날짜 목록(YYYY-MM-DD). 그 날이 든 주는 '쉼'으로 남기고 다음 주로 민다.
              "4월 넷째 주"처럼 날짜가 아닌 글이면 그 주의 아무 날짜로 바꿔 달라고 알리고 종료 코드 2.

양력 고정 공휴일(1/1, 3/1, 5/5, 6/6, 8/15, 10/3, 10/9, 12/25)에 걸린 모임 날은 '쉼(공휴일)'로 두고 다음 주로 민다.
음력 공휴일(설, 부처님오신날, 추석)과 대체 공휴일은 계산하지 않는다. 표 아래 안내대로 건너뛸주에 넣는다.
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
import unicodedata

WEEKDAYS = '월화수목금토일'
# 양력 고정 공휴일(월, 일). 음력 공휴일과 대체 공휴일은 해마다 달라 건너뛸주로 받는다.
FIXED_HOLIDAYS = {(1, 1): '신정', (3, 1): '삼일절', (5, 5): '어린이날', (6, 6): '현충일', (8, 15): '광복절',
                  (10, 3): '개천절', (10, 9): '한글날', (12, 25): '성탄절'}
HOLIDAY_NOTE = '음력 공휴일, 대체 공휴일, 중간·기말고사 주는 magazine.json의 건너뛸주에 넣으세요.'
SKIP_HINT = '날짜로 바꿔 주세요: 그 주의 아무 날짜(YYYY-MM-DD). 예: "건너뛸주": ["2027-04-21", "2027-04-28"]'
RECRUIT_NOTE = ' (학기 초 동아리라면 동아리 홍보가 기자 모집이다)'

# 주, 단계, 동아리 시간에 할 일, 관문·마감, 선생님 바깥일 (SKILL.md 단계 지도와 stages/*.md 요약)
PLAN = [
    (0, '준비', '학생 모임 없음. 잡지 이름, 꼭지와 쪽수, 일정, 인쇄 방식을 정하고 기자를 모은다',
     '운영 계획 결재', '운영 계획서 결재, 인쇄소 두세 곳 견적, 설문 꼭지 부탁, 기자 명단(roster.csv)'),
    (1, '시작', '원칙 넷과 일정 소개, 질문 다섯 개를 모아 셋으로 줄이기, 역할 나누기',
     '질문 후보 셋과 그 질문이 생긴 장면', '교직원 투고 안내(12주 마감), 학교장 축사 요청'),
    (2, '주제 확정', "'질문 다듬기' 프롬프트로 대화, 질문 제목 직접 쓰기, 팀과 쪽수 발표, 설문 질문 만들기",
     '주제 확정(질문 제목 제출)', '팀과 쪽수 배정을 magazine.json에 반영, 설문 꼭지 시작'),
    (3, '첫 문장 쓰기', "'1단계 첫 문장 인터뷰' 프롬프트로 10문단의 첫 문장을 직접 쓰기",
     '첫 문장 10개 제출', '설문 꼭지 진행 확인'),
    (4, '관문① 첫 문장 검사', '두괄식 설명, 짝과 첫 문장 소리 내어 읽기, 선생님 검사, 걸린 번호 다시 쓰기',
     "관문①: 검사표 여섯 칸 모두 '예'", '통과 못 한 학생이 셋 넘으면 5주 첫 10분을 다시 쓰기로'),
    (5, '문단 채우기', "'2단계 문단 채우기' 프롬프트로 2~7, 9번 채우기, 이해 안 되는 문장 고치거나 지우기",
     '', ''),
    (6, '★ 문단', 'AI 창을 닫고 1, 8, 10번 쓰기, 원고 전체를 소리 내어 읽고 제출',
     '1차 원고 마감', '마감 다음 날 제출 현황표(roster.py), 안 낸 학생에게 개인 메시지'),
    (7, '관문② 출처 확인', '출처 확인표 채우기, 짝의 확인표에서 세 줄 다시 열기, 못 찾은 문장 지우거나 바꾸기',
     "관문②: 확인표 모두 '찾음', 믿을 만한 출처 2개 이상", '1차 원고를 원고 폴더에 모으기, 교직원 투고 중간 안내'),
    (8, '시안 조판', '시안을 종이로 보며 줄일 문단, 늘릴 문단, 그림 자리 표시, 꼭지 순서와 대표 질문 후보 정하기',
     '모임 전 시안 조판', '인쇄소 견적 다시 묻기, 구입 품의 일정, 표지 문구 초안'),
    (9, '동료 검토', '친구 원고 두 편을 양식대로 검토하고 단톡방에 올리기',
     '검토 결과 올리기', '검토 글을 기사별 표로 모으기'),
    (10, '고쳐 쓰기', '검토와 시안 표시를 반영해 고쳐 쓰고 소리 내어 읽기',
     '2차 수정본 마감', '마감 다음 날 제출 현황표, 축사와 투고 진행 확인'),
    (11, '그림', '대표 그림 1장, 원리 그림 1~2장 만들거나 찾기, 짝과 그림 확인',
     '그림 마감', "'수업 속 질문' 고르기, 인쇄 구입 품의"),
    (12, '모으기', '기자의 말 쓰기, 설문 답 다섯 개, 이름 표기 정하기, 못 푼 질문 모으기',
     '투고, 축사, 기자의 말 마감', '교직원 투고와 축사 받기, 실명 동의 목록 정리, 구입 품의 마감'),
    (13, '조판', '교정지로 자기 기사를 소리 내어 읽고 고칠 곳을 빨간 펜으로 적기',
     '점검 보고 0(넘침, 빈 그림, 출처, 해상도)', '모든 원고와 그림 조판, check_unchanged.py 대조, 교정지 인쇄'),
    (14, '교정', '짝꿍 교정, 확인 목록 점검, 교정지 걷기',
     '교정 마감', '교정 반영, 인쇄 파일 확정(도련, CMYK, 표지 펼침면)'),
    (15, '인쇄 발주', '돌아보기 준비, 다음 호 질문함 만들기',
     '인쇄 발주', '인쇄소에 PDF와 메모 보내기, 교정쇄로 색과 잘림, 쪽 순서 확인'),
    (16, '배부와 돌아보기', '처음 질문과 바뀐 질문 말하기, 후배에게 남길 말 쓰기, 다음 호 주제 후보 고르기',
     '배부', '학급, 교무실, 도서관 배부, 활동 기록표와 생활기록부 초안'),
]
COLUMNS = ['주', '날짜', '단계', '동아리 시간에 할 일', '관문·마감', '선생님 바깥일']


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


def norm_key(key):
    return unicodedata.normalize('NFC', str(key)).replace(' ', '')


def parse_date(value, label):
    text = unicodedata.normalize('NFC', str(value or '')).strip()
    if not text:
        return None
    match = re.match(r'^(\d{4})[-./](\d{1,2})[-./](\d{1,2})', text)
    if not match:
        fail(f'{label} 날짜를 읽지 못했습니다: {text} (YYYY-MM-DD로 써 주세요)')
    try:
        return dt.date(*map(int, match.groups()))
    except ValueError:
        fail(f'{label} 날짜가 달력에 없습니다: {text}')


def parse_weekday(value):
    text = unicodedata.normalize('NFC', str(value or '')).strip()
    if not text:
        return None
    if text[0] not in WEEKDAYS[:5]:
        fail(f'모임요일은 월~금 가운데 하나로 써 주세요: {text}')
    return WEEKDAYS.index(text[0])


def parse_skips(value):
    """건너뛸주를 날짜 목록으로 읽는다. 날짜가 아닌 글이 있으면 모두 모아 알리고 종료 코드 2."""
    if isinstance(value, str):
        items = [part for part in re.split(r'[,;\n]+', value) if part.strip()]
        # "2027-04-21 2027-04-28"처럼 빈칸으로 나눈 날짜도 받는다.
        items = [word for part in items for word in (part.split() if re.fullmatch(r'(?:\s*\d{4}[-./]\d{1,2}[-./]\d{1,2}\s*)+', part) else [part])]
    elif isinstance(value, list):
        items = value
    elif not value:
        items = []
    else:
        items = [value]
    days, wrong = [], []
    for item in items:
        text = unicodedata.normalize('NFC', str(item)).strip()
        if not text:
            continue
        if not re.match(r'^\d{4}[-./]\d{1,2}[-./]\d{1,2}', text):
            wrong.append(text)
            continue
        days.append(parse_date(text, '건너뛸주'))
    if wrong:
        fail('건너뛸주에 날짜가 아닌 글이 있습니다: ' + ', '.join(f'「{text}」' for text in wrong) + '\n' + SKIP_HINT, code=2)
    return days


def holiday(day):
    return FIXED_HOLIDAYS.get((day.month, day.day))


def monday(day):
    return day - dt.timedelta(days=day.weekday())


def label(day):
    return f'{day.month}/{day.day}({WEEKDAYS[day.weekday()]})'


def build(config):
    first = parse_date(config.get('첫모임'), '첫모임')
    order = parse_date(config.get('발주일'), '발주일')
    weekday = parse_weekday(config.get('모임요일'))
    skip_weeks = {monday(day) for day in parse_skips(config.get('건너뛸주'))}
    notes = []

    if first:
        if weekday is not None and first.weekday() != weekday:
            notes.append(f'첫모임 {label(first)}이 모임요일({WEEKDAYS[weekday]})과 다릅니다. 첫모임 요일로 셉니다.')
        rows = place(walk(first, skip_weeks))
        basis = f'첫 모임 {first.isoformat()}({WEEKDAYS[first.weekday()]})부터 앞으로 셈'
        fifteen = next(day for week, day in rows if week == 15)
        if order and fifteen > order:
            notes.append(f'15주({label(fifteen)})가 발주일({label(order)})보다 늦습니다. 건너뛸 주나 교정 기간을 줄여야 합니다.')
    elif order:
        if weekday is None:
            fail('발주일로 거꾸로 세려면 모임요일(월~금)이 필요합니다.')
        anchor = monday(order) + dt.timedelta(days=weekday)
        if anchor > order:  # 15주 모임은 발주일과 같거나 그 앞이어야 한다
            anchor -= dt.timedelta(days=7)
        back, day = [], anchor
        while len(back) < 15:
            if monday(day) not in skip_weeks and not holiday(day):
                back.append(day)
            day -= dt.timedelta(days=7)
        rows = place(walk(back[-1], skip_weeks))
        basis = f'인쇄 발주일 {order.isoformat()}이나 그 앞의 가장 가까운 모임 날을 15주로 놓고 거꾸로 셈'
    else:
        fail('magazine.json에 첫모임이나 발주일이 있어야 합니다.')

    week1 = next(day for week, day in rows if week == 1)
    if week1.month == 3:
        # 3월 첫 모임이면 4~2주 전은 방학이다. 기자 모집은 동아리 편성 때 한다.
        prep = '학기 초(동아리 편성 전후), 첫 모임 전'
    else:
        prep = f'{label(week1 - dt.timedelta(weeks=4))}~{label(week1 - dt.timedelta(weeks=2))}, 첫 모임 전'
    stage, todo, *rest = PLAN[0][1:]
    table = [['0', prep, stage, todo + RECRUIT_NOTE, *rest]]
    for week, day in rows:
        if week is None:
            name = holiday(day)
            if name and monday(day) not in skip_weeks:
                table.append(['쉼', label(day), '쉼(공휴일)', f'모임 없음({name})', '', ''])
            else:
                table.append(['쉼', label(day), '쉼', '모임 없음', '', ''])
        else:
            table.append([str(week), label(day), *PLAN[week][1:]])
    skipped = sum(1 for week, _ in rows if week is None)
    holidays = sum(1 for week, day in rows if week is None and holiday(day) and monday(day) not in skip_weeks)
    if skipped:
        basis += f', 건너뛴 주 {skipped}개' + (f'(공휴일 {holidays}개)' if holidays else '')
    return table, basis, notes


def walk(start, skip_weeks):
    """start부터 한 주씩 나아가며 모임 16번이 찰 때까지 (날짜, 쉼 여부)를 모은다."""
    meetings, day = [], start
    while sum(1 for _, skip in meetings if not skip) < 16:
        meetings.append((day, monday(day) in skip_weeks or bool(holiday(day))))
        day += dt.timedelta(days=7)
    return meetings


def place(meetings):
    """(날짜, 쉼 여부) 목록에 주 번호를 붙인다. 쉬는 주는 None."""
    rows, week = [], 0
    for day, skip in meetings:
        if skip:
            rows.append((None, day))
        else:
            week += 1
            rows.append((week, day))
        if week == 16:
            break
    return rows


def markdown(table, title, basis):
    def cell(text):
        return str(text).replace('|', '\\|').replace('\n', ' ')
    lines = [f'## {title} 16주 일정표', '', f'기준: {basis}', '',
             '| ' + ' | '.join(COLUMNS) + ' |', '|' + '---|' * len(COLUMNS)]
    lines += ['| ' + ' | '.join(cell(value) for value in row) + ' |' for row in table]
    lines += ['', HOLIDAY_NOTE]
    return '\n'.join(lines) + '\n'


def main():
    parser = Parser(prog='schedule.py', description='magazine.json으로 질문 잡지 16주 일정표(0주 준비 포함)를 만듭니다.')
    parser.add_argument('config', metavar='magazine.json', help='호 설정 파일')
    parser.add_argument('--md', metavar='경로', help='마크다운 표를 이 파일에 씁니다')
    parser.add_argument('--csv', metavar='경로', help='CSV(엑셀용 UTF-8)를 이 파일에 씁니다')
    args = parser.parse_args()
    try:
        with open(args.config, encoding='utf-8-sig') as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        fail(f'파일이 없습니다: {args.config}')
    except json.JSONDecodeError as error:
        fail(f'JSON을 읽지 못했습니다({error.lineno}번째 줄): {args.config}')
    config = {norm_key(key): value for key, value in raw.items()}
    table, basis, notes = build(config)
    title = ' '.join(part for part in [f"「{config['잡지']}」" if config.get('잡지') else '질문 잡지', str(config.get('호') or '')] if part)
    text = markdown(table, title, basis)
    for note in notes:
        print(f'알림: {note}', file=sys.stderr)
    if args.md:
        with open(args.md, 'w', encoding='utf-8') as handle:
            handle.write(text)
        print(f'마크다운 일정표를 썼습니다: {args.md}')
    if args.csv:
        with open(args.csv, 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            writer.writerows(table)
        print(f'CSV 일정표를 썼습니다: {args.csv}')
        if not args.md:
            print(f'알림: {HOLIDAY_NOTE}', file=sys.stderr)
    if not args.md and not args.csv:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
