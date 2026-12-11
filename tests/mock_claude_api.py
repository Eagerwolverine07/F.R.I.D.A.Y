"""A stand-in for Claude's API on this Mac only (127.0.0.1): the first reply asks to run MOCK_CMD in Bash (or MOCK_TOOL with
MOCK_INPUT, a JSON object), the next one says MOCK_FINAL, or "ok". It lets the real `claude` program, with its real sandbox and don't-ask mode, be tested without an AI,
an account or the network. Usage: python3 mock_claude_api.py PORT (MOCK_CMD in the environment)."""
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

CMD = os.environ.get('MOCK_CMD', '')
TOOL = os.environ.get('MOCK_TOOL', 'Bash')
# __FOLDER__: the scratch task folder the live test made, which only exists once the test has its scratch home
INPUT = json.loads(os.environ['MOCK_INPUT'].replace('__FOLDER__', os.path.join(os.environ.get('ATTICUS_DIR', ''), 'agents', 'ab' * 16))) if os.environ.get('MOCK_INPUT') else {'command': CMD, 'description': 'test'}
FINAL = os.environ.get('MOCK_FINAL', 'ok')


def event(name, data):
    return f'event: {name}\ndata: {json.dumps(data)}\n\n'.encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or b'{}')
        if 'count_tokens' in self.path:
            self.send_response(200); self.send_header('content-type', 'application/json'); self.end_headers()
            self.wfile.write(b'{"input_tokens": 10}'); return
        answered = 'tool_result' in json.dumps(body.get('messages', []))   # once the command came back, the turn ends
        wants_tool = any(t.get('name') == TOOL for t in body.get('tools', []))
        self.send_response(200); self.send_header('content-type', 'text/event-stream'); self.end_headers()
        w = self.wfile.write
        w(event('message_start', {'type': 'message_start', 'message': {'id': 'msg_mock', 'type': 'message', 'role': 'assistant',
              'model': body.get('model', 'mock'), 'content': [], 'stop_reason': None, 'usage': {'input_tokens': 1, 'output_tokens': 1}}}))
        if wants_tool and not answered:
            w(event('content_block_start', {'type': 'content_block_start', 'index': 0,
                  'content_block': {'type': 'tool_use', 'id': 'toolu_mock', 'name': TOOL, 'input': {}}}))
            w(event('content_block_delta', {'type': 'content_block_delta', 'index': 0,
                  'delta': {'type': 'input_json_delta', 'partial_json': json.dumps(INPUT)}}))
            stop = 'tool_use'
        else:
            w(event('content_block_start', {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}}))
            w(event('content_block_delta', {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': FINAL}}))
            stop = 'end_turn'
        w(event('content_block_stop', {'type': 'content_block_stop', 'index': 0}))
        w(event('message_delta', {'type': 'message_delta', 'delta': {'stop_reason': stop}, 'usage': {'output_tokens': 5}}))
        w(event('message_stop', {'type': 'message_stop'}))


if __name__ == '__main__':
    HTTPServer(('127.0.0.1', int(sys.argv[1])), Handler).serve_forever()
