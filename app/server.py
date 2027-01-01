#!/usr/bin/env python3
"""Simple MD Kanban のローカルサーバー。HTTP と JSON の変換だけを担当する。

使い方: タスクを管理したいリポジトリの中で実行する。
    python3 /path/to/simple-md-kanban/app/server.py
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import claude_slug
from markdown_store import MarkdownStore
from store import Conflict, Invalid, NotFound, PRIORITIES, STATUSES

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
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
API = "/api/tasks"


class Handler(BaseHTTPRequestHandler):
    store = None
    project = ""

    def do_GET(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def do_PATCH(self):
        self._handle(self._patch)

    # --- 各操作 ---

    def _get(self, path):
        if path in STATIC:
            name, content_type = STATIC[path]
            return self._send(200, (STATIC_DIR / name).read_bytes(), content_type)
        if path == API:
            return self._json(200, {
                "project": self.project,
                "statuses": STATUSES,
                "priorities": PRIORITIES,
                "tasks": self.store.list(),
            })
        self._json(200, self.store.get(self._id(path)))

    def _post(self, path):
        if path != API:
            raise NotFound(path)
        self._json(201, self.store.create(self._body()))

    def _patch(self, path):
        id, body = self._id(path), self._body()
        changes, version = body.get("changes"), body.get("version")
        if not isinstance(changes, dict) or not isinstance(version, str):
            raise Invalid("changes と version が必要です")
        self._json(200, self.store.update(id, changes, version))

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

    @staticmethod
    def _id(path):
        if not path.startswith(API + "/"):
            raise NotFound(path)
        return unquote(path[len(API) + 1:])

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


def find_root(start):
    """start から上にたどり、Git リポジトリの最上位を返す。なければ start。"""
    for directory in (start, *start.parents):
        if (directory / ".git").exists():
            return directory
    return start


def listen(port):
    """port から順に空きを探して待ち受ける。"""
    for candidate in range(port, port + 20):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), Handler)
        except OSError:
            continue
    raise SystemExit(f"{port}〜{port + 19} に空きポートがありません。--port で指定してください")


def main():
    parser = argparse.ArgumentParser(description="Simple MD Kanban を起動する")
    parser.add_argument("--dir", type=Path, help="タスクと設定の置き場所（既定: リポジトリの .kanban）")
    parser.add_argument("--port", type=int, default=8787, help="使用中なら次の番号を試す（既定: 8787）")
    args = parser.parse_args()

    directory = (args.dir or find_root(Path.cwd()) / ".kanban").resolve()
    Handler.store = MarkdownStore(  # データソースの差し替えはここ
        directory, lambda title: claude_slug.suggest(title, directory.parent))
    Handler.project = directory.parent.name

    server = listen(args.port)
    print(f"置き場所: {directory}")
    print(f"画面:     http://127.0.0.1:{server.server_port}/  （終了は Ctrl+C）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
