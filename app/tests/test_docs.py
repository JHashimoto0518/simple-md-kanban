import re
import tempfile
import unittest
from pathlib import Path

from markdown_store import MarkdownStore
from store import FIELDS, PRIORITIES, STATUSES

ROOT = Path(__file__).resolve().parents[2]


class FormatDocumentTest(unittest.TestCase):
    """書式の説明が README と skill の両方にあるため、実装とのずれを検出する。"""

    def test_書式の説明が実装と一致する(self):
        for name in ["README.md", "skills/manage-tasks/SKILL.md"]:
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                sample = re.search(r"```markdown\n(.*?)```", text, re.S).group(1)
                Path(directory, "tasks").mkdir()
                Path(directory, "tasks", "sample.md").write_text(sample, encoding="utf-8")
                self.assertEqual(MarkdownStore(directory).get("sample")["problems"], [])
                for word in (*FIELDS, *STATUSES, *PRIORITIES):
                    self.assertIn(f"`{word}`", text)


if __name__ == "__main__":
    unittest.main()
