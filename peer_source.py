"""提供本地合成资料和合作方信道。"""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
import json


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class Partner:
    """保存合作方收到的消息及其回执，供调用方在断开后查询。"""

    def __init__(self, state):
        self.operations = state
        self.receipts = {}
        self.lock = RLock()

    def read(self, operation, message_id):
        if operation not in self.operations:
            return 404, {"message": "没有此项业务"}
        with self.lock:
            receipt = self.receipts.get((operation, message_id))
            if receipt is None:
                return 404, {"message": "未找到此笔消息"}
            return 200, receipt

    def send(self, operation, message):
        config = self.operations.get(operation)
        if config is None:
            return 404, {"message": "没有此项业务"}
        message_id = message.get("message_id")
        if (not isinstance(message_id, str) or not message_id or "/" in message_id
                or any(field not in message for field in config["fields"])):
            return 400, {"message": "消息缺少约定字段"}
        key = (operation, message_id)
        with self.lock:
            prior = self.receipts.get(key)
            if prior is not None:
                if prior["message"] != message:
                    return 409, {"message": "此消息编号已有不同内容"}
                return 200, prior
            receipt = {
                "receipt_id": f"{operation}/{message_id}",
                "message_id": message_id,
                "message": message,
            }
            self.receipts[key] = receipt
            if message_id in config["lost_replies"]:
                return 503, {"message": "本次未返回业务回执"}
            return 201, receipt


class Source:
    """将来源资料的文件记录原样提供给本地的调用方。"""

    def __init__(self, directory=FIXTURES):
        self.catalogs = json.loads((directory / "records.json").read_text(encoding="utf-8"))
        operations = json.loads((directory / "operations.json").read_text(encoding="utf-8"))
        self.partner = Partner(operations)
        self.extra = None

    def get(self, path):
        match path:
            case ["health"]:
                return 200, {"state": "available"}
            case ["records"]:
                return 200, {"catalogs": sorted(self.catalogs)}
            case ["records", catalog] if catalog in self.catalogs:
                return 200, {"records": self.catalogs[catalog]}
            case ["records", catalog, identifier] if catalog in self.catalogs:
                for record in self.catalogs[catalog]:
                    if record["id"] == identifier:
                        return 200, record
            case ["partner", operation, message_id]:
                return self.partner.read(operation, message_id)
            case ["backend", *segments] if self.extra is not None:
                return self.extra.read(segments)
        return 404, {"message": "未找到此项来源资料"}

    def post(self, path, message):
        match path:
            case ["partner", operation]:
                return self.partner.send(operation, message)
            case ["backend", *segments] if self.extra is not None:
                return self.extra.call(segments, message)
        return 404, {"message": "没有此项业务"}


def serve(source, address="127.0.0.1", port=8765):
    class Handler(BaseHTTPRequestHandler):
        def json_response(self, status, data):
            content = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def path_segments(self):
            return urlsplit(self.path).path.strip("/").split("/")

        def do_GET(self):
            self.json_response(*source.get(self.path_segments()))

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValueError("消息长度超出范围")
                message = json.loads(self.rfile.read(length))
                if not isinstance(message, dict):
                    raise ValueError("消息须为 JSON 对象")
            except (ValueError, UnicodeError):
                self.json_response(400, {"message": "无法读取消息"})
                return
            self.json_response(*source.post(self.path_segments(), message))

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer((address, port), Handler)


def make_source():
    return Source()


def main():
    parser = ArgumentParser(description="本地合成资料服务")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with serve(make_source(), port=args.port) as server:
        print(f"资料服务监听 http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
