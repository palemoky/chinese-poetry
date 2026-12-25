"""数据文件都是合法的 UTF-8 JSON；loader 能读出每个数据集。"""
import json
import os

import pytest

from common import ROOT
from data_loader import PlainDataLoader


def book_directories():
    """数据目录：仓库根目录下名字含汉字的目录。"""
    return sorted(d for d in os.listdir(ROOT)
                  if os.path.isdir(os.path.join(ROOT, d)) and any('\u4e00' <= c <= '\u9fff' for c in d))


def test_book_directories_found():
    assert '全唐诗' in book_directories()


@pytest.mark.parametrize('book', book_directories())
def test_json_files_parse(book):
    bad = []
    for dirpath, _, filenames in os.walk(os.path.join(ROOT, book)):
        for name in sorted(filenames):
            if not name.endswith('.json'):
                continue
            path = os.path.join(dirpath, name)
            try:
                with open(path, encoding='utf-8') as fp:
                    json.load(fp)
            except ValueError as e:               # JSONDecodeError 与 UnicodeDecodeError 都是 ValueError
                bad.append(f'{os.path.relpath(path, ROOT)}: {e}')
    assert not bad, '校验失败：\n' + '\n'.join(bad)


LOADER = PlainDataLoader()


@pytest.mark.parametrize('name', sorted(LOADER.datasets))
def test_loader_reads_every_dataset(name):
    body = LOADER.body_extractor(name)
    assert body, f'{name} 没有读出正文'
    assert all(isinstance(line, str) for line in body)


def test_loader_does_not_depend_on_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    loader = PlainDataLoader()
    assert loader.body_extractor('wudai-nantang') == LOADER.body_extractor('wudai-nantang')
    assert loader.extract_with_ids([1]) == loader.extract_from_multiple(['wudai-nantang'])


def test_loader_rejects_unknown_dataset():
    with pytest.raises(KeyError):
        LOADER.body_extractor('no-such-dataset')
