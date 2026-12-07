"""Web demo for M8: the examiner picks a case (or edits its times, or types a request), presses Solve, and
watches the baseline and the five agents with tools solve it live, step by step, then the harness score.

    python demo/web_demo.py            # then open http://localhost:8765

The DeepSeek key is read from DEEPSEEK_API_KEY or asked for, hidden, in this terminal; it never goes
into the page. Press Enter with no key to run in saved-runs mode only (no API call). Every live run is
saved in demo/live_runs/. "Saved run" shows the seed-11 run of the same case from the results folders.
"""
import getpass
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file

HERE = Path(__file__).resolve().parent
CODE = HERE.parent / 'M6_multi_agent'
sys.path[:0] = [str(CODE), str(HERE)]

from berth_core import find_conflicts, format_time, parse_time, rows_from_case  # noqa: E402
from build_demo import CONDITIONS, GOLDEN, SEED, run_view, short  # noqa: E402

SYSTEMS = [('single', 'Baseline: one LLM agent, no tools'), ('multi_tools', 'Five agents with tools'),
           ('fcfs', 'Plain code: FCFS rule, no LLM')]
app = Flask(__name__)
JOBS = {}
LIVE = {'on': False}


def step_of(call):
    return {'agent': call['agent'], 'round': call['round'], 'reply': short(call.get('raw')),
            'tokens': call.get('tokens_in', 0) + call.get('tokens_out', 0), 'seconds': round(call.get('latency_s', 0), 1),
            'model': call.get('model_returned'),
            'tools': [{'name': t['name'], 'arguments': short(t['arguments'], 400), 'result': short(json.dumps(t['result']), 600)}
                      for t in call.get('tool_calls') or []]}


def make_case(case_id, rows=None, extra=None):
    """The chosen case, with the examiner's edited times and extra request. Edited times get a new answer key."""
    case = json.loads(json.dumps(GOLDEN[case_id]))
    if rows:
        by_id = {r['vessel_id']: r for r in case['rows']}
        for r in rows:
            eta, etd = parse_time(r.get('eta')), parse_time(r.get('etd'))
            if r.get('vessel_id') not in by_id or not eta or not etd or etd <= eta:
                raise ValueError(f"Times of {r.get('vessel_id')} are not valid (format YYYY-MM-DD HH:MM, ETD after ETA).")
            by_id[r['vessel_id']].update(eta=format_time(eta), etd=format_time(etd))
        if [(r['eta'], r['etd']) for r in case['rows']] != [(r['eta'], r['etd']) for r in GOLDEN[case_id]['rows']]:
            import tools
            plain = rows_from_case(case)
            exp = case.get('expected') or {}
            _, best, status = tools.optimal(plain, no_delay=exp.get('no_delay', ()), not_before=exp.get('not_before'))
            case['ground_truth'] = {'reference_conflicts': [list(p) for p in sorted(find_conflicts(plain))],
                                    'optimal_total_delay_min': best if status == 'optimal' else None}
            case['note'] = 'edited by the examiner'
    if extra and extra.get('text', '').strip():
        case['requests'] = (case.get('requests') or []) + [{'from': extra.get('from', 'vessel'), 'text': extra['text'].strip()[:600]}]
        case['custom_request'] = True
    return case


def live_llm(progress):
    from llm import LLM

    class Traced(LLM):
        def call(self, sender, system, messages, trace, round_no, *a, **k):
            try:
                return super().call(sender, system, messages, trace, round_no, *a, **k)
            finally:
                if trace:
                    progress.append(step_of(trace[-1]))

        def call_tools(self, sender, system, messages, trace, round_no, *a, **k):
            try:
                return super().call_tools(sender, system, messages, trace, round_no, *a, **k)
            finally:
                if trace:
                    progress.append(step_of(trace[-1]))

    return Traced('deepseek-chat', os.environ.get('DEMO_BASE_URL', 'https://api.deepseek.com'), 0.2, max_tokens=8192, max_workers=4)


def run_system(job, key, case):
    import systems
    import tool_systems
    state = job['systems'][key]
    runner = {'single': systems.run_single, 'multi_tools': tool_systems.run_multi_tools, 'fcfs': systems.run_fcfs}[key]
    start = time.perf_counter()
    try:
        model = None if key == 'fcfs' else live_llm(state['steps'])  # FCFS is plain code: no model call, no cost
        run = runner(rows_from_case(case), model, case['case_id'], SEED, requests=case.get('requests'))
        run.update(condition=key, seed=SEED, case_id=case['case_id'], demo_case=case)
        stamp = time.strftime('%Y%m%d_%H%M%S')
        out = HERE / 'live_runs'
        out.mkdir(exist_ok=True)
        f = out / f"{case['case_id']}_{key}_{stamp}_web.json"
        f.write_text(json.dumps(run, indent=1, ensure_ascii=False, default=str))
        state['view'] = {**run_view(case, run), 'file': f'demo/live_runs/{f.name}'}
    except Exception as exc:  # shown in the page; the saved run is the fallback
        state['error'] = f'{type(exc).__name__}: {exc}'
    state['seconds'] = round(time.perf_counter() - start)
    state['done'] = True


@app.route('/')
def page():
    return send_file(HERE / 'web_demo.html')


@app.route('/api/cases')
def cases():
    return jsonify(live=LIVE['on'], cases=[
        {'id': c['case_id'], 'set': 'language' if c['case_id'].startswith('L') else 'main', 'tier': c['tier'],
         'note': c.get('note', ''), 'requests': c.get('requests', []),
         'rows': [{k: r[k] for k in ('vessel_id', 'berth', 'modules', 'eta', 'etd')} for r in c['rows']],
         'truth': c['ground_truth']['reference_conflicts'], 'optimum': c['ground_truth'].get('optimal_total_delay_min')}
        for c in GOLDEN.values()])


@app.route('/api/saved/<case_id>')
def saved(case_id):
    case = GOLDEN.get(case_id) or abort(404)
    case_set = 'language' if case_id.startswith('L') else 'main'
    out = {}
    for key, _, folders in CONDITIONS:
        if key in dict(SYSTEMS) and case_set in folders:
            f = CODE / folders[case_set] / 'runs' / key / f'seed{SEED}' / f'{case_id}.json'
            if f.exists():
                out[key] = {**run_view(case, json.loads(f.read_text())), 'file': f'M6_multi_agent/{f.relative_to(CODE)}'}
    return jsonify(out)


@app.route('/api/check', methods=['POST'])
def check():
    """Answer key of the case as edited: conflicts and minimum delay (exact MILP), no LLM."""
    body = request.get_json(force=True)
    if body.get('case_id') not in GOLDEN:
        abort(404)
    try:
        case = make_case(body['case_id'], body.get('rows'))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(truth=case['ground_truth']['reference_conflicts'], optimum=case['ground_truth'].get('optimal_total_delay_min'))


@app.route('/api/solve', methods=['POST'])
def solve():
    if not LIVE['on']:
        return jsonify(error='No API key was given when the demo started; use "Saved run".'), 400
    body = request.get_json(force=True)
    if body.get('case_id') not in GOLDEN:
        abort(404)
    try:
        case = make_case(body['case_id'], body.get('rows'), body.get('request'))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    job_id = uuid.uuid4().hex[:10]
    job = JOBS[job_id] = {'case': {'truth': case['ground_truth']['reference_conflicts'],
                                   'optimum': case['ground_truth'].get('optimal_total_delay_min'),
                                   'custom_request': case.get('custom_request', False)},
                          'systems': {k: {'steps': [], 'done': False} for k, _ in SYSTEMS}}
    for key, _ in SYSTEMS:
        threading.Thread(target=run_system, args=(job, key, case), daemon=True).start()
    return jsonify(job=job_id, **job)


@app.route('/api/job/<job_id>')
def job(job_id):
    return jsonify(JOBS.get(job_id) or abort(404))


if __name__ == '__main__':
    if not os.environ.get('DEEPSEEK_API_KEY'):
        os.environ['DEEPSEEK_API_KEY'] = getpass.getpass('DeepSeek API key (hidden; Enter alone = saved runs only): ').strip()
        if not os.environ['DEEPSEEK_API_KEY']:
            os.environ.pop('DEEPSEEK_API_KEY')
    LIVE['on'] = bool(os.environ.get('DEEPSEEK_API_KEY'))
    port = int(os.environ.get('DEMO_PORT', 8765))
    print(f"\n  Open http://localhost:{port}   ({'live + saved runs' if LIVE['on'] else 'saved runs only'})   Ctrl+C to stop\n")
    app.run(host='127.0.0.1', port=port, threaded=True)
