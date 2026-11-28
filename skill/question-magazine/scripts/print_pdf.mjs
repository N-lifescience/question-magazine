#!/usr/bin/env node
// 잡지 HTML(magazine.js로 그리는 파일)을 인쇄용 PDF와 점검 보고(JSON)로 뽑는다.
// 쓰임: node print_pdf.mjs <잡지.html> <out.pdf> [--bleed] [--final] [--report 경로] [--table 경로]
// 그림과 글꼴 주소를 받아 오는 일 말고는 바깥으로 아무것도 보내지 않는다(GET 밖의 요청은 막는다).
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { basename, dirname, extname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';

const USAGE = `쓰임: node print_pdf.mjs <잡지.html> <out.pdf> [--bleed] [--final] [--report 경로] [--table 경로]

  --bleed          도련 3mm를 켜고 216×303mm 쪽으로 뽑습니다.
  --final          인쇄소에 넘기기 전 검사. errors, overflow, emptyFigures, brokenImages,
                   lowRes, noSource, type3 가운데 하나라도 0이 아니면(또는 type3를 못 보면) 종료 코드 1.
  --report 경로    점검 보고(JSON)를 쓸 곳. 없으면 PDF 옆에 <PDF 이름>.점검.json
  --table 경로     기사별 표(마크다운)를 쓸 곳. 없으면 표준 출력에 짧게 보입니다.
  -h, --help       이 도움말을 봅니다.

시안(--final 없음)은 errors, overflow, type3만 오류로 셉니다.
종료 코드: 0 통과, 1 넘친 글, 오류, Type 3 글꼴(--final이면 남은 항목 모두) 있음, 2 실행하지 못함(파일, Playwright, 렌더러)`;
const INSTALL = '이 폴더에서 Playwright를 설치해 주세요.\n  npm i -D playwright && npx playwright install chromium';
const LOW_DPI = 200;
const MIN_RENDERER = '1.2.0';
const OLD_RENDERER = `렌더러가 ${MIN_RENDERER} 전 판입니다: 꼭지 차례, 맺음말이 무시되고 Type 3 글꼴이 생길 수 있습니다.`
  + ` <script src>의 magazine.js가 ${MIN_RENDERER} 이상인지 확인해 주세요(CDN @1 주소는 새 판이 나온 뒤에도 한동안 옛 판을 줄 수 있습니다).`;
const TYPE3_NOTE = 'Type 3 글꼴이 있으면 인쇄소에서 깨질 수 있습니다.';

function fail(text, code = 2) { console.error(text); process.exit(code); }
// 브라우저를 띄운 뒤에는 바로 끝내지 않고 이것을 던져 브라우저를 닫고 끝낸다.
class Stop extends Error { constructor(text, code = 2) { super(text); this.code = code; } }

function parseArgs(argv) {
  const files = [];
  let bleed = false, final = false, report = '', table = '';
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '-h' || arg === '--help') { console.log(USAGE); process.exit(0); }
    else if (arg === '--bleed') bleed = true;
    else if (arg === '--final') final = true;
    else if (arg === '--report') { report = argv[++i] || ''; if (!report) fail('--report 뒤에 보고 파일 경로를 적어 주세요.'); }
    else if (arg.startsWith('--report=')) report = arg.slice('--report='.length);
    else if (arg === '--table') { table = argv[++i] || ''; if (!table) fail('--table 뒤에 표 파일 경로를 적어 주세요.'); }
    else if (arg.startsWith('--table=')) table = arg.slice('--table='.length);
    else if (arg.startsWith('-')) fail(`모르는 선택지입니다: ${arg}\n\n${USAGE}`);
    else files.push(arg);
  }
  if (files.length !== 2) fail(USAGE);
  const output = resolve(files[1]);
  const fallback = join(dirname(output), basename(output, extname(output)) + '.점검.json');
  return { input: resolve(files[0]), output, bleed, final, report: report ? resolve(report) : fallback, table: table ? resolve(table) : '' };
}

// 스크립트 옆(또는 그 위 폴더)에 없으면, npm i -D playwright를 한 지금 폴더와 NODE_PATH에서 찾는다.
async function loadPlaywright() {
  try { const mod = await import('playwright'); return mod.chromium ? mod : mod.default; } catch { /* 다음 자리에서 찾는다 */ }
  for (const base of [join(process.cwd(), 'package.json'), import.meta.url]) {
    try { return createRequire(base)('playwright'); } catch { /* 다음 자리에서 찾는다 */ }
  }
  return null;
}

function withTimeout(promise, ms, text) {
  let timer;
  const limit = new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(text)), ms); });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

// pdffonts가 있으면 Type 3 글꼴 이름 목록, 없으면 null(확인하지 못함).
function type3Fonts(file) {
  const run = spawnSync('pdffonts', [file], { encoding: 'utf8' });
  if (run.error || run.status !== 0) return null;
  return run.stdout.split('\n').slice(2).filter(line => /\sType 3\s/.test(line)).map(line => line.trim().split(/\s+/)[0]);
}

// pdfinfo가 있으면 PDF 쪽수와 쪽 크기(mm), 없으면 null.
function pdfInfo(file) {
  const run = spawnSync('pdfinfo', [file], { encoding: 'utf8' });
  if (run.error || run.status !== 0) return null;
  const pages = Number((run.stdout.match(/^Pages:\s+(\d+)/m) || [])[1]);
  const size = run.stdout.match(/^Page size:\s+([\d.]+) x ([\d.]+) pts/m);
  return { pages, sizeMM: size ? [Number(size[1]), Number(size[2])].map(pt => Math.round(pt * 25.4 / 72 * 10) / 10) : null };
}

// '1.2.0' 꼴 판 번호가 min보다 낮거나 없으면 true.
function olderThan(version, min) {
  const parse = text => (String(text || '').match(/^(\d+)\.(\d+)\.(\d+)$/) || []).slice(1).map(Number);
  const a = parse(version), b = parse(min);
  if (a.length !== 3) return true;
  for (let i = 0; i < 3; i += 1) if (a[i] !== b[i]) return a[i] < b[i];
  return false;
}

// 기사별 표의 줄. 1.2.0 전 렌더러처럼 audit에 칸이 없으면 쪽 화면에서 센 값(dom)으로 채운다.
function articleRows(pieces, dom) {
  return pieces.filter(piece => piece.kind === 'article').map(piece => {
    const pages = Array.isArray(piece.pages) ? piece.pages : [], seen = dom[piece.title] || {};
    const firstPage = piece.firstPage !== undefined ? piece.firstPage : pages.length ? pages[0] : null;
    const lastPage = piece.lastPage !== undefined ? piece.lastPage : pages.length ? pages[pages.length - 1] : null;
    return { title: piece.title || '제목 없는 기사', section: piece.section || '', firstPage, lastPage, pageCount: pages.length,
      emptyFigures: typeof piece.emptyFigures === 'number' ? piece.emptyFigures : seen.emptyFigures ?? null,
      sources: typeof piece.sources === 'number' ? piece.sources : seen.sources ?? null };
  }).sort((a, b) => (a.firstPage ?? Infinity) - (b.firstPage ?? Infinity));
}
const pageRange = row => row.firstPage === null ? '그리지 못함' : row.firstPage === row.lastPage ? String(row.firstPage) : `${row.firstPage}~${row.lastPage}`;
const count = value => value === null || value === undefined ? '?' : String(value);
const cell = text => String(text).replace(/\|/g, '\\|').replace(/\n/g, ' ');

function markdownTable(rows, result) {
  const lines = [`## 기사별 표: ${basename(result.input)}`, '',
    `만든 때 ${result.createdAt} | ${result.final ? '인쇄 전 검사(--final)' : '시안'} | 전체 ${result.pages}쪽 | 렌더러 ${result.renderer}`, '',
    '| 제목 | 꼭지 | 쪽 | 쪽수 | 빈 그림 | 출처 |', '|---|---|---|---|---|---|'];
  rows.forEach(row => lines.push(`| ${cell(row.title)} | ${cell(row.section)} | ${pageRange(row)} | ${row.pageCount} | ${count(row.emptyFigures)} | ${count(row.sources)} |`));
  if (!rows.length) lines.push('| (기사 없음) |  |  |  |  |  |');
  const inArticles = rows.reduce((sum, row) => sum + (row.emptyFigures || 0), 0);
  lines.push('', `빈 그림 모두 ${result.emptyFigures}개` + (result.emptyFigures > inArticles ? `(기사 밖, 표지 등 ${result.emptyFigures - inArticles}개)` : ''));
  lines.push(`채움 쪽 ${result.fillerPages.length}쪽` + (result.fillerPages.length ? ': ' + result.fillerPages.map(item => `${item.page}쪽 ${item.name}`).join(', ') : ''));
  if (result.blocking.length) lines.push(`${result.final ? '인쇄소에 넘기기 전에' : '시안에서'} 고칠 것: ${result.blocking.join(', ')}`);
  return lines.join('\n') + '\n';
}

const options = parseArgs(process.argv.slice(2));
if (!existsSync(options.input)) fail(`잡지 파일이 없습니다: ${options.input}`);
const playwright = await loadPlaywright();
if (!playwright || !playwright.chromium) fail('Playwright를 찾지 못했습니다. ' + INSTALL);

let browser;
try {
  browser = await playwright.chromium.launch();
} catch (error) {
  fail('크로미움을 띄우지 못했습니다. ' + INSTALL + '\n' + String(error.message || error).split('\n')[0]);
}

let exitCode = 0;
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
  await context.route('**/*', route => (route.request().method() === 'GET' ? route.continue() : route.abort()));
  const page = await context.newPage();
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(String(error.message || error)));

  await page.goto(pathToFileURL(options.input).href, { waitUntil: 'load', timeout: 120000 });
  const loaded = await page.waitForFunction(() => window.QuestionMagazine && window.QuestionMagazine.ready, null, { timeout: 60000 })
    .then(() => true, () => false);
  if (!loaded) throw new Stop('magazine.js를 불러오지 못했습니다. 인터넷 연결과 <script src> 주소를 확인해 주세요.');
  await withTimeout(page.evaluate(async () => { await window.QuestionMagazine.ready; await window.QuestionMagazine.imagesReady; }),
    180000, '쪽 나누기나 그림 불러오기가 3분 안에 끝나지 않았습니다.');

  if (options.bleed) {
    const how = await withTimeout(page.evaluate(async () => {
      const qm = window.QuestionMagazine;
      if (typeof qm.setBleed === 'function') { await qm.setBleed(true); await qm.imagesReady; return 'setBleed'; }
      // 1.2.0 전 magazine.js: 화면의 「도련 3mm」 상자를 켜고, 다시 그리기가 끝나기를 기다린다.
      const box = document.querySelector('.qm-bleed input');
      if (!box) return '';
      if (!box.checked) { box.checked = true; box.dispatchEvent(new Event('change')); }
      await qm.render(); await qm.imagesReady; return 'checkbox';
    }), 180000, '도련을 켠 뒤 다시 그리기가 3분 안에 끝나지 않았습니다.');
    if (!how) throw new Stop('도련을 켜지 못했습니다. magazine.js가 그린 잡지 파일인지 확인해 주세요.');
  }

  const measured = await page.evaluate(lowDpi => {
    const qm = window.QuestionMagazine, report = qm.audit(), lowRes = [], mmPerPx = 25.4 / 96;
    let checked = 0;
    document.querySelectorAll('.qm-sheet').forEach(sheet => {
      // 화면에서는 쪽을 폭에 맞춰 줄여 보여 준다. 그 배율을 되돌려 인쇄 크기(mm)를 구한다.
      const scale = sheet.getBoundingClientRect().width / sheet.offsetWidth || 1;
      sheet.querySelectorAll('.qm-figure img').forEach(img => {
        const src = img.getAttribute('src') || '';
        if (img.hidden || !src || !img.naturalWidth || !img.naturalHeight) return;
        // SVG는 벡터라 인쇄 크기와 관계없이 선명하다.
        if (/^data:image\/svg\+xml/i.test(src) || /\.svg(?:[?#]|$)/i.test(src)) return;
        const box = img.getBoundingClientRect(), widthMM = box.width / scale * mmPerPx, heightMM = box.height / scale * mmPerPx;
        if (!widthMM || !heightMM) return;
        // object-fit: cover는 그림을 틀에 맞게 키운 뒤 자른다. 더 많이 키운 쪽이 인쇄 해상도를 정한다.
        const dpi = Math.round(25.4 / Math.max(widthMM / img.naturalWidth, heightMM / img.naturalHeight));
        checked += 1;
        if (dpi < lowDpi) {
          lowRes.push({ page: Number(sheet.dataset.page), caption: img.alt || '', dpi,
            pixels: [img.naturalWidth, img.naturalHeight], mm: [Math.round(widthMM), Math.round(heightMM)] });
        }
      });
    });
    const css = getComputedStyle(document.documentElement);
    // 1.2.0 전 렌더러의 audit에는 조각별 빈 그림, 출처 수와 채움 쪽이 없다. 쪽 화면에서 같은 것을 센다.
    const dom = {}, fillers = [];
    document.querySelectorAll('.qm-sheet').forEach(sheet => {
      const kind = sheet.dataset.kind, page = Number(sheet.dataset.page);
      if (kind === 'questions' || kind === 'memo') fillers.push({ page, kind, name: kind === 'questions' ? '독자 질문함' : '메모' });
      if (kind !== 'article') return;
      const title = sheet.getAttribute('aria-label') || '', seen = dom[title] || (dom[title] = { emptyFigures: 0, sources: 0 });
      seen.emptyFigures += sheet.querySelectorAll('.qm-figure[data-empty="true"]').length;
      seen.sources += sheet.querySelectorAll('.qm-source:not(.qm-continuation)').length;
    });
    return { report, lowRes, checked, version: qm.version || '', dom, fillers,
      pageSize: [css.getPropertyValue('--qm-width').trim(), css.getPropertyValue('--qm-height').trim()] };
  }, LOW_DPI);

  if (options.bleed && measured.pageSize[0] !== '216mm') throw new Stop('도련을 켰는데 쪽 크기가 216mm가 아닙니다: ' + measured.pageSize.join(' × '), 1);
  mkdirSync(dirname(options.output), { recursive: true });
  await page.pdf({ path: options.output, preferCSSPageSize: true, printBackground: true });

  const audit = measured.report;
  // 1.2.0 전 렌더러는 noSource가 없다. 같은 판단의 경고 문장에서 제목을 꺼낸다.
  const noSource = Array.isArray(audit.noSource) ? audit.noSource
    : audit.warnings.filter(text => text.endsWith(': 출처가 없습니다.')).map(text => text.slice(0, -': 출처가 없습니다.'.length));
  const type3 = type3Fonts(options.output);
  const oldRenderer = olderThan(measured.version, MIN_RENDERER);
  const fillerPages = Array.isArray(audit.fillerPages) ? audit.fillerPages : measured.fillers;
  const warnings = (audit.warnings || []).slice();
  if (oldRenderer) warnings.unshift(OLD_RENDERER);
  if (type3 && type3.length) warnings.unshift(TYPE3_NOTE);
  // 시안은 errors, overflow, type3만, --final은 인쇄소에 넘기기 전 모든 항목을 막는다.
  const checks = [['errors', audit.errors.length], ['overflow', audit.overflow.length], ['type3', type3 === null ? null : type3.length]];
  if (options.final) checks.push(['emptyFigures', audit.emptyFigures], ['brokenImages', audit.brokenImages.length], ['lowRes', measured.lowRes.length], ['noSource', noSource.length]);
  const blocking = checks.filter(([name, value]) => value === null ? options.final : value > 0)
    .map(([name, value]) => value === null ? `${name} 못 봄(pdffonts 없음: brew install poppler)` : `${name} ${value}`);
  const result = Object.assign({ input: options.input, output: options.output, bleed: options.bleed, final: options.final,
    renderer: measured.version || '1.2.0 전', rendererOld: oldRenderer, pageSize: measured.pageSize, createdAt: new Date().toISOString() }, audit,
  { noSource, fillerPages, warnings, lowRes: measured.lowRes, imagesChecked: measured.checked, type3, pdf: pdfInfo(options.output), pageErrors });
  result.articles = articleRows(audit.pieces || [], measured.dom);
  result.blocking = blocking;
  mkdirSync(dirname(options.report), { recursive: true });
  writeFileSync(options.report, JSON.stringify(result, null, 2) + '\n');
  if (options.table) { mkdirSync(dirname(options.table), { recursive: true }); writeFileSync(options.table, markdownTable(result.articles, result)); }

  const type3Text = type3 === null ? '못 봄(pdffonts 없음)' : String(type3.length);
  if (oldRenderer) console.warn('경고: ' + OLD_RENDERER);
  console.log(`쪽 ${audit.pages} | errors ${audit.errors.length} | overflow ${audit.overflow.length} | emptyFigures ${audit.emptyFigures} | brokenImages ${audit.brokenImages.length}`
    + ` | lowRes ${measured.lowRes.length} | noSource ${noSource.length} | type3 ${type3Text} | 채움 쪽 ${fillerPages.length}`
    + ` → ${options.output} (보고 ${options.report})`);
  // 「ABCDEF+」 부분 글꼴 머리를 떼고 글꼴 이름만 한 번씩 보인다.
  if (type3 && type3.length) console.log(`  ${TYPE3_NOTE} (${[...new Set(type3.map(name => name.replace(/^[A-Z]{6}\+/, '')))].join(', ')}, ${type3.length}개)`);
  console.log(`기사별 표(${result.articles.length}편)` + (options.table ? ` → ${options.table}` : ''));
  result.articles.forEach(row => console.log(`  ${pageRange(row)}쪽(${row.pageCount}) ${row.section || '(꼭지 없음)'} | ${row.title} | 빈 그림 ${count(row.emptyFigures)} | 출처 ${count(row.sources)}`));
  if (fillerPages.length) console.log(`  채움 쪽: ${fillerPages.map(item => `${item.page}쪽 ${item.name}`).join(', ')}`);
  if (blocking.length) {
    console.log(`${options.final ? '인쇄소에 넘기기 전에' : '시안에서'} 고칠 것: ${blocking.join(', ')}`);
    exitCode = 1;
  } else {
    console.log(options.final ? '인쇄 전 검사 통과: 인쇄소에 넘겨도 됩니다.' : '시안 통과(인쇄소에 넘기기 전에는 --final로 다시 뽑아 보세요).');
  }
} catch (error) {
  if (error instanceof Stop) { console.error(error.message); exitCode = error.code; }
  else { console.error('PDF를 만들지 못했습니다. ' + String(error.message || error).split('\n')[0]); exitCode = 2; }
} finally {
  await browser.close();
}
process.exit(exitCode);
