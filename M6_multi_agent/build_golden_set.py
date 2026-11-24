"""Build the frozen golden set from the Port of Barcelona CSV.

Every reference conflict of the cleaned data appears in a case. Ground truth per case:
  - reference_conflicts: brute-force pairwise check, cross-checked with the sweep in berth_core
  - fcfs_total_delay_min: delay of the first-come-first-served reference
  - optimal_total_delay_min: minimum total delay, from an exact MILP (scipy/HiGHS)

Run once; the JSON output is what the experiment uses. Needs scipy only for this step.
    python build_golden_set.py --csv "../escales_arribades_2025 3.csv"
"""
import argparse
import hashlib
import itertools
import json
import random
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from berth_core import (apply_changes, fcfs_changes, find_conflicts, format_time, load_csv,
                        minutes_between, modules_as_set)

MAX_VESSELS = 20
PAD_BEFORE = timedelta(hours=12)
PAD_AFTER = timedelta(hours=24)     # room for a delay to reach the next vessel at the quay
BUILD_SEED = 2025
NEGATIVE_CASES = 6
TOUCHING_CASES = 2


def brute_force_conflicts(rows):
    pairs = set()
    for a, b in itertools.combinations(rows, 2):
        if (a['berth'] == b['berth'] and a['eta'] < b['etd'] and b['eta'] < a['etd']
                and modules_as_set(a['modules']) & modules_as_set(b['modules'])):
            pairs.add(tuple(sorted((a['vessel_id'], b['vessel_id']))))
    return pairs


def optimal_total_delay(rows, time_limit=120):
    """Exact minimum of total delay with fixed modules, forward-only moves and fixed durations."""
    pairs = [(i, j) for i, j in itertools.combinations(range(len(rows)), 2)
             if modules_as_set(rows[i]['modules']) & modules_as_set(rows[j]['modules'])]
    if not pairs:
        return 0.0, 'optimal'
    origin = min(r['eta'] for r in rows)
    release = [minutes_between(r['eta'], origin) for r in rows]
    length = [minutes_between(r['etd'], r['eta']) for r in rows]
    big_m = max(release) + sum(length) + 1

    n, m = len(rows), len(pairs)
    A = lil_matrix((2 * m, n + m))
    upper = np.zeros(2 * m)
    for k, (i, j) in enumerate(pairs):
        # y=1: i before j (s_i + d_i <= s_j).  y=0: j before i (s_j + d_j <= s_i).
        A[2 * k, i], A[2 * k, j], A[2 * k, n + k] = 1, -1, big_m
        upper[2 * k] = big_m - length[i]
        A[2 * k + 1, j], A[2 * k + 1, i], A[2 * k + 1, n + k] = 1, -1, -big_m
        upper[2 * k + 1] = -length[j]
    result = milp(c=np.concatenate([np.ones(n), np.zeros(m)]),
                  constraints=LinearConstraint(A.tocsr(), -np.inf, upper),
                  integrality=np.concatenate([np.zeros(n), np.ones(m)]),
                  bounds=Bounds(np.concatenate([release, np.zeros(m)]),
                                np.concatenate([np.full(n, big_m * 2), np.ones(m)])),
                  options={'time_limit': time_limit})
    if result.x is None:
        return None, 'no_solution'
    total = float(sum(result.x[i] - release[i] for i in range(n)))
    return round(total, 1), 'optimal' if result.status == 0 else 'time_limit'


def make_case(case_id, tier, provenance, rows, note):
    rows = sorted(rows, key=lambda r: (r['eta'], r['vessel_id']))
    pairs = find_conflicts(rows)
    assert pairs == brute_force_conflicts(rows), case_id
    fcfs = apply_changes(rows, fcfs_changes(rows))
    assert not find_conflicts(fcfs), case_id
    fcfs_delay = sum(minutes_between(f['eta'], r['eta']) for f, r in zip(fcfs, rows))
    optimum, status = optimal_total_delay(rows)
    assert optimum is None or optimum <= fcfs_delay + 1e-6, case_id
    return {
        'case_id': case_id, 'tier': tier, 'provenance': provenance, 'note': note,
        'rows': [{'vessel_id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'],
                  'eta': format_time(r['eta']), 'etd': format_time(r['etd'])} for r in rows],
        'ground_truth': {
            'reference_conflicts': sorted(list(p) for p in pairs),
            'fcfs_total_delay_min': round(fcfs_delay, 1),
            'optimal_total_delay_min': optimum,
            'optimal_status': status,
        },
    }


def conflict_clusters(rows):
    """Connected groups of vessels linked by reference conflicts."""
    by_id = {r['vessel_id']: r for r in rows}
    parent = {}

    def find(v):
        parent.setdefault(v, v)
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    for a, b in sorted(find_conflicts(rows)):
        parent[find(a)] = find(b)
    groups = defaultdict(list)
    for v in list(parent):
        groups[find(v)].append(by_id[v])
    return sorted(groups.values(), key=lambda g: (g[0]['berth'], min(r['eta'] for r in g)))


def real_conflict_case(index, cluster, by_berth):
    """A cluster plus the vessels at the same berth around it, up to MAX_VESSELS."""
    low, high = min(r['eta'] for r in cluster), max(r['etd'] for r in cluster)
    ids = {r['vessel_id'] for r in cluster}

    def distance(r):
        return max((low - r['etd']).total_seconds(), (r['eta'] - high).total_seconds(), 0)

    context = [r for r in by_berth[cluster[0]['berth']] if r['vessel_id'] not in ids
               and r['eta'] < high + PAD_AFTER and r['etd'] > low - PAD_BEFORE]
    context = sorted(context, key=lambda r: (distance(r), r['eta'], r['vessel_id']))
    rows = cluster + context[:MAX_VESSELS - len(cluster)]
    pairs = find_conflicts(rows)
    tier = 'hard' if len(pairs) >= 2 or len(rows) >= 15 else 'medium' if len(rows) >= 6 else 'easy'
    note = f'{len(cluster)} clustered vessels with {len(context[:MAX_VESSELS - len(cluster)])} at-quay neighbours'
    return make_case(f'R{index:02d}', tier, 'real', rows, note)


def negative_cases(rows, by_berth, rng):
    """Real windows where vessels share the quay in time on different modules: no conflict.
    This is the situation that caused most false alarms in the M4 baseline."""
    conflicted = {v for pair in find_conflicts(rows) for v in pair}
    candidates = []
    for berth, group in sorted(by_berth.items()):
        for start in range(0, len(group) - 12, 12):
            window = group[start:start + 12]
            if conflicted & {r['vessel_id'] for r in window} or find_conflicts(window):
                continue
            concurrent = sum(a['eta'] < b['etd'] and b['eta'] < a['etd']
                             for a, b in itertools.combinations(window, 2))
            if concurrent >= 4:
                candidates.append((berth, window))
    rng.shuffle(candidates)
    chosen, used = [], set()
    for berth, window in candidates:
        if berth not in used:
            used.add(berth)
            chosen.append(window)
        if len(chosen) == NEGATIVE_CASES:
            break
    assert len(chosen) == NEGATIVE_CASES
    return [make_case(f'N{i + 1:02d}', 'negative', 'real', w,
                      'concurrent stays on different modules, no conflict')
            for i, w in enumerate(chosen)]


def touching_cases(by_berth):
    """The data has no exact touching stays, so two are derived: the follower is moved
    to start at the very minute the leader departs. Must not be reported as a conflict."""
    cases = []
    for berth in ['32C', '90A']:
        group = by_berth[berth]
        for a, b in zip(group, group[1:]):
            gap = b['eta'] - a['etd']
            if timedelta(0) < gap < timedelta(days=3):
                moved = dict(b, eta=a['etd'], etd=a['etd'] + (b['etd'] - b['eta']))
                cases.append(make_case(f'T{len(cases) + 1:02d}', 'negative', 'real-derived',
                                       [a, moved], 'ETD of one equals ETA of the next'))
                break
    assert len(cases) == TOUCHING_CASES
    return cases


def stress_cases():
    """Evaluation document, abnormal case 9: many overlapping schedules. Synthetic."""
    from berth_core import parse_time
    base = parse_time('2025-06-01 08:00')
    single = [{'vessel_id': f'S1-{i:02d}', 'berth': 'X1', 'modules': '1',
               'eta': base + timedelta(minutes=30 * i),
               'etd': base + timedelta(minutes=30 * i + 240 + 37 * (i % 3))} for i in range(8)]
    ranges = ['1-4', '3-6', '5-8', '7-10', '9-12', '2-5', '6-9', '10-12', '1-3', '4-7', '8-11', '3-5']
    staggered = [{'vessel_id': f'S2-{i:02d}', 'berth': 'X2', 'modules': m,
                  'eta': base + timedelta(minutes=45 * i),
                  'etd': base + timedelta(minutes=45 * i + 300 + 29 * (i % 4))}
                 for i, m in enumerate(ranges)]
    return [make_case('S01', 'stress', 'synthetic', single, 'eight vessels stacked on one module'),
            make_case('S02', 'stress', 'synthetic', staggered, 'twelve vessels on chained module ranges')]


def main():
    here = Path(__file__).parent
    parser = argparse.ArgumentParser()
    csv_name = 'escales_arribades_2025 3.csv'
    parser.add_argument('--csv', default=str(here / csv_name if (here / csv_name).exists() else here.parent / csv_name))
    parser.add_argument('--out', default=str(here / 'golden_set' / 'golden_set.json'))
    args = parser.parse_args()

    rows, rejected = load_csv(args.csv)
    reference = find_conflicts(rows)
    assert len(rows) == 8675 and len(reference) == 47, 'cleaning differs from the M4 notebooks'

    by_berth = defaultdict(list)
    for row in rows:
        by_berth[row['berth']].append(row)
    for group in by_berth.values():
        group.sort(key=lambda r: (r['eta'], r['vessel_id']))

    rng = random.Random(BUILD_SEED)
    cases = [real_conflict_case(i + 1, c, by_berth) for i, c in enumerate(conflict_clusters(rows))]
    cases += negative_cases(rows, by_berth, rng) + touching_cases(by_berth) + stress_cases()

    covered = {tuple(p) for c in cases if c['provenance'] == 'real'
               for p in c['ground_truth']['reference_conflicts']}
    assert reference <= covered, 'a reference conflict is not covered by any case'

    body = json.dumps(cases, indent=1, ensure_ascii=False, sort_keys=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding='utf-8')
    (out.parent / 'golden_set.sha256').write_text(hashlib.sha256(body.encode()).hexdigest() + '\n')

    tiers = defaultdict(int)
    for c in cases:
        tiers[c['tier']] += 1
    print(f'{len(cases)} cases {dict(tiers)} | vessels per case max '
          f'{max(len(c["rows"]) for c in cases)} | conflict pairs '
          f'{sum(len(c["ground_truth"]["reference_conflicts"]) for c in cases)} '
          f'(covers all {len(reference)} reference conflicts)')
    print('Not proven optimal:', [c['case_id'] for c in cases
                                  if c['ground_truth']['optimal_status'] != 'optimal'] or 'none')
    print('FCFS above optimum on:', [c['case_id'] for c in cases
                                     if c['ground_truth']['optimal_total_delay_min'] is not None
                                     and c['ground_truth']['fcfs_total_delay_min']
                                     > c['ground_truth']['optimal_total_delay_min'] + 0.5])


if __name__ == '__main__':
    main()
