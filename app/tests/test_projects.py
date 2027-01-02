import tempfile
import unittest
from pathlib import Path

from projects import Projects, search


class ProjectsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def make(self, path):
        directory = self.root / path / ".kanban"
        directory.mkdir(parents=True)
        return directory

    def test_直下のkanbanがあるリポジトリを名前順に探す(self):
        b, a = self.make("x/b"), self.make("x/A")
        self.make("x/group/deep")
        (self.root / "x/none").mkdir()
        (self.root / "x/file").write_text("")
        self.assertEqual(list(search([self.root / "x"]).items()), [("A", a), ("b", b)])
        self.assertEqual(search([self.root / "x/b"]), {"b": b})  # リポジトリ自身を指定した場合
        self.assertEqual(search([self.root / "ない"]), {})

    def test_同じ名前のリポジトリを区別する(self):
        first, second = self.make("x/app"), self.make("y/app")
        folders = [self.root / "x", self.root / "y", self.root / "x"]
        self.assertEqual(search(folders), {"app": first, "app (y)": second})

    def test_追加と削除がすぐに反映され_ストアは使い回す(self):
        projects = Projects(lambda: search([self.root]), lambda directory: [directory])
        self.assertIsNone(projects.store("a"))
        directory = self.make("a")
        self.assertEqual(projects.names(), ["a"])
        self.assertEqual(projects.store("a"), [directory])
        self.assertIs(projects.store("a"), projects.store("a"))
        directory.rmdir()
        self.assertIsNone(projects.store("a"))


if __name__ == "__main__":
    unittest.main()
