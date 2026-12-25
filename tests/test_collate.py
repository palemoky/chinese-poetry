import argparse
import json

import pytest

pytest.importorskip('opencc')
import collate  # noqa: E402
import recheck  # noqa: E402
import shidian as sd  # noqa: E402
import twin_collate as twin  # noqa: E402

FILE = '宋词/ci.song.0.json'
VARIANTS = '''# Unihan_Variants.txt（节选）
U+758E\tkSemanticVariant\tU+758F<kMatthews
U+4E21\tkZVariant\tU+5169
U+53F0\tkTraditionalVariant\tU+81FA
'''


def norm(t):
    return sd.T2S.convert(t)


def test_build_variant_map_merges_semantic_and_z_variants():
    vmap = collate.build_variant_map(VARIANTS)
    assert vmap['疏'] == vmap['疎'] == '疎'       # 语义异体并成一组，代表字取码位小的
    assert vmap['两'] == vmap['両'] == '両'       # 字形异体；兩 先转成简体 两
    assert '台' not in vmap                      # 繁简关系不在归并之列（比对前已统一转简体）


def test_norm_factory_uses_cached_map_without_network(tmp_path, monkeypatch):
    (tmp_path / 'variant_map.json').write_text(json.dumps({'峯': '峰'}, ensure_ascii=False), encoding='utf-8')
    monkeypatch.setattr(collate.urllib.request, 'urlopen', lambda *a, **k: pytest.fail('不应联网'))
    assert collate.norm_factory(str(tmp_path))('羣峯') == '群峰'


def test_norm_factory_rejects_wrong_checksum(tmp_path, monkeypatch):
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'not the pinned file'
    monkeypatch.setattr(collate.urllib.request, 'urlopen', lambda *a, **k: Resp())
    with pytest.raises(SystemExit):
        collate.norm_factory(str(tmp_path))
    assert not (tmp_path / 'variant_map.json').exists()


def test_interchangeable_pairs_in_both_scripts():
    assert collate.interchangeable('遊', '游')
    assert collate.interchangeable('閒', '間') and collate.interchangeable('闲', '间')
    assert collate.interchangeable('元', '原')
    assert not collate.interchangeable('关', '光')


def test_judge_sentence_substitution():
    snips = [('床前明月光疑是地上霜', '床前明月光疑是地上霜', '甲'), ('床前明月光疑是地上霜也', '床前明月光疑是地上霜也', '乙')]
    as_is, cand = collate.judge_sentence(norm, '床前明月关', '', '疑是地上霜', snips)
    assert as_is == set()
    assert dict(cand) == {(4, '光', 'sub'): {'甲', '乙'}}


def test_judge_sentence_confirms_as_is_reading():
    snips = [('床前明月光疑是地上霜', '床前明月光疑是地上霜', '甲')]
    as_is, cand = collate.judge_sentence(norm, '床前明月光', '', '疑是地上霜', snips)
    assert as_is == {'甲'}
    assert not cand


def test_judge_sentence_dropped_rare_char():
    snips = [('縱使相逢紞如三鼓鏗然一葉', norm('縱使相逢紞如三鼓鏗然一葉'), '甲')]
    _, cand = collate.judge_sentence(norm, '如三鼓', '纵使相逢', '铿然一叶', snips)
    assert dict(cand) == {(0, '紞', 'ins'): {'甲'}}
    # 多出的字在 GB2312 之内，不是导入时丢的生僻字
    snips = [('縱使相逢正如三鼓鏗然一葉', norm('縱使相逢正如三鼓鏗然一葉'), '甲')]
    _, cand = collate.judge_sentence(norm, '如三鼓', '纵使相逢', '铿然一叶', snips)
    assert not cand


def test_apply_edits_the_right_poem_and_closes_rows(repo, tmp_path):
    line = '床前明月关，疑是地上霜。'
    raw = repo.write(FILE, [{'author': '甲', 'paragraphs': [line]}, {'author': '乙', 'paragraphs': [line]},
                            {'author': '丙', 'paragraphs': ['举头望明月，举头望明月。']}], indent=4)
    repo.progress({FILE: {'date': '2026-01-01', 'reviewer': 'old', 'status': 'clean', 'fixes': []}})
    work = tmp_path / 'work'
    row = dict(file=FILE, author='', title='', evidence='2 books: 甲, 乙')
    repo.tsv(work / 'review.tsv', [
        dict(row, key=f'{FILE}#1#0', decision='accept', idx=1, original='床前明月关', proposed='床前明月光'),
        dict(row, key=f'{FILE}#0#1', decision='reject', idx=0, original='疑是地上霜', proposed='疑是地上雪'),
        dict(row, key=f'{FILE}#2#0', decision='accept', idx=2, original='举头望明月', proposed='举头望山月'),  # 不唯一
        dict(row, key=f'{FILE}#2#1', decision='', idx=2, original='举头望明月', proposed='举头望山月'),
    ])
    applied = tmp_path / 'applied.json'
    collate.cmd_apply(argparse.Namespace(work=str(work), applied=str(applied), reviewer='tester', date='2026-12-25'))

    new = repo.read(FILE)
    assert [(a, b) for a, b in zip(raw, new) if a != b] == [('关', '光')] and len(new) == len(raw)
    data = repo.load(FILE)
    assert data[0]['paragraphs'] == [line]
    assert data[1]['paragraphs'] == ['床前明月光，疑是地上霜。']
    assert json.loads(applied.read_text(encoding='utf-8')) == [f'{FILE}#0#1', f'{FILE}#1#0']   # 写回的与否决的
    entry = repo.load('fix_progress.json')['reviewed'][FILE]
    assert entry['status'] == 'fixed' and entry['reviewer'] == 'old'
    assert [(f['original'], f['corrected'], f['reviewer']) for f in entry['fixes']] == [('床前明月关', '床前明月光', 'tester')]


# ---------------------------------------------------------------- twin_collate

def test_walk_finds_nested_poems():
    data = {'title': '唐诗三百首', 'content': [{'type': '五言', 'content': [{'paragraphs': ['a']}, {'paragraphs': ['b']}]}]}
    assert [(path, it['paragraphs']) for path, it in twin.walk(data)] == [
        (('content', 0, 'content', 0), ['a']), (('content', 0, 'content', 1), ['b'])]


def test_twin_edit_changes_title_with_the_same_sentence(repo):
    repo.write(FILE, [{'rhythmic': '菩萨蛮・小山重叠金明灭', 'paragraphs': ['小山重叠金明灭，鬓云欲度香腮雪。']},
                      {'rhythmic': '菩萨蛮', 'paragraphs': ['小山重叠金明灭，小山重叠金明灭。']}])
    progress = {'reviewed': {}}
    patches = twin.Patches(str(repo.root))
    assert twin.edit(patches, progress, FILE, [0], '小山重叠金明灭', 6, '滅', 'note', 'tester', '2026-12-25') is None
    err = twin.edit(patches, progress, FILE, [1], '小山重叠金明灭', 6, '滅', 'note', 'tester', '2026-12-25')
    assert err and err.startswith('skip')
    patches.save()
    data = repo.load(FILE)
    assert data[0] == {'rhythmic': '菩萨蛮・小山重叠金明滅', 'paragraphs': ['小山重叠金明滅，鬓云欲度香腮雪。']}
    assert data[1]['paragraphs'] == ['小山重叠金明灭，小山重叠金明灭。']
    assert len(progress['reviewed'][FILE]['fixes']) == 1
    assert progress['reviewed'][FILE]['status'] == 'fixed'


def test_twin_analyze_with_nothing_left_writes_header_only(tmp_path):
    (tmp_path / 'variant_map.json').write_text('{}', encoding='utf-8')
    (tmp_path / 'diffs.json').write_text('[]', encoding='utf-8')
    twin.cmd_analyze(argparse.Namespace(work=str(tmp_path), applied=None))
    assert (tmp_path / 'review.tsv').read_text(encoding='utf-8').split('\t')[:3] == ['verdict', 'file', 'path']


# ---------------------------------------------------------------- recheck

@pytest.mark.parametrize('past, a, b, expected', [
    ('reject', 0, 2, 'overturn_reject'),     # 本库读法无书、建议读法两种书
    ('reject', 1, 1, 'weak'),
    ('reject', 2, 0, ''),                    # 否决得对
    ('reject', 0, 1, 'weak'),
    ('accept', 1, 3, 'overturn_accept'),     # 原读法有书：可能把异文改掉了
    ('accept', 0, 0, 'overturn_accept'),     # 建议读法无书：可能改错了
    ('accept', 0, 2, ''),
    ('accept', 0, 1, 'weak'),
])
def test_recheck_verdict(past, a, b, expected):
    assert recheck.verdict(past, set(range(a)), set(range(b))) == expected


def test_recheck_helpers():
    assert recheck.book_name('[御選]歷代詩餘') == recheck.book_name('御選歷代詩餘') == '歷代詩餘'
    assert recheck.context('甲乙丙丁戊己庚', 3, 1, n=2) == '戊己'
    assert recheck.context('甲乙丙丁戊己庚', 3, -1, n=2) == '乙丙'
    assert recheck.context('甲□丙丁', 3, -1) == '丙'          # 遇缺字即停
    row = {'original': '床前明月关', 'proposed': '床前明月光'}
    assert recheck.locate('起句床前明月光疑是', row, 4) == 2   # 已写回：按建议读法找到
    assert recheck.locate('起句床前明月霜疑是', row, 4) == 2   # 差异字又变了：通配
    assert recheck.locate('不相干', row, 4) is None


def test_recheck_apply_fix_and_revert(repo, tmp_path):
    repo.write(FILE, [{'paragraphs': ['床前明月关，疑是地上霜。']}, {'paragraphs': ['举头望山月，低头思故乡。']}])
    repo.progress({FILE: {'date': '2026-01-01', 'reviewer': 'old', 'status': 'fixed', 'fixes': [
        {'original': '举头望明月', 'corrected': '举头望山月', 'note': '当时误改的异文'}]}})
    decisions = tmp_path / 'decisions.tsv'
    repo.tsv(decisions, [
        dict(key='k1', file=FILE, idx=0, current='床前明月关', new='床前明月光', action='fix', evidence='2 books'),
        dict(key='k2', file=FILE, idx=1, current='举头望山月', new='举头望明月', action='revert', evidence=''),
        dict(key='k3', file=FILE, idx=1, current='不存在的句子', new='x', action='fix', evidence=''),
    ])
    recheck.cmd_apply(argparse.Namespace(decisions=str(decisions), reviewer='tester', date='2026-12-25'))
    assert repo.load(FILE) == [{'paragraphs': ['床前明月光，疑是地上霜。']}, {'paragraphs': ['举头望明月，低头思故乡。']}]
    fixes = repo.load('fix_progress.json')['reviewed'][FILE]['fixes']
    assert [(f['original'], f['corrected']) for f in fixes] == [('床前明月关', '床前明月光')]   # 误改的记录已撤销
