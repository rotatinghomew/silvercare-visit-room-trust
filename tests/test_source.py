"""检查来源资料和合作方接口能在本地读写。"""
import json
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import unittest

import peer_source


class LocalSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = peer_source.make_source()
        cls.server = peer_source.serve(cls.source, port=0)
        cls.root = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path, message=None):
        body = None if message is None else json.dumps(message).encode()
        request = Request(self.root + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_records_and_identity(self):
        code, index = self.request("/records")
        self.assertEqual(code, 200)
        fixtures = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "records.json").read_text())
        self.assertEqual(index["catalogs"], sorted(fixtures))
        for catalog, expected in fixtures.items():
            with self.subTest(catalog=catalog):
                self.assertEqual(self.request(f"/records/{catalog}"), (200, {"records": expected}))
                self.assertEqual(len({record["id"] for record in expected}), len(expected))
                for record in expected:
                    self.assertEqual(self.request(f"/records/{catalog}/{record['id']}"), (200, record))

    def test_transport_recovery(self):
        operations = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "operations.json").read_text())
        for action, config in operations.items():
            with self.subTest(action=action):
                message_id = next(iter(config["lost_replies"]), "wire-check")
                body = dict.fromkeys(config["fields"], None)
                body["message_id"] = message_id
                code, _ = self.request(f"/partner/{action}", body)
                self.assertEqual(code, 503 if config["lost_replies"] else 201)
                code, saved = self.request(f"/partner/{action}/{message_id}")
                self.assertEqual(code, 200)
                self.assertEqual(saved["message"], body)
                self.assertEqual(self.request(f"/partner/{action}", body), (200, saved))
                self.assertEqual(self.request(f"/partner/{action}", dict(body, wire_check="another"))[0], 409)

    def test_unknown_route(self):
        self.assertEqual(self.request("/records/not-present")[0], 404)
