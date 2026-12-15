"""Web demo for M8: the examiner picks a case (or edits its times, or types a request), presses Solve, and
watches the systems solve it live, step by step, then the harness score and the schedule before and after.

    python demo/web_demo.py            # then open http://localhost:8765

The DeepSeek key is read from DEEPSEEK_API_KEY or asked for, hidden, in this terminal; it never reaches the page.
Press Enter with no key for saved runs only (no API call). Live runs are saved in demo/live_runs/.
"Saved run" shows the seed-11 run of the same case from the results folders, and works offline.
All logic is in adapter.py, which imports the research code unchanged.
"""
import getpass
import json
import os
import sys
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapter as A  # noqa: E402
from berth_core import format_time  # noqa: E402

# Code without and with the solver tool, then one agent and five agents, each without and with tools.
SYSTEMS = ['fcfs', 'mip', 'single', 'single_tools', 'multi', 'multi_tools']
SEED = 11
app = Flask(__name__)
CASES = A.load_cases()
JOBS = {}


def text(value, limit=2500):
    value = value or ''
    return value if len(value) <= limit else value[:limit] + f'\n... ({len(value) - limit:,} more characters)'


def step(rec, running):
    if rec.get('raw') is None and not rec.get('error'):
        status = 'running' if running else 'failed'
    elif rec.get('raw') is None:
        status = 'failed'
    else:
        status = 'done'
    return {'agent': rec.get('agent'), 'round': rec.get('round'), 'status': status,
            'tokens': rec.get('tokens_in', 0) + rec.get('tokens_out', 0), 'seconds': round(rec.get('latency_s', 0), 1),
            'input': text(rec.get('prompt')), 'output': text(rec.get('raw')), 'error': rec.get('error'),
            'tools': [{'name': t['name'], 'arguments': text(t['arguments'], 800), 'result': text(json.dumps(t['result']), 1200)}
                      for t in rec.get('tool_calls') or []]}


def schedule(case, changes=None):
    rows, pairs = A.schedule_frame(case, changes)
    return {'rows': [{'id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'], 'start': format_time(r['start']),
                      'end': format_time(r['end']), 'delay': r['delay_min'], 'conflict': r['in_conflict']} for r in rows],
            'pairs': [list(p) for p in pairs]}


def view(case, run, path):
    m = A.metrics(case, run)
    m['violations'] = list(m['violations'])
    tools_used = [{'agent': c.get('agent'), 'name': tc['name'], 'args': text(tc.get('arguments'), 160)}
                  for c in run.get('calls') or [] for tc in c.get('tool_calls') or []]
    return {'steps': [step(r, False) for r in run.get('calls') or []], 'metrics': m, 'tools_used': tools_used,
            'after': schedule(case, A.final_changes(run)), 'file': path}


def case_info(c):
    return {'id': c['case_id'], 'set': c['set'], 'tier': c['tier'], 'kind': c.get('kind'), 'note': c.get('note', ''),
            'requests': c.get('requests') or [], 'expected': c.get('expected'),
            'rows': [{k: r[k] for k in ('vessel_id', 'berth', 'modules', 'eta', 'etd')} for r in c['rows']],
            'truth': c['ground_truth']['reference_conflicts'], 'optimum': c['ground_truth'].get('optimal_total_delay_min'),
            'before': schedule(c)}


@app.route('/')
def page():
    return send_file(HERE / 'web_demo.html', cache_timeout=0)


@app.route('/api/cases')
def cases():
    return jsonify(live=A.api_key_available(), seed=SEED,
                   systems={k: A.CONFIGS[k]['label'] for k in SYSTEMS}, cases=[case_info(c) for c in CASES.values()])


@app.route('/api/check', methods=['POST'])
def check():
    """The case as edited: new answer key (conflict rule + exact MILP) and schedule. No LLM."""
    body = request.get_json(force=True)
    base = CASES.get(body.get('case_id')) or abort(404)
    try:
        case = A.make_case(base, body.get('rows'))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(case_info(case))


@app.route('/api/saved/<case_id>')
def saved(case_id):
    case = CASES.get(case_id) or abort(404)
    out = {}
    for k in SYSTEMS:
        if case['set'] not in A.CONFIGS[k]['sets']:
            out[k] = {'na': 'Not run on the request cases (no way to give it the requests).'}
            continue
        run, path = A.load_replay(k, case, SEED)
        out[k] = view(case, run, path) if run else {'error': 'No saved run for this case.'}
    return jsonify(out)


@app.route('/api/solve', methods=['POST'])
def solve():
    body = request.get_json(force=True)
    base = CASES.get(body.get('case_id')) or abort(404)
    try:
        case = A.make_case(base, body.get('rows'), body.get('request'))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    if not A.api_key_available():
        return jsonify(error='No API key was given when the demo started: use "Saved run".'), 400
    job_id = uuid.uuid4().hex[:10]
    JOBS[job_id] = {'case': case, 'jobs': {k: A.start_live(k, case, SEED) for k in SYSTEMS
                                           if case['set'] in A.CONFIGS[k]['sets']}}
    return jsonify(job=job_id, case=case_info(case), custom_request=bool(case.get('custom_request')),
                   systems_run={k: True for k in JOBS[job_id]['jobs']})


@app.route('/api/job/<job_id>')
def job(job_id):
    entry = JOBS.get(job_id) or abort(404)
    out = {}
    for k, j in entry['jobs'].items():
        if j.done and j.run:
            out[k] = {'done': True, **view(entry['case'], j.run, j.saved_to)}
        else:
            out[k] = {'done': j.done, 'error': j.error, 'steps': [step(r, not j.done) for r in list(j.trace or [])]}
    return jsonify(out)


if __name__ == '__main__':
    if not A.api_key_available():
        try:
            key = getpass.getpass('DeepSeek API key (hidden; Enter alone = saved runs only): ').strip()
        except (EOFError, OSError):
            key = ''
        if key:
            os.environ['DEEPSEEK_API_KEY'] = key
    port = int(os.environ.get('DEMO_PORT', 8765))
    mode = 'live + saved runs' if A.api_key_available() else 'saved runs only'
    print(f'\n  Open http://localhost:{port}   ({mode})   Ctrl+C to stop\n')
    app.run(host='127.0.0.1', port=port, threaded=True)
