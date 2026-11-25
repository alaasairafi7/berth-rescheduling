"""Live demo for M8: run one case, chosen by the examiner or at random, through the baseline and the
multi-agent system with tools, print the trace and the harness score.

    python demo/live_demo.py R17          # a main-set case
    python demo/live_demo.py L01          # a request case
    python demo/live_demo.py random       # a random case from both sets

Needs DEEPSEEK_API_KEY (asked for, hidden, if it is not set). One case costs well under one US cent on
deepseek-chat. Each live run is saved in demo/live_runs/. If the API fails, open demo/replay.html,
which has the saved runs of every case.
"""
import getpass
import json
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent / 'M6_multi_agent'
sys.path.insert(0, str(CODE))

from berth_core import rows_from_case  # noqa: E402
from score import score_run  # noqa: E402

BOLD, DIM, GREEN, RED, CYAN, YELLOW, END = '\033[1m', '\033[2m', '\033[32m', '\033[31m', '\033[36m', '\033[33m', '\033[0m'
SYSTEMS = [('single', 'Baseline: one LLM agent, no tools'), ('multi_tools', 'Five agents with tools')]


def load_cases():
    cases = {}
    for name in ('golden_set.json', 'language_set.json'):
        for c in json.loads((CODE / 'golden_set' / name).read_text()):
            cases[c['case_id']] = c
    return cases


def clip(text, n=600):
    text = (text or '').strip()
    return text if len(text) <= n else text[:n] + f' {DIM}... ({len(text) - n:,} more characters){END}'


def show_case(case):
    print(f'\n{BOLD}Case {case["case_id"]}{END} ({case["tier"]}): {case.get("note", "")}')
    print(f'{DIM}{"call":>10}  berth  modules      eta               etd{END}')
    for r in case['rows']:
        print(f'{r["vessel_id"]:>10}  {r["berth"]:5}  {r["modules"]:11}  {r["eta"]}  {r["etd"]}')
    truth = case['ground_truth']['reference_conflicts']
    print(f'{DIM}Answer key, conflicts:{END} ' + (', '.join(' x '.join(p) for p in truth) or 'none'))
    for q in case.get('requests') or []:
        print(f'{YELLOW}Request from the {q["from"]}:{END} {q["text"]}')


def show_trace(run):
    for i, call in enumerate(run.get('calls') or [], 1):
        print(f'\n{CYAN}{i}. {call["agent"]}{END} {DIM}(round {call["round"]}, '
              f'{call.get("tokens_in", 0) + call.get("tokens_out", 0):,} tokens, {call.get("latency_s", 0):.1f} s){END}')
        for t in call.get('tool_calls') or []:
            print(f'   {GREEN}tool {t["name"]}{END}({clip(t["arguments"], 200)})')
            print(f'   {DIM}-> {clip(json.dumps(t["result"]), 300)}{END}')
        print('   ' + clip(call.get('raw')).replace('\n', '\n   '))


def show_score(case, run):
    s = score_run(case, run)
    mark = f'{GREEN}{BOLD}SOLVED{END}' if s['solved'] else f'{RED}{BOLD}NOT SOLVED{END}'
    parts = [f'stopped by: {run["terminated_by"]}', f'conflicts left: {s["remaining_conflicts"]}',
             f'total delay: {s["total_delay_min"]:,.0f} min (minimum {case["ground_truth"]["optimal_total_delay_min"]:,.0f})',
             f'tokens: {s["tokens_in"] + s["tokens_out"]:,}']
    if s['violations']:
        parts.append('rules broken: ' + ', '.join(sorted({v[0] for v in s['violations']})))
    if s.get('unmet_requests'):
        parts.append('requests not met: ' + ', '.join(s['unmet_requests']))
    print(f'\n{mark}  ' + ' | '.join(parts))


def main():
    cases = load_cases()
    wanted = sys.argv[1] if len(sys.argv) > 1 else 'random'
    case = cases[random.choice(sorted(cases))] if wanted == 'random' else cases.get(wanted.upper())
    if not case:
        raise SystemExit(f'Unknown case {wanted}. Main set: R01-R40, N01-N06, T01-T02, S01-S02; requests: L01-L18.')
    if not os.environ.get('DEEPSEEK_API_KEY'):
        os.environ['DEEPSEEK_API_KEY'] = getpass.getpass('DeepSeek API key (hidden): ')

    import systems
    import tool_systems
    from llm import LLM
    llm = LLM('deepseek-chat', os.environ.get('DEMO_BASE_URL', 'https://api.deepseek.com'), 0.2, max_tokens=8192, max_workers=4)
    runners = {'single': systems.run_single, 'multi_tools': tool_systems.run_multi_tools}

    show_case(case)
    out = HERE / 'live_runs'
    out.mkdir(exist_ok=True)
    for key, title in SYSTEMS:
        print(f'\n{BOLD}{"=" * 70}\n{title}\n{"=" * 70}{END}')
        start = time.perf_counter()
        run = runners[key](rows_from_case(case), llm, case['case_id'], 11, requests=case.get('requests'))
        run.update(condition=key, seed=11, case_id=case['case_id'])
        show_trace(run)
        show_score(case, run)
        print(f'{DIM}({time.perf_counter() - start:.0f} s){END}')
        stamp = time.strftime('%Y%m%d_%H%M%S')
        (out / f'{case["case_id"]}_{key}_{stamp}.json').write_text(json.dumps(run, indent=1, ensure_ascii=False))
    os.environ.pop('DEEPSEEK_API_KEY', None)


if __name__ == '__main__':
    main()
