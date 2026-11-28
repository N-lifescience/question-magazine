#!/usr/bin/env python3
"""무선 제본용으로 표지 펼침면 둘과 본문을 나눈다(pypdf 필요).

    python3 split_bind.py 잡지_CMYK.pdf --spine 3.4 --out 인쇄소_보낼_파일

입력은 표지까지 든 전체 PDF다(1쪽 = 앞표지, 마지막 쪽 = 뒤표지).
    표지_겉.pdf  마지막 쪽 | 책등 | 1쪽
    표지_안.pdf  2쪽 | 흰 책등 | 끝에서 둘째 쪽
    본문.pdf     3쪽부터 끝에서 셋째 쪽까지
쪽 크기로 도련을 알아낸다(216×303mm면 도련 3mm, 210×297mm면 도련 없음).
도련은 펼친 판 바깥에만 남기고 책등에 맞닿는 쪽은 잘라 낸다. 책등 색은 CMYK로 칠한다.
"""
import argparse
import os
import re
import sys

MM = 72 / 25.4


class Formatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, prefix or '사용법: ')


class Parser(argparse.ArgumentParser):
    ERRORS = [(r'the following arguments are required: (.*)', r'\1 인자가 필요합니다'),
              (r'unrecognized arguments: (.*)', r'모르는 인자: \1'),
              (r'argument (\S+): expected one argument', r'\1 뒤에 값이 하나 필요합니다'),
              (r"argument (\S+): invalid float value: (.*)", r'\1 값은 숫자로 써 주세요: \2')]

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


try:
    from pypdf import PdfReader, PdfWriter, Transformation
    from pypdf.generic import ContentStream, DecodedStreamObject, FloatObject, NameObject
except ImportError:
    PdfReader = None


def cmyk_of(color):
    match = re.fullmatch(r'#?([0-9a-fA-F]{6})', color.strip())
    if not match:
        fail(f'책등 색은 "#RRGGBB"로 써 주세요: {color}')
    r, g, b = (int(match.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4))
    k = 1 - max(r, g, b)
    if k >= 1:
        return 0.0, 0.0, 0.0, 1.0
    return tuple(round(v, 4) for v in ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k))


def detect_bleed(width, height, forced):
    """쪽 크기(mm)에서 도련과 재단 크기를 알아낸다."""
    if forced is not None:
        return forced, width - 2 * forced, height - 2 * forced
    if abs(width - 216) < 1 and abs(height - 303) < 1:
        return 3.0, 210.0, 297.0
    if abs(width - 210) < 1 and abs(height - 297) < 1:
        return 0.0, 210.0, 297.0
    bleed = (width - 210) / 2
    if bleed > 0 and abs((height - 297) / 2 - bleed) < 0.5:
        return bleed, 210.0, 297.0
    fail(f'쪽 크기 {width:.1f}×{height:.1f}mm에서 도련을 알 수 없습니다. A4가 아니면 --bleed로 도련 폭(mm)을 알려 주세요.')


def clip(page, x, y, w, h):
    """page의 내용이 (x, y, w, h) 사각형 밖에 그려지지 않게 앞에 자르기 경로를 단다."""
    content = ContentStream(page.get_contents(), page.pdf)
    clip_ops = [([FloatObject(x), FloatObject(y), FloatObject(w), FloatObject(h)], b're'), ([], b'W'), ([], b'n')]
    content.operations = [([], b'q')] + clip_ops + content.operations + [([], b'Q')]
    page.replace_contents(content)
    return page


def spread(pdf_path, left_no, right_no, spine_cmyk, geometry, path):
    """왼쪽 쪽 | 책등 | 오른쪽 쪽을 한 장으로 붙인다. 쪽 번호는 1부터."""
    bleed, trim_w, page_h, spine, ox, oy = geometry
    # 자르기 경로를 달려면 쪽이 writer에 붙어 있어야 한다(pypdf 7). 원본은 건드리지 않는다.
    source = PdfWriter(clone_from=pdf_path)
    width = (trim_w * 2 + spine + bleed * 2) * MM
    height = page_h * MM
    writer = PdfWriter()
    sheet = writer.add_blank_page(width=width, height=height)

    stream = DecodedStreamObject()
    c, m, y, k = spine_cmyk
    stream.set_data(f'q {c} {m} {y} {k} k {(bleed + trim_w) * MM:.3f} 0 {spine * MM:.3f} {height:.3f} re f Q'.encode())
    sheet[NameObject('/Contents')] = writer._add_object(stream)

    # 왼쪽 쪽: 바깥(왼쪽) 도련 + 재단 폭만 남긴다
    left = clip(source.pages[left_no - 1], ox, oy, (bleed + trim_w) * MM, height)
    sheet.merge_transformed_page(left, Transformation().translate(-ox, -oy))
    # 오른쪽 쪽: 재단 폭 + 바깥(오른쪽) 도련만 남긴다
    right = clip(source.pages[right_no - 1], ox + bleed * MM, oy, (trim_w + bleed) * MM, height)
    sheet.merge_transformed_page(right, Transformation().translate(-ox + (trim_w + spine) * MM, -oy))
    with open(path, 'wb') as handle:
        writer.write(handle)


def size_of(path):
    reader = PdfReader(path)
    box = reader.pages[0].mediabox
    return len(reader.pages), float(box.width) / MM, float(box.height) / MM


def main():
    parser = Parser(prog='split_bind.py', description='전체 PDF를 무선 제본용 표지 펼침면 둘과 본문으로 나눕니다.')
    parser.add_argument('pdf', metavar='full.pdf', help='표지까지 든 전체 PDF(1쪽 앞표지, 마지막 쪽 뒤표지)')
    parser.add_argument('--spine', metavar='mm', type=float, required=True, help='책등 폭(인쇄소 책등 계산기로 구한 값)')
    parser.add_argument('--out', metavar='폴더', help='결과를 둘 폴더(없으면 PDF 옆 「인쇄소_보낼_파일」)')
    parser.add_argument('--spine-color', metavar='#RRGGBB', default='#000000', help='표지 겉 책등 색(기본 검정)')
    parser.add_argument('--bleed', metavar='mm', type=float, help='도련 폭을 직접 알려 줄 때(A4가 아닌 판형)')
    args = parser.parse_args()

    if PdfReader is None:
        fail('pypdf가 필요합니다: pip install pypdf', 2)
    if not os.path.isfile(args.pdf):
        fail(f'파일이 없습니다: {args.pdf}')
    if args.spine < 0:
        fail('책등 폭은 0 이상이어야 합니다.')
    spine_cmyk = cmyk_of(args.spine_color)

    source = PdfReader(args.pdf)
    count = len(source.pages)
    if count < 5:
        fail(f'{count}쪽입니다. 표지 4쪽과 본문 1쪽 이상이 든 PDF가 필요합니다.')
    box = source.pages[0].mediabox
    width, height = float(box.width) / MM, float(box.height) / MM
    for number, page in enumerate(source.pages, 1):
        other = page.mediabox
        if abs(float(other.width) / MM - width) > 0.5 or abs(float(other.height) / MM - height) > 0.5:
            fail(f'{number}쪽 크기가 1쪽과 다릅니다. 모든 쪽 크기가 같아야 합니다.')
    bleed, trim_w, trim_h = detect_bleed(width, height, args.bleed)
    geometry = (bleed, trim_w, height, args.spine, float(box.left), float(box.bottom))

    folder = args.out or os.path.join(os.path.dirname(os.path.abspath(args.pdf)), '인쇄소_보낼_파일')
    os.makedirs(folder, exist_ok=True)
    outer = os.path.join(folder, '표지_겉.pdf')
    inner = os.path.join(folder, '표지_안.pdf')
    body = os.path.join(folder, '본문.pdf')

    # 같은 쪽 객체를 두 번 자르지 않게 펼침면마다 새로 읽는다
    spread(args.pdf, count, 1, spine_cmyk, geometry, outer)
    spread(args.pdf, 2, count - 1, (0, 0, 0, 0), geometry, inner)
    writer = PdfWriter()
    for number in range(3, count - 1):
        writer.add_page(source.pages[number - 1])
    with open(body, 'wb') as handle:
        writer.write(handle)

    print(f'입력: {count}쪽, 쪽 크기 {width:.1f}×{height:.1f}mm, 도련 {bleed:g}mm, 책등 {args.spine:g}mm')
    for path, note in ((outer, f'뒤표지 | 책등 {args.spine:g}mm | 앞표지'), (inner, '2쪽 | 흰 책등 | 끝에서 둘째 쪽'),
                       (body, f'3~{count - 2}쪽')):
        pages, w, h = size_of(path)
        print(f'{os.path.basename(path)}: {pages}쪽, {w:.1f}×{h:.1f}mm ({note})')
    body_pages = count - 4
    if body_pages % 2:
        print(f'알림: 본문이 {body_pages}쪽(홀수)입니다. 인쇄소에 쪽수를 확인해 주세요.')


if __name__ == '__main__':
    main()
