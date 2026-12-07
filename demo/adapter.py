"""Thin adapter between the web demo (demo/web_demo.py) and the research code in M6_multi_agent/.

Nothing here changes the method: cases, prompts, runners, tools and the scorer are imported as they are.
The adapter only (1) lists which configurations exist and where their saved runs are, (2) runs a configuration
live through the existing runner, keeping a reference to the real trace so the page can show it while it grows,
and (3) turns a run into the numbers the page shows, all computed by the existing scorer and berth_core.
"""
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CODE = REPO / 'M6_multi_agent'
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from berth_core import apply_changes, find_conflicts, format_time, minutes_between, parse_time, rows_from_case  # noqa: E402
from final_report import PRICES, SOURCES, cost as run_cost  # noqa: E402
from score import score_run  # noqa: E402

SEEDS = (11, 23, 47)
MODEL = 'deepseek-chat'          # as in the experiments (the API answered with deepseek-flash, V4.1-Flash-1017)
TEMPERATURE = 0.2
RESULTS_REPORT = CODE / 'results' / 'report' / 'final'
LIVE_DIR = REPO / 'demo' / 'live_runs'

# ---- configurations --------------------------------------------------------------------------------------------
# key -> label, family, number of agents, tools, which case sets the existing code supports, runner name.
CONFIGS = {
    'fcfs': dict(label='FCFS rule (no LLM)', family='code', agents=0, tools=False, sets=('main', 'language'),
                 runner=('systems', 'run_fcfs')),
    'mip': dict(label='MILP optimum (no LLM, cannot read text)', family='code', agents=0, tools=False,
                sets=('main', 'language'), runner=('tool_systems', 'run_mip')),
    'mip_requests': dict(label='MILP given the expected constraints (oracle reference)', family='oracle', agents=0,
                         tools=False, sets=('language',), runner=('tool_systems', 'run_mip_requests')),
    'single': dict(label='Single agent, no tools', family='llm', agents=1, tools=False, sets=('main', 'language'),
                   runner=('systems', 'run_single')),
    'multi': dict(label='Multi-agent, no tools', family='llm', agents=5, tools=False, sets=('main',),
                  runner=('systems', 'run_multi')),
    'single_tools': dict(label='Single agent + tools', family='llm', agents=1, tools=True, sets=('main', 'language'),
                         runner=('tool_systems', 'run_single_tools')),
    'multi_tools': dict(label='Multi-agent + tools', family='llm', agents=5, tools=True, sets=('main', 'language'),
                        runner=('tool_systems', 'run_multi_tools')),
}
# Ablations of the multi-agent system with tools (paper Section VI-E), runnable through the same registry.
ABLATIONS = {
    'multi_tools_no_conflict_tool': ('without find_conflicts', ('main', 'language')),
    'multi_tools_no_check_tool': ('without check_schedule', ('main', 'language')),
    'multi_tools_no_solver_tools': ('without optimal_schedule and fcfs_schedule', ('main', 'language')),
    'multi_tools_no_detection_agent': ('without the Detection agent', ('main', 'language')),
    'multi_tools_no_berth_agent': ('without the Berth agent', ('language',)),
    'multi_tools_no_vessel_agent': ('without the Vessel agent', ('language',)),
    'multi_tools_no_coordinator': ('without the Coordinator', ('main', 'language')),
}
for _key, (_what, _sets) in ABLATIONS.items():
    CONFIGS[_key] = dict(label=f'Multi-agent + tools, {_what}', family='llm', agents=5, tools=True, sets=_sets,
                         runner=('tool_systems.CONDITIONS', _key), ablation=True)

AGENT_ROLES = {
    'berth': ('Berth Agent', 'Without tools: builds the module timeline. With tools: states the terminal side of '
                             'the requests (vessels that cannot start before a time). Runs only on request cases.'),
    'detection': ('Detection Agent', 'Lists every conflicting pair in the original schedule '
                                     '(tool: find_conflicts when tools are on).'),
    'vessel': ('Vessel Agent', 'Without tools: checks each moved vessel. With tools: states the vessel side of the '
                               'requests (vessels that must keep their time). Runs only on request cases.'),
    'resolution': ('Resolution Agent', 'Proposes the delayed timetable (tools: optimal_schedule, fcfs_schedule, '
                                       'check_schedule).'),
    'coordinator': ('Coordinator Agent', 'Supervisor. Agrees the constraints from the two positions, then approves '
                                         'or returns each proposal, up to three (tools: check_schedule, find_conflicts).'),
    'single': ('Single Agent', 'Does every function in one agent and reviews its own answer up to two more times.'),
}
TOOLS = {
    'find_conflicts': 'Conflicting pairs after applying the given changes to the original table.',
    'check_schedule': 'Rule violations, remaining conflicts and total added delay of a change list.',
    'fcfs_schedule': 'First-come-first-served schedule, with chosen vessels placed first.',
    'optimal_schedule': 'Exact minimum-total-delay schedule (MILP, SciPy/HiGHS) under no_delay / not_before.',
}


def configs_for(case_set, include_ablations=False):
    return {k: v for k, v in CONFIGS.items() if case_set in v['sets'] and (include_ablations or not v.get('ablation'))}


def _runner(config_key):
    import importlib
    module, name = CONFIGS[config_key]['runner']
    if module.endswith('.CONDITIONS'):
        return importlib.import_module(module.split('.')[0]).CONDITIONS[name]
    return getattr(importlib.import_module(module), name)


# ---- cases ---------------------------------------------------------------------------------------------------
def load_cases():
    cases = {}
    for case_set, name in (('main', 'golden_set.json'), ('language', 'language_set.json')):
        for case in json.loads((CODE / 'golden_set' / name).read_text()):
            case['set'] = case_set
            cases[case['case_id']] = case
    return cases


def dataset_facts():
    """Counts from the files (cleaned data numbers are from berth_core's cleaning, as in the paper)."""
    cases = load_cases()
    main = [c for c in cases.values() if c['set'] == 'main']
    lang = [c for c in cases.values() if c['set'] == 'language']
    facts = {'main_cases': len(main), 'language_cases': len(lang),
             'main_calls': sum(len(c['rows']) for c in main), 'language_calls': sum(len(c['rows']) for c in lang),
             'main_pairs': sum(len(c['ground_truth']['reference_conflicts']) for c in main),
             'tiers': {}, 'kinds': {}}
    for c in main:
        facts['tiers'][c['tier']] = facts['tiers'].get(c['tier'], 0) + 1
    for c in lang:
        facts['kinds'][c.get('kind')] = facts['kinds'].get(c.get('kind'), 0) + 1
    raw = REPO / 'M5_evaluation_harness' / 'escales_arribades_2025 3.csv'
    facts['raw_file'] = raw.name if raw.exists() else None
    if raw.exists():
        import csv
        from berth_core import clean_rows
        with open(raw, encoding='utf-8-sig', newline='') as f:
            records = list(csv.DictReader(f))
        rows, rejected = clean_rows(records)
        facts['raw_records'] = len(records)
        facts['rejected'] = dict(rejected)
        facts['clean_calls'] = len(rows)
        facts['berths'] = len({r['berth'] for r in rows})
        facts['conflicts'] = len(find_conflicts(rows))
    return facts


def make_case(base, rows=None, extra_request=None):
    """The chosen case with edited times and/or an extra request. Edited times get a new answer key from the same
    conflict rule and MILP that built the ground truth. An extra request has no expected effect, so it is not scored."""
    case = json.loads(json.dumps(base))
    if rows:
        by_id = {r['vessel_id']: r for r in case['rows']}
        for r in rows:
            eta, etd = parse_time(str(r.get('eta'))), parse_time(str(r.get('etd')))
            if r.get('vessel_id') not in by_id:
                raise ValueError(f"Unknown vessel {r.get('vessel_id')}.")
            if not eta or not etd or etd <= eta:
                raise ValueError(f"Times of {r['vessel_id']} are not valid: use YYYY-MM-DD HH:MM, ETD after ETA.")
            by_id[r['vessel_id']].update(eta=format_time(eta), etd=format_time(etd))
        if [(r['eta'], r['etd']) for r in case['rows']] != [(r['eta'], r['etd']) for r in base['rows']]:
            import tools
            plain = rows_from_case(case)
            exp = case.get('expected') or {}
            _, best, status = tools.optimal(plain, no_delay=exp.get('no_delay', ()), not_before=exp.get('not_before'))
            case['ground_truth'] = {'reference_conflicts': [list(p) for p in sorted(find_conflicts(plain))],
                                    'optimal_total_delay_min': best if status == 'optimal' else None,
                                    'optimal_status': status}
            case['edited'] = True
    if extra_request and str(extra_request.get('text', '')).strip():
        case['requests'] = (case.get('requests') or []) + [
            {'from': extra_request.get('from', 'vessel'), 'text': str(extra_request['text']).strip()[:600]}]
        case['custom_request'] = True
    return case


# ---- saved runs (Replay Mode) --------------------------------------------------------------------------------
def replay_path(config_key, case, seed):
    for _, (case_set, folder, condition, _label) in SOURCES.items():
        if case_set == case['set'] and condition == config_key:
            f = CODE / folder / 'runs' / condition / f'seed{seed}' / f"{case['case_id']}.json"
            if f.exists():
                return f
    return None


def load_replay(config_key, case, seed):
    f = replay_path(config_key, case, seed)
    return (json.loads(f.read_text()), f.relative_to(REPO).as_posix()) if f else (None, None)


# ---- metrics ---------------------------------------------------------------------------------------------------
def final_changes(run):
    rounds = run.get('rounds') or []
    return rounds[-1]['changes'] if rounds else []


def metrics(case, run):
    """Every number shown for a run, from score_run and berth_core. N/A (None) when it does not apply."""
    s = score_run(case, run)
    rows = rows_from_case(case)
    after = apply_changes(rows, final_changes(run))
    delays = [minutes_between(a['eta'], r['eta']) for a, r in zip(after, rows)]
    calls = run.get('calls') or []
    optimum = case['ground_truth'].get('optimal_total_delay_min')
    if not s['solved']:
        optimality = 'not solved'
    elif optimum is None:
        optimality = 'N/A (no verified optimum)'
    elif abs(s['total_delay_min'] - optimum) < 1e-6:
        optimality = 'optimal (equals the MILP minimum)'
    else:
        optimality = f"feasible, {s['total_delay_min'] - optimum:,.0f} min above the MILP minimum"
    models = sorted({c.get('model_returned') for c in calls if c.get('model_returned')})
    return {
        'solved': s['solved'], 'valid': s['valid'], 'status': s['status'], 'terminated_by': s['terminated_by'],
        'conflicts_before': s['initial_conflicts'], 'conflicts_after': s['remaining_conflicts'],
        'new_conflicts': s['new_conflicts'], 'moved_vessels': s['moved_vessels'],
        'total_delay_min': s['total_delay_min'], 'max_delay_min': max(delays) if delays else 0,
        'optimum_min': optimum, 'optimality': optimality,
        'violations': sorted({t for t, _ in s['violations']}),
        'requests_met': s['requests_met'], 'unmet_requests': s['unmet_requests'],
        'custom_request': bool(case.get('custom_request')),
        'latency_s': s['latency_s'], 'wall_s': run.get('wall_s'),
        'tokens': s['tokens_in'] + s['tokens_out'], 'tokens_in': s['tokens_in'], 'tokens_out': s['tokens_out'],
        'llm_calls': len(calls), 'tool_calls': sum(len(c.get('tool_calls') or []) for c in calls),
        'cost_usd': run_cost(run) if calls else 0.0,
        'models': models, 'false_termination': s['false_termination'], 'failure_labels': s['failure_labels'],
        'detection': s['detection'], 'error': run.get('error'),
        'constraints': (run.get('rounds') or [{}])[-1].get('constraints'),
    }


def schedule_frame(case, changes=None):
    """One row per call for the Gantt chart, with the conflicts of that schedule (computed, never assumed)."""
    rows = rows_from_case(case)
    sched = apply_changes(rows, changes or [])
    pairs = find_conflicts(sched)
    partners = {}
    for a, b in pairs:
        partners.setdefault(a, []).append(b)
        partners.setdefault(b, []).append(a)
    out = []
    for r, s in zip(rows, sched):
        out.append({'vessel_id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'],
                    'start': s['eta'], 'end': s['etd'], 'orig_start': r['eta'], 'orig_end': r['etd'],
                    'delay_min': minutes_between(s['eta'], r['eta']),
                    'in_conflict': r['vessel_id'] in partners,
                    'conflicts_with': ', '.join(sorted(partners.get(r['vessel_id'], [])))})
    return out, sorted(pairs)


# ---- live runs (Live Mode) -----------------------------------------------------------------------------------
def api_key_available():
    return bool(os.environ.get('DEEPSEEK_API_KEY'))


@dataclass
class LiveJob:
    """One live execution in a background thread. `trace` is the runner's own list of call records: the LLM
    wrapper keeps a reference to it, so the page shows exactly what the runner logs, while it grows."""
    config_key: str
    case: dict
    seed: int
    trace: list = field(default_factory=list)
    run: dict = None
    error: str = None
    started: float = field(default_factory=time.time)
    finished: float = None
    saved_to: str = None

    @property
    def done(self):
        return self.finished is not None


def _traced_llm(job):
    from llm import LLM

    class TracedLLM(LLM):
        def call(self, sender, system, messages, trace, *a, **k):
            job.trace = trace
            return super().call(sender, system, messages, trace, *a, **k)

        def call_tools(self, sender, system, messages, trace, *a, **k):
            job.trace = trace
            return super().call_tools(sender, system, messages, trace, *a, **k)

    return TracedLLM(MODEL, os.environ.get('DEMO_BASE_URL', 'https://api.deepseek.com'), TEMPERATURE,
                     max_tokens=8192, max_workers=4)


def start_live(config_key, case, seed=11, llm_factory=None):
    """Run one configuration on one case in a thread. Code-only configurations make no API call."""
    if config_key not in CONFIGS:
        raise ValueError(f'Unknown configuration {config_key}.')
    if case['set'] not in CONFIGS[config_key]['sets']:
        raise ValueError(f"{CONFIGS[config_key]['label']} is not implemented for the {case['set']} set.")
    family = CONFIGS[config_key]['family']
    if family == 'llm' and not api_key_available() and llm_factory is None:
        raise RuntimeError('No DEEPSEEK_API_KEY in the environment: Live Mode for LLM systems is off. '
                           'Use the saved runs, or restart the demo and paste the key when asked.')
    job = LiveJob(config_key, case, seed)

    def work():
        try:
            llm = None
            if family == 'llm':
                llm = (llm_factory or _traced_llm)(job)
            runner = _runner(config_key)
            rows = rows_from_case(case)
            if config_key == 'mip_requests':
                run = runner(rows, llm, case['case_id'], seed, expected=case.get('expected'))
            else:
                run = runner(rows, llm, case['case_id'], seed, requests=case.get('requests'))
            run.update(condition=config_key, seed=seed, case_id=case['case_id'], live=True,
                       demo_case=case if case.get('edited') or case.get('custom_request') else None)
            job.run = run
            job.trace = run.get('calls') or job.trace
            LIVE_DIR.mkdir(exist_ok=True)
            f = LIVE_DIR / f"{case['case_id']}_{config_key}_{time.strftime('%Y%m%d_%H%M%S')}_web.json"
            f.write_text(json.dumps(run, indent=1, ensure_ascii=False, default=str))
            job.saved_to = f.relative_to(REPO).as_posix() if REPO in f.parents else str(f)
        except Exception as exc:  # shown on the page; nothing is invented in its place
            job.error = f'{type(exc).__name__}: {exc}'
        finally:
            job.finished = time.time()

    threading.Thread(target=work, daemon=True).start()
    return job


# ---- historical results (paper) ----------------------------------------------------------------------------------
def parse_markdown_tables(text):
    """The tables of report.md (written by final_report.py) as {section heading: [rows as dicts]}."""
    tables, heading, lines = {}, None, text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('#'):
            heading = line.lstrip('#').strip()
        if line.startswith('|') and i + 1 < len(lines) and re.match(r'^\|[-| :]+\|$', lines[i + 1].strip()):
            header = [h.strip() for h in line.strip('|').split('|')]
            rows, i = [], i + 2
            while i < len(lines) and lines[i].startswith('|'):
                cells = [c.strip() for c in lines[i].strip('|').split('|')]
                rows.append(dict(zip(header, cells)))
                i += 1
            name, n = heading, 2
            while name in tables:
                name, n = f'{heading} ({n})', n + 1
            tables[name] = rows
            continue
        i += 1
    return tables


def mean_sd(cell):
    """'52.0 ± 3.5' -> (52.0, 3.5); 'n/a' -> (None, None)."""
    m = re.match(r'^\s*([-+\d.,]+)\s*(?:±\s*([\d.,]+))?', cell or '')
    if not m:
        return None, None
    num = lambda s: float(s.replace(',', '')) if s else None
    return num(m.group(1)), num(m.group(2))


def load_results():
    report = RESULTS_REPORT / 'report.md'
    if not report.exists():
        raise FileNotFoundError(f'{report.relative_to(REPO)} is missing: run `python final_report.py` in M6_multi_agent.')
    return parse_markdown_tables(report.read_text(encoding='utf-8'))


def model_prices():
    return PRICES
