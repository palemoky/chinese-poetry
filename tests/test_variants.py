"""add_variants.py：选本文字记到全唐诗记录的 variants 字段；以及数据里 variants 与选本文件保持一致。"""
import glob
import json
import os

import add_variants as av
import collate
from common import ROOT

norm = collate.sd.T2S.convert


# ---------------------------------------------------------------- 比较

def test_real_difference_is_reported():
    ref = ['牀前看月光', '疑是地上霜', '舉頭望山月', '低頭思故鄉']
    src = ['牀前明月光', '疑是地上霜', '舉頭望明月', '低頭思故鄉']
    assert av.diff_sentences(ref, src, norm) == [('牀前看月光', '牀前明月光'), ('舉頭望山月', '舉頭望明月')]


def test_script_and_interchangeable_chars_are_not_differences():
    assert av.diff_sentences(['紅豆生南國'], ['红豆生南国'], norm) == []
    assert av.diff_sentences(['羅帷不捲'], ['羅幃不捲'], norm) == []          # 帷/幃 在 INTERCHANGEABLE 中


def test_different_sentence_breaks_are_not_differences():
    assert av.diff_sentences(['君不見高堂明鏡悲白髮'], ['君不見', '高堂明鏡悲白髮'], norm) == []


def test_missing_sentences_show_as_empty_side():
    assert av.diff_sentences(['甲乙丙丁戊', '己庚辛壬癸'], ['甲乙丙丁戊'], norm) == [('己庚辛壬癸', '')]


def test_walk_flattens_poem_groups():
    book = {'content': [{'type': '七絕', 'content': [
        {'chapter': '靜夜思', 'subchapter': '夜思', 'author': '李白', 'paragraphs': ['甲。']},
        {'chapter': '雪梅', 'author': '（宋）盧梅坡', 'paragraphs': [
            {'subchapter': '其一', 'paragraphs': ['乙。']}, {'subchapter': '其二', 'paragraphs': ['丙。']}]}]}]}
    assert list(av.walk(book)) == [
        dict(title='靜夜思', author='李白', paragraphs=['甲。']),
        dict(title='雪梅 其一', author='（宋）盧梅坡', paragraphs=['乙。']),
        dict(title='雪梅 其二', author='（宋）盧梅坡', paragraphs=['丙。'])]


# ---------------------------------------------------------------- 写回

JINGYESI = {'author': '李白', 'paragraphs': ['牀前看月光，疑是地上霜。', '舉頭望山月，低頭思故鄉。'],
            'tags': ['唐诗三百首'], 'title': '靜夜思', 'id': 'a'}
SAME = {'author': '王之渙', 'paragraphs': ['白日依山盡，黃河入海流。', '欲窮千里目，更上一層樓。'], 'title': '登鸛雀樓', 'id': 'b'}
BOOK = {'title': '唐詩三百首', 'content': [{'type': '五言絕句', 'content': [
    {'chapter': '靜夜思', 'subchapter': None, 'author': '李白', 'paragraphs': ['床前明月光，疑是地上霜，', '舉頭望明月，低頭思故鄉。']},
    {'chapter': '登鸛雀樓', 'subchapter': None, 'author': '王之渙', 'paragraphs': SAME['paragraphs']}]}]}


def run(repo):
    ref = av.Ref(norm, root=str(repo.root))
    rows, add = av.plan(ref, root=str(repo.root))
    return rows, av.write_back(ref, add)


def test_variant_is_added_and_body_untouched(repo, monkeypatch):
    monkeypatch.setattr(av, 'SOURCES', [('蒙学/tangshisanbaishou.json', '唐诗三百首')])
    repo.write('全唐诗/poet.tang.0.json', [JINGYESI, SAME], indent=4)
    repo.write('蒙学/tangshisanbaishou.json', BOOK)
    rows, n = run(repo)
    a, b = repo.load('全唐诗/poet.tang.0.json')
    assert n == 1
    assert a['paragraphs'] == JINGYESI['paragraphs']
    assert a['variants'] == [{'source': '唐诗三百首', 'title': '靜夜思', 'paragraphs': BOOK['content'][0]['content'][0]['paragraphs']}]
    assert 'variants' not in b                                 # 文字相同的不加
    assert [(r[6], r[7]) for r in rows] == [('牀前看月光', '床前明月光'), ('舉頭望山月', '舉頭望明月')]


def test_rerun_changes_nothing_and_keeps_other_sources(repo, monkeypatch):
    monkeypatch.setattr(av, 'SOURCES', [('蒙学/tangshisanbaishou.json', '唐诗三百首')])
    other = {'source': '别的来源', 'title': '靜夜思', 'paragraphs': ['甲。']}
    stale = {'source': '唐诗三百首', 'title': '旧', 'paragraphs': ['乙。']}
    repo.write('全唐诗/poet.tang.0.json', [dict(JINGYESI, variants=[other, stale])], indent=4)
    repo.write('蒙学/tangshisanbaishou.json', BOOK)
    run(repo)
    text = repo.read('全唐诗/poet.tang.0.json')
    got = repo.load('全唐诗/poet.tang.0.json')[0]['variants']
    assert [v['source'] for v in got] == ['别的来源', '唐诗三百首'] and got[1]['title'] == '靜夜思'
    assert run(repo)[1] == 0
    assert repo.read('全唐诗/poet.tang.0.json') == text


# ---------------------------------------------------------------- 数据

def tang_records():
    for path in glob.glob(os.path.join(ROOT, '全唐诗', 'poet.*.json')):
        with open(path, encoding='utf-8') as fp:
            for p in json.load(fp):
                yield os.path.relpath(path, ROOT), p


def test_jingyesi_keeps_the_quantangshi_reading():
    """《静夜思》底本作「看月光」「望山月」，通行的「明月光」「望明月」是选本异文，记在 variants 里，不是错字。"""
    hits = [p for _, p in tang_records() if p.get('title') == '靜夜思' and p.get('author') == '李白']
    assert len(hits) == 1
    poem = hits[0]
    assert poem['paragraphs'] == ['牀前看月光，疑是地上霜。', '舉頭望山月，低頭思故鄉。']
    popular = {v['source']: ''.join(v['paragraphs']) for v in poem['variants']}
    assert '明月光' in popular['唐诗三百首'] and '望明月' in popular['唐诗三百首']
    assert '明月光' in popular['千家诗'] and '望明月' in popular['千家诗']


def test_variants_match_the_anthology_files():
    """variants 是选本文字的副本：选本文件改动后要重跑 scripts/add_variants.py --apply。"""
    known = {}
    for rel, tag in av.SOURCES:
        with open(os.path.join(ROOT, rel), encoding='utf-8') as fp:
            known[tag] = {(p['title'], tuple(p['paragraphs'])) for p in av.walk(json.load(fp))}
    stale, count = [], 0
    for rel, p in tang_records():
        for v in p.get('variants') or []:
            count += 1
            assert set(v) <= {'source', 'title', 'author', 'paragraphs'}
            if (v['title'], tuple(v['paragraphs'])) not in known[v['source']]:
                stale.append(f"{rel} {p.get('author')}《{p.get('title')}》 ← {v['source']}《{v['title']}》")
    assert count > 0
    assert not stale, '与选本文件不一致：\n' + '\n'.join(stale)
