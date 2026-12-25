# AGENTS.md — chinese-poetry Dataset Maintenance

Instructions for AI agents contributing to this dataset. Currently one active task:

---

## Task: Fix Typos & Garbled Characters (乱码修复)

Community task: systematically review all JSON poetry files and fix typos and garbled characters. Progress is tracked in `fix_progress.json` so contributors (human or AI) can pick up where others left off.

---

> **Status (2026-12-23):** every in-scope file has been through the per-file review below (Steps 1–2), so the script in Step 1 now prints `Pending: 0`. Remaining work goes through the batch tools in **Step 3b** and the open items listed in `docs/` (`人工复核清单.tsv`, the `*对勘.md` progress tables). Steps 1–2 still apply when new data files are added, and Step 2's rules apply to every fix however it is found.

### Step 1 — Find the next 5 files to review

Files are processed in **priority order**: known-issue files first, then alphabetically by path.

Run this script to get your next batch:

```python
import os, json, re

ROOT = os.path.dirname(os.path.abspath('fix_progress.json'))
SKIP = {'author', 'rank', 'settings', '表面结构字', 'error', 'fix_progress'}
SKIP_DIRS = {'loader', 'strains', 'images', 'rank', 'error', 'scripts', 'docs', 'tests', 'node_modules'}  # 全唐诗/error is out of scope; dot-directories (.git, .venv, …) are skipped below
CYRILLIC_GREEK = re.compile(r'[Ѐ-ӿͰ-Ͽ]')

# Build full file list (alphabetical)
all_files = []
for dirpath, dirs, filenames in os.walk(ROOT):
    dirs[:] = sorted([d for d in dirs if d not in SKIP_DIRS and not d.startswith('.')])
    for f in sorted(filenames):
        if not f.endswith('.json') or any(s in f for s in SKIP):
            continue
        rel = os.path.relpath(os.path.join(dirpath, f), ROOT)
        all_files.append(rel)

with open(os.path.join(ROOT, 'fix_progress.json'), 'r', encoding='utf-8') as fp:
    progress = json.load(fp)

reviewed = set(progress.get('reviewed', {}).keys())
pending = [f for f in all_files if f not in reviewed]

# Priority 1: files with confirmed Cyrillic/Greek characters
priority = []
normal = []
for rel in pending:
    fpath = os.path.join(ROOT, rel)
    try:
        content = open(fpath, encoding='utf-8').read()
        if CYRILLIC_GREEK.search(content):
            priority.append(rel)
        else:
            normal.append(rel)
    except Exception:
        normal.append(rel)

queue = priority + normal
print(f"Total: {len(all_files)} | Reviewed: {len(reviewed)} | Pending: {len(pending)}")
print(f"Priority (Cyrillic/Greek detected): {len(priority)}")
print("\nNext 5 files:")
for f in queue[:5]:
    tag = " ⚠ Cyrillic/Greek detected" if f in priority else ""
    print(f"  {f}{tag}")
```

Pick the first 5 from the output.

---

### Step 2 — Review each file

For each file, read it fully and check for the following:

#### 2a. Cyrillic / Greek garbled characters (highest priority)

Encoding errors where non-Chinese characters replaced Chinese ones. Always wrong in poetry text.

Known offenders in this dataset:

| Wrong | Unicode | Likely correct | Confirmed example                      |
|-------|---------|----------------|----------------------------------------|
| и     | U+0438  | 婵             | 风月正и娟 → 风月正婵娟                        |
| б     | U+0431  | 婵             | 风月正б娟 → 风月正婵娟                        |
| Н     | U+041D  | 潺             | НН绕城萦市 → 潺潺绕城萦市                      |
| ь     | U+044C  | 枝             | 一ь杨柳作腰肢 → 一枝杨柳作腰肢                    |
| Α     | U+0391  | 秩             | 七Α开颜 → 七秩开颜                          |
| Ι     | U+0399  | 徽             | Ι州 → 徽州                              |
| Θ     | U+0398  | 种             | Θ瓜邵平 → 种瓜邵平                          |
| с     | U+0441  | □ (lacuna)     | 只守伯禽法，с野万云烟 → □野万云烟 (《全宋词》底本缺字) |
| М     | U+041C  | 剉 / 挫          | 斋时М → 斋时剉；眼М了 → 眼挫了               |
| Λ     | U+039B  | ?              | determine from context + sources below |

The same symbol does not always map to the same character (и and б both → 婵; Θ → 种 but Θ迁 → 鉏麑), so verify every occurrence against a source.

Japanese kana and bopomofo (e.g. け然 → 翛然, 荼コ → 荼蘼, ゐ惶 → 恓惶, 不会ㄐ → 不会搊) are the same kind of garble. The title separator `・` (U+30FB) is legitimate.

So are CJK vertical presentation forms and Roman numerals (雨﹀云︽ → 雨僝云僽, 釂琼ⅲ也 → 釂琼𨠑也). The Japanese iteration mark `々` is not used in this dataset: write the repeated character out (塺々 → 塺塺).

**Detection**: regex `[Ѐ-ӿͰ-Ͽ]` (Cyrillic/Greek), `[぀-ヺー-ヿ㄀-ㄯㆠ-ㆿ]` (kana/bopomofo) and `[︰-﹏Ⅰ-ⅿ々]` (`symbol_garble`: vertical forms, Roman numerals, 々). `python3 scripts/check_structure.py` runs these and other structural checks over the whole dataset, including `title` fields (元曲 titles contain body text) and author names (`author` in poems, `name` in the author tables): garbles there, and `author_truncated` — a one-character author name, left when the 宋词 import dropped non-GB2312 characters (张鎡 → 张, 向子諲 → 向), which merges different poets. Restore such names only with evidence (a 词集/词选 crediting the 词 to that person), never by guessing among same-surname poets.

**Correction approach** (in order of confidence):
1. Obvious from immediate context (single character gap, clear word/phrase)
2. Look up the poem by title/author in authoritative sources (see §Authoritative Sources)
3. Infer from meter (平仄) and rhyme scheme
4. If still uncertain → mark `needs_review`, do not guess

#### 2b. PUA characters (U+E000–U+F8FF)

`{...}` notation like `{疒}`, `{厓厂=}` = **intentional** placeholders for rare unencoded characters. Leave them alone.

Bare PUA chars outside `{}` in sentence body may be genuine errors — check context and sources before changing.

#### 2c. General typos (错别字)

Typo detection requires assessing your own confidence before acting. Apply the following tiers:

**Tier 1 — Fix directly**

You can name the work, author, and the correct line from your training data. Fix the character and cite the source in the `note` field.

Example: a line reads "白曰依山尽" → you recognize 王之涣《登鹳雀楼》, the line is "白日依山尽" in every edition. Fix it.

**Textbook wording ≠ correct wording.** Many lines you "know" come from modern anthologies that changed the old text. 白居易《琵琶引》 reads "枫叶荻花秋**索索**" in 《全唐诗》 and Song-era sources (黄庭坚《山谷外集诗注》, 《舆地纪胜》); the familiar "秋瑟瑟" comes from Ming–Qing anthologies. That is an edition variant (异文), not a typo — do not change it. Likewise 李白《静夜思》 is "牀前**看**月光…舉頭望**山**月" in 《全唐诗》 and the Song editions; "明月光/望明月" is the 《唐诗三百首》 text. Where an anthology in this repo (`蒙学/tangshisanbaishou.json`, `蒙学/qianjiashi.json`) reads differently from `全唐诗/poet.*`, the anthology text is kept on the 全唐诗 record in a `variants` field (see `scripts/add_variants.py`, list in `docs/通行本异文.tsv`) — never "correct" one side to match the other on that basis. Fix only when the dataset's reading is attested in **no** edition; when in doubt, check 识典古籍 for older editions and mark `needs_review`.

**Tier 2 — Mark `needs_review`, do not fix**

The line reads strangely or a character seems wrong, but you cannot recall the authoritative text with confidence. Add a `needs_review` entry describing what looks suspicious and why. Do not guess.

**Tier 3 — Skip typo checking entirely**

You do not recognize the poem at all. Only apply the mechanical scans (Cyrillic/Greek, PUA). A missed error is safer than a hallucinated "fix".

The threshold in plain terms: **if you are not willing to stake your confidence on it, do not change it.**

Common typo patterns when Tier 1 applies:
- Look-alike (形近字): 日/曰，己/已/巳，戊/戌/戍，土/士，末/未
- Sound-alike (音近字): 关/光

#### 2d. Do not change

- `·` (U+00B7) in titles like `《宋史·乐志》` — standard Chinese punctuation
- Traditional/simplified variants — intentional: simplified files stay simplified, traditional files traditional, and glyph or variant forms the base text uses (黄/黃, 却/卻, 别/別, 户/戶) stay as they are. The one exception is a simplified character from 《简化字总表》 inside traditional text (風带泉聲 → 風帶泉聲): `check_structure.py` flags it as `simplified_in_trad` and `scripts/fix_simplified.py` fixes it from a curated table — see `docs/繁体混入简化字.md`. Extend that table rather than fixing such characters by hand.
- Archaic character forms

---

### Step 3 — Authoritative sources for verification

When context alone is insufficient, look up the poem in these sources (in order of preference):

| Source | URL | Notes |
|--------|-----|-------|
| 搜韵网 | https://sou-yun.cn | Comprehensive poetry search with rhyme annotation; good for Tang/Song |
| 古文岛 | https://www.guwendao.net | Covers most canonical works; good full-text search |
| 汉典 | https://www.zdic.net | Character-level dictionary; use for verifying individual characters |
| 识典古籍 | https://www.shidianguji.com | Full-text search over scanned editions (OCR + page images), cites book / 卷 / page; independent of web-crawled texts. Best source for 元曲/散曲 (《雍熙乐府》《词林摘艳》《盛世词林》 etc.). Search URL: `https://www.shidianguji.com/search/<query>` (simplified display) or `https://www.shidianguji.com/zh/search/<query>` (traditional display); texts are mostly unpunctuated, so search a 4–6 character run without punctuation. Both displays are automatic conversions, not the original glyphs: simplified display turns rare chars into 类推简化 forms (搊→𫼝, 篘→𫇴, 紞→𬘘), traditional display can over-convert (卜→蔔). Use the traditional display to read a rare character, then write it in the form this dataset already uses (e.g. 䕷 not 𧃲, 裀 not 䄄) |

Search by: poem title (`rhythmic` field) + author (`author` field). Compare the suspect line against the authoritative version character by character.

**Caveat for 元曲**: 古文岛/古诗文网's 元曲 texts largely share this dataset's crawled source and often carry the same garbled characters (e.g. `阁门珠路Λ`). It sometimes lists a second, proofread version of the same piece — use only a version without the garble, and prefer 识典古籍 when the two disagree.

If the authoritative source shows a different character, that is strong evidence for a fix. Record the source URL in the `note` field of your fix entry.

If neither source covers the poem, mark it `needs_review` — do not infer from uncertain sources such as crowdsourced wikis or link-aggregator sites.

---

### Step 3b — Batch tools (dataset-wide, alternative to the per-file loop)

Per-file review cannot scale to rare poems you do not recognize. These tools fix whole categories of defects with 识典古籍 as evidence, and leave every decision reviewable.

| Tool | Purpose |
|------|---------|
| `scripts/check_structure.py` | Scan the whole dataset: garbles (Cyrillic/Greek, kana/bopomofo, box-drawing, U+FFFD, bare PUA, ASCII residue), `□` gaps, line-length and 词牌 anomalies. Report only. |
| `scripts/collate.py` | Whole-corpus, sentence-by-sentence collation against 识典古籍, with humans reviewing its `review.tsv`. 宋词 is done (`docs/宋词对勘.md`); 元曲 finished 2026-12-22 (workflow `collate-yuanqu.yml` now disabled) — see `docs/元曲对勘.md`. `INTERCHANGEABLE` in the script lists 通用字/古今字 pairs that are never typos; extend it rather than rejecting the same pair repeatedly. |
| `scripts/twin_collate.py` | Collate anthologies (花间集, 南唐, 唐诗三百首, 千家诗, 水墨唐诗) against the same poems in 全唐诗/宋词; one-char differences judged on 识典古籍, reviewed in `review.tsv`, closed items kept in `docs/小合集互校.applied.json`. Read its docstring for review lessons before deciding. |
| `scripts/fix_simplified.py` | Replace simplified characters inside traditional poems (`全唐诗/poet.*`) from the curated `SIMPLIFIED_IN_TRAD` table in `check_structure.py`; dry-run by default, `--apply` writes back in the original JSON format and records every change in `docs/繁体混入简化字.tsv`. Already applied. |
| `scripts/merge_anthologies.py` | Merge Tang anthologies into 全唐诗/poet.tang.* (tags + `prologue`) and drop poet.tang copies of 花间集/南唐 词; dry-run by default, `--apply` writes `docs/唐诗去重.tsv`. Already applied — rerun only if those files are re-imported. |
| `scripts/add_variants.py` | Copy the anthology text (唐诗三百首, 千家诗 in `蒙学/`) onto the matching `全唐诗/poet.*` record as `variants: [{source, title, paragraphs[, author]}]` when the two differ in wording (not just glyphs, punctuation or line breaks), and write the differing sentences to `docs/通行本异文.tsv`. Body text is not touched. Rerunnable; **rerun with `--apply` after editing either anthology file** (`tests/test_variants.py` fails when the copies are stale). |
| `scripts/shidian.py` + `scripts/shidian/search.mjs` | Evidence pipeline: `build` → search 识典古籍 → `analyze` → review `review.tsv` → `apply`. |
| `scripts/common.py` | Shared helpers, not a command. Every `apply` writes through its `JsonPatch`, which changes one string at a given record and leaves the rest of the file byte-for-byte; use it for any new write-back instead of `str.replace` on the file text (the same line often occurs in several poems of one file). |

```bash
pip install -r requirements.txt                  # or: uv sync (then prefix commands with `uv run`)
(cd scripts/shidian && npm install && npx playwright install chromium)
W=/tmp/sd_kana                                   # work dir — never inside the data directories
python3 scripts/shidian.py build --check kana_bopomofo --work $W
node scripts/shidian/search.mjs $W/queries.json $W/results.jsonl   # add --cdp http://127.0.0.1:9333 to reuse an open browser
python3 scripts/shidian.py analyze --work $W     # writes $W/review.tsv
# review: decision column = accept / reject / verified / or type the correct text yourself
python3 scripts/shidian.py apply --work $W --reviewer <model or handle> --date YYYY-MM-DD [--record-pending]
```

After changing a script, run `pytest` and `ruff check` (both configured in `pyproject.toml`; CI runs them too). `tests/` covers the write-back and the judging functions — add a case when you fix a bug in them.

Rules built into `analyze` (learned the hard way — keep them if you change it):
- **Garbles almost always replaced a character outside GB2312.** Use this to rank candidates: non-GB2312 candidates first; a GB2312 candidate (often OCR noise) is accepted only with ≥2 books and ≥6 characters of matching context. Confirmed exceptions: 裔、綸、撲、峰、楹 — and edition variants such as 纤纤 vs 攕攕; flag these in the note.
- **The same garble symbol or PUA code point can stand for different characters** in different files; each occurrence needs its own evidence.
- **`□` gaps** are mostly lacunae in the base text. Filling one from another edition needs ≥2 independent books — or one book when it is the author's own collection (本集: 《本堂集》 for 陳著, 《逃禪詞》 for 杨无咎), the author in the dataset matches, and the filled line reads naturally (2026-12-23: 40 filled this way; candidates that read oddly or came from gazetteers/anthologies were left); if a book shows a box-like OCR char (`口 囗 丶 〇`) at the same spot, the source has the same gap — do not fill.
- **Compare in simplified form** (`t2s` on both sides) so variants like 峯/峰 do not hide matches, but **write back with the dataset's own glyphs**: change only the inserted/deleted character, and use the form the dataset already uses (e.g. 搊 not 𫼝, 䕷 not 𧃲, 殢 not 𣨼).
- **Line edits next to garbage are not line edits**: `noisy` status means the sentence touches a residue/garble — replace that token instead of inserting a character.
- `missing_char` is slow (thousands of queries); expect ~4 s per query, run overnight, and reruns resume where they stopped.

---

### Step 4 — Fix and update progress

1. **Edit the file**: change only the erroneous characters, nothing else.

2. **Update `fix_progress.json`** — add each reviewed file to the `reviewed` object:

```json
{
  "reviewed": {
    "宋词/ci.song.13000.json": {
      "date": "YYYY-MM-DD",
      "reviewer": "<AI model name or GitHub handle>",
      "status": "clean",
      "fixes": []
    },
    "元曲/yuanqu.json": {
      "date": "YYYY-MM-DD",
      "reviewer": "<AI model name or GitHub handle>",
      "status": "fixed",
      "fixes": [
        {
          "original": "Θ瓜邵平",
          "corrected": "种瓜邵平",
          "note": "Greek Θ → 种; verified at https://www.gushiwen.cn/..."
        }
      ]
    }
  }
}
```

Status values:
- `clean` — no issues found
- `fixed` — issues found and corrected
- `needs_review` — suspicious but not corrected; include details in `fixes` with `corrected: null`
- `out_of_scope` — not part of the published dataset (currently all of `全唐诗/error/`, records the upstream project flagged as defective and `loader/datas.json` excludes); kept for reference, not counted as pending

When appending fixes to a file that is already in `reviewed`, keep the file's `date`/`reviewer` (they belong to the earlier review) and put `date` and `reviewer` on each new fix entry instead. Record one decision per entry: a garble replacement and an unrelated typo in the same phrase (雨﹀人︽ → 雨僝人僽, then 雨僝人僽 → 雨僝云僽) are two entries, each with its own evidence.

Also update the top-level `stats` counters (`total_files`, `reviewed`, `clean`, `fixed`, `needs_review`, `out_of_scope`, `in_scope_files`). The batch tools recompute them from file statuses automatically.

---

### Step 5 — Report

After the batch, summarize:
- Files processed and their status
- Total characters fixed
- Any `needs_review` items with the suspect text and your reasoning
- Overall progress: X in-scope files still `needs_review` (see `stats.in_scope_files` in `fix_progress.json`)

**Do not commit.** The maintainer will review and commit manually.
