#!/bin/sh
# 인쇄소가 CMYK 파일을 요구할 때 PDF를 CMYK로 바꾼다(Ghostscript pdfwrite, gs 기본 CMYK).
#   sh cmyk.sh 잡지.pdf 잡지_CMYK.pdf
# 그림은 줄이지 않는다(다운샘플 끔). 끝나면 쪽수와 Type 3 글꼴 여부를 알려 준다.
set -eu

usage() {
  echo "사용법: sh cmyk.sh <in.pdf> <out.pdf>"
  echo "PDF를 인쇄용 CMYK로 바꿉니다(Ghostscript 필요)."
}
case "${1:-}" in
  -h|--help) usage; exit 0 ;;
esac
if [ "$#" -ne 2 ]; then
  usage >&2
  exit 2
fi

in=$1
out=$2

if ! command -v gs >/dev/null 2>&1; then
  echo "오류: Ghostscript(gs)가 없습니다." >&2
  echo "  macOS: brew install ghostscript" >&2
  echo "  Ubuntu: sudo apt install ghostscript" >&2
  echo "  Windows: https://ghostscript.com/releases/ 에서 설치" >&2
  exit 2
fi
if [ ! -f "$in" ]; then
  echo "오류: 파일이 없습니다: $in" >&2
  exit 1
fi
if [ "$in" = "$out" ]; then
  echo "오류: 들어갈 파일과 나올 파일 이름을 다르게 써 주세요." >&2
  exit 1
fi

gs -q -dNOPAUSE -dBATCH -dSAFER \
  -sDEVICE=pdfwrite -dPDFSETTINGS=/prepress \
  -sColorConversionStrategy=CMYK -dProcessColorModel=/DeviceCMYK \
  -dDownsampleColorImages=false -dDownsampleGrayImages=false -dDownsampleMonoImages=false \
  -dAutoRotatePages=/None \
  -o "$out" "$in"

if command -v pdfinfo >/dev/null 2>&1; then
  pages=$(pdfinfo "$out" | awk '/^Pages:/ {print $2}')
else
  pages=$(gs -q -dNODISPLAY -dNOSAFER -sFile="$out" -c "File (r) file runpdfbegin pdfpagecount = quit" 2>/dev/null || echo "?")
fi

if command -v pdffonts >/dev/null 2>&1; then
  type3=$(pdffonts "$out" 2>/dev/null | grep -c "Type 3" || true)
  if [ "$type3" -gt 0 ]; then
    fonts="Type 3 글꼴 ${type3}개(인쇄소에서 깨질 수 있습니다. 고정 굵기 TTF 글꼴로 다시 뽑아 주세요)"
  else
    fonts="Type 3 글꼴 없음"
  fi
else
  fonts="Type 3 확인 못 함(pdffonts 없음, poppler를 설치하면 봅니다)"
fi

echo "CMYK로 바꿨습니다: $out (${pages}쪽, ${fonts})"
