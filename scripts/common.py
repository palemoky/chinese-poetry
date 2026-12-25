"""各脚本共用的工具：汉字范围、文件读写、按原格式改写 JSON 里的一个字符串。只依赖标准库。"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 汉字：扩展 A 区、基本区与第 2、3 平面的扩展区。各脚本统一用这一个范围
HAN_RANGE = '\u3400-\u9fff\U00020000-\U0003ffff'
HAN_CLASS = f'[{HAN_RANGE}]'
HAN = re.compile(HAN_CLASS)


# ---------------------------------------------------------------- 文件读写

def read_text(path):
    with open(path, encoding='utf-8', newline='') as fp:     # newline=''：保留文件原有的换行符
        return fp.read()


def write_text(path, text):
    """先写临时文件再改名：中途出错或被打断时，原文件保持完整。"""
    tmp = f'{path}.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='') as fp:
        fp.write(text)
    os.replace(tmp, path)


def read_json(path):
    return json.loads(read_text(path))


def write_json(path, obj, newline=False, **kw):
    """ensure_ascii 默认为 False；newline=True 时文件以换行结尾。"""
    kw.setdefault('ensure_ascii', False)
    write_text(path, json.dumps(obj, **kw) + ('\n' if newline else ''))


def read_tsv(path):
    import csv
    with open(path, encoding='utf-8', newline='') as fp:
        return list(csv.DictReader(fp, delimiter='\t'))


def read_jsonl(path):
    with open(path, encoding='utf-8') as fp:
        return [json.loads(line) for line in fp if line.strip()]


# ---------------------------------------------------------------- 按原格式改写 JSON

class PatchError(Exception):
    """这一处无法安全写回（定位不到、文字已变等）；调用方跳过该条并报告。"""


def node_at(data, path):
    try:
        for p in path:
            data = data[p]
    except (KeyError, IndexError, TypeError):
        raise PatchError(f'路径 {list(path)} 不存在') from None
    return data


def _strings(node, path=()):
    """按文档顺序产出 (路径, 字符串)；对象的键也是 JSON 文本里的字符串，路径记为 None。"""
    if isinstance(node, dict):
        for k, v in node.items():
            yield None, k
            yield from _strings(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _strings(v, path + (i,))
    elif isinstance(node, str):
        yield path, node


class JsonPatch:
    """对一个 JSON 文件做若干处字符串替换，其余字节原样保留（不重新序列化，避免整文件 diff）。

    同一行文字常在一个文件里出现多次（重出的诗、套语）。这里按「它是文档中第几个相同的字符串」
    定位到 path 所指的那一处，而不是替换第一次出现的地方。定位不可靠时抛 PatchError，不写。
    所有替换先在内存里完成，save() 时才写盘。
    """

    def __init__(self, path):
        self.path = path
        self.raw = read_text(path)
        self.data = json.loads(self.raw)
        self.changed = False

    def base(self, idx):
        """第 idx 条记录的路径；整个文件只有一条记录（顶层是对象）时为空路径。"""
        return (idx,) if isinstance(self.data, list) else ()

    def get(self, path):
        return node_at(self.data, path)

    def replace(self, path, new):
        path = tuple(path)
        old = node_at(self.data, path)
        if not isinstance(old, str) or not path:
            raise PatchError(f'路径 {list(path)} 处不是字符串')
        if new == old:
            return
        token = json.dumps(old, ensure_ascii=False)
        before = total = 0
        found = False
        for p, s in _strings(self.data):
            if s != old:
                continue
            if p == path:
                found = True
            elif not found:
                before += 1
            total += 1
        spots = [m.start() for m in re.finditer(re.escape(token), self.raw)]
        if len(spots) != total:
            raise PatchError(f'{token} 在文件中出现 {len(spots)} 次、解析后为 {total} 次，无法定位')
        at = spots[before]
        self.raw = self.raw[:at] + json.dumps(new, ensure_ascii=False) + self.raw[at + len(token):]
        node_at(self.data, path[:-1])[path[-1]] = new
        self.changed = True

    def replace_many(self, changes):
        """[(path, new), ...] 要么全部替换，要么一处都不动。"""
        raw, changed, done = self.raw, self.changed, []
        try:
            for path, new in changes:
                path = tuple(path)
                done.append((path, node_at(self.data, path)))
                self.replace(path, new)
        except PatchError:
            for path, old in reversed(done):
                node_at(self.data, path[:-1])[path[-1]] = old
            self.raw, self.changed = raw, changed
            raise

    def save(self):
        if self.changed:
            write_text(self.path, self.raw)
            self.changed = False
            return True
        return False


class Patches:
    """按文件缓存 JsonPatch；全部改完后 save() 一次写回。"""

    def __init__(self, root=None):
        self.root = root
        self._by_rel = {}

    def __getitem__(self, rel):
        if rel not in self._by_rel:
            try:
                self._by_rel[rel] = JsonPatch(os.path.join(self.root or ROOT, rel))
            except (OSError, ValueError) as e:
                raise PatchError(f'读不了 {rel}：{e}') from None
        return self._by_rel[rel]

    def save(self):
        """返回实际写回的文件数。"""
        return sum(p.save() for p in self._by_rel.values())


BODY_FIELDS = ('paragraphs', 'para', 'content')


def find_sentence(patch, base, sent, fields=BODY_FIELDS):
    """在一首作品的正文里找到 sent，返回 (该段的路径, 该段文字)。sent 必须在整首中恰好出现一次。"""
    poem = patch.get(base)
    if not isinstance(poem, dict):
        raise PatchError('记录不是对象')
    field = next((f for f in fields if poem.get(f)), None)
    if field is None:
        raise PatchError('没有正文')
    body = poem[field]
    where = tuple(base) + (field,)
    paras = [(where, body)] if isinstance(body, str) else [(where + (k,), p) for k, p in enumerate(body)]
    hits = [(p, text) for p, text in paras if isinstance(text, str) and sent in text]
    if len(hits) != 1 or hits[0][1].count(sent) != 1:
        raise PatchError(f'「{sent}」在这首作品中出现 {sum(t.count(sent) for _, t in hits)} 次，须恰好一次')
    return hits[0]
