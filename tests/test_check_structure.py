import check_structure as cs


def collect(fn, *args):
    found = []

    def report(kind, rel, idx, it, text, token=None, detail=None, ctx=None):
        found.append((kind, token, text, ctx))
    fn(*args, report)
    return found


def test_sentences_split_and_count_only_hanzi():
    assert cs.sentences(['白日依山尽，黄河入海流。']) == ['白日依山尽', '黄河入海流']
    # 夹注不计；{...} 生僻字占位计一字；□ 计一字；书名号、引号不计
    assert cs.sentences(['春眠不觉晓（一作晚），处处闻{口帝}鸟。']) == ['春眠不觉晓', '处处闻〇鸟']
    assert cs.sentences(['夜来风□声；花落知多少？']) == ['夜来风□声', '花落知多少']
    assert cs.sentences(['读《离骚》罢']) == ['读离骚罢']
    assert cs.sentences(['', '。']) == []


def test_ci_tune_takes_the_part_after_the_separator():
    assert cs.ci_tune({'rhythmic': '菩萨蛮'}) == '菩萨蛮'
    assert cs.ci_tune({'rhythmic': '双调・水仙子'}) == '水仙子'
    assert cs.ci_tune({'rhythmic': '南吕·一枝花'}) == '一枝花'
    assert cs.ci_tune({}) == ''


def test_check_shi_flags_the_odd_line():
    lines = ['一二三四五，六七八九十。'] * 4 + ['一二三四五六，六七八九十。']
    found = collect(cs.check_shi, 'f', 0, {'title': '无题'}, lines)
    assert [(k, text) for k, _, text, _ in found] == [('shi_line_length', '一二三四五六')]
    assert found[0][3] == {'main': 5, 'prev': '六七八九十', 'next': '六七八九十'}


def test_check_shi_skips_irregular_forms():
    lines = ['一二三四五，六七八九十。'] * 4 + ['一二三四五六，六七八九十。']
    assert collect(cs.check_shi, 'f', 0, {'title': '短歌行'}, lines) == []            # 歌行杂言
    assert collect(cs.check_shi, 'f', 0, {'title': '无题'}, lines[:1]) == []          # 太短
    odd = ['一二三四五，六七八九十。'] * 4 + ['君不见五六，六七八九十。']
    assert collect(cs.check_shi, 'f', 0, {'title': '无题'}, odd[:4] + ['君不见三四五，六七八九十。']) == []


def test_check_chars_reports_each_kind():
    it = {'author': '张', 'title': 'Ι州', 'paragraphs': []}
    lines = ['风月正и娟', '不会ㄐ筝', '雨﹀云︽', '斋时{疒}', '明月zB光', '问君，，何事', '缺□字']
    kinds = {(k, tok) for k, tok, _, _ in collect(cs.check_chars, 'f', 0, it, lines)}
    assert kinds == {
        ('cyrillic_greek', 'и'), ('cyrillic_greek', 'Ι'), ('kana_bopomofo', 'ㄐ'),
        ('symbol_garble', '﹀'), ('symbol_garble', '︽'), ('ascii_residue', 'zB'),
        ('dup_punct', '，，'), ('missing_char', '□'), ('author_truncated', '张'),
    }


def test_title_separator_and_placeholders_are_not_garbles():
    it = {'author': '关汉卿', 'rhythmic': '双调・沉醉东风', 'paragraphs': []}
    assert collect(cs.check_chars, 'f', 0, it, ['咫尺的天南地北{左口右乃}。[1]']) == []


def test_written_in_simplified():
    assert cs.written_in_simplified('时来天地皆同力')            # 整首简体
    assert not cs.written_in_simplified('時來天地皆同力，運去英雄不自由')   # 繁体里混入一个「时」也不算
    assert not cs.written_in_simplified('風带泉聲流谷口')
    assert not cs.written_in_simplified('白日依山')              # 没有表中的简化字


def test_ci_anomalies_finds_the_poem_off_by_one():
    normal = ['一二三四五，六七八九十。']
    poems = [('f', i, {'rhythmic': '某调'}, normal) for i in range(40)]
    poems.append(('f', 40, {'rhythmic': '某调'}, ['一二三四，六七八九十。']))
    (a,) = list(cs.ci_anomalies(poems))
    assert (a['idx'], a['total'], a['main_total'], a['bad']) == (40, 9, 10, [(0, 5)])


def test_iter_files_skips_non_data(repo):
    repo.write('宋词/ci.song.0.json', [])
    repo.write('宋词/author.song.json', [])
    repo.write('全唐诗/error/poet.song.0.json', [])
    repo.write('docs/x.json', [])
    repo.write('.venv/lib/site-packages/opencc/config/t2s.json', {})     # 虚拟环境里的 JSON 不是数据
    repo.write('tests/fixture.json', [])
    repo.write('fix_progress.json', {})
    assert list(cs.iter_files()) == ['宋词/ci.song.0.json']
    assert list(cs.iter_author_tables()) == ['宋词/author.song.json']
