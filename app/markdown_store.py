"""1タスク1ファイルの Markdown をデータソースとするストア。

フロントマターは「キー: 値」の1行1項目だけを読み書きする。
知らない項目や本文には触れず、変更する行だけを書き換える。
"""

import hashlib
import json
import os
import re
import shutil
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from store import Conflict, FIELDS, Invalid, NotFound, check_field, require_valid, with_completed

CONFIG = "config.json"
FILENAMES = ("slug", "title")  # ファイル名の補足の種類。先頭が既定
# ファイル名は一般に255バイトまで。日時、重複時の番号、拡張子の分を残す（日本語で70文字）
MAX_SUFFIX_BYTES = 210
KEY_LINE = re.compile(r"^([A-Za-z_][\w-]*):(?:[ \t]+(.*))?$")


def parse_value(raw):
    raw = (raw or "").strip()
    if raw.startswith('"'):
        try:
            value, _ = json.JSONDecoder().raw_decode(raw)
            return value
        except ValueError:
            return raw
    if raw.startswith("'"):
        quoted = re.match(r"'((?:[^']|'')*)'", raw)
        return quoted.group(1).replace("''", "'") if quoted else raw
    return re.sub(r"(^|\s+)#.*$", "", raw)


def format_value(value):
    """YAML として解釈が変わりうる値だけを二重引用符で囲む。"""
    risky = (
        value != value.strip()
        or value[:1] in "-?:,[]{}#&*!|>'\"%@`"
        or ": " in value
        or " #" in value
        or value.endswith(":")
    )
    return json.dumps(value, ensure_ascii=False) if risky else value


def title_suffix(title):
    """題名の文字と数字を残し、記号や空白など、ファイル名に使えないことがある文字を - にする。"""
    # 濁点が分かれた文字や全角英数字を、先に標準の形へそろえる
    title = unicodedata.normalize("NFKC", title)
    suffix = re.sub(r"[\W_]+", "-", title).strip("-")
    return suffix.encode()[:MAX_SUFFIX_BYTES].decode(errors="ignore").strip("-")


def split(text):
    """(フロントマターの行, 本文) を返す。行末の改行は残す。"""
    lines = text.splitlines(keepends=True)
    if lines and lines[0].rstrip() == "---":
        for i, line in enumerate(lines[1:], start=1):
            if line.rstrip() == "---":
                return lines[1:i], "".join(lines[i + 1:])
    raise Invalid("先頭に --- で囲んだフロントマターがありません")


class MarkdownStore:
    def __init__(self, directory, suggest_slug=lambda title: ""):
        """directory の tasks/ にタスク、config.json に設定を置く。

        suggest_slug は題名からファイル名の補足を作る関数。作れなければ空文字を返す。
        """
        self.directory = Path(directory) / "tasks"
        self.config = Path(directory) / CONFIG
        self.suggest_slug = suggest_slug
        self.lock = threading.Lock()

    # --- 公開する4操作 ---

    def list(self):
        tasks = []
        for path in sorted(self.directory.glob("*.md")):
            try:
                task = self._parse(path.stem, path.read_bytes())
            except FileNotFoundError:
                continue  # 一覧の取得中に削除された
            del task["body"]
            tasks.append(task)
        return tasks

    def get(self, id):
        return self._parse(id, self._read(id))

    def create(self, task):
        fields = {"status": "todo", "priority": "medium", "due": ""}
        fields.update({k: v for k, v in task.items() if k != "summary"})
        fields.setdefault("title", "")
        require_valid(fields)
        fields = with_completed(fields)
        summary = task.get("summary", "")
        if not isinstance(summary, str):
            raise Invalid("summary は文字列で指定してください")

        front = "".join(
            f"{key}: {format_value(fields[key])}\n" for key in FIELDS if fields.get(key)
        )
        sections = ["## 概要", summary.strip(), "## 手順", "## コメント"]
        body = "\n\n".join(filter(None, sections)) + "\n"
        content = f"---\n{front}---\n\n{body}".encode()

        self.directory.mkdir(parents=True, exist_ok=True)
        now = datetime.now().strftime("%Y%m%d-%H%M")
        base = "-".join(filter(None, [now, self._suffix(fields["title"])]))
        number = 1
        while True:
            id = base if number == 1 else f"{base}-{number}"
            try:
                with open(self.directory / f"{id}.md", "xb") as f:
                    f.write(content)
                return self._parse(id, content)
            except FileExistsError:
                number += 1

    def update(self, id, changes, version):
        changes = dict(changes)
        new_body = changes.pop("body", None)
        if not isinstance(new_body, (str, type(None))):
            raise Invalid("body は文字列で指定してください")
        require_valid(changes)
        with self.lock:
            data = self._read(id)
            if self._version(data) != version:
                raise Conflict("ほかで更新されていました")
            front, body = split(self._decode(data))
            newline = "\r\n" if b"\r\n" in data else "\n"
            status = self._values(front).get("status", "")
            for key, value in with_completed(changes, status).items():
                self._replace_line(front, key, value, newline)
            if new_body is not None:
                body = self._format_body(new_body, newline)
            fence = "---" + newline
            content = (fence + "".join(front) + fence + body).encode()
            self._write(self._path(id), content)
        return self._parse(id, content)

    # --- 内部処理 ---

    def _filename(self):
        """設定からファイル名の補足の種類を読む。作成のたびに読むので、変更はすぐに反映される。"""
        try:
            config = json.loads(self.config.read_text(encoding="utf-8"))
        except FileNotFoundError:
            config = {}
        except ValueError:
            raise Invalid(f"{CONFIG} を JSON として読み取れません") from None
        value = config.get("filename", FILENAMES[0]) if isinstance(config, dict) else None
        if value not in FILENAMES:
            raise Invalid(f"{CONFIG} の filename には {' か '.join(FILENAMES)} を指定してください")
        return value

    def _suffix(self, title):
        return title_suffix(title) if self._filename() == "title" else self._slug(title)

    def _slug(self, title):
        """英数字だけの補足を作る。題名が日本語などを含むなら suggest_slug に任せる。"""
        slug = "" if title.isascii() else self.suggest_slug(title)
        return slug or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:30].strip("-")

    def _path(self, id):
        if not id or re.search(r"[/\\\x00]", id):
            raise NotFound(id)
        return self.directory / f"{id}.md"

    def _read(self, id):
        try:
            return self._path(id).read_bytes()
        except (FileNotFoundError, IsADirectoryError):
            raise NotFound(id) from None

    @staticmethod
    def _version(data):
        return hashlib.sha256(data).hexdigest()[:16]

    @staticmethod
    def _decode(data):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise Invalid("文字コードが UTF-8 ではありません") from None

    def _parse(self, id, data):
        """壊れたファイルでも例外にせず、problems に理由を入れて返す。"""
        values, body, problems = {}, "", []
        try:
            front, body = split(self._decode(data))
            values = self._values(front)
        except Invalid as e:
            problems.append(str(e))
            body = data.decode("utf-8", errors="replace")
        else:
            values.setdefault("priority", "medium")
            for key in FIELDS:
                problem = check_field(key, values.get(key, ""))
                if problem:
                    problems.append(problem)
        task = {key: values.get(key, "") for key in FIELDS}
        task["title"] = task["title"] or id
        return {"id": id, "version": self._version(data), **task,
                "problems": problems, "body": body}

    @staticmethod
    def _format_body(text, newline):
        """改行コードをファイルに合わせ、フロントマターとの間の空行と末尾の改行をそろえる。"""
        text = re.sub(r"\r\n?", "\n", text).strip("\n").rstrip()
        return f"\n{text}\n".replace("\n", newline) if text else ""

    @staticmethod
    def _values(front):
        values = {}
        for line in front:
            match = KEY_LINE.match(line.rstrip())
            if match:
                values.setdefault(match.group(1), parse_value(match.group(2)))
        return values

    @staticmethod
    def _replace_line(front, key, value, newline):
        """該当する行を置き換える。値が空なら行を消し、行がなければ末尾に足す。"""
        new = [f"{key}: {format_value(value)}{newline}"] if value else []
        for i, line in enumerate(front):
            match = KEY_LINE.match(line.rstrip())
            if match and match.group(1) == key:
                front[i:i + 1] = new
                return
        front.extend(new)

    @staticmethod
    def _write(path, content):
        """書き込み途中のファイルを読まれないよう、一時ファイルから置き換える。"""
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.write_bytes(content)
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
