"""按 loader/datas.json 的配置读出各数据集的正文。

    from loader.data_loader import PlainDataLoader
    loader = PlainDataLoader()
    lines = loader.body_extractor("wudai-huajianji")
"""
import json
import os

LOADER_DIR = os.path.dirname(os.path.abspath(__file__))
DATAS_CONFIG = os.path.join(LOADER_DIR, "datas.json")


class PlainDataLoader:
    def __init__(self, config_path: str = DATAS_CONFIG) -> None:
        self._path = config_path
        with open(config_path, encoding="utf-8") as config:
            data = json.load(config)
        self.top_level_path: str = data["cp_path"]
        # 自带配置里的 cp_path 是相对仓库根目录写的，不随当前工作目录变
        if config_path == DATAS_CONFIG and not os.path.isabs(self.top_level_path):
            self.top_level_path = os.path.normpath(os.path.join(LOADER_DIR, os.pardir, self.top_level_path))
        self.datasets: dict = data["datasets"]
        self.id_table = {v["id"]: k for k, v in self.datasets.items()}

    def _files(self, configs: dict) -> list:
        full_path = os.path.join(self.top_level_path, configs["path"])
        if os.path.isfile(full_path):  # 单个 JSON 文件
            return [full_path]
        # 目录：按文件名排序（os.listdir 的顺序不固定），只读其中的 JSON 文件
        excludes = set(configs.get("excludes", ()))
        paths = (os.path.join(full_path, name) for name in sorted(os.listdir(full_path)) if name not in excludes)
        return [p for p in paths if p.endswith(".json") and os.path.isfile(p)]

    def body_extractor(self, target: str) -> list:
        """数据集 target 的全部正文行。target 不在 datas.json 中时抛 KeyError。"""
        if target not in self.datasets:
            raise KeyError(f"{target} is not included in datas.json as a dataset")
        configs = self.datasets[target]
        tag = configs["tag"]
        body = []  # may get a bit huge...
        for path in self._files(configs):
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
            for poem in data:
                text = poem[tag]
                if isinstance(text, str):  # 正文是一整段文字（如幽梦影）：算一行，不拆成单字
                    body.append(text)
                else:
                    body += text
        return body

    def extract_from_multiple(self, targets: list) -> list:
        results = []
        for target in targets:
            results += self.body_extractor(target)
        return results

    def extract_with_ids(self, ids: list) -> list:
        return self.extract_from_multiple([self.id_table[i] for i in ids])


if __name__ == "__main__":
    loader = PlainDataLoader()
    print(loader.id_table)
    print(loader.body_extractor("wudai-huajianji")[-1])
    print(len(loader.extract_from_multiple(["wudai-huajianji", "wudai-nantang"])))
    print(len(loader.extract_with_ids([0, 1, 2])))
