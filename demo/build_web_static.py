"""Build demo/index.html: the web demo with every saved run built in, for a static link (no live solving)."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop('DEEPSEEK_API_KEY', None)
import web_demo  # noqa: E402

client = web_demo.app.test_client()
cases = client.get('/api/cases').get_json()
saved = {}
for c in cases['cases']:
    runs = client.get('/api/saved/' + c['id']).get_json()
    for r in runs.values():
        r['steps'] = []  # the page shows results and the explanation, not the messages
    saved[c['id']] = runs
data = json.dumps({'cases': cases, 'saved': saved}, separators=(',', ':')).replace('</', '<\\/')
page = (HERE / 'web_demo.html').read_text().replace('<script>\n{', '<script>window.DEMO_DATA = ' + data + ';</script>\n<script>\n{', 1)
assert 'window.DEMO_DATA' in page
(HERE / 'index.html').write_text(page)
print(f'wrote demo/index.html ({len(page) // 1024} KB, {len(saved)} cases)')
