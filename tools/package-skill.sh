#!/bin/sh
# skill/question-magazine/ 을 dist/question-magazine-skill.zip 으로 묶는다.
# zip 안 맨 위 폴더는 question-magazine/ 이다. .DS_Store, __pycache__, *.pyc 는 뺀다.
#   sh tools/package-skill.sh
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
src="$root/skill/question-magazine"
out="$root/dist/question-magazine-skill.zip"

if [ ! -f "$src/SKILL.md" ]; then
  echo "오류: $src/SKILL.md 가 없습니다." >&2
  exit 1
fi
if ! command -v zip >/dev/null 2>&1; then
  echo "오류: zip 명령이 없습니다(macOS에는 기본으로 있고, Ubuntu는 sudo apt install zip)." >&2
  exit 2
fi

mkdir -p "$root/dist"
rm -f "$out"
cd "$root/skill"
zip -r -X -q "$out" question-magazine \
  -x '*.DS_Store' -x '*/__pycache__/*' -x '*/__pycache__' -x '*.pyc' -x '*/._*'

count=$(unzip -Z1 "$out" | grep -vc '/$' || true)
size=$(du -h "$out" | awk '{print $1}')
echo "묶었습니다: dist/question-magazine-skill.zip (파일 ${count}개, ${size})"
