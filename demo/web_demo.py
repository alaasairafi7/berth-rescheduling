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
            'flow': flow(case, run),
            'after': schedule(case, A.final_changes(run)), 'file': path}


ROLE = {'detection': 'Detection', 'berth': 'Berth', 'vessel': 'Vessel', 'resolution': 'Resolution',
        'coordinator': 'Coordinator', 'single': 'Single agent'}


def _mins(a, b):
    from berth_core import minutes_between, parse_time
    return minutes_between(parse_time(a), parse_time(b))


def _h(m):
    m = round(m)
    return f'{m} min' if abs(m) < 60 else f'{m // 60} h' + (f' {m % 60} min' if m % 60 else '')


def _changes(case, changes):
    eta = {r['vessel_id']: r['eta'] for r in case['rows']}
    parts = []
    for c in changes if isinstance(changes, list) else []:
        if not isinstance(c, dict) or c.get('vessel_id') not in eta or not c.get('new_eta'):
            continue
        d = _mins(c['new_eta'], eta[c['vessel_id']])
        parts.append(f"delay {c['vessel_id']} by {_h(d)}" if d >= 0 else f"move {c['vessel_id']} {_h(-d)} earlier")
    return ', '.join(parts[:4]) + (f' (+{len(parts) - 4} more)' if len(parts) > 4 else '') if parts else 'move nothing'


def _pairs(conflicts):
    ps = [f"{c.get('a')} × {c.get('b')}" for c in conflicts if isinstance(c, dict)]
    return 'no conflict' if not ps else f"{len(ps)} conflict{'s' if len(ps) > 1 else ''}: " + ', '.join(ps[:3]) + (' …' if len(ps) > 3 else '')


def _summary(case, rec):
    """One short line for what an agent sent on, read from its own JSON reply."""
    from llm import parse_json
    try:
        a = parse_json(rec.get('raw'))
    except Exception:
        return 'no usable reply' if rec.get('raw') is None else 'reply could not be read'
    agent = rec.get('agent')
    if agent == 'detection' or (agent == 'single' and 'conflicts' in a and 'changes' in a):
        s = _pairs(a.get('conflicts') or [])
        if agent == 'single':
            s += '; proposal: ' + _changes(case, a.get('changes')) + ('; says it is correct' if a.get('approved') else '')
        return s
    if 'timeline' in a:
        return f"module timeline for {len(a.get('timeline') or [])} quay modules"
    if 'not_before' in a and agent == 'berth':
        nb = a.get('not_before') or {}
        return 'terminal: ' + (', '.join(f'{v} not before {t}' for v, t in nb.items()) if nb else 'no constraint')
    if 'no_delay' in a and agent == 'vessel':
        nd = a.get('no_delay') or []
        return 'ships: ' + (', '.join(f'keep {v} on time' for v in nd) if nd else 'no ship must keep its time')
    if 'objections' in a:
        ob = a.get('objections') or []
        return 'no objection' if not ob else f"{len(ob)} objection{'s' if len(ob) > 1 else ''}: " + \
            ', '.join(f"{o.get('vessel_id')} ({o.get('rule')})" for o in ob[:3] if isinstance(o, dict))
    if 'constraints' in a:
        c = a.get('constraints') or {}
        bits = [f'keep {v} on time' for v in c.get('no_delay') or []] + \
               [f'{v} not before {t}' for v, t in (c.get('not_before') or {}).items()]
        return 'agreed: ' + (', '.join(bits) if bits else 'no constraint')
    if 'changes' in a:
        return 'proposal: ' + _changes(case, a.get('changes'))
    if 'decision' in a:
        fb = (a.get('feedback') or '').strip()
        return 'approve' if a.get('decision') == 'approve' else 'revise: ' + (fb[:140] + ('…' if len(fb) > 140 else ''))
    return 'reply'


def _recipient(rec, raw, last, tools_system):
    """Who receives this agent's message, by the design of each system (paper, Fig. 1)."""
    agent = rec.get('agent')
    if agent == 'single':
        return 'final answer' if last else 'itself (self-review)'
    if agent == 'detection':
        if last:
            return 'final answer (stops: no conflict)'
        return 'Resolution' if tools_system or rec.get('round') == 0 else 'Coordinator'
    if agent == 'berth':
        return 'Coordinator' if tools_system else 'Detection'
    if agent == 'vessel':
        return 'Coordinator'
    if agent == 'resolution':
        return 'Coordinator' if tools_system else 'Vessel'
    if agent == 'coordinator':
        if '"constraints"' in raw:
            return 'Resolution'
        return 'final answer' if '"approve"' in raw else 'Resolution (revise)'
    return ''


def _inputs(rec, raw, tools_system, negotiated, pending):
    """What this agent reads, and from whom (as Python builds its message, tool_systems.py / systems.py)."""
    agent = rec.get('agent')
    if agent == 'detection':
        if not tools_system:
            return 'the module timeline from Berth'
        return 'the case table' if rec.get('round') == 0 else 'the schedule after the proposal'
    if agent in ('berth', 'vessel'):
        return 'the case table and the messages' if tools_system else (
            'the case table (or the proposed schedule, to re-check)' if agent == 'berth' else 'the proposal from Resolution')
    if agent == 'coordinator':
        if '"constraints"' in raw:
            return 'the positions of Berth and Vessel'
        return 'the proposal from Resolution' + ('' if tools_system else ', objections from Vessel, re-check from Detection')
    if agent == 'resolution':
        s = 'the case table + the conflicts from Detection' + (' + the agreed constraints from Coordinator' if negotiated else '')
        return s + (' + feedback from Coordinator' if pending else '')
    return 'the case table'


def flow(case, run):
    calls = run.get('calls') or []
    tools_system = any(c.get('tool_calls') for c in calls) or str(run.get('condition', '')).endswith('tools')
    negotiated = any(c.get('agent') in ('berth', 'vessel') for c in calls) and tools_system
    out, revised = [], False
    for i, rec in enumerate(calls):
        raw = rec.get('raw') or ''
        to = _recipient(rec, raw, i == len(calls) - 1, tools_system)
        if rec.get('agent') == 'detection' and tools_system and negotiated and to == 'Resolution':
            to = 'Resolution (kept until the constraints are agreed)'
        out.append({'agent': ROLE.get(rec.get('agent'), rec.get('agent')), 'round': rec.get('round'), 'to': to,
                    'reads': _inputs(rec, raw, tools_system, negotiated, revised),
                    'tools': [t['name'] for t in rec.get('tool_calls') or []], 'says': _summary(case, rec)})
        if rec.get('agent') == 'coordinator' and '"revise"' in raw:
            revised = True
    return out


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
