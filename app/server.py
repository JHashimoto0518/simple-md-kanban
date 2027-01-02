#!/usr/bin/env python3
"""Simple MD Kanban のローカルサーバー。HTTP と JSON の変換だけを担当する。

使い方:
    python3 /path/to/simple-md-kanban/app/server.py            今いるリポジトリだけを表示する
    python3 /path/to/simple-md-kanban/app/server.py 親フォルダー  その直下のリポジトリを表示する
"""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import claude_slug
from markdown_store import MarkdownStore
from projects import DIRECTORY, Projects, find_root, search
from store import Conflict, Invalid, NotFound, PRIORITIES, STATUSES

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX = ("index.html", "text/html; charset=utf-8")
STATIC = {
    "/": INDEX,
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/vendor/marked.js": ("vendor/marked.js", "text/javascript; charset=utf-8"),
    "/vendor/purify.js": ("vendor/purify.js", "text/javascript; charset=utf-8"),
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)
MAX_BODY = 1_000_000
PAGE = re.compile(r"/[^/]+/")  # /<リポジトリ名>/ はどれも同じ画面を返し、名前は画面が URL から読む
API = "/api/projects"
TASKS = re.compile(API + r"/([^/]+)/tasks(?:/([^/]+))?")


class Handler(BaseHTTPRequestHandler):
    projects = None

    def do_GET(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def do_PATCH(self):
        self._handle(self._patch)

    # --- 各操作 ---

    def _get(self, path):
        if path in STATIC or PAGE.fullmatch(path):
            name, content_type = STATIC.get(path, INDEX)
            return self._send(200, (STATIC_DIR / name).read_bytes(), content_type)
        if path == API:
            return self._json(200, {"projects": self.projects.names()})
        store, id = self._target(path)
        if id is not None:
            return self._json(200, store.get(id))
        self._json(200, {
            "projects": self.projects.names(),
            "statuses": STATUSES,
            "priorities": PRIORITIES,
            "tasks": store.list(),
        })

    def _post(self, path):
        store, id = self._target(path)
        if id is not None:
            raise NotFound(path)
        self._json(201, store.create(self._body()))

    def _patch(self, path):
        store, id = self._target(path)
        if id is None:
            raise NotFound(path)
        body = self._body()
        changes, version = body.get("changes"), body.get("version")
        if not isinstance(changes, dict) or not isinstance(version, str):
            raise Invalid("changes と version が必要です")
        self._json(200, store.update(id, changes, version))

    # --- 共通処理 ---

    def _handle(self, action):
        try:
            if not self._is_local():
                return self._json(403, {"error": "許可されていないアクセス元です"})
            action(urlsplit(self.path).path)
        except NotFound:
            self._json(404, {"error": "見つかりません"})
        except Conflict as e:
            self._json(409, {"error": str(e)})
        except Invalid as e:
            self._json(400, {"error": str(e)})
        except OSError as e:
            self._json(500, {"error": f"ファイルを読み書きできません: {e.strerror}"})

    def _is_local(self):
        """ほかのサイトを経由した読み書き（CSRF、DNS リバインディング）を防ぐ。"""
        host = self.headers.get("Host", "")
        if urlsplit(f"//{host}").hostname not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == f"http://{host}"

    def _target(self, path):
        """パスが指すストアと、タスクの ID（一覧なら None）を返す。"""
        match = TASKS.fullmatch(path)
        store = match and self.projects.store(unquote(match[1]))
        if not store:
            raise NotFound(path)
        return store, match[2] and unquote(match[2])

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise Invalid("Content-Type は application/json にしてください")
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= MAX_BODY:
                raise Invalid("データが大きすぎます")
            body = json.loads(self.rfile.read(length))
        except ValueError:
            raise Invalid("JSON として読み取れません") from None
        if not isinstance(body, dict):
            raise Invalid("JSON のオブジェクトを送ってください")
        return body

    def _json(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode()
        self._send(status, data, "application/json; charset=utf-8")

    def _send(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(data)

    def log_request(self, code="-", size="-"):
        pass  # 自動更新のたびに出力されるのを防ぐ


def listen(port):
    """port から順に空きを探して待ち受ける。"""
    for candidate in range(port, port + 20):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), Handler)
        except OSError:
            continue
    raise SystemExit(f"{port}〜{port + 19} に空きポートがありません。--port で指定してください")


def create_store(directory):
    return MarkdownStore(  # データソースの差し替えはここ
        directory, lambda title: claude_slug.suggest(title, directory.parent))


def main():
    parser = argparse.ArgumentParser(description="Simple MD Kanban を起動する")
    parser.add_argument("folders", nargs="*", type=Path, metavar="親フォルダー",
                        help=f"直下にある、{DIRECTORY} を持つリポジトリをすべて表示する（省略時: 今いるリポジトリだけ）")
    parser.add_argument("--dir", type=Path, help=f"タスクと設定の置き場所（既定: リポジトリの {DIRECTORY}）")
    parser.add_argument("--port", type=int, default=8787, help="使用中なら次の番号を試す（既定: 8787）")
    args = parser.parse_args()
    if args.folders and args.dir:
        parser.error("親フォルダーと --dir は同時に指定できません")
    for folder in args.folders:
        if not folder.is_dir():
            parser.error(f"フォルダーがありません: {folder}")

    if args.folders:
        folders = [folder.resolve() for folder in args.folders]
        Handler.projects = Projects(lambda: search(folders), create_store)
    else:
        directory = (args.dir or find_root(Path.cwd()) / DIRECTORY).resolve()
        Handler.projects = Projects(lambda: {directory.parent.name: directory}, create_store)

    server = listen(args.port)
    for name, directory in Handler.projects.find().items():
        print(f"{name}: {directory}")
    if not Handler.projects.names():
        print(f"{DIRECTORY} があるリポジトリはまだありません。作ると画面に表示されます。")
    print(f"画面: http://127.0.0.1:{server.server_port}/  （終了は Ctrl+C）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
