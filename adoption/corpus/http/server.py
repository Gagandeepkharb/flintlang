import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
NUMBERS = os.path.join(HERE, "numbers.txt")


def stats():
    with open(NUMBERS) as f:
        nums = [float(line) for line in f if line.strip()]
    count = len(nums)
    return {"count": count, "mean": sum(nums) / count if count else None}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/stats":
            self.send_error(404)
            return
        try:
            body, code = stats(), 200
        except (OSError, ValueError) as e:
            body, code = {"error": str(e)}, 500
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
