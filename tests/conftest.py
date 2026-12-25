"""脚本测试的公共夹具。scripts/ 由 pyproject.toml 的 pythonpath 加入导入路径。"""
import json
import sys

import pytest


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """一个临时的数据根目录：把已导入的各脚本模块的 ROOT 都指向它，写回类测试不会碰到真实数据。"""
    for name in ('common', 'check_structure', 'shidian', 'collate', 'twin_collate', 'recheck'):
        mod = sys.modules.get(name)
        if mod is not None and hasattr(mod, 'ROOT'):
            monkeypatch.setattr(mod, 'ROOT', str(tmp_path))
    return Repo(tmp_path)


class Repo:
    def __init__(self, root):
        self.root = root

    def write(self, rel, obj, indent=2, newline='\n'):
        """写一个 JSON 文件，返回写入的原始文本。"""
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        text = (json.dumps(obj, ensure_ascii=False, indent=indent) + '\n').replace('\n', newline)
        path.write_bytes(text.encode('utf-8'))
        return text

    def read(self, rel):
        return (self.root / rel).read_bytes().decode('utf-8')

    def load(self, rel):
        return json.loads(self.read(rel))

    def progress(self, reviewed=None):
        self.write('fix_progress.json', {'stats': {}, 'reviewed': reviewed or {}})

    def tsv(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = list(rows[0])
        lines = ['\t'.join(fields)] + ['\t'.join(str(r[f]) for f in fields) for r in rows]
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
