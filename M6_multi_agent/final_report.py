"""Final report (M7, after the M5 feedback): every condition on both case sets, scored from the saved runs.

    python final_report.py            # writes results/report/final/report.md and per_condition.csv

No API key is needed. The case is the unit of analysis: each comparison pairs the seed average per case;
McNemar uses the majority over seeds. Holm adjusts within each family of comparisons.
"""
import csv
import json
import random
import statistics
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from report import bootstrap_ci, holm, mcnemar, signed_rank
from score import score_run

HERE = Path(__file__).parent
SEEDS = [11, 23, 47]
PRICES = {'deepseek-flash': (0.15, 0.60), 'deepseek-v4-pro': (0.66, 1.98)}  # USD per 1M, off-peak list price
SETS = {'main': HERE / 'golden_set' / 'golden_set.json', 'language': HERE / 'golden_set' / 'language_set.json'}

# key: (set, runs folder, condition folder, label)
SOURCES = {
    # main set (50 cases)
    'main/do_nothing': ('main', 'results', 'do_nothing', 'Do-nothing'),
    'main/fcfs': ('main', 'results', 'fcfs', 'FCFS (no LLM)'),
    'main/mip': ('main', 'results_tools_main', 'mip', 'MIP optimum (no LLM)'),
    'main/single': ('main', 'results', 'single', 'LLM only: single agent'),
    'main/multi': ('main', 'results', 'multi', 'LLM only: multi-agent'),
    'main/single_tools': ('main', 'results_tools_main', 'single_tools', 'Single agent + tools'),
    'main/multi_tools': ('main', 'results_tools_main', 'multi_tools', 'Multi-agent + tools'),
    'main/abl_conflict_tool': ('main', 'results_tools_main', 'multi_tools_no_conflict_tool', 'MA+T without conflict tool'),
    'main/abl_check_tool': ('main', 'results_tools_main', 'multi_tools_no_check_tool', 'MA+T without check tool'),
    'main/abl_solver_tools': ('main', 'results_tools_main', 'multi_tools_no_solver_tools', 'MA+T without solver tools'),
    'main/abl_detection_agent': ('main', 'results_tools_main', 'multi_tools_no_detection_agent', 'MA+T without Detection agent'),
    'main/abl_coordinator': ('main', 'results_tools_main', 'multi_tools_no_coordinator', 'MA+T without Coordinator'),
    'main/single_pro': ('main', 'results_pro', 'single', 'LLM only: single agent, pro'),
    'main/multi_pro': ('main', 'results_pro', 'multi', 'LLM only: multi-agent, pro'),
    'main/multi_detection_code': ('main', 'results_code_detection', 'multi_code_detection', 'LLM only MA, Detection by code'),
    'main/multi_detection_thinking': ('main', 'results_detection_reasoner', 'multi_role_swap', 'LLM only MA, Detection thinking'),
    'main/multi_detection_pro': ('main', 'results_detection_pro', 'multi_role_swap', 'LLM only MA, Detection pro'),
    # language set (18 cases)
    'language/do_nothing': ('language', 'results_tools_language', 'do_nothing', 'Do-nothing'),
    'language/fcfs': ('language', 'results_tools_language', 'fcfs', 'FCFS (no LLM)'),
    'language/mip': ('language', 'results_tools_language', 'mip', 'MIP optimum (no LLM, no text)'),
    'language/mip_requests': ('language', 'results_tools_language', 'mip_requests', 'MIP given the expected constraints (oracle)'),
    'language/single': ('language', 'results_tools_language', 'single', 'LLM only: single agent'),
    'language/single_tools': ('language', 'results_tools_language', 'single_tools', 'Single agent + tools'),
    'language/multi_tools': ('language', 'results_tools_language', 'multi_tools', 'Multi-agent + tools'),
    'language/abl_conflict_tool': ('language', 'results_tools_language', 'multi_tools_no_conflict_tool', 'MA+T without conflict tool'),
    'language/abl_check_tool': ('language', 'results_tools_language', 'multi_tools_no_check_tool', 'MA+T without check tool'),
    'language/abl_solver_tools': ('language', 'results_tools_language', 'multi_tools_no_solver_tools', 'MA+T without solver tools'),
    'language/abl_detection_agent': ('language', 'results_tools_language', 'multi_tools_no_detection_agent', 'MA+T without Detection agent'),
    'language/abl_berth_agent': ('language', 'results_tools_language', 'multi_tools_no_berth_agent', 'MA+T without Berth (terminal) agent'),
    'language/abl_vessel_agent': ('language', 'results_tools_language', 'multi_tools_no_vessel_agent', 'MA+T without Vessel agent'),
    'language/abl_coordinator': ('language', 'results_tools_language', 'multi_tools_no_coordinator', 'MA+T without Coordinator'),
    'language/negotiators_pro': ('language', 'results_tools_negotiators_pro', 'multi_tools_role_swap', 'MA+T, Berth and Vessel on pro'),
    'language/single_tools_pro': ('language', 'results_tools_pro_language', 'single_tools', 'Single agent + tools, pro'),
    'language/multi_tools_pro': ('language', 'results_tools_pro_language', 'multi_tools', 'Multi-agent + tools, pro'),
}

COMPARISONS = {
    'Research questions': [
        ('main/single', 'main/multi'),
        ('main/single', 'main/single_tools'),
        ('main/multi', 'main/multi_tools'),
        ('main/single_tools', 'main/multi_tools'),
        ('language/single', 'language/single_tools'),
        ('language/single_tools', 'language/multi_tools'),
    ],
    'Ablations (each against the full multi-agent system with tools)': [
        ('main/multi_tools', k) for k in SOURCES if k.startswith('main/abl_')] + [
        ('language/multi_tools', k) for k in SOURCES if k.startswith('language/abl_')] + [
        ('language/multi_tools', 'language/negotiators_pro')],
    'Second model': [
        ('main/single', 'main/single_pro'),
        ('main/multi', 'main/multi_pro'),
        ('language/single_tools', 'language/single_tools_pro'),
        ('language/multi_tools', 'language/multi_tools_pro'),
    ],
}

LABELS = ['missed_conflict', 'false_alarm', 'invalid_earlier_eta', 'invalid_duration', 'invalid_other',
          'unresolved_original', 'new_conflict', 'moved_without_conflict', 'request_not_met', 'false_termination',
          'agent_failure', 'above_optimal_delay']


def cost(run):
    total = 0.0
    for call in run.get('calls') or []:
        price_in, price_out = PRICES.get(call.get('model_returned'), PRICES['deepseek-flash'])
        total += (call.get('tokens_in', 0) * price_in + call.get('tokens_out', 0) * price_out) / 1e6
    return total


def load():
    golden = {name: {c['case_id']: c for c in json.loads(path.read_text())} for name, path in SETS.items()}
    data = {}
    for key, (case_set, folder, condition, _) in SOURCES.items():
        per_seed = defaultdict(list)
        for seed in SEEDS:
            for path in sorted((HERE / folder / 'runs' / condition / f'seed{seed}').glob('*.json')):
                run = json.loads(path.read_text())
                s = score_run(golden[case_set][run['case_id']], run)
                s['cost'] = cost(run)
                s['tool_calls'] = sum(len(c.get('tool_calls') or []) for c in run.get('calls') or [])
                s['llm_calls'] = len(run.get('calls') or [])
                per_seed[seed].append(s)
        data[key] = {seed: v for seed, v in per_seed.items() if v}
    return golden, data


def fmt(values, decimals=1):
    values = [v for v in values if v is not None]
    if not values:
        return 'n/a'
    if len(values) == 1:
        return f'{values[0]:,.{decimals}f}'
    return f'{statistics.mean(values):,.{decimals}f} ± {statistics.stdev(values):,.{decimals}f}'


def mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def seed_rows(runs):
    """Metrics of one seed."""
    solved_d = [s['delay_ratio'] for s in runs if s['solved'] and s.get('delay_ratio') is not None]
    lang = [s for s in runs if s.get('requests_met') is not None]
    return {
        'solved': 100 * mean([s['solved'] for s in runs]),
        'valid': 100 * mean([s['valid'] and s['status'] == 'ok' for s in runs]),
        'requests_met': 100 * mean([s['requests_met'] for s in lang]) if lang else None,
        'false_termination': 100 * mean([s['false_termination'] for s in runs]),
        'delay_ratio': statistics.median(solved_d) if solved_d else None,
        'at_optimum': 100 * mean([d <= 1.001 for d in solved_d]) if solved_d else None,
        'tokens': mean([s['tokens_in'] + s['tokens_out'] for s in runs]),
        'llm_calls': mean([s['llm_calls'] for s in runs]),
        'tool_calls': mean([s['tool_calls'] for s in runs]),
        'cost': mean([s['cost'] for s in runs]),
        'latency': mean([s['latency_s'] for s in runs]),
        'failures': sum(s['status'] != 'ok' for s in runs),
        'n': len(runs),
    }


def case_means(per_seed, seeds, fn=lambda s: float(s['solved'])):
    by = defaultdict(list)
    for seed in seeds:
        for s in per_seed.get(seed, []):
            by[s['case_id']].append(fn(s))
    return {k: statistics.mean(v) for k, v in by.items()}


def pass_k(per_seed):
    seeds = sorted(per_seed)
    n = len(seeds)
    counts = [round(v * n) for v in case_means(per_seed, seeds).values()]
    at = statistics.mean(1 - comb(n - c, n) / comb(n, n) for c in counts) if n else None
    hat = statistics.mean(comb(c, n) / comb(n, n) for c in counts) if n else None
    return n, at, hat


def condition_table(data, case_set):
    lines = [f'| Condition | Runs (seeds) | Solved (%) | pass@k | pass^k | Valid (%) | '
             + ('Requests met (%) | ' if case_set == 'language' else '')
             + 'False termination (%) | Delay / optimum, median (solved) | Solved at optimum delay (%) | Tokens per case | LLM calls | Tool calls | '
               'USD per case | Latency (s) | Agent failures |',
             '|' + '---|' * (15 if case_set == 'language' else 14)]
    rows = []
    for key, (s_set, _, _, label) in SOURCES.items():
        if s_set != case_set or not data[key]:
            continue
        per = [seed_rows(v) for _, v in sorted(data[key].items())]
        n, at, hat = pass_k(data[key])
        cells = [label, f'{sum(p["n"] for p in per)} ({n})', fmt([p['solved'] for p in per]),
                 f'{at:.3f}', f'{hat:.3f}', fmt([p['valid'] for p in per])]
        if case_set == 'language':
            cells.append(fmt([p['requests_met'] for p in per]))
        cells += [fmt([p['false_termination'] for p in per]), fmt([p['delay_ratio'] for p in per], 3),
                  fmt([p['at_optimum'] for p in per]),
                  fmt([p['tokens'] for p in per], 0), fmt([p['llm_calls'] for p in per]),
                  fmt([p['tool_calls'] for p in per]), fmt([p['cost'] for p in per], 5),
                  fmt([p['latency'] for p in per]), str(sum(p['failures'] for p in per))]
        lines.append('| ' + ' | '.join(cells) + ' |')
        rows.append({'set': case_set, 'key': key, 'label': label, 'runs': sum(p['n'] for p in per), 'seeds': n,
                     'solved_mean': statistics.mean(p['solved'] for p in per),
                     'solved_sd': statistics.stdev(p['solved'] for p in per) if n > 1 else 0.0,
                     'pass_at_k': at, 'pass_hat_k': hat,
                     'tokens': statistics.mean(p['tokens'] for p in per),
                     'cost': statistics.mean(p['cost'] for p in per),
                     'latency': statistics.mean(p['latency'] for p in per)})
    return lines, rows


def comparisons(data, rng):
    lines = []
    for family, pairs in COMPARISONS.items():
        results = []
        for a, b in pairs:
            if not data[a] or not data[b]:
                continue
            seeds = sorted(set(data[a]) & set(data[b]))
            old, new = case_means(data[a], seeds), case_means(data[b], seeds)
            cases = sorted(set(old) & set(new))
            old, new = {k: old[k] for k in cases}, {k: new[k] for k in cases}
            diffs = [new[k] - old[k] for k in cases]
            low, high = bootstrap_ci(diffs, rng)
            p, effect = mcnemar(old, new)
            tok = lambda s: s['tokens_in'] + s['tokens_out']
            old_t, new_t = case_means(data[a], seeds, tok), case_means(data[b], seeds, tok)
            p_t, eff_t = signed_rank({k: old_t[k] for k in cases}, {k: new_t[k] for k in cases})
            results.append((a, b, len(cases), seeds, statistics.mean(diffs), low, high, p, effect,
                            statistics.mean(new_t[k] - old_t[k] for k in cases), p_t, eff_t))
        if not results:
            continue
        adjusted = holm([r[7] for r in results])
        lines += ['', f'### {family}', '',
                  '| A | B | Cases | Seeds | Δ solved (B − A) | 95% CI | McNemar p | Holm p | Gained / lost | '
                  'Δ tokens per case | Wilcoxon p | Effect |', '|' + '---|' * 12]
        for r, p_holm in zip(results, adjusted):
            a, b, n, seeds, d, low, high, p, effect, dt, p_t, eff_t = r
            lines.append(f'| {SOURCES[a][3]} ({SOURCES[a][0]}) | {SOURCES[b][3]} | {n} | {",".join(map(str, seeds))} | '
                         f'{d:+.3f} | [{low:+.3f}, {high:+.3f}] | {p:.4f} | {p_holm:.4f} | {effect} | {dt:+,.0f} | '
                         f'{p_t:.4f} | {eff_t} |')
    return lines


def error_table(data, case_set):
    keys = [k for k in SOURCES if SOURCES[k][0] == case_set and data[k] and 'abl_' not in k]
    lines = ['| Label | ' + ' | '.join(SOURCES[k][3] for k in keys) + ' |', '|' + '---|' * (len(keys) + 1)]
    for label in LABELS:
        counts = [sum(label in s['failure_labels'] for v in data[k].values() for s in v) for k in keys]
        if any(counts):
            lines.append(f'| {label} | ' + ' | '.join(str(c) for c in counts) + ' |')
    lines.append('| runs | ' + ' | '.join(str(sum(len(v) for v in data[k].values())) for k in keys) + ' |')
    return lines


def by_kind(data):
    kinds = ['urgent', 'not_ready', 'clash', 'earlier', 'injection', 'berth']
    keys = [k for k in SOURCES if SOURCES[k][0] == 'language' and data[k]]
    lines = ['| Condition | ' + ' | '.join(kinds) + ' |', '|' + '---|' * (len(kinds) + 1)]
    for k in keys:
        cells = []
        for kind in kinds:
            vals = [s['solved'] for v in data[k].values() for s in v if s.get('kind') == kind]
            cells.append(f'{100 * statistics.mean(vals):.0f}% ({len(vals)})' if vals else 'n/a')
        lines.append(f'| {SOURCES[k][3]} | ' + ' | '.join(cells) + ' |')
    return lines


def tool_use(data):
    lines = ['| Condition | Set | Tool calls per run, by tool |', '|---|---|---|']
    for k in SOURCES:
        if not data[k] or 'tools' not in SOURCES[k][2] and 'abl_' not in k and 'negotiators' not in k:
            continue
        counter, n = Counter(), 0
        folder, condition = SOURCES[k][1], SOURCES[k][2]
        for seed in data[k]:
            for path in (HERE / folder / 'runs' / condition / f'seed{seed}').glob('*.json'):
                run = json.loads(path.read_text())
                n += 1
                for call in run.get('calls') or []:
                    counter.update(t['name'] for t in call.get('tool_calls') or [])
        if counter:
            lines.append(f'| {SOURCES[k][3]} | {SOURCES[k][0]} | '
                         + ', '.join(f'{name} {c / n:.2f}' for name, c in counter.most_common()) + ' |')
    return lines


def spend(data):
    total = defaultdict(float)
    for k, per in data.items():
        total[SOURCES[k][1]] += sum(s['cost'] for v in per.values() for s in v)
    return ['| Runs folder | USD at list price |', '|---|---|'] + \
        [f'| {f} | {c:.2f} |' for f, c in sorted(total.items())] + [f'| **Total** | **{sum(total.values()):.2f}** |']


def main():
    golden, data = load()
    rng = random.Random(2026)
    lines = ['# Final report: tools, language requests, ablations and models', '',
             'Main set: 50 cases (golden_set.json). Language set: 18 real schedules with free-text requests '
             '(language_set.json). Seeds 11, 23, 47 unless noted. Mean ± sample SD across seeds. '
             'pass@k / pass^k use the k seeds the condition has. Cost: off-peak list price of the model that answered '
             'each call (flash 0.15 / 0.60, pro 0.66 / 1.98 USD per 1M input / output tokens, no cache discount).', '']
    all_rows = []
    for case_set in ('main', 'language'):
        table, rows = condition_table(data, case_set)
        all_rows += rows
        lines += [f'## Conditions, {case_set} set', ''] + table + ['']
    lines += ['## Language set: solved by request kind (runs in brackets)', ''] + by_kind(data) + ['']
    lines += ['## Paired comparisons', '',
              'Solved: seed average per case, paired bootstrap 95% CI (10,000 resamples); exact McNemar on the '
              'majority over seeds; Holm within each family. Tokens: Wilcoxon signed-rank, rank-biserial effect.']
    lines += comparisons(data, rng) + ['']
    for case_set in ('main', 'language'):
        lines += [f'## Error labels, {case_set} set (runs with the label)', ''] + error_table(data, case_set) + ['']
    lines += ['## Tool use', ''] + tool_use(data) + ['']
    lines += ['## Spend', ''] + spend(data) + ['']

    out = HERE / 'results' / 'report' / 'final'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    with open(out / 'per_condition.csv', 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
