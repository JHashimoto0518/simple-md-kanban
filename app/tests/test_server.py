import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen

from server import Handler


class StaticFileTest(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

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


if __name__ == "__main__":
    unittest.main()
