#!/usr/bin/env python3
"""把通行选本的文字记到 全唐诗 的对应记录上（`variants` 字段），并列出两处不同的句子。

全唐诗/poet.* 保留《全唐诗》《全宋诗》底本的读法，与课本、选本常常不同：李白《静夜思》底本作
「牀前看月光……舉頭望山月」，《唐诗三百首》作「床前明月光……舉頭望明月」。两种都不是错字（AGENTS.md 2c），
但按标签「唐诗三百首」筛到底本记录的人会以为数据有误。这里不改正文，只在记录上加：

    "variants": [{"source": "唐诗三百首", "title": "靜夜思", "paragraphs": ["床前明月光，疑是地上霜，", …]}]

source 与 tags 里的选本名写法相同；title、paragraphs 原样取自 SOURCES 中的选本文件（含其中的「一作」校注）；
选本署名与全唐诗不同时另有 author（千家诗把朱熹的诗题作程顥之类）。

  python3 scripts/add_variants.py            # 预演：只打印统计
  python3 scripts/add_variants.py --apply    # 写回 全唐诗/poet.*，并生成 docs/通行本异文.tsv

可以重复运行：每次先去掉记录上来自 SOURCES 的旧条目再重新生成，选本文字改动后重跑即可同步
（tests/test_variants.py 会检查两边是否一致）。

判定：
  同一首    作者相同且正文相似度 ≥ 0.5，或作者不同但相似度 ≥ 0.9（选本署名与全唐诗不同，说明列注明）。
            一首诗在全唐诗重出时，取相似度最高的一条；并列时优先已带该选本标签的记录。
  有异文    切句后逐句比较（t2s + Unihan 异体归并，通用字见 collate.INTERCHANGEABLE），仍有不同的句子。
            只是字形、标点、断行不同的不算；选本只是节选（句子全部见于底本）的也不算，只记进表里。
"""
import argparse
import collections
import difflib
import glob
import json
import os
import re

import check_structure as cs
import collate
from common import ROOT, read_json, read_text, write_text

SOURCES = [('蒙学/tangshisanbaishou.json', '唐诗三百首'), ('蒙学/qianjiashi.json', '千家诗')]
REF_GLOBS = ['全唐诗/poet.tang.*.json', '全唐诗/poet.song.*.json']
TSV = 'docs/通行本异文.tsv'
TSV_HEAD = ['来源', '选本记录', '全唐诗文件', '全唐诗记录', 'id', '处理', '全唐诗读法', '选本读法', '说明']
WORK = os.path.expanduser('~/.cache/chinese-poetry/variants')

# 同一人的不同署名（t2s 之后比较）
ALIAS = {'唐玄宗': '李隆基', '明皇帝': '李隆基', '朱庆馀': '朱庆余', '韩竑': '韩翃', '张佖': '张泌',
         '佚名': '无名氏', '张文潜': '张耒'}
DYNASTY = re.compile(r'^[（(][^）)]*[）)]')          # 千家诗的署名带朝代：（唐）李白


def author_key(a):
    a = DYNASTY.sub('', collate.sd.T2S.convert((a or '').strip()))
    return ALIAS.get(a, a)


def walk(node, parent=None):
    """选本文件是 content[].content[] 的嵌套结构：递归找出作品 → dict(title, author, paragraphs)。

    千家诗的组诗把各首放在 paragraphs 里（[{subchapter: 其一, paragraphs: […]}, …]），题目记作「题 其一」、
    作者取自上一层；唐诗三百首的 subchapter 是别题（「黃鶴樓 / 登黃鶴樓」），不并入题目。
    """
    if isinstance(node, dict):
        paras = node.get('paragraphs')
        if isinstance(paras, list):
            if all(isinstance(s, str) for s in paras):
                title = f"{parent['chapter']} {node.get('subchapter', '')}".strip() if parent else node.get('chapter', '')
                yield dict(title=title, author=(parent or node).get('author', ''), paragraphs=paras)
            else:
                for v in paras:
                    yield from walk(v, node)
            return
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            yield from walk(v, parent)


def same_sentence(a, b, na, nb):
    """归一后相同，或只差通用字。"""
    if na == nb:
        return True
    if not len(a) == len(b) == len(na) == len(nb):
        return False
    return all(collate.interchangeable(x, y) for x, y, nx, ny in zip(a, b, na, nb) if nx != ny)


def diff_sentences(ref, src, norm):
    """两组句子的差异 → [(底本读法, 选本读法)]；一方没有的句子另一侧为空串。只差字形或通用字的不算。"""
    nr, ns = [norm(s) for s in ref], [norm(s) for s in src]
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, nr, ns, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        if ''.join(nr[a1:a2]) == ''.join(ns[b1:b2]):       # 只是断句不同：君不見，高堂明鏡 / 君不見高堂明鏡
            continue
        if op == 'replace' and a2 - a1 == b2 - b1:
            out += [(ref[i], src[j]) for i, j in zip(range(a1, a2), range(b1, b2))
                    if not same_sentence(ref[i], src[j], nr[i], ns[j])]
        else:
            out.append(('，'.join(ref[a1:a2]), '，'.join(src[b1:b2])))
    return out


class Ref:
    """全唐诗/poet.* 的全部记录，按归一后的句子建索引。"""

    def __init__(self, norm, root=None):
        self.norm, self.root = norm, root or ROOT
        files = [f for g in REF_GLOBS for f in glob.glob(os.path.join(self.root, g))]
        self.files = sorted((os.path.relpath(f, self.root) for f in files),
                            key=lambda f: (f.split('.')[1], int(f.split('.')[-2])))
        self.data = {f: read_json(os.path.join(self.root, f)) for f in self.files}
        self.recs = [(f, p) for f in self.files for p in self.data[f] if isinstance(p.get('paragraphs'), list)]
        self.index = collections.defaultdict(set)
        for k, (_, p) in enumerate(self.recs):
            for s in self.sents(p):
                if len(s) >= 4:
                    self.index[norm(s)].add(k)

    @staticmethod
    def sents(p):
        return cs.sentences([s for s in p['paragraphs'] if isinstance(s, str)])

    def match(self, p, tag):
        """选本作品 p 对应的记录 → (k, 相似度, 作者是否相同)；找不到为 None。"""
        ns = [self.norm(s) for s in self.sents(p)]
        body, a = ''.join(ns), author_key(p.get('author'))
        hits = collections.Counter(k for s in set(ns) if len(s) >= 4 for k in self.index.get(s, ()))
        best = None
        for k, _ in hits.most_common(20):
            f, q = self.recs[k]
            ratio = difflib.SequenceMatcher(None, body, ''.join(self.norm(s) for s in self.sents(q)), autojunk=False).ratio()
            same = author_key(q.get('author')) == a
            if ratio < (0.5 if same else 0.9):
                continue
            key = (same, round(ratio, 4), tag in (q.get('tags') or []), -k)
            if best is None or key > best[0]:
                best = (key, k, ratio, same)
        return best and best[1:]


def plan(ref, root=None):
    """→ (rows, add)：rows 是 TSV 的行；add 是 {记录下标 k: [variants 条目]}。"""
    rows, add = [], collections.defaultdict(list)
    for rel, tag in SOURCES:
        for p in walk(read_json(os.path.join(root or ROOT, rel))):
            name = f"{p['author']}《{p['title']}》"
            m = ref.match(p, tag)
            if not m:
                rows.append([tag, name, '', '', '', '无对应', '', '', ''])
                continue
            k, ratio, same = m
            f, q = ref.recs[k]
            head = [tag, name, f, f"{q.get('author', '')}《{q.get('title', '')}》", q.get('id', '')]
            note = '' if same else '选本署名与全唐诗不同'
            diffs = diff_sentences(ref.sents(q), ref.sents(p), ref.norm)
            if not diffs:
                continue
            if all(not b for _, b in diffs):                # 底本多出的句子，选本没有：节选
                rows.append(head + ['节选，未记', '', '', (note + f' 选本少 {len(diffs)} 处句子').strip()])
                continue
            v = dict(source=tag, title=p['title'], paragraphs=p['paragraphs'])
            if not same:
                v['author'] = p['author']                  # 选本署名与全唐诗不同时才记
            add[k].append(v)
            rows += [head + ['记入 variants', a, b, note] for a, b in diffs]
    return rows, add


def dump_like(raw, data):
    """按原文件的缩进与结尾换行序列化。"""
    indent = len(re.match(r'\[\n( *)', raw).group(1)) if raw.startswith('[\n') else 2
    return json.dumps(data, ensure_ascii=False, indent=indent) + ('\n' if raw.endswith('\n') else '')


def write_back(ref, add):
    """去掉旧的 SOURCES 条目，写入新的；只重写内容有变的文件。返回改动的文件数。"""
    ours = {tag for _, tag in SOURCES}
    raws = {f: read_text(os.path.join(ref.root, f)) for f in ref.files}
    for f in ref.files:
        if dump_like(raws[f], ref.data[f]) != raws[f]:
            raise SystemExit(f'{f} 不是标准缩进格式，重新序列化会改动整个文件，已中止')
    for k, (_, q) in enumerate(ref.recs):
        keep = [v for v in q.get('variants') or [] if v.get('source') not in ours]
        if keep + add.get(k, []):
            q['variants'] = keep + add.get(k, [])
        else:
            q.pop('variants', None)
    n = 0
    for f in ref.files:
        text = dump_like(raws[f], ref.data[f])
        if text != raws[f]:
            write_text(os.path.join(ref.root, f), text)
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--work', default=WORK, help='存放 Unihan 异体表缓存的目录（仓库之外）')
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)
    ref = Ref(collate.norm_factory(args.work))
    rows, add = plan(ref)
    c = collections.Counter((r[0], r[5]) for r in rows)
    for (tag, what), n in sorted(c.items()):
        print(f'{tag}\t{what}\t{n} 行')
    print(f'{sum(len(v) for v in add.values())} 首选本作品与全唐诗有异文，涉及 {len(add)} 条记录')
    if not args.apply:
        return
    n = write_back(ref, add)
    write_text(os.path.join(ROOT, TSV), ''.join('\t'.join(r) + '\n' for r in [TSV_HEAD] + rows))
    print(f'写回 {n} 个文件，明细见 {TSV}')


if __name__ == '__main__':
    main()
