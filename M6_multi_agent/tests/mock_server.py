"""A fake OpenAI-compatible server for offline tests of the whole pipeline. NOT a research result.

Its answers come from Python rules with injected mistakes, only to prove that retries, logging and
scoring work. Runs against this server are marked MOCK in the report.
"""
import csv
import hashlib
import io
import json
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from berth_core import fcfs_changes, find_conflicts, format_time, parse_time


def parse_table(text):
    return [{'vessel_id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'],
             'eta': parse_time(r['eta']), 'etd': parse_time(r['etd'])}
            for r in csv.DictReader(io.StringIO(text))]


def pairs_json(rows):
    return [{'a': a, 'b': b, 'shared_modules': []} for a, b in sorted(find_conflicts(rows))]


def spoil(changes, table_text):
    """Inject a mistake into a proposal for about a third of the tables."""
    if changes and int(hashlib.md5(table_text.encode()).hexdigest(), 16) % 3 == 0:
        first = dict(changes[0])
        first['new_etd'] = format_time(parse_time(first['new_etd']) + timedelta(minutes=5))
        return [first] + changes[1:]
    return changes


def reply_for(system, messages):
    user = messages[-1]['content']
    if system.startswith('You are the BERTH AGENT'):
        rows = parse_table(user)
        modules = sorted({m for r in rows for m in map(int, r['modules'].split(','))})
        return {'timeline': [{'module': m, 'occupancy': [
            {'vessel_id': r['vessel_id'], 'eta': format_time(r['eta']), 'etd': format_time(r['etd']),
             'modules': r['modules'], 'berth': r['berth']}
            for r in sorted(rows, key=lambda r: r['eta']) if m in map(int, r['modules'].split(','))]}
            for m in modules]}
    if system.startswith('You are the CONFLICT DETECTION'):
        seen = {}
        for module in json.loads(user)['timeline']:
            for o in module['occupancy']:
                seen[o['vessel_id']] = {'vessel_id': o['vessel_id'], 'berth': o['berth'], 'modules': o['modules'],
                                        'eta': parse_time(o['eta']), 'etd': parse_time(o['etd'])}
        return {'conflicts': pairs_json(list(seen.values()))}
    if system.startswith('You are the CONFLICT RESOLUTION'):
        brief = json.loads(user)
        changes = fcfs_changes(parse_table(brief['original_table']))
        return {'changes': changes if 'coordinator_feedback' in brief else spoil(changes, brief['original_table']),
                'notes': 'mock'}
    if system.startswith('You are the VESSEL AGENT'):
        review = json.loads(user)
        rows = {r['vessel_id']: r for r in parse_table(review['original_table'])}
        objections = []
        for c in review['proposed_changes']:
            r = rows[c['vessel_id']]
            if parse_time(c['new_etd']) - parse_time(c['new_eta']) != r['etd'] - r['eta']:
                objections.append({'vessel_id': c['vessel_id'], 'rule': 'duration', 'detail': 'mock'})
        return {'objections': objections}
    if system.startswith('You are the COORDINATOR'):
        summary = json.loads(user)
        ok = not summary['vessel_objections'] and not summary['remaining_conflicts']
        return {'decision': 'approve' if ok else 'revise', 'feedback': 'mock feedback'}
    # single agent: its first answer may be spoiled, and the review repairs it
    table = messages[0]['content']
    rows = parse_table(table)
    changes = fcfs_changes(rows)
    if len(messages) == 1:
        return {'conflicts': pairs_json(rows), 'changes': spoil(changes, table), 'approved': False, 'notes': 'mock'}
    return {'conflicts': pairs_json(rows), 'changes': changes, 'approved': True, 'notes': 'mock'}


class MockServer:
    """Also answers the first request with HTTP 429 and the second with broken JSON."""

    def __init__(self):
        self.count = 0
        self.lock = threading.Lock()
        mock = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                with mock.lock:
                    mock.count += 1
                    number = mock.count
                if number == 1:
                    self.send_response(429)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(b'{"error": {"message": "mock rate limit"}}')
                    return
                messages = body['messages']
                content = 'this is not JSON' if number == 2 else json.dumps(
                    reply_for(messages[0]['content'], messages[1:]))
                payload = {'id': 'mock', 'object': 'chat.completion', 'created': 0, 'model': 'mock-model',
                           'choices': [{'index': 0, 'finish_reason': 'stop',
                                        'message': {'role': 'assistant', 'content': content}}],
                           'usage': {'prompt_tokens': sum(len(m['content']) for m in messages) // 4,
                                     'completion_tokens': len(content) // 4,
                                     'total_tokens': 0}}
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
