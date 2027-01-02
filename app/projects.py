"""画面に表示するリポジトリを探し、リポジトリごとのストアを返す。"""

import os
import threading
from pathlib import Path

DIRECTORY = ".kanban"  # リポジトリの中の、タスクと設定の置き場所


def find_root(start):
    """start から上にたどり、Git リポジトリの最上位を返す。なければ start。"""
    for directory in (start, *start.parents):
        if (directory / ".git").exists():
            return directory
    return start


def search(folders):
    """folders とその直下から、.kanban があるフォルダーを探す。{名前: .kanban のパス} を返す。"""
    found = {}
    for folder in folders:
        try:
            children = sorted(folder.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue  # 起動後に消えた、または読めない
        for repository in (folder, *children):
            directory = repository / DIRECTORY
            if not os.path.isdir(directory) or directory in found.values():
                continue
            name = repository.name
            while name in found:  # 別の親フォルダーに同じ名前がある
                name += f" ({repository.parent.name})"
            found[name] = directory
    return found


class Projects:
    """find は {名前: 置き場所} を返す関数。呼ぶたびに探すので、追加や削除はすぐに反映される。"""

    def __init__(self, find, create_store):
        self.find = find
        self.create_store = create_store
        self.stores = {}
        self.lock = threading.Lock()

    def names(self):
        return list(self.find())

    def store(self, name):
        """名前に対応するストアを返す。なければ None。"""
        directory = self.find().get(name)
        if directory is None:
            return None
        with self.lock:  # 同時更新の検査が働くよう、同じ置き場所には同じストアを使う
            if directory not in self.stores:
                self.stores[directory] = self.create_store(directory)
            return self.stores[directory]
