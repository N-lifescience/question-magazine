#!/usr/bin/env python3
"""원고 파일에서 글자만 뽑아 문단마다 한 줄로 쓴다.

    python3 extract_text.py "10101 홍길동 1차(0415).hwpx"
    python3 extract_text.py 원고.docx --out 원고.txt

읽는 꼴: .hwpx .docx .pdf .txt .md
옛 한글 파일(.hwp)은 읽지 않는다. 한글에서 .hwpx로 다시 저장해 받는다.
PDF는 줄을 이어 붙여 문단을 짐작한다. 원고 대조에는 hwpx나 docx가 더 정확하다.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET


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


def local(tag):
    return tag.rsplit('}', 1)[-1] if isinstance(tag, str) else ''


def paragraphs_from_xml(data, para, text, breaks):
    """para 요소마다 글자를 모은다. 표 안 문단도 따로 한 줄이 된다."""
    root = ET.fromstring(data)
    out = []

    def collect_text(node, buffer):
        if node.text:
            buffer.append(node.text)
        for child in node:
            name = local(child.tag)
            if name in breaks:
                buffer.append(' ')
            if child.tail:
                buffer.append(child.tail)

    def walk(node, buffer):
        for child in node:
            name = local(child.tag)
            if name == para:
                inner = []
                walk(child, inner)
                line = ''.join(inner).replace(' ', ' ').strip()
                if line:
                    out.append(line)
            elif name == text:
                collect_text(child, buffer)
            elif name in breaks:
                buffer.append(' ')
            else:
                walk(child, buffer)

    walk(root, [])
    return out


def read_hwpx(path):
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if re.match(r'^Contents/section\d+\.xml$', n)]
        if not names:
            fail('hwpx 안에 Contents/section*.xml이 없습니다. 한글에서 다시 저장해 주세요.')
        names.sort(key=lambda n: int(re.search(r'(\d+)\.xml$', n).group(1)))
        lines = []
        for name in names:
            lines += paragraphs_from_xml(archive.read(name), 'p', 't', {'tab', 'lineBreak'})
        return lines


def read_docx(path):
    with zipfile.ZipFile(path) as archive:
        try:
            data = archive.read('word/document.xml')
        except KeyError:
            fail('docx 안에 word/document.xml이 없습니다.')
    return paragraphs_from_xml(data, 'p', 't', {'tab', 'br', 'cr'})


def join_pdf_lines(text):
    """PDF의 눈에 보이는 줄을 문단으로 잇는다. 빈 줄, 문장 끝, 짧은 줄에서 끊는다."""
    out, current = [], ''
    for raw in text.replace('\f', '\n').split('\n'):
        line = raw.strip()
        if not line:
            if current:
                out.append(current)
            current = ''
            continue
        if re.match(r'^(?:\d+[.)]?\s|\(\d+\)|[①-⑳]|[-•]\s|#)', line) and current:
            out.append(current)
            current = ''
        current = f'{current} {line}' if current else line
        if re.search(r'[.?!。…"”’)\]]$', line) or len(line) < 25:
            out.append(current)
            current = ''
    if current:
        out.append(current)
    return out


def read_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        PdfReader = None
    if PdfReader:
        reader = PdfReader(path)
        text = '\n\n'.join(page.extract_text() or '' for page in reader.pages)
    elif shutil.which('pdftotext'):
        text = subprocess.run(['pdftotext', '-enc', 'UTF-8', path, '-'], check=True,
                              capture_output=True).stdout.decode('utf-8', 'replace')
    else:
        fail('PDF를 읽으려면 pypdf(pip install pypdf)나 pdftotext(poppler)가 필요합니다. '
             '원고를 hwpx나 docx로 받으면 이 도구 없이 읽습니다.', 2)
    return join_pdf_lines(text)


def read_plain(path):
    raw = open(path, 'rb').read()
    for encoding in ('utf-8-sig', 'cp949'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode('utf-8', 'replace')
    return [line.strip() for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n') if line.strip()]


def main():
    parser = Parser(prog='extract_text.py', description='hwpx, docx, pdf, txt, md 원고에서 글자를 뽑아 문단마다 한 줄로 씁니다.')
    parser.add_argument('file', metavar='파일', help='원고 파일')
    parser.add_argument('--out', metavar='경로', help='이 파일에 씁니다(없으면 화면에)')
    args = parser.parse_args()
    path = args.file
    if not os.path.isfile(path):
        fail(f'파일이 없습니다: {path}')
    ext = os.path.splitext(unicodedata.normalize('NFC', path))[1].lower()
    if ext == '.hwp':
        print("옛 한글 파일(.hwp)은 읽지 못합니다. 한글에서 '다른 이름으로 저장 → .hwpx'로 바꿔 주세요.", file=sys.stderr)
        sys.exit(2)
    readers = {'.hwpx': read_hwpx, '.docx': read_docx, '.pdf': read_pdf, '.txt': read_plain, '.md': read_plain}
    if ext not in readers:
        fail(f'읽을 수 없는 파일 꼴입니다({ext or "확장자 없음"}). hwpx, docx, pdf, txt, md만 읽습니다.')
    try:
        lines = readers[ext](path)
    except zipfile.BadZipFile:
        fail(f'{ext} 파일이 깨졌거나 다른 꼴입니다. 다시 저장해 주세요.')
    except ET.ParseError:
        fail('파일 안 XML을 읽지 못했습니다. 다시 저장해 주세요.')
    text = '\n'.join(unicodedata.normalize('NFC', line) for line in lines) + ('\n' if lines else '')
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as handle:
            handle.write(text)
        print(f'{len(lines)}문단을 썼습니다: {args.out}', file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main()
