"""Score every saved trajectory and write separate M5 and M6 reports. No API calls.

    python report.py                  # results/report/M5 and results/report/M6
    python report.py --milestone M5   # only M5
"""
import argparse
import csv
import json
import random
import statistics
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from scipy.stats import binomtest, wilcoxon

from berth_core import modules_as_set, parse_time, rows_from_case
from score import score_proposal, score_run

HERE = Path(__file__).parent
ORDER = ['do_nothing', 'fcfs', 'single', 'multi']
NAMES = {'do_nothing': 'Do-nothing', 'fcfs': 'Non-agent (FCFS)', 'single': 'Single agent', 'multi': 'Multi-agent'}
COLORS = {'do_nothing': '#2a78d6', 'fcfs': '#eb6834', 'single': '#1baf7a', 'multi': '#eda100'}
BOOTSTRAP = 10000
# Official deepseek-flash list price, off-peak, USD per 1M tokens (api-docs.deepseek.com, checked 22 Nov 2026).
# Cache hits cost less, so these give an upper bound.
LIST_PRICE_IN, LIST_PRICE_OUT = 0.15, 0.60
# Amount billed per run day, from the DeepSeek usage page; each day includes a 3-run trial.
BILLED = {'single': '0.13 (2 Nov 2026)', 'multi': '0.40 (7 Nov 2026)'}


def ratio(a, b):
    return a / b if b else None


def mean_of(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def seed_metrics(scores, price_in, price_out):
    """All metrics for one condition and one seed, over all its cases."""
    conflict = [s for s in scores if s['initial_conflicts']]
    negative = [s for s in scores if not s['initial_conflicts']]
    initial = sum(s['initial_conflicts'] for s in scores)
    moved = sum(s['moved_vessels'] for s in scores)
    tp = sum(s['detection']['tp'] for s in scores)
    fp = sum(s['detection']['fp'] for s in scores)
    fn = sum(s['detection']['fn'] for s in scores)
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    tokens = sum(s['tokens_in'] + s['tokens_out'] for s in scores)
    cost = (sum(s['tokens_in'] for s in scores) * price_in + sum(s['tokens_out'] for s in scores) * price_out) / 1e6
    solved = sum(s['solved'] for s in scores)
    real = [s for s in scores if s['provenance'] == 'real']
    real_initial = sum(s['initial_conflicts'] for s in real)
    solved_conflict = [s for s in conflict if s['solved'] and s['optimal_delay_min'] is not None]
    rtp = sum(s['detection']['tp'] for s in real)
    rfp = sum(s['detection']['fp'] for s in real)
    rfn = sum(s['detection']['fn'] for s in real)
    return {
        'solved_pct': 100 * solved / len(scores),
        'solved_conflict_pct': 100 * ratio(sum(s['solved'] for s in conflict), len(conflict)) if conflict else None,
        'correct_negative_pct': 100 * ratio(sum(s['solved'] for s in negative), len(negative)) if negative else None,
        'crr_pct': 100 * ratio(initial - sum(s['remaining_conflicts'] for s in scores), initial) if initial else None,
        'strict_crr_pct': 100 * ratio(initial - sum(s['strict_remaining'] for s in scores), initial) if initial else None,
        'crr_real_pct': 100 * ratio(real_initial - sum(s['remaining_conflicts'] for s in real), real_initial) if real_initial else None,
        'strict_crr_real_pct': 100 * ratio(real_initial - sum(s['strict_remaining'] for s in real), real_initial) if real_initial else None,
        'remaining_conflicts': sum(s['remaining_conflicts'] for s in scores),
        'remaining_real': sum(s['remaining_conflicts'] for s in real),
        'new_conflicts': sum(s['new_conflicts'] for s in scores),
        'valid_pct': 100 * sum(s['valid'] and s['status'] == 'ok' for s in scores) / len(scores),
        'aad_min': ratio(sum(s['added_delay_min'] for s in scores), sum(s['delayed_vessels'] for s in scores)),
        'total_delay_h': sum(s['added_delay_min'] for s in scores) / 60,
        'deviation_min': ratio(sum(s['abs_deviation_sum_min'] for s in scores), sum(s['vessels'] for s in scores)),
        # Total over total: a mean of per-case ratios explodes when a case's optimum is 1 minute.
        'delay_ratio': ratio(sum(s['total_delay_min'] for s in solved_conflict),
                             sum(s['optimal_delay_min'] for s in solved_conflict)),
        'delay_ratio_median': statistics.median([s['delay_ratio'] for s in solved_conflict if s['delay_ratio'] is not None])
                              if solved_conflict else None,
        'detection_precision': precision,
        'detection_recall': recall,
        'detection_f1': 2 * precision * recall / (precision + recall) if precision and recall else 0.0,
        'detection_precision_real': ratio(rtp, rtp + rfp),
        'detection_recall_real': ratio(rtp, rtp + rfn),
        'criteria_passed': statistics.mean(s['criteria_passed'] for s in scores),
        'rounds': statistics.mean(s['rounds'] for s in scores),
        'llm_calls': statistics.mean(s['llm_calls'] for s in scores),
        'rounds_to_solved': mean_of([s['rounds_to_solved'] for s in scores]),
        'false_termination_pct': 100 * sum(s['false_termination'] for s in scores) / len(scores),
        'parse_retries': statistics.mean(s['parse_retries'] for s in scores),
        'latency_s': statistics.mean(s['latency_s'] for s in scores),
        'tokens_per_case': tokens / len(scores),
        'cost_usd_per_case': cost / len(scores),
        'cost_usd_total': cost,
        'solved_per_1k_tokens': solved / (tokens / 1000) if tokens else None,
    }


# (key, label, unit, decimals)
QUALITY = [
    ('solved_pct', 'Solved cases: valid and conflict-free', '%', 1),
    ('solved_conflict_pct', 'Solved, cases with conflicts', '%', 1),
    ('correct_negative_pct', 'Solved, cases without conflicts', '%', 1),
    ('crr_pct', 'CRR, schedule as proposed', '%', 1),
    ('strict_crr_pct', 'CRR, invalid proposals rejected', '%', 1),
    ('crr_real_pct', 'CRR, as proposed, real cases only', '%', 1),
    ('strict_crr_real_pct', 'CRR, invalid rejected, real cases only', '%', 1),
    ('remaining_conflicts', 'Remaining conflicts (total)', 'pairs', 1),
    ('remaining_real', 'Remaining conflicts, real cases only', 'pairs', 1),
    ('new_conflicts', 'New conflicts (total)', 'pairs', 1),
    ('valid_pct', 'Runs with no constraint violation', '%', 1),
    ('aad_min', 'Average added delay per delayed vessel (AAD)', 'min', 1),
    ('total_delay_h', 'Total added delay (later starts only)', 'h', 1),
    ('deviation_min', 'Schedule deviation', 'min', 1),
    ('delay_ratio', 'Total delay / total optimal delay, solved cases', 'ratio', 2),
    ('delay_ratio_median', 'Median per-case delay / optimal, solved cases', 'ratio', 2),
    ('detection_precision', 'Detection precision', '', 3),
    ('detection_recall', 'Detection recall', '', 3),
    ('detection_f1', 'Detection F1', '', 3),
    ('detection_precision_real', 'Detection precision, real cases', '', 3),
    ('detection_recall_real', 'Detection recall, real cases', '', 3),
    ('criteria_passed', 'Success criteria passed (of 10)', '', 2),
]
PROCESS = [
    ('rounds', 'Rescheduling attempts per case', '', 2),
    ('llm_calls', 'LLM calls per case', '', 2),
    ('rounds_to_solved', 'Attempts until first solved proposal', '', 2),
    ('false_termination_pct', 'False termination (claimed done, not solved)', '%', 1),
    ('parse_retries', 'Invalid replies retried per case', '', 3),
]
COST = [
    ('latency_s', 'Latency per case', 's', 4),
    ('tokens_per_case', 'Tokens per case', '', 0),
    ('cost_usd_per_case', 'Cost per case at list price, no cache', 'USD', 5),
    ('cost_usd_total', 'Cost of one full pass of the golden set', 'USD', 4),
    ('solved_per_1k_tokens', 'Solved cases per 1K tokens', '', 3),
]


def spread(per_seed, key, decimals):
    values = [m[key] for m in per_seed if m[key] is not None]
    if not values:
        return 'n/a'
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return (f'{statistics.mean(values):,.{decimals}f} ± {sd:,.{decimals}f} '
            f'[{min(values):,.{decimals}f}–{max(values):,.{decimals}f}]')


def metric_table(rows, conditions, by_condition):
    header = ['Metric'] + [NAMES[c] for c in conditions]
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    for key, label, unit, decimals in rows:
        name = f'{label} ({unit})' if unit else label
        lines.append('| ' + ' | '.join([name] + [spread(by_condition[c], key, decimals) for c in conditions]) + ' |')
    return '\n'.join(lines)


def holm(pvalues):
    """Holm step-down adjustment, returned in the input order."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * len(pvalues), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def bootstrap_ci(diffs, rng):
    n = len(diffs)
    means = sorted(statistics.mean(rng.choices(diffs, k=n)) for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP)]


def mcnemar(single, multi):
    """Exact McNemar test on majority-over-seeds success per case."""
    gain = sum(1 for k in single if multi[k] >= 0.5 > single[k])
    loss = sum(1 for k in single if single[k] >= 0.5 > multi[k])
    p = binomtest(min(gain, loss), gain + loss, 0.5).pvalue if gain + loss else 1.0
    odds = f'{gain / loss:.2f}' if loss else 'inf'
    return p, f'{gain} gained / {loss} lost, OR {odds}'


def signed_rank(single, multi):
    """Wilcoxon signed-rank test with the matched-pairs rank-biserial correlation as effect size."""
    diffs = [multi[k] - single[k] for k in single if multi[k] != single[k]]
    if not diffs:
        return 1.0, 'r = 0'
    ranked = sorted(range(len(diffs)), key=lambda i: abs(diffs[i]))
    ranks, i = [0.0] * len(diffs), 0
    while i < len(ranked):
        j = i
        while j + 1 < len(ranked) and abs(diffs[ranked[j + 1]]) == abs(diffs[ranked[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[ranked[k]] = (i + j) / 2 + 1
        i = j + 1
    plus = sum(r for r, d in zip(ranks, diffs) if d > 0)
    minus = sum(r for r, d in zip(ranks, diffs) if d < 0)
    return wilcoxon(diffs).pvalue, f'r = {(plus - minus) / (plus + minus):.2f}'


def case_values(scores, seeds, condition, fn, keep=lambda s: True):
    """Seed average per case, so the case is the unit of analysis."""
    by = defaultdict(list)
    for seed in seeds:
        for s in scores[condition].get(seed, []):
            if keep(s):
                by[s['case_id']].append(fn(s))
    return {case: statistics.mean(v) for case, v in by.items()}


def paired_section(scores, seeds):
    if not {'single', 'multi'} <= set(scores):
        return 'Needs the single and multi runs.'
    rng = random.Random(2026)
    solved = lambda s: float(s['solved'])
    conflict = lambda s: s['initial_conflicts'] > 0
    real_conflict = lambda s: s['initial_conflicts'] > 0 and s['provenance'] == 'real'
    primary = [
        ('Solved (0/1), all cases', solved, lambda s: True, 'McNemar'),
        ('Remaining conflicts after rejection, conflict cases', lambda s: float(s['strict_remaining']), conflict, 'Wilcoxon'),
        ('Tokens per case', lambda s: float(s['tokens_in'] + s['tokens_out']), lambda s: True, 'Wilcoxon'),
        ('Latency per case (s)', lambda s: s['latency_s'], lambda s: True, 'Wilcoxon'),
    ]
    exploratory = [
        ('Solved, conflict cases', solved, conflict, 'McNemar'),
        ('Solved, real conflict cases', solved, real_conflict, 'McNemar'),
        ('Solved, cases without conflicts', solved, lambda s: s['initial_conflicts'] == 0, 'McNemar'),
        ('Solved, without case R35 (near-duplicate of R36)', solved, lambda s: s['case_id'] != 'R35', 'McNemar'),
        ('Remaining conflicts after rejection, real conflict cases', lambda s: float(s['strict_remaining']), real_conflict, 'Wilcoxon'),
        ('Remaining conflicts as proposed, real conflict cases', lambda s: float(s['remaining_conflicts']), real_conflict, 'Wilcoxon'),
    ]

    def run(tests):
        rows = []
        for name, fn, keep, test in tests:
            single = case_values(scores, seeds, 'single', fn, keep)
            multi = case_values(scores, seeds, 'multi', fn, keep)
            diffs = [multi[k] - single[k] for k in single]
            low, high = bootstrap_ci(diffs, rng)
            p, effect = mcnemar(single, multi) if test == 'McNemar' else signed_rank(single, multi)
            rows.append([name, len(diffs), statistics.mean(diffs), low, high, test, p, effect])
        return rows

    head = '| Multi-agent minus single agent | Cases | Mean difference | Bootstrap 95% CI | Test | p | {} | Effect size |\n|---|---|---|---|---|---|---|---|'
    rows = run(primary)
    for row, adjusted in zip(rows, holm([r[6] for r in rows])):
        row.append(f'{adjusted:.4f}')
    lines = ['Each case is averaged over seeds first, so the unit of analysis is the case. McNemar uses the majority over '
             'seeds as the per-case outcome. The four primary tests are Holm-adjusted together.', '', head.format('Holm p')]
    fmt = lambda r: f'| {r[0]} | {r[1]} | {r[2]:,.3f} | [{r[3]:,.3f}, {r[4]:,.3f}] | {r[5]} | {r[6]:.4f} | {r[8]} | {r[7]} |'
    lines += [fmt(r) for r in rows]
    lines += ['', '**Exploratory subsets** (chosen after the M5 results were seen; not adjusted):', '', head.format('Adjusted')]
    lines += [fmt(r + ['n/a']) for r in run(exploratory)]

    by = {c: {(s['case_id'], seed): s for seed in seeds for s in scores[c].get(seed, [])} for c in ('single', 'multi')}
    matched = [(by['single'][k], by['multi'][k]) for k in by['single']
               if by['single'][k]['solved'] and by['multi'][k]['solved'] and by['single'][k]['initial_conflicts']]
    if matched:
        a = statistics.mean(x['total_delay_min'] for x, _ in matched)
        b = statistics.mean(y['total_delay_min'] for _, y in matched)
        lines.append(f'\nDelay on the {len(matched)} case-seed pairs with conflicts that both systems solved: single {a:,.1f} min, '
                     f'multi {b:,.1f} min per case. This is the fair delay comparison, because each system solved different cases.')
    return '\n'.join(lines)


def pass_section(scores, seeds, conditions):
    """pass@k: at least one of k runs succeeds; pass^k: all k runs succeed (unbiased estimates)."""
    n = len(seeds)
    lines = ['| Condition | ' + ' | '.join(f'pass@{k}' for k in range(1, n + 1)) + ' | '
             + ' | '.join(f'pass^{k}' for k in range(2, n + 1)) + ' |',
             '|' + '---|' * (2 * n)]
    for c in conditions:
        wins = case_values(scores, seeds, c, lambda s: float(s['solved']))
        counts = [round(v * n) for v in wins.values()]
        at = [statistics.mean(1 - comb(n - s, k) / comb(n, k) for s in counts) for k in range(1, n + 1)]
        hat = [statistics.mean(comb(s, k) / comb(n, k) for s in counts) for k in range(2, n + 1)]
        lines.append(f'| {NAMES[c]} | ' + ' | '.join(f'{v:.3f}' for v in at + hat) + ' |')
    return '\n'.join(lines)


def ablation_section(scores, raw_runs, seeds):
    """Limit of one proposal, replayed exactly from the logs: later rounds cannot change the first proposal."""
    solved_first = {}
    for c in ('single', 'multi'):
        for seed in seeds:
            for s in scores[c].get(seed, []):
                solved_first[c, seed, s['case_id']] = (s['solved_by_round'][0] if s['solved_by_round'] else False, s['solved'])
    lines = ['| Variant | Solved (%) | Change (points) | Tokens per case | Change (%) |', '|---|---|---|---|---|']
    for c in ('single', 'multi'):
        rows = {'full': ([], []), 'one': ([], [])}
        for seed in seeds:
            runs = [r for r in raw_runs[c] if r['seed'] == seed]
            if not runs:
                continue
            rows['full'][0].append(100 * statistics.mean(solved_first[c, seed, r['case_id']][1] for r in runs))
            rows['one'][0].append(100 * statistics.mean(solved_first[c, seed, r['case_id']][0] for r in runs))
            rows['full'][1].append(statistics.mean(sum(x['tokens_in'] + x['tokens_out'] for x in r['calls']) for r in runs))
            rows['one'][1].append(statistics.mean(sum(x['tokens_in'] + x['tokens_out'] for x in r['calls'] if x['round'] <= 1)
                                                  for r in runs))
        if not rows['full'][0]:
            continue
        sd = lambda v: statistics.stdev(v) if len(v) > 1 else 0.0
        full_s, full_t = statistics.mean(rows['full'][0]), statistics.mean(rows['full'][1])
        one_s, one_t = statistics.mean(rows['one'][0]), statistics.mean(rows['one'][1])
        lines.append(f'| {NAMES[c]}, up to 3 proposals (as run) | {full_s:.1f} ± {sd(rows["full"][0]):.1f} | – | '
                     f'{full_t:,.0f} | – |')
        lines.append(f'| {NAMES[c]}, 1 proposal | {one_s:.1f} ± {sd(rows["one"][0]):.1f} | {one_s - full_s:+.1f} | '
                     f'{one_t:,.0f} | {100 * (one_t - full_t) / full_t:+.0f} |')
    lines.append('\nThe one-proposal variant is read from the saved runs: a run limited to one proposal ends with the '
                 'same first proposal, because later rounds cannot change it. Its tokens are those of the calls up to the '
                 'first proposal.')
    return '\n'.join(lines)


def reply(call):
    raw = call.get('raw') or ''
    try:
        return json.loads(raw[raw.find('{'):raw.rfind('}') + 1])
    except ValueError:
        return {}


def error_section(scores, raw_runs, golden, seeds):
    """Where the multi-agent runs fail, traced through the messages of each role."""
    if not raw_runs.get('multi'):
        return 'Needs the multi run.'
    score_of = {(s['case_id'], seed): s for seed in seeds for s in scores['multi'].get(seed, [])}
    failed = [r for r in raw_runs['multi'] if score_of[r['case_id'], r['seed']]['initial_conflicts']
              and not score_of[r['case_id'], r['seed']]['solved']]
    endings = Counter(r['terminated_by'] for r in failed)
    lines = [f'**How the {len(failed)} unsolved multi-agent runs on cases with conflicts ended:** '
             + ', '.join(f'{k} {v} ({100 * v / len(failed):.0f}%)' for k, v in endings.most_common()) + '.']

    visible = exact = 0
    stopped = [r for r in failed if r['terminated_by'] == 'no_conflicts']
    for r in stopped:
        rows = rows_from_case(golden[r['case_id']])
        want = {(m, x['vessel_id']): (x['eta'], x['etd']) for x in rows for m in modules_as_set(x['modules'])}
        have = {}
        for module in reply(r['calls'][0]).get('timeline') or []:
            for o in module.get('occupancy') or []:
                try:
                    have[int(module['module']), o['vessel_id']] = (parse_time(o['eta']), parse_time(o['etd']))
                except (KeyError, TypeError, ValueError):
                    pass
        exact += have == want
        shown = 0
        for a, b in golden[r['case_id']]['ground_truth']['reference_conflicts']:
            for m in {m for m, v in have if v == a} & {m for m, v in have if v == b}:
                (ea, da), (eb, db) = have[m, a], have[m, b]
                if None not in (ea, da, eb, db) and ea < db and eb < da:
                    shown += 1
                    break
        visible += shown == len(golden[r['case_id']]['ground_truth']['reference_conflicts'])
    if stopped:
        lines.append(f'\n**Berth or Detection?** In {visible} of the {len(stopped)} runs that stopped with no conflicts, every '
                     f'reference conflict was visible in the Berth agent\'s timeline (both vessels under a shared module with '
                     f'overlapping times), and the Berth timeline matched the input exactly in {exact}. The Detection agent '
                     f'returned no conflict in all of them.')

    checks = Counter()
    for r in raw_runs['multi']:
        case = golden[r['case_id']]
        for proposal in r['rounds']:
            said = {x['agent']: reply(x) for x in r['calls'] if x['round'] == proposal['round']}
            if 'coordinator' not in said:
                continue
            s = score_proposal(case, proposal['changes'])
            checks['vessel', bool(said['vessel'].get('objections')), s['valid']] += 1
            checks['detection', bool(said['detection'].get('conflicts')), s['remaining_conflicts'] > 0] += 1
            checks['coordinator', said['coordinator'].get('decision'), s['solved']] += 1
    lines += ['', '**Checks inside each proposal round** (all multi-agent proposals):', '',
              '| Role | Case | Count |', '|---|---|---|',
              f'| Vessel | objected to an invalid proposal | {checks["vessel", True, False]} |',
              f'| Vessel | did not object to an invalid proposal | {checks["vessel", False, False]} |',
              f'| Vessel | objected to a valid proposal (false objection) | {checks["vessel", True, True]} |',
              f'| Vessel | did not object to a valid proposal | {checks["vessel", False, True]} |',
              f'| Detection (re-check) | found conflicts that remained | {checks["detection", True, True]} |',
              f'| Detection (re-check) | missed conflicts that remained | {checks["detection", False, True]} |',
              f'| Detection (re-check) | reported conflicts in a conflict-free proposal | {checks["detection", True, False]} |',
              f'| Coordinator | approved a solved proposal | {checks["coordinator", "approve", True]} |',
              f'| Coordinator | approved an unsolved proposal | {checks["coordinator", "approve", False]} |',
              f'| Coordinator | asked to revise a solved proposal | {checks["coordinator", "revise", True]} |',
              f'| Coordinator | asked to revise an unsolved proposal | {checks["coordinator", "revise", False]} |']
    return '\n'.join(lines)


def examples_section(scores, conditions, seeds):
    """One example run per failure label and condition, to read in the logs (results/runs/<condition>/seed<s>/<case>.json)."""
    labels = sorted({l for c in conditions for seed in seeds for s in scores[c][seed] for l in s['failure_labels']})
    lines = ['| Failure label | ' + ' | '.join(NAMES[c] for c in conditions) + ' |', '|' + '---|' * (len(conditions) + 1)]
    for label in labels:
        cells = []
        for c in conditions:
            hit = next((f'{s["case_id"]} seed {seed}' for seed in seeds for s in sorted(scores[c][seed], key=lambda s: s['case_id'])
                        if label in s['failure_labels']), '–')
            cells.append(hit)
        lines.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def cost_section(raw_runs, conditions):
    """Cost at the official list price, with cache discounts ignored, against the amount actually billed."""
    lines = ['| Condition | Input tokens | Output tokens | Output share of list cost | List cost, all 150 runs (USD) | '
             'List cost per case (USD) | Billed by DeepSeek (USD) |', '|---|---|---|---|---|---|---|']
    for c in conditions:
        if c not in BILLED:
            continue
        tin = sum(x['tokens_in'] for r in raw_runs[c] for x in r['calls'])
        tout = sum(x['tokens_out'] for r in raw_runs[c] for x in r['calls'])
        cost = (tin * LIST_PRICE_IN + tout * LIST_PRICE_OUT) / 1e6
        lines.append(f'| {NAMES[c]} | {tin:,} | {tout:,} | {100 * tout * LIST_PRICE_OUT / 1e6 / cost:.0f}% | {cost:.3f} | '
                     f'{cost / len(raw_runs[c]):.5f} | {BILLED[c]} |')
    lines.append(f'\nList price: deepseek-flash (V4.1-Flash-1017), off-peak, {LIST_PRICE_IN} / {LIST_PRICE_OUT} USD per 1M uncached '
                 f'input / output tokens (cache hits 0.003). Both runs were off-peak; peak hours cost twice as much. '
                 f'Billed amounts are from the DeepSeek usage page for each run day and include a 3-run trial.')
    return '\n'.join(lines)


def trajectory_section(scores, seeds):
    """Share of cases solved if the run had stopped after each round (later rounds carry the last proposal)."""
    lines = ['| Condition | Attempt | Solved (%) | Remaining conflicts |', '|---|---|---|---|']
    curves = {}
    for condition in [c for c in ('single', 'multi') if c in scores]:
        curves[condition] = []
        for k in range(3):
            solved, remaining = [], []
            for seed in seeds:
                runs = scores[condition].get(seed, [])
                solved.append(100 * statistics.mean(
                    (s['solved_by_round'][min(k, len(s['solved_by_round']) - 1)] if s['solved_by_round'] else False)
                    for s in runs))
                remaining.append(sum(
                    (s['remaining_by_round'][min(k, len(s['remaining_by_round']) - 1)] if s['remaining_by_round']
                     else s['initial_conflicts']) for s in runs))
            curves[condition].append((statistics.mean(remaining), statistics.stdev(remaining) if len(remaining) > 1 else 0))
            lines.append(f'| {NAMES[condition]} | {k + 1} | {statistics.mean(solved):.1f} | {statistics.mean(remaining):.1f} |')
    return '\n'.join(lines), curves


def tier_section(scores, conditions, seeds):
    tiers = sorted({s['tier'] for runs in scores.values() for seed in runs for s in runs[seed]})
    lines = ['| Tier (solved %) | ' + ' | '.join(NAMES[c] for c in conditions) + ' |', '|' + '---|' * (len(conditions) + 1)]
    for tier in tiers:
        cells = []
        for c in conditions:
            values = [100 * statistics.mean(s['solved'] for s in scores[c][seed] if s['tier'] == tier) for seed in seeds]
            cells.append(f'{statistics.mean(values):.1f} ± {statistics.stdev(values) if len(values) > 1 else 0:.1f}')
        lines.append(f'| {tier} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def failure_section(scores, conditions, seeds):
    labels = sorted({l for c in conditions for seed in seeds for s in scores[c][seed] for l in s['failure_labels']})
    lines = ['| Failure label (share of runs, %) | ' + ' | '.join(NAMES[c] for c in conditions) + ' |', '|' + '---|' * (len(conditions) + 1)]
    for label in labels:
        cells = []
        for c in conditions:
            runs = [s for seed in seeds for s in scores[c][seed]]
            cells.append(f'{100 * sum(label in s["failure_labels"] for s in runs) / len(runs):.1f}')
        lines.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def agent_section(runs_by_condition):
    """Where the multi-agent system spends its tokens and which role fails."""
    totals = defaultdict(Counter)
    for run in runs_by_condition.get('multi', []):
        for call in run.get('calls', []):
            t = totals[call['agent']]
            t['calls'] += 1
            t['tokens'] += call['tokens_in'] + call['tokens_out']
            t['latency'] += call['latency_s']
            t['retries'] += call['parse_retries']
    if not totals:
        return 'Needs the multi run.'
    lines = ['| Agent | Calls | Tokens | Share of tokens (%) | Total latency (s) | Invalid replies retried |', '|---|---|---|---|---|---|']
    all_tokens = sum(t['tokens'] for t in totals.values()) or 1
    for agent, t in sorted(totals.items(), key=lambda kv: -kv[1]['tokens']):
        lines.append(f'| {agent} | {t["calls"]} | {t["tokens"]:,} | {100 * t["tokens"] / all_tokens:.1f} | {t["latency"]:.1f} | {t["retries"]} |')
    return '\n'.join(lines)


def discrimination_section(scores, conditions, seeds):
    """Module 7: a good task gives weak and strong systems different scores."""
    cases = sorted({s['case_id'] for seed in seeds for s in scores[conditions[0]][seed]})
    agreement = Counter()
    hardest = []
    llm = [c for c in conditions if c in ('single', 'multi')]
    for case in cases:
        rates = {c: statistics.mean(next(s for s in scores[c][seed] if s['case_id'] == case)['solved'] for seed in seeds)
                 for c in conditions}
        if llm:
            values = [rates[c] for c in llm]
            if all(v == 1 for v in values):
                agreement['solved by every LLM condition in every seed'] += 1
            elif all(v == 0 for v in values):
                agreement['failed by every LLM condition in every seed'] += 1
                hardest.append(case)
            else:
                agreement['separates conditions or seeds'] += 1
    lines = [f'- {k}: {v} cases' for k, v in agreement.items()]
    if hardest:
        lines.append(f'- Cases no LLM condition solved: {", ".join(hardest)}')
    return '\n'.join(lines) or 'Needs an LLM condition.'


def figures(out, by_condition, conditions, curves):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                         'axes.edgecolor': '#52514e', 'axes.labelcolor': '#52514e',
                         'xtick.color': '#52514e', 'ytick.color': '#52514e',
                         'figure.facecolor': '#fcfcfb', 'axes.facecolor': '#fcfcfb'})

    def stats(condition, key):
        values = [m[key] or 0 for m in by_condition[condition]]
        return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0

    fig, axis = plt.subplots(figsize=(6, 3.2))
    for i, c in enumerate(conditions):
        mean, sd = stats(c, 'solved_pct')
        axis.bar(i, mean, width=0.5, color=COLORS[c], yerr=sd, capsize=3, error_kw={'ecolor': '#0b0b0b', 'lw': 1})
        axis.text(i, min(mean + sd + 2, 103), f'{mean:.1f}', ha='center', color='#0b0b0b')
    axis.set_xticks(range(len(conditions)), [NAMES[c] for c in conditions])
    axis.set_ylabel('Solved cases (%)')
    axis.set_ylim(0, 110)
    axis.grid(axis='y', color='#e8e7e2', lw=0.8)
    axis.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(out / 'fig_solved_by_condition.png', dpi=200)
    plt.close(fig)

    llm = [c for c in conditions if c in ('single', 'multi')]
    if len(llm) == 2:
        fig, axis = plt.subplots(figsize=(6, 3.2))
        for c in llm:
            x, xe = stats(c, 'cost_usd_per_case')
            y, ye = stats(c, 'solved_pct')
            axis.errorbar(x, y, xerr=xe, yerr=ye, fmt='o', ms=8, color=COLORS[c], capsize=3, label=NAMES[c])
            axis.annotate(NAMES[c], (x, y), xytext=(8, 6), textcoords='offset points', color='#0b0b0b')
        axis.set_xlabel('Cost per case (USD)')
        axis.set_ylabel('Solved cases (%)')
        axis.grid(color='#e8e7e2', lw=0.8)
        axis.set_ylim(0, 105)
        axis.margins(x=0.3)
        axis.legend(frameon=False, loc='lower right')
        fig.tight_layout()
        fig.savefig(out / 'fig_solved_vs_cost.png', dpi=200)
        plt.close(fig)

    if llm:
        fig, axis = plt.subplots(figsize=(6, 3.2))
        for c in llm:
            xs = [1, 2, 3]
            ys = [v[0] for v in curves[c]]
            axis.errorbar(xs, ys, yerr=[v[1] for v in curves[c]], color=COLORS[c], lw=2, marker='o', ms=8, capsize=3, label=NAMES[c])
            lift = 9 if c == 'multi' else -9    # keeps the labels apart when the lines end together
            axis.annotate(NAMES[c], (3, ys[-1]), xytext=(8, lift), textcoords='offset points', va='center', color='#0b0b0b')
        axis.set_xticks([1, 2, 3])
        axis.set_xlim(0.8, 3.8)
        axis.set_ylim(bottom=0)
        axis.set_xlabel('Rescheduling attempt')
        axis.set_ylabel('Conflicts left across the golden set')
        axis.grid(axis='y', color='#e8e7e2', lw=0.8)
        axis.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(out / 'fig_conflicts_by_attempt.png', dpi=200)
        plt.close(fig)


M5_CONDITIONS = ('do_nothing', 'fcfs', 'single')
M6_CONDITIONS = tuple(ORDER)


def golden_summary(golden):
    tiers = defaultdict(lambda: Counter())
    for case in golden.values():
        t = tiers[case['tier']]
        t['cases'] += 1
        t['vessels'] += len(case['rows'])
        t['pairs'] += len(case['ground_truth']['reference_conflicts'])
    lines = ['| Tier | Cases | Vessels | Conflict pairs |', '|---|---|---|---|']
    for tier, t in sorted(tiers.items()):
        lines.append(f"| {tier} | {t['cases']} | {t['vessels']} | {t['pairs']} |")
    lines.append(f"| **All** | **{sum(t['cases'] for t in tiers.values())}** | {sum(t['vessels'] for t in tiers.values())} "
                 f"| {sum(t['pairs'] for t in tiers.values())} |")
    return '\n'.join(lines)


def write_data_files(report_dir, conditions, seeds, by_condition, scores):
    with open(report_dir / 'per_seed_metrics.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        keys = [k for k, *_ in QUALITY + PROCESS + COST]
        writer.writerow(['condition', 'seed'] + keys)
        for c in conditions:
            for seed, m in zip(seeds, by_condition[c]):
                writer.writerow([c, seed] + [m[k] for k in keys])
    with open(report_dir / 'per_case_scores.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        keys = ['case_id', 'tier', 'status', 'solved', 'valid', 'initial_conflicts', 'remaining_conflicts',
                'new_conflicts', 'moved_vessels', 'total_delay_min', 'delay_ratio', 'criteria_passed', 'rounds',
                'llm_calls', 'rounds_to_solved', 'terminated_by', 'false_termination', 'tokens_in', 'tokens_out', 'latency_s']
        writer.writerow(['condition', 'seed'] + keys + ['failure_labels'])
        for c in conditions:
            for seed in seeds:
                for s in scores[c][seed]:
                    writer.writerow([c, seed] + [s[k] for k in keys] + [';'.join(s['failure_labels'])])


def write_report(milestone, wanted, all_scores, raw_runs, golden, config, out, partial):
    """One self-contained folder per milestone: report, data files and figures."""
    seeds = config['seeds']
    conditions = [c for c in ORDER if c in wanted and c in all_scores]
    scores = {c: all_scores[c] for c in conditions}
    runs = {c: raw_runs[c] for c in conditions}
    by_condition = {c: [seed_metrics(scores[c][seed], LIST_PRICE_IN, LIST_PRICE_OUT) for seed in seeds] for c in conditions}

    expected = len(golden) * len(seeds)
    done = {c: sum(len(all_scores[c][s]) for s in seeds) if c in all_scores else 0 for c in wanted}
    missing = {} if partial else {c: expected - n for c, n in done.items() if n != expected}

    report_dir = out / 'report' / milestone
    report_dir.mkdir(parents=True, exist_ok=True)
    write_data_files(report_dir, conditions, seeds, by_condition, scores)
    trajectory, curves = trajectory_section(scores, seeds)
    figures(report_dir, by_condition, conditions, curves)

    models = sorted({call['model_returned'] for condition_runs in runs.values() for run in condition_runs
                     for call in run.get('calls', []) if call.get('model_returned')})
    is_mock = '127.0.0.1' in config['base_url'] or 'localhost' in config['base_url']
    title = {'M5': 'M5: evaluation harness and baseline scores', 'M6': 'M6: experimental condition and results'}[milestone]
    parts = [f'# {title}']
    if is_mock:
        parts.append('> **MOCK RUN. These numbers come from a fake offline server and are NOT research results.**')
    if missing:
        parts.append(f'> **INCOMPLETE. Runs still missing per condition: {missing}. Do not report these as final.**')
    parts.append(f"""## Setup
- Golden set: {len(golden)} cases, SHA-256 `{config['golden_set_sha256'][:16]}…`
- Seeds: {seeds}. The seed sets the row order of the table given to the system; all conditions get the same order.
- Model requested: `{config['model']}`; model reported by the API: {', '.join(f'`{m}`' for m in models) or 'none (no LLM run yet)'}
- Temperature {config['temperature']}, at most {config['max_rounds']} rescheduling attempts, tools: {config['tools']}
- Prices: {LIST_PRICE_IN} / {LIST_PRICE_OUT} USD per 1M input / output tokens, the official off-peak list price (cache discounts ignored)
- Last run: {config.get('last_run')}

Cells show mean ± sample SD across seeds [min–max]. With three seeds, the SD is a rough spread, not a precise estimate.""")

    if milestone == 'M5':
        parts.append('## Golden set\n' + golden_summary(golden))
        parts.append('## Baseline scores with variance\n' + metric_table(QUALITY, conditions, by_condition))
        parts.append('## Trajectory-level metrics\n' + metric_table(PROCESS, conditions, by_condition))
    else:
        parts.append('## Results by condition\n' + metric_table(QUALITY, conditions, by_condition))
        parts.append('## Process and trajectory metrics\n' + metric_table(PROCESS, conditions, by_condition))
    parts.append('## Cost and latency per condition\n' + metric_table(COST, conditions, by_condition))
    if milestone == 'M6':
        parts.append('## Cost at list price and as billed\n' + cost_section(runs, conditions))
        parts.append('## Paired comparison by case\n' + paired_section(scores, seeds))
        parts.append('## pass@k and pass^k\n' + pass_section(scores, seeds, conditions))
        parts.append('## Ablation: one proposal instead of three\n' + ablation_section(scores, runs, seeds))
        parts.append('## Multi-agent cost by role\n' + agent_section(runs))
    parts.append('## Conflicts by attempt\n' + trajectory)
    parts.append('## Failure analysis\n### By tier\n' + tier_section(scores, conditions, seeds))
    parts.append('### By failure label\nA run can carry several labels.\n\n' + failure_section(scores, conditions, seeds))
    parts.append('### Example run per failure label\n' + examples_section(scores, conditions, seeds))
    if milestone == 'M6':
        parts.append('### Multi-agent failures by role\n' + error_section(scores, runs, golden, seeds))
    parts.append('### Do the cases separate the systems?\n' + discrimination_section(scores, conditions, seeds))
    (report_dir / 'report.md').write_text('\n\n'.join(parts) + '\n', encoding='utf-8')
    print(f'Wrote {report_dir / "report.md"}' + (f' | INCOMPLETE: {missing}' if missing else ''))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(HERE / 'results'))
    parser.add_argument('--milestone', choices=['M5', 'M6', 'both'], default='both')
    parser.add_argument('--allow-partial-golden', action='store_true', help='for tests with a few cases')
    args = parser.parse_args()
    out = Path(args.out)

    golden = {c['case_id']: c for c in json.loads((HERE / 'golden_set' / 'golden_set.json').read_text(encoding='utf-8'))}
    config = json.loads((out / 'run_config.json').read_text(encoding='utf-8'))

    scores, raw_runs = {}, defaultdict(list)
    for condition_dir in sorted((out / 'runs').iterdir()):
        condition = condition_dir.name
        scores[condition] = defaultdict(list)
        for path in sorted(condition_dir.glob('seed*/*.json')):
            run = json.loads(path.read_text(encoding='utf-8'))
            scores[condition][run['seed']].append(score_run(golden[run['case_id']], run))
            raw_runs[condition].append(run)

    if args.milestone in ('M5', 'both'):
        write_report('M5', M5_CONDITIONS, scores, raw_runs, golden, config, out, args.allow_partial_golden)
    if args.milestone in ('M6', 'both'):
        write_report('M6', M6_CONDITIONS, scores, raw_runs, golden, config, out, args.allow_partial_golden)


if __name__ == '__main__':
    main()
