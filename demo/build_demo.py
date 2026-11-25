"""Build demo/replay.html: the saved-run fallback for the M8 demo. No API call.

    python demo/build_demo.py

Every case of both sets is included (seed 11), so the examiner can pick any case or a random one;
every step shown is copied from a saved trajectory file. The live demo is demo/live_demo.py.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent / 'M6_multi_agent'
sys.path.insert(0, str(CODE))
from berth_core import apply_changes, format_time, rows_from_case  # noqa: E402
from score import score_run  # noqa: E402

GOLDEN = {c['case_id']: c for c in json.loads((CODE / 'golden_set' / 'golden_set.json').read_text())}
GOLDEN.update({c['case_id']: c for c in json.loads((CODE / 'golden_set' / 'language_set.json').read_text())})

# Every case of both sets, seed 11; the examiner picks the case (or a random one). Baseline first.
CONDITIONS = [
    ('single', 'LLM only: one agent (baseline)', {'main': 'results', 'language': 'results_tools_language'}),
    ('multi', 'LLM only: five agents (M6)', {'main': 'results'}),
    ('single_tools', 'One agent + tools', {'main': 'results_tools_main', 'language': 'results_tools_language'}),
    ('multi_tools', 'Five agents + tools (M7)', {'main': 'results_tools_main', 'language': 'results_tools_language'}),
    ('fcfs', 'FCFS rule (no LLM)', {'main': 'results', 'language': 'results_tools_language'}),
]
SEED = 11


def short(text, limit=1400):
    text = text or ''
    return text if len(text) <= limit else text[:limit] + f'\n... ({len(text) - limit:,} more characters)'


def run_view(case, run):
    s = score_run(case, run)
    rows = rows_from_case(case)
    final_changes = run['rounds'][-1]['changes'] if run.get('rounds') else []
    after = apply_changes(rows, final_changes)
    moved = {c['vessel_id'] for c in final_changes if isinstance(c, dict)}
    steps = [{'agent': c['agent'], 'round': c['round'], 'reply': short(c.get('raw')),
              'tokens': c.get('tokens_in', 0) + c.get('tokens_out', 0), 'seconds': round(c.get('latency_s', 0), 1),
              'model': c.get('model_returned'),
              'tools': [{'name': t['name'], 'arguments': short(t['arguments'], 400),
                         'result': short(json.dumps(t['result']), 600)} for t in c.get('tool_calls') or []]}
             for c in run.get('calls') or []]
    if not steps:
        steps = [{'agent': 'FCFS rule (plain code, no LLM)', 'round': 1, 'tokens': 0, 'seconds': 0, 'model': None,
                  'tools': [], 'reply': json.dumps({'changes': final_changes}, indent=1)}]
    return {'steps': steps,
            'new': {r['vessel_id']: [format_time(a['eta']), format_time(a['etd'])] for r, a in zip(rows, after)
                    if r['vessel_id'] in moved},
            'verdict': {'solved': s['solved'], 'stopped': run.get('terminated_by'), 'remaining': s['remaining_conflicts'],
                        'violations': sorted({v[0] for v in s['violations']}), 'unmet': s.get('unmet_requests') or [],
                        'delay': s['total_delay_min'], 'optimum': case['ground_truth']['optimal_total_delay_min'],
                        'tokens': s['tokens_in'] + s['tokens_out']}}


def build():
    cases = []
    for case_set in ('main', 'language'):
        path = 'golden_set.json' if case_set == 'main' else 'language_set.json'
        for case in json.loads((CODE / 'golden_set' / path).read_text()):
            runs = {}
            for key, label, folders in CONDITIONS:
                if case_set not in folders:
                    continue
                f = CODE / folders[case_set] / 'runs' / key / f'seed{SEED}' / f"{case['case_id']}.json"
                if f.exists():
                    runs[key] = {'label': label, 'file': f'M6_multi_agent/{f.relative_to(CODE)}',
                                 **run_view(case, json.loads(f.read_text()))}
            cases.append({'id': case['case_id'], 'set': case_set, 'tier': case['tier'], 'note': case.get('note', ''),
                          'requests': case.get('requests', []),
                          'rows': [{k: r[k] for k in ('vessel_id', 'berth', 'modules', 'eta', 'etd')} for r in case['rows']],
                          'truth': case['ground_truth']['reference_conflicts'], 'runs': runs})
    data = json.dumps(cases, ensure_ascii=False).replace('<', '\\u003c')
    html = (HERE / 'replay_template.html').read_text(encoding='utf-8').replace('/*DATA*/[]', data)
    (HERE / 'replay.html').write_text(html, encoding='utf-8')
    print('wrote demo/replay.html:', len(cases), 'cases,', sum(len(c['runs']) for c in cases), 'saved runs')


if __name__ == '__main__':
    build()
