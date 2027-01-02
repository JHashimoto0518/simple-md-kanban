import json
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from projects import Projects, search
from server import Handler, create_store


class ServerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in ["a", "b", "日本 語"]:
            (self.root / name / ".kanban").mkdir(parents=True)
        (self.root / "対象外").mkdir()
        Handler.projects = Projects(lambda: search([self.root]), create_store)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def call(self, path, method="GET", body=None):
        request = Request(self.url + path, method=method, data=body and json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            return json.load(response)

    def assert_not_found(self, path, method="GET", body=None):
        with self.assertRaises(HTTPError) as caught:
            self.call(path, method, body)
        caught.exception.close()
        self.assertEqual(caught.exception.code, 404)

    def test_画面が参照するファイルをすべて配信する(self):
        with urlopen(self.url + "/") as response:
            html = response.read().decode()
        paths = re.findall(r'(?:src|href)="(/[^"]+)"', html)
        self.assertIn("/app.js", paths)
        self.assertIn("/style.css", paths)
        for path in paths:
            with self.subTest(path), urlopen(self.url + path) as response:
                expected = "text/css" if path.endswith(".css") else "text/javascript"
                self.assertEqual(response.headers.get_content_type(), expected)
                self.assertTrue(response.read())
        with urlopen(self.url + "/a/") as response:
            self.assertEqual(response.read().decode(), html)

    def test_リポジトリごとにタスクを分けて扱う(self):
        names = ["a", "b", "日本 語"]
        self.assertEqual(self.call("/api/projects"), {"projects": names})
        for name in names:
            with self.subTest(name):
                tasks = f"/api/projects/{quote(name)}/tasks"
                task = self.call(tasks, "POST", {"title": f"task {name}"})
                path = f"{tasks}/{quote(task['id'])}"
                changed = self.call(path, "PATCH", {"version": task["version"], "changes": {"status": "doing"}})
                self.assertEqual(self.call(path), changed)
                board = self.call(tasks)
                self.assertEqual(board["projects"], names)
                self.assertEqual([(t["title"], t["status"]) for t in board["tasks"]], [(f"task {name}", "doing")])
                self.assertEqual(len(list((self.root / name / ".kanban/tasks").glob("*.md"))), 1)

    def test_対象でないリポジトリは扱わない(self):
        for name in ["対象外", "ない", "..", "a/../b", ""]:
            with self.subTest(name):
                tasks = f"/api/projects/{quote(name, safe='')}/tasks"
                self.assert_not_found(tasks)
                self.assert_not_found(tasks, "POST", {"title": "x"})
        self.assert_not_found("/api/projects/a/tasks", "PATCH", {"version": "", "changes": {}})
        self.assert_not_found("/api/projects/a/tasks/x", "POST", {"title": "x"})
        self.assertFalse((self.root / "対象外/.kanban").exists())


if __name__ == "__main__":
    unittest.main()
