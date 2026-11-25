"""M7 report: ablations and LLM/role assignment, scored from the saved runs (no API key needed).

    python m7_report.py

Each M7 condition is compared with the M6 condition it changes, paired by case (the case is the unit):
the multi-agent variants with the M6 multi-agent system, and the single agent on pro with the M6 single agent.
Cost uses the off-peak list price of the model that answered each call.
"""
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

from report import bootstrap_ci, case_values, holm, mcnemar, signed_rank
from score import score_run

HERE = Path(__file__).parent
SEEDS = [11, 23, 47]
# USD per 1M tokens, off-peak, uncached input / output (DeepSeek price page, checked 25 Nov 2026).
PRICES = {'deepseek-flash': (0.15, 0.60), 'deepseek-v4-pro': (0.66, 1.98)}

# name: (runs folder, condition folder, label, M6 condition it is compared with)
CONDITIONS = {
    'single': ('results', 'single', 'Single agent, flash (M6)', None),
    'multi': ('results', 'multi', 'Multi-agent, all flash (M6)', None),
    'multi_code_detection': ('results_code_detection', 'multi_code_detection',
                             'Multi-agent, Detection by code (tool)', 'multi'),
    'multi_detection_thinking': ('results_detection_reasoner', 'multi_role_swap',
                                 'Multi-agent, Detection flash with thinking', 'multi'),
    'multi_detection_pro': ('results_detection_pro', 'multi_role_swap',
                            'Multi-agent, Detection pro, others flash', 'multi'),
    'multi_resolution_pro': ('results_resolution_pro', 'multi_role_swap',
                             'Multi-agent, Resolution pro, others flash', 'multi'),
    'multi_pro': ('results_pro', 'multi', 'Multi-agent, all pro', 'multi'),
    'single_pro': ('results_pro', 'single', 'Single agent, pro', 'single'),
}


def load():
    golden = {c['case_id']: c for c in json.loads((HERE / 'golden_set' / 'golden_set.json').read_text())}
    scores, runs = {}, {}
    for name, (folder, condition, _, _) in CONDITIONS.items():
        scores[name], runs[name] = defaultdict(list), defaultdict(list)
        for seed in SEEDS:
            for path in sorted((HERE / folder / 'runs' / condition / f'seed{seed}').glob('*.json')):
                run = json.loads(path.read_text())
                scores[name][seed].append(score_run(golden[run['case_id']], run))
                runs[name][seed].append(run)
    return golden, scores, runs


def cost(run):
    total = 0.0
    for call in run.get('calls') or []:
        price_in, price_out = PRICES.get(call.get('model_returned'), PRICES['deepseek-flash'])
        total += (call.get('tokens_in', 0) * price_in + call.get('tokens_out', 0) * price_out) / 1e6
    return total


def per_seed(scores, runs, seed):
    s, r = scores[seed], runs[seed]
    real = [x for x in s if x['provenance'] == 'real' and x['detection']['tp'] + x['detection']['fn']]
    tp = sum(x['detection']['tp'] for x in real)
    fn = sum(x['detection']['fn'] for x in real)
    detection_out = [c['tokens_out'] for run in r for c in run.get('calls') or [] if c['agent'] == 'detection']
    return {
        'n': len(s),
        'solved': 100 * statistics.mean(x['solved'] for x in s),
        'solved_conflict': 100 * statistics.mean(x['solved'] for x in s if x['detection']['tp'] + x['detection']['fn']),
        'recall_real': tp / (tp + fn) if tp + fn else float('nan'),
        'false_termination': 100 * statistics.mean(x['false_termination'] for x in s),
        'tokens': statistics.mean(x['tokens_in'] + x['tokens_out'] for x in s),
        'latency': statistics.mean(x['latency_s'] for x in s),
        'cost': statistics.mean(cost(run) for run in r),
        'agent_failures': sum(run['status'] != 'ok' for run in r),
        'detection_out': statistics.mean(detection_out) if detection_out else float('nan'),
    }


def where_it_failed(score, run):
    """The step of the trajectory where an unsolved run went wrong (Module 7: judge the process, not only the answer)."""
    if run['status'] != 'ok':
        agent = (run.get('error') or 'unknown').split(':')[0]
        return f'{agent.capitalize()} gave no usable reply'
    stop = run.get('terminated_by')
    if stop == 'no_conflicts':
        return 'Detection said no conflict remained' if run['condition'] != 'single' else 'Agent said no conflict remained'
    if stop == 'approved':
        return 'Coordinator approved a wrong proposal' if run['condition'] != 'single' else 'Self-review approved a wrong answer'
    if stop == 'max_rounds':
        return 'Ran out of proposals'
    return f'Other ({stop})'


def trajectory_tables(scores, runs):
    names = [n for n in CONDITIONS if all(scores[n][seed] for seed in SEEDS)]
    lines = ['', '## Trajectory: cost and time per agent', '',
             'Per case, averaged over all runs of the condition. Share = share of the condition\'s tokens.', '',
             '| Condition | Agent | Calls per case | Tokens per case | Share of tokens | USD per case | '
             'Latency per case (s) | Parse retries per case |', '|' + '---|' * 8]
    for name in names:
        all_runs = [run for seed in SEEDS for run in runs[name][seed]]
        per_agent = defaultdict(lambda: [0, 0, 0.0, 0.0, 0])
        for run in all_runs:
            for call in run.get('calls') or []:
                a = per_agent[call['agent']]
                price_in, price_out = PRICES.get(call.get('model_returned'), PRICES['deepseek-flash'])
                a[0] += 1
                a[1] += call.get('tokens_in', 0) + call.get('tokens_out', 0)
                a[2] += (call.get('tokens_in', 0) * price_in + call.get('tokens_out', 0) * price_out) / 1e6
                a[3] += call.get('latency_s', 0)
                a[4] += call.get('parse_retries', 0)
        total = sum(a[1] for a in per_agent.values()) or 1
        n = len(all_runs)
        for agent, a in per_agent.items():
            lines.append(f'| {CONDITIONS[name][2]} | {agent} | {a[0] / n:.2f} | {a[1] / n:,.0f} | '
                         f'{100 * a[1] / total:.0f}% | {a[2] / n:.5f} | {a[3] / n:.1f} | {a[4] / n:.2f} |')

    lines += ['', '## Trajectory: solved after each proposal', '',
              'Cumulative: a run counts as solved after proposal k if its last proposal up to k is solved '
              '(the run stops when it is approved). Mean over seeds.', '',
              '| Condition | After proposal 1 | After proposal 2 | After proposal 3 (final) | Proposals per case |',
              '|---|---|---|---|---|']
    for name in names:
        row, proposals = [], []
        for k in (1, 2, 3):
            per_seed_rate = []
            for seed in SEEDS:
                vals = []
                for s in scores[name][seed]:
                    by_round = s['solved_by_round'][:k]
                    vals.append(bool(by_round) and by_round[-1] and s['status'] == 'ok')
                per_seed_rate.append(100 * statistics.mean(vals))
            row.append(fmt(per_seed_rate, 1))
        proposals = [statistics.mean(s['rounds'] for s in scores[name][seed]) for seed in SEEDS]
        lines.append(f'| {CONDITIONS[name][2]} | {" | ".join(row)} | {fmt(proposals, 2)} |')

    lines += ['', '## Trajectory: where unsolved runs went wrong', '',
              'Each unsolved run (all seeds) is assigned the step at which it stopped.', '',
              '| Condition | Unsolved runs | Step where it went wrong (runs) |', '|---|---|---|']
    for name in names:
        counts = defaultdict(int)
        for seed in SEEDS:
            for s, run in zip(scores[name][seed], runs[name][seed]):
                if not s['solved']:
                    counts[where_it_failed(s, run)] += 1
        detail = '; '.join(f'{k}: {v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1])) or 'none'
        lines.append(f'| {CONDITIONS[name][2]} | {sum(counts.values())} | {detail} |')
    return lines


def fmt(values, decimals):
    values = [v for v in values if v == v]
    if not values:
        return 'n/a'
    if len(values) == 1:
        return f'{values[0]:,.{decimals}f}'
    return f'{statistics.mean(values):,.{decimals}f} ± {statistics.stdev(values):,.{decimals}f}'


def main():
    golden, scores, runs = load()
    lines = ['# M7: ablations and LLMs per role', '',
             'Same 50 cases and seeds (11, 23, 47) as M6. Mean ± sample SD across seeds. Cost: off-peak list price '
             'of the model that answered each call (flash 0.15 / 0.60, pro 0.66 / 1.98 USD per 1M input / output '
             'tokens, no cache discount). Thinking models had a 32,768-token output limit; flash agents 8,192.', '',
             '| Condition | Runs | Solved (%) | Solved, conflict cases (%) | Detection recall, real | '
             'False termination (%) | Tokens per case | Detection output tokens per call | Latency per case (s) | '
             'USD per case | Agent failures |', '|' + '---|' * 11]
    for name, (_, _, label, _) in CONDITIONS.items():
        seeds = [seed for seed in SEEDS if scores[name][seed]]
        if not seeds:
            lines.append(f'| {label} | 0 | not run | | | | | | | | |')
            continue
        m = [per_seed(scores[name], runs[name], seed) for seed in seeds]
        lines.append(f'| {label} | {sum(x["n"] for x in m)} | {fmt([x["solved"] for x in m], 1)} | '
                     f'{fmt([x["solved_conflict"] for x in m], 1)} | {fmt([x["recall_real"] for x in m], 3)} | '
                     f'{fmt([x["false_termination"] for x in m], 1)} | {fmt([x["tokens"] for x in m], 0)} | '
                     f'{fmt([x["detection_out"] for x in m], 0)} | {fmt([x["latency"] for x in m], 1)} | '
                     f'{fmt([x["cost"] for x in m], 5)} | {sum(x["agent_failures"] for x in m)} |')

    rng = random.Random(2026)
    rows, pvalues = [], []
    for name, (_, _, label, base) in CONDITIONS.items():
        if not base or not all(len(scores[name][seed]) == 50 for seed in SEEDS):
            continue
        new = case_values(scores, SEEDS, name, lambda s: float(s['solved']))
        old = case_values(scores, SEEDS, base, lambda s: float(s['solved']))
        diffs = [new[k] - old[k] for k in old]
        low, high = bootstrap_ci(diffs, rng)
        p, effect = mcnemar(old, new)
        new_t = case_values(scores, SEEDS, name, lambda s: s['tokens_in'] + s['tokens_out'])
        old_t = case_values(scores, SEEDS, base, lambda s: s['tokens_in'] + s['tokens_out'])
        p_t, effect_t = signed_rank(old_t, new_t)
        rows.append((label, CONDITIONS[base][2], statistics.mean(diffs), low, high, p, effect,
                     statistics.mean(new_t[k] - old_t[k] for k in old_t), p_t, effect_t))
        pvalues.append(p)
    adjusted = holm(pvalues)
    lines += ['', '## Paired comparison with the M6 condition each variant changes', '',
              'Solved: seed average per case, paired bootstrap 95% CI (10,000 resamples), exact McNemar on the '
              'majority over seeds; Holm-adjusted over the M7 comparisons, which are exploratory. '
              'Tokens: Wilcoxon signed-rank.', '',
              '| Variant | Compared with | Δ solved | 95% CI | McNemar p | Holm p | Effect | Δ tokens per case | '
              'Wilcoxon p | Effect |', '|' + '---|' * 10]
    for row, p_holm in zip(rows, adjusted):
        label, base, d, low, high, p, effect, dt, p_t, effect_t = row
        lines.append(f'| {label} | {base} | {d:+.3f} | [{low:.3f}, {high:.3f}] | {p:.4f} | {p_holm:.4f} | '
                     f'{effect} | {dt:+,.0f} | {p_t:.4f} | {effect_t} |')

    lines += trajectory_tables(scores, runs)

    out = HERE / 'results' / 'report' / 'M7'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
