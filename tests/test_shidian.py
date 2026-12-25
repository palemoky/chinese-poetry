import argparse
import json

import pytest

pytest.importorskip('opencc')
import shidian as sd  # noqa: E402

FILE = '宋词/ci.song.0.json'


@pytest.mark.parametrize('a, b, expected', [
    ('如三鼓', '紞如三鼓', True),        # 句首多一字
    ('紞如三鼓', '如三鼓', True),        # 顺序无关
    ('明月几时', '明月几时有', True),    # 句尾
    ('明月时有', '明月几时有', True),    # 句中
    ('明月几时有', '明月几时有', False),
    ('明月几时有', '明月何时有', False),  # 同长度的一字之差不算
    ('明月', '明月几时有', False),
    ('', '月', True),
    ('', '', False),
])
def test_one_edit(a, b, expected):
    assert sd.one_edit(a, b) is expected


def test_side_takes_adjacent_hanzi_only():
    assert sd.side('明月几时有，把酒问青天。') == '明月几时有把'
    assert sd.side('明月ㄐ几时有') == '明月'              # 遇到乱码即停
    assert sd.side('，。') == ''
    assert sd.side('明月几时有', n=2) == '明月'


def test_in_gb2312():
    assert sd.in_gb2312('婵')
    assert sd.in_gb2312('風')            # 先转简体再判断
    assert not sd.in_gb2312('搊')
    assert not sd.in_gb2312('紞')


def test_script_conversion_follows_the_directory():
    assert sd.to_trad('宋词/ci.song.0.json', '风') == '風'
    assert sd.to_trad('全唐诗/poet.tang.0.json', '风') == '风'          # 繁体目录原样
    assert sd.to_dataset_script('宋词/ci.song.0.json', '風') == '风'
    assert sd.to_dataset_script('全唐诗/poet.tang.0.json', '風') == '風'
    # 生僻字不转成基本平面之外的类推简化字，本库写 紞、殢、篘
    assert sd.to_dataset_script('宋词/ci.song.0.json', '紞如三鼓，殢酒篘風') == '紞如三鼓，殢酒篘风'


def test_snippets_parse_result_page():
    page = ('页头 筛选项《不相干》\n' + sd.RESULT_MARKER + '\n'
            '雲想衣裳花想容，春風拂檻露華濃。\n《李太白集》卷五，唐 李白\n'
            '若非羣玉山頭見，會向瑤臺月下逢\n《唐詩品彙》卷四十七\n')
    got = list(sd.snippets(page))
    assert [(raw, book, src) for raw, _, book, src in got] == [
        ('雲想衣裳花想容春風拂檻露華濃', '李太白集', '《李太白集》卷五'),
        ('若非羣玉山頭見會向瑤臺月下逢', '唐詩品彙', '《唐詩品彙》卷四十七'),
    ]
    assert got[0][1] == '云想衣裳花想容春风拂槛露华浓'
    assert all(len(raw) == len(norm) for raw, norm, _, _ in got)
    assert list(sd.snippets('')) == []


def test_apply_edit_inserts_and_deletes_in_original_script():
    # 插入：古籍多一字「紞」，原句其余字形不动（繁体数据保持繁体）
    assert sd.apply_edit('全唐诗/x.json', '如三鼓', '如三鼓', '紞如三鼓', '紞如三鼓') == '紞如三鼓'
    assert sd.apply_edit('全唐诗/x.json', '風雨夜', '风雨夜', '风雨深夜', '風雨深夜') == '風雨深夜'
    # 插入的字按目录转成简体
    assert sd.apply_edit('宋词/x.json', '东风夜', '东风夜', '东风夜放', '東風夜放') == '东风夜放'
    # 删除：衍字
    assert sd.apply_edit('全唐诗/x.json', '風雨雨夜', '风雨雨夜', '风雨夜', '風雨夜') == '風雨夜'


def test_load_results_requires_rendered_page(tmp_path):
    rows = [
        {'q': '完成', 'text': sd.RESULT_MARKER + '\n片段', 'err': None},
        {'q': '零命中', 'text': sd.RESULT_MARKER + '\n(0 results)', 'err': None},
        {'q': '没渲染', 'text': '页头而已', 'err': None},
        {'q': '出错', 'text': sd.RESULT_MARKER, 'err': 'timeout'},
        {'q': '空', 'text': '', 'err': 'no result list rendered'},
    ]
    (tmp_path / 'results.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows),
                                            encoding='utf-8')
    assert set(sd.load_results(str(tmp_path))) == {'完成', '零命中'}
    assert sd.load_results(str(tmp_path / 'nowhere')) == {}


def test_analyze_token_picks_the_attested_non_gb2312_char():
    it = dict(check='kana_bopomofo', file=FILE, n=1, left='银筝不会', right='筝', queries=['q1'])
    page = sd.RESULT_MARKER + '\n銀箏不會搊箏\n《甲集》卷一\n銀箏不會搊箏也\n《乙集》卷二\n'
    sd.analyze_token(it, {'q1': page})
    assert it['status'] == 'fix'
    assert it['proposed'] == '搊'
    assert it['candidates'][0]['books'] == 2
    assert it['candidates'][0]['gb2312'] is False


def test_analyze_token_gap_seen_as_box_in_source_is_not_filled():
    it = dict(check='missing_char', file=FILE, n=1, left='只守伯禽法', right='野万云烟', queries=['q1'])
    page = sd.RESULT_MARKER + '\n只守伯禽法口野萬雲煙\n《甲集》卷一\n'
    sd.analyze_token(it, {'q1': page})
    assert it['status'] == 'source_lacuna'
    assert it['lacuna_books'] == ['甲集']
    assert it['proposed'] == ''


def test_analyze_line_proposes_the_extra_char():
    it = dict(check='shi_line_length', file=FILE, s='如三鼓', main=4, prev='纵使相逢', next='铿然一叶', queries=['q1'])
    page = (sd.RESULT_MARKER + '\n縱使相逢紞如三鼓鏗然一葉\n《甲集》卷一\n'
            '縱使相逢紞如三鼓鏗然一葉也\n《乙集》卷二\n')
    sd.analyze_line(it, {'q1': page})
    assert it['status'] == 'fix'
    assert it['proposed'] == '紞如三鼓'


# ---------------------------------------------------------------- apply

def token_item(idx, start, **kw):
    return dict(dict(id=idx, check='kana_bopomofo', file=FILE, idx=idx, field='paragraphs', k=0,
                     start=start, end=start + 1, token='ㄐ', n=1, ctx='银筝不会ㄐ筝。', status='fix', proposed='搊',
                     candidates=[dict(text='搊', books=2, hits=2, ctx=6, gb2312=False, sources=['《甲》', '《乙》'])]), **kw)


def run_apply(repo, tmp_path, items, decisions, **kw):
    work = tmp_path / 'work'
    work.mkdir(exist_ok=True)
    (work / 'items.json').write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
    repo.tsv(work / 'review.tsv', [
        dict(id=it['id'], status=it['status'], decision=dec, file=it['file'], author='', title='',
             original=it.get('ctx') or it['s'], proposed=it['proposed'], evidence='搊×2书2次')
        for it, dec in zip(items, decisions)])
    sd.cmd_apply(argparse.Namespace(work=str(work), reviewer='tester', date='2026-12-25',
                                    record_pending=kw.get('record_pending', False)))


def test_apply_edits_the_right_poem_when_the_line_is_duplicated(repo, tmp_path):
    dup = '银筝不会ㄐ筝。'
    raw = repo.write(FILE, [{'author': '甲', 'paragraphs': [dup]}, {'author': '乙', 'paragraphs': [dup]}], indent=4)
    repo.progress()
    run_apply(repo, tmp_path, [token_item(1, 4)], ['accept'])

    data = repo.load(FILE)
    assert data[0]['paragraphs'] == [dup]
    assert data[1]['paragraphs'] == ['银筝不会搊筝。']
    assert repo.read(FILE).count('搊') == 1 and len(repo.read(FILE)) == len(raw)
    entry = repo.load('fix_progress.json')['reviewed'][FILE]
    assert entry['status'] == 'fixed'
    assert [(f['original'], f['corrected'], f['reviewer']) for f in entry['fixes']] == [(dup, '银筝不会搊筝。', 'tester')]
    assert repo.load('fix_progress.json')['stats']['fixed'] == 1


def test_apply_skips_stale_offsets_and_records_nothing(repo, tmp_path, capsys):
    raw = repo.write(FILE, [{'paragraphs': ['已经改过的银筝不会搊筝。']}])
    repo.progress()
    run_apply(repo, tmp_path, [token_item(0, 4)], ['accept'])
    assert repo.read(FILE) == raw
    assert repo.load('fix_progress.json')['reviewed'] == {}
    assert 'skip #0' in capsys.readouterr().out


def test_apply_two_tokens_in_one_line_with_length_change(repo, tmp_path):
    repo.write(FILE, [{'paragraphs': ['ㄐ筝又ㄐ筝。']}])
    repo.progress()
    items = [token_item(0, 0, ctx='ㄐ筝又ㄐ筝。'), token_item(0, 3, id=1, ctx='ㄐ筝又ㄐ筝。')]
    run_apply(repo, tmp_path, items, ['搊搊', 'accept'])     # 第一处由审核人填了两个字
    assert repo.load(FILE)[0]['paragraphs'] == ['搊搊筝又搊筝。']


def test_apply_line_item_and_title_field(repo, tmp_path):
    repo.write(FILE, [{'rhythmic': '永遇乐ㄐ', 'paragraphs': ['纵使相逢，如三鼓，铿然一叶。']}])
    repo.progress()
    line = dict(id=0, check='shi_line_length', file=FILE, idx=0, s='如三鼓', main=4, status='fix', proposed='紞如三鼓',
                candidates=[dict(text='紞如三鼓', books=2, sources=['甲集', '乙集'])], as_is_books=[])
    title = token_item(0, 3, id=1, field='rhythmic', k=None, ctx='永遇乐ㄐ')
    run_apply(repo, tmp_path, [line, title], ['accept', '慢'])
    assert repo.load(FILE) == [{'rhythmic': '永遇乐慢', 'paragraphs': ['纵使相逢，紞如三鼓，铿然一叶。']}]


def test_apply_verified_and_pending_are_recorded_without_edits(repo, tmp_path):
    raw = repo.write(FILE, [{'paragraphs': ['银筝不会ㄐ筝。']}, {'paragraphs': ['如三鼓。']}])
    repo.progress()
    line = dict(id=1, check='shi_line_length', file=FILE, idx=1, s='如三鼓', main=4, status='as_is', proposed='',
                candidates=[], as_is_books=['甲集', '乙集'])
    run_apply(repo, tmp_path, [token_item(0, 4), line], ['', 'verified'], record_pending=True)
    assert repo.read(FILE) == raw
    entry = repo.load('fix_progress.json')['reviewed'][FILE]
    assert entry['status'] == 'needs_review'
    assert [(f['original'], f['corrected']) for f in entry['fixes']] == [('银筝不会ㄐ筝。', None), ('如三鼓', '如三鼓')]


def test_add_fix_keeps_the_earlier_review_metadata():
    progress = {'reviewed': {'a.json': {'date': '2026-01-01', 'reviewer': 'old', 'status': 'clean', 'fixes': []}}}
    e = sd.add_fix(progress, 'a.json', dict(original='关', corrected='光', note='n'), '2026-12-25', 'new')
    assert (e['date'], e['reviewer']) == ('2026-01-01', 'old')
    assert e['fixes'] == [dict(original='关', corrected='光', note='n', date='2026-12-25', reviewer='new')]
    e = sd.add_fix(progress, 'b.json', dict(original='x', corrected='y', note='n'), '2026-12-25', 'new')
    assert (e['date'], e['reviewer'], e['status']) == ('2026-12-25', 'new', 'clean')


def test_recompute_stats(repo):
    repo.write('宋词/ci.song.0.json', [])
    repo.write('宋词/ci.song.1000.json', [])
    progress = {'reviewed': {
        '宋词/ci.song.0.json': {'status': 'fixed'},
        '宋词/author.song.json': {'status': 'clean'},            # 扫描清单之外但在册
        '全唐诗/error/poet.song.0.json': {'status': 'out_of_scope'},
    }}
    sd.recompute_stats(progress)
    assert progress['stats'] == dict(reviewed=3, clean=1, fixed=1, needs_review=0, out_of_scope=1,
                                     in_scope_files=2, total_files=3)
