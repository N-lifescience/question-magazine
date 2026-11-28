# 질문 잡지

학생 기자와 한 학기 동안 학교 '질문 잡지'를 만드는 도구 모음입니다. 2026년 천안쌍용고등학교 과학·사회 잡지 「쌍용의 질문」 창간호를 만든 과정에서 나왔습니다.

> 답은 AI가 내놓아도, 질문은 우리가 던집니다.

| 무엇 | 어디 | 누구에게 |
|---|---|---|
| 「질문 잡지 만들기」 스킬 | [`skill/question-magazine/`](skill/question-magazine/SKILL.md) | Claude, Codex 같은 AI 도구에 올려 16주 단계마다 공지, 학생용 프롬프트, 검사표, 조판을 맡기려는 선생님 |
| 교사용 수첩(PDF) | [최신 릴리스](https://github.com/N-lifescience/question-magazine/releases/latest)의 `question-magazine-handbook.pdf` | AI 도구 없이 주마다 펴서 따라 하려는 선생님 |
| 잡지 렌더러 `magazine.js` | 이 문서 아래 | 기사 글을 A4 잡지 쪽으로 펼치려는 사람 |

스킬이 지키는 원칙은 넷입니다. 제목은 질문으로 쓴다. 문단의 첫 문장은 학생이 직접 쓴다. ★ 문단(내가 겪은 일, 내 경험 다시 보기, 남은 궁금증)은 AI 없이 쓴다. AI가 알려 준 사실은 학생이 출처를 열어 확인한다.

스킬 묶음 `question-magazine-skill.zip`도 [최신 릴리스](https://github.com/N-lifescience/question-magazine/releases/latest)에 있습니다. 받는 법과 올리는 법은 [handbook/install.md](handbook/install.md)에 있습니다. 수첩은 `python3 handbook/build.py`로 다시 만들고, 스킬 묶음은 `sh tools/package-skill.sh`로 만듭니다.

## 잡지 렌더러 magazine.js

기사 글을 A4 잡지로 펼치는 의존성 없는 스크립트입니다. HTML의 `<head>`에서 `magazine.js`를 불러오면 표지, 차례와 2단 기사 쪽을 만듭니다. 화면에서 기사를 더하고 그림을 넣은 뒤 HTML로 저장하거나 인쇄할 수 있습니다.

```html
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>질문 하나</title>
<script src="../magazine.js"></script>
</head>
<body>
<script type="text/x-article">
꼭지: 자연과학
제목: 태양과 더 가까워지면 여름이 올까?
기자: 햇살

## 질문의 시작
여기에 문단을 한 줄씩 씁니다.
</script>
</body>
</html>
```

한 파일에 `text/x-cover` 표지 하나와 `text/x-article` 기사 여러 개를 넣을 수 있습니다. 자세한 문법은 [SPEC.md](SPEC.md), 완성된 예시는 [기사 하나](examples/article.html)와 [잡지 한 권](examples/magazine.html)을 보세요. 예시 글은 공개 자료를 읽고 쓴 설명이며 실제 설문이나 현장 관측 결과가 아닙니다. 기자 이름은 필명입니다.

`[쉽게 보기] 제목` 아래에 그림 줄을 2~4개 쓰면 기사 둘째 쪽 맨 위에 가로 띠로 나옵니다. 짧은 기사는 첫 쪽 아래의 여유 공간을 쓰고, 자리가 없으면 새 쪽에 놓습니다. 빈 줄이나 다음 덩어리에서 끝나며, 주소를 비워 두면 그림 자리가 남습니다.

```text
[쉽게 보기] 동생에게 설명하면
그림: https://example.org/one.jpg | 빛이 모여요
그림: | 빛이 넓게 퍼져요
```

수식은 KaTeX로 그립니다. 문단 안에는 `\(A_t\)`처럼, 한 줄 수식은 줄 전체를 `$$M = \rho D$$`처럼 씁니다. 수식이 있을 때만 KaTeX를 불러옵니다.

그림은 `![설명](https://…)`와 `그림: ![설명](https://…) | 새 설명`도 받습니다. 주소 그림은 처음 열 때 JPEG로 줄여 메모리에 담습니다(표지와 대표 그림 1600px, 나머지 900px 이내, 품질 0.85). 마주온 그림 주소는 7일 뒤 사라지므로 **「잡지 파일로 저장」을 눌러 그림을 HTML 안에 넣어 두세요.** 그림 자리에는 파일이나 다른 탭의 https 그림을 끌어다 놓을 수 있습니다(그림 칸을 눌러 파일을 골라도 됩니다). 글을 고치려면 「AI에게 보낼 말 복사」를 눌러 에이전트 대화에 붙여 넣고 `고칠 곳:` 뒤에 고칠 것을 적습니다.

설치나 빌드 없이 시험합니다.

```sh
node test/parse.test.mjs
node --check magazine.js
```

브라우저에서 `await QuestionMagazine.ready` 뒤 `QuestionMagazine.audit()`를 실행하면 실제 DOM의 넘침, 빈 그림과 출처 누락 등을 확인할 수 있습니다. `ready`는 쪽 나누기만 기다립니다. 그림 변환까지 기다리려면 `await QuestionMagazine.imagesReady`를 실행하세요. `pages`는 전체 쪽수, 각 `pieces[].pages`는 그 조각의 쪽 번호 배열, `pieces[].easyPanels`는 쉽게 보기 컷 수입니다. `emptyFigures`는 개수, `brokenImages`는 주소와 쪽 번호의 배열, `noSource`는 출처가 없는 기사 제목의 배열입니다. `setBleed(true)`는 도련 3mm를 켜고 다시 그린 뒤 풀리는 Promise를 돌려줍니다(1.2.0). `add(text)`와 `render()`는 쪽 나누기가 끝나면 풀리는 Promise를 돌려줍니다. Node에서는 `require('./magazine.js')`로 순수 파서를 불러옵니다.

쪽은 축소 전 크기로 재고 화면 폭에 맞춰 줄입니다. 글꼴이나 주소 그림은 인터넷 연결이 필요합니다. 그림을 파일에 담지 못하면 저장한 HTML에 원래 주소를 남깁니다. 저장 파일은 처음 불러온 스크립트의 전체 주소를 사용합니다. 도련을 켜면 출력 용지는 216×303mm입니다.

1.2.0에서 스킬의 빈 잡지 틀을 크롬으로 PDF로 뽑아 쪽 차례, 도련 216×303mm, Type 3 글꼴 0을 확인했습니다. 글꼴은 크롬 PDF에서 Type 3로 들어가지 않는 Pretendard 정적판과 나눔명조를 씁니다. 두 예시를 320px, 375px, 768px, 1024px와 PC 폭에서 열어 `audit()` 결과와 인쇄 미리 보기를 함께 확인하세요. 한 단보다 큰 통째 덩어리는 보존하고 오류로 알립니다.
