import subprocess
import unittest
from unittest.mock import patch

import claude_slug

RUNNING = '[{"pid": 1}]'


class ClaudeSlugTest(unittest.TestCase):
    def suggest(self, *outputs):
        with patch("claude_slug.run", side_effect=outputs) as run:
            return claude_slug.suggest("題名", "/repo"), run.call_count

    def test_起動中なら英語の補足を返す(self):
        self.assertEqual(self.suggest(RUNNING, "branch-strategy\n"), ("branch-strategy", 2))

    def test_起動していなければ呼ばない(self):
        self.assertEqual(self.suggest("[]"), ("", 1))

    def test_ファイル名に使えない応答は捨てる(self):
        for output in ["", "../a", "Branch Strategy", "a\nb", "ブランチ", "a" * 51]:
            with self.subTest(output):
                self.assertEqual(self.suggest(RUNNING, output)[0], "")

    def test_失敗しても例外にしない(self):
        for error in [
            FileNotFoundError(),
            subprocess.TimeoutExpired("claude", 1),
            subprocess.CalledProcessError(1, "claude"),
        ]:
            with self.subTest(error):
                self.assertEqual(self.suggest(error)[0], "")
                self.assertEqual(self.suggest(RUNNING, error)[0], "")
        self.assertEqual(self.suggest("JSON ではない")[0], "")


if __name__ == "__main__":
    unittest.main()
