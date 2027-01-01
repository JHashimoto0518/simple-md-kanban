"""実行: python3 -m unittest discover app（simple-md-kanban ディレクトリで）"""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from markdown_store import MarkdownStore
from store import Conflict, Invalid, NotFound

SAMPLE = """---
title: "ALB: ルール整理"
status: doing # 作業中
tags:
  - aws
due: 2027-01-15
---

## コメント
status: この行は本文
"""


NOW = "2027-01-20 09:05"


class MarkdownStoreTest(unittest.TestCase):
    def setUp(self):
        clock = patch("store.datetime", wraps=datetime)
        clock.start().now.return_value = datetime(2027, 1, 20, 9, 5)
        self.addCleanup(clock.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "tasks"
        self.directory.mkdir()
        self.store = MarkdownStore(self.root)
        self.path = self.directory / "a.md"

    def put(self, text):
        self.path.write_bytes(text.encode())
        return self.store.get("a")

    def test_読み取り(self):
        task = self.put(SAMPLE)
        self.assertEqual(task["title"], "ALB: ルール整理")
        self.assertEqual(task["status"], "doing")
        self.assertEqual(task["priority"], "medium")
        self.assertEqual(task["problems"], [])

    def test_変更した行だけが書き換わる(self):
        task = self.put(SAMPLE)
        self.store.update("a", {"status": "done"}, task["version"])
        expected = SAMPLE.replace("status: doing # 作業中", "status: done").replace(
            "due: 2027-01-15\n", f"due: 2027-01-15\ncompleted: {NOW}\n")
        self.assertEqual(self.path.read_text(), expected)

    def test_改行コードを保つ(self):
        text = SAMPLE.replace("\n", "\r\n")
        task = self.put(text)
        self.store.update("a", {"priority": "low"}, task["version"])
        data = self.path.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_期限を消すと行がなくなる(self):
        task = self.put(SAMPLE)
        self.store.update("a", {"due": ""}, task["version"])
        self.assertNotIn("due:", self.path.read_text())

    def test_古いversionでは更新しない(self):
        task = self.put(SAMPLE)
        appended = SAMPLE + "Claudeの追記\n"
        self.path.write_text(appended)
        with self.assertRaises(Conflict):
            self.store.update("a", {"status": "done"}, task["version"])
        self.assertEqual(self.path.read_text(), appended)

    def test_作成した内容を読み戻せる(self):
        for title in ["普通の題名", "a: b", "# 見出し", '"引用" と \\', "'x'", "末尾:"]:
            with self.subTest(title):
                task = self.store.create({"title": title, "summary": "説明"})
                loaded = self.store.get(task["id"])
                self.assertEqual(loaded["title"], title)
                self.assertEqual(loaded["problems"], [])
                self.assertIn("説明", loaded["body"])
        self.assertEqual(len(self.store.list()), 6)

    def test_本文だけを書き換える(self):
        task = self.put(SAMPLE)
        front = SAMPLE[:SAMPLE.index("\n## コメント")]
        for body, expected in [("\n\n## 概要\r\n\r\n---\n説明\n\n", "\n## 概要\n\n---\n説明\n"), (" \n", "")]:
            with self.subTest(body):
                task = self.store.update("a", {"body": body}, task["version"])
                self.assertEqual(self.path.read_text(), front + expected)
                self.assertEqual(task["body"], expected)

    def test_本文の改行コードをファイルに合わせる(self):
        task = self.put(SAMPLE.replace("\n", "\r\n"))
        self.store.update("a", {"body": "a\nb", "status": "done"}, task["version"])
        data = self.path.read_bytes()
        self.assertTrue(data.endswith(b"---\r\n\r\na\r\nb\r\n"))
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_完了にすると完了日時が入り_戻すと消える(self):
        task = self.put(SAMPLE)
        task = self.store.update("a", {"status": "done"}, task["version"])
        self.assertEqual(task["completed"], NOW)
        task = self.store.update("a", {"status": "doing"}, task["version"])
        self.assertEqual(task["completed"], "")
        self.assertNotIn("completed:", self.path.read_text())
        self.assertEqual(self.store.create({"title": "a", "status": "done"})["completed"], NOW)

    def test_完了済みの完了日時は変わらない(self):
        done = SAMPLE.replace("doing # 作業中", "done").replace("due:", "completed: 2026-12-01 10:00\ndue:")
        task = self.put(done)
        for changes in [{"priority": "low"}, {"status": "done"}]:
            task = self.store.update("a", changes, task["version"])
            self.assertEqual(task["completed"], "2026-12-01 10:00")

    def test_完了日時は省略でき_指定もできる(self):
        task = self.put(SAMPLE.replace("doing", "done"))
        self.assertEqual((task["completed"], task["problems"]), ("", []))
        task = self.put(SAMPLE)
        task = self.store.update("a", {"status": "done", "completed": "2026-12-01 10:00"}, task["version"])
        self.assertEqual(task["completed"], "2026-12-01 10:00")
        for value in ["昨日", "2026-12-01", "2026-12-01 9:00", "2026-12-01 24:00", "2026-12-01T10:00"]:
            with self.subTest(value):
                self.assertTrue(self.put(SAMPLE.replace("due: 2027-01-15", f"completed: {value}"))["problems"])

    def test_見出しの前後に空行を1つ入れる(self):
        for summary, body in [
            ("説明\n", "\n## 概要\n\n説明\n\n## 手順\n\n## コメント\n"),
            ("", "\n## 概要\n\n## 手順\n\n## コメント\n"),
        ]:
            with self.subTest(summary):
                task = self.store.create({"title": "a", "summary": summary})
                self.assertEqual(task["body"], body)

    def test_ファイル名の補足(self):
        for title, suggested, slug in [
            ("ブランチ戦略をルール化する", "branch-strategy", "-branch-strategy"),
            ("ブランチ戦略をルール化する", "", ""),
            ("index.htmlを分ける", "", "-index-html"),
            ("Fix the bug", "使われない", "-fix-the-bug"),
        ]:
            with self.subTest(title, suggested=suggested):
                store = MarkdownStore(self.root / (slug or "none"), lambda _: suggested)
                self.assertRegex(store.create({"title": title})["id"], rf"^\d{{8}}-\d{{4}}{slug}$")

    def test_設定でファイル名の補足に題名を使う(self):
        store = MarkdownStore(self.root, lambda _: "使われない")
        (self.root / "config.json").write_text('{"filename": "title"}')
        for title, suffix in [
            ("ブランチ戦略をルール化する", "-ブランチ戦略をルール化する"),
            ("READMEのcss/jsを直す", "-READMEのcss-jsを直す"),
            ("ＡＬＢのカ\u3099イト\u3099", "-ALBのガイド"),
            ('a\\b:c*d?e"f<g>h|i🎉', "-a-b-c-d-e-f-g-h-i"),
            ("../あ", "-あ"),
            ("あ" * 70, "-" + "あ" * 70),
            ("a" + "あ" * 100, "-a" + "あ" * 69),
            ("𠮷" * 100, "-" + "𠮷" * 52),
            ("!?", ""),
        ]:
            with self.subTest(title):
                id = store.create({"title": title})["id"]
                self.assertRegex(id, rf"^\d{{8}}-\d{{4}}{suffix}$")
                self.assertEqual(store.get(id)["title"], title)
        self.assertEqual(len(store.list()), 9)

    def test_設定の変更はすぐに反映し_誤りは知らせる(self):
        config = self.root / "config.json"
        store = MarkdownStore(self.root, lambda _: "slug")
        for text in ["{}", '{"filename": "slug"}']:
            config.write_text(text)
            self.assertIn("-slug", store.create({"title": "題名"})["id"])
        for text in ["{", "[]", '{"filename": "英語"}', '{"filename": []}', "\xff"]:
            config.write_bytes(text.encode("latin-1", "ignore") if text == "\xff" else text.encode())
            with self.subTest(text), self.assertRaises(Invalid):
                store.create({"title": "題名"})

    def test_壊れたファイルがあっても一覧を返す(self):
        self.put("フロントマターなし")
        (self.directory / "b.md").write_bytes(b"\xff\xfe")
        (self.directory / "c.md").write_text(SAMPLE.replace("doing", "完了"))
        self.assertTrue(all(t["problems"] for t in self.store.list()))

    def test_不正な入力を拒否する(self):
        version = self.put(SAMPLE)["version"]
        for changes in [{"status": "完了"}, {"due": "2027-02-30"}, {"title": "a\nb"}, {"id": "x"}, {"body": 1}]:
            with self.subTest(changes), self.assertRaises(Invalid):
                self.store.update("a", changes, version)

    def test_置き場所の外を読めない(self):
        for id in ["../a", "..\\a", "", "a\0"]:
            with self.subTest(id), self.assertRaises(NotFound):
                self.store.get(id)


if __name__ == "__main__":
    unittest.main()
