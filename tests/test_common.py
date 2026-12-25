import json

import pytest

import common
from common import JsonPatch, PatchError, find_sentence

LINE = '床前明月关，疑是地上霜。'
POEMS = [
    {'author': '甲', 'title': '重出一', 'paragraphs': [LINE, '举头望明月，低头思故乡。']},
    {'author': '乙', 'title': '重出二', 'paragraphs': ['起句不同。', LINE]},
    {'author': '丙', 'title': LINE, 'paragraphs': [LINE]},
]


def test_replace_hits_the_addressed_occurrence_only(repo):
    raw = repo.write('a.json', POEMS)
    patch = JsonPatch(str(repo.root / 'a.json'))
    patch.replace((1, 'paragraphs', 1), LINE.replace('关', '光'))
    assert patch.save() is True

    data = repo.load('a.json')
    assert data[1]['paragraphs'][1] == '床前明月光，疑是地上霜。'
    assert data[0]['paragraphs'][0] == LINE          # 前面那首重出的不动
    assert data[2] == POEMS[2]
    # 其余字节原样：整个文件只差一个字
    new = repo.read('a.json')
    assert len(new) == len(raw)
    assert [(a, b) for a, b in zip(raw, new) if a != b] == [('关', '光')]


def test_title_and_body_with_same_text_are_told_apart(repo):
    repo.write('a.json', POEMS)
    patch = JsonPatch(str(repo.root / 'a.json'))
    patch.replace((2, 'title'), '静夜思')
    patch.save()
    data = repo.load('a.json')
    assert data[2]['title'] == '静夜思'
    assert data[2]['paragraphs'] == [LINE]


def test_successive_replaces_see_earlier_ones(repo):
    repo.write('a.json', POEMS)
    patch = JsonPatch(str(repo.root / 'a.json'))
    fixed = LINE.replace('关', '光')
    patch.replace((0, 'paragraphs', 0), fixed)
    patch.replace((1, 'paragraphs', 1), fixed)       # 此时它成了第一个仍是原文的
    patch.save()
    data = repo.load('a.json')
    assert [data[0]['paragraphs'][0], data[1]['paragraphs'][1], data[2]['paragraphs'][0]] == [fixed, fixed, LINE]


@pytest.mark.parametrize('indent, newline', [(4, '\n'), (None, '\n'), (2, '\r\n')])
def test_file_format_is_preserved(repo, indent, newline):
    raw = repo.write('a.json', POEMS, indent=indent, newline=newline)
    patch = JsonPatch(str(repo.root / 'a.json'))
    patch.replace((0, 'paragraphs', 1), '举头望山月，低头思故乡。')
    patch.save()
    assert repo.read('a.json') == raw.replace('望明月', '望山月')


def test_untouched_file_is_not_rewritten(repo):
    repo.write('a.json', POEMS)
    patch = JsonPatch(str(repo.root / 'a.json'))
    patch.replace((0, 'paragraphs', 0), LINE)        # 新旧相同
    assert patch.save() is False


def test_refuses_when_text_cannot_be_located(repo):
    # 文件用 \uXXXX 转义书写，按原样查找找不到：拒绝，而不是乱改
    path = repo.root / 'a.json'
    path.write_text(json.dumps(POEMS, ensure_ascii=True), encoding='utf-8')
    patch = JsonPatch(str(path))
    with pytest.raises(PatchError):
        patch.replace((0, 'paragraphs', 0), '改')
    assert patch.save() is False


@pytest.mark.parametrize('path', [(9, 'paragraphs', 0), (0, 'nope'), (0, 'paragraphs'), ()])
def test_bad_paths_raise_patch_error(repo, path):
    repo.write('a.json', POEMS)
    with pytest.raises(PatchError):
        JsonPatch(str(repo.root / 'a.json')).replace(path, '改')


def test_replace_many_is_all_or_nothing(repo):
    raw = repo.write('a.json', POEMS)
    patch = JsonPatch(str(repo.root / 'a.json'))
    with pytest.raises(PatchError):
        patch.replace_many([((0, 'title'), '改了'), ((0, 'missing'), '改')])
    assert patch.raw == raw
    assert patch.data == POEMS
    assert patch.save() is False


def test_single_record_file_has_empty_base(repo):
    repo.write('a.json', {'title': '关雎', 'content': ['关关雎鸠，在河之洲。']})
    patch = JsonPatch(str(repo.root / 'a.json'))
    assert patch.base(0) == ()
    path, text = find_sentence(patch, patch.base(0), '在河之洲')
    assert path == ('content', 0)
    assert text == '关关雎鸠，在河之洲。'


def test_find_sentence(repo):
    repo.write('a.json', [
        {'paragraphs': ['行行重行行，与君生别离。', '相去万余里，各在天一涯。']},
        {'paragraphs': ['行行重行行，行行重行行。']},
        {'paragraphs': ['思君令人老。', '思君令人老。']},
        {'para': '一段到底的正文，没有分行。'},
        {'title': '无正文'},
    ])
    patch = JsonPatch(str(repo.root / 'a.json'))
    assert find_sentence(patch, (0,), '各在天一涯') == ((0, 'paragraphs', 1), '相去万余里，各在天一涯。')
    assert find_sentence(patch, (3,), '没有分行') == ((3, 'para'), '一段到底的正文，没有分行。')
    for base, sent in (((0,), '不存在的句子'), ((1,), '行行重行行'), ((2,), '思君令人老'), ((4,), '无'), ((7,), '无')):
        with pytest.raises(PatchError):
            find_sentence(patch, base, sent)


def test_patches_caches_per_file_and_counts_saved(repo):
    repo.write('a.json', POEMS)
    repo.write('b.json', POEMS)
    patches = common.Patches(str(repo.root))
    assert patches['a.json'] is patches['a.json']
    patches['a.json'].replace((0, 'title'), '改')
    patches['b.json'].get((0, 'title'))
    assert patches.save() == 1
    with pytest.raises(PatchError):
        patches['missing.json']


def test_write_text_leaves_no_temp_file(tmp_path):
    path = tmp_path / 'x.txt'
    common.write_text(str(path), '一\r\n二\n')
    assert path.read_bytes() == '一\r\n二\n'.encode()
    assert common.read_text(str(path)) == '一\r\n二\n'
    assert [p.name for p in tmp_path.iterdir()] == ['x.txt']
