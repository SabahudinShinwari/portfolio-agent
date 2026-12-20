"""A pretend AI server. It answers with prepared tool calls, so the tests need no key and no internet."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeAI:
    def __init__(self):
        self.answers, self.requests = [], []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                outer.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                answer = outer.answers.pop(0) if outer.answers else "I have no more prepared answers."
                if isinstance(answer, int):
                    return self.send({"error": {"message": "problem"}}, answer)
                message = {"role": "assistant", "content": answer if isinstance(answer, str) else None}
                if isinstance(answer, list):
                    message["tool_calls"] = [{
                        "id": f"call_{i}", "type": "function",
                        "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)},
                        "extra_content": {"google": {"thought_signature": f"sig_{i}"}},
                    } for i, (name, args) in enumerate(answer)]
                self.send({"id": "x", "object": "chat.completion", "created": 1, "model": "fake",
                           "choices": [{"index": 0, "finish_reason": "stop", "message": message}]})

            def send(self, body, code=200):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
