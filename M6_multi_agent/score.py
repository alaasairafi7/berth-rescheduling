"""Automated scoring of one run. The system output is scored as proposed: never repaired.

The same function scores every condition, and it reads only the logged output, so
re-scoring a saved run always gives the same numbers.
"""
from berth_core import (find_conflicts, minutes_between, modules_as_set, parse_time, rows_from_case,
                        valid_modules)


def validate_proposal(rows, changes):
    """Check hard constraints. Returns (schedule as proposed, violations as (type, detail))."""
    original = {r['vessel_id']: r for r in rows}
    final = {v: dict(r) for v, r in original.items()}
    violations, seen = [], set()
    if not isinstance(changes, list):
        return [final[r['vessel_id']] for r in rows], [('malformed', 'changes is not a list')]

    for change in changes:
        vessel = change.get('vessel_id') if isinstance(change, dict) else None
        if vessel not in original:
            violations.append(('unknown_vessel', f'{change}'))
            continue
        if vessel in seen:
            violations.append(('duplicate_change', vessel))
            continue
        seen.add(vessel)
        old = original[vessel]
        if 'berth' in change and str(change['berth']).strip() != old['berth']:
            violations.append(('berth_or_modules_changed', vessel))
        if 'modules' in change:
            given = str(change['modules']).strip('[] ').replace(' ', '')
            if not valid_modules(given) or modules_as_set(given) != modules_as_set(old['modules']):
                violations.append(('berth_or_modules_changed', vessel))
        eta, etd = parse_time(change.get('new_eta')), parse_time(change.get('new_etd'))
        if eta is None or etd is None:
            violations.append(('unparseable_time', vessel))
            continue
        if eta < old['eta']:
            violations.append(('earlier_eta', vessel))
        if etd <= eta:
            violations.append(('eta_not_before_etd', vessel))
        if etd - eta != old['etd'] - old['eta']:
            violations.append(('duration_changed', vessel))
        final[vessel].update(eta=eta, etd=etd)
    return [final[r['vessel_id']] for r in rows], violations


def evaluate_proposal(rows, changes):
    """Evaluation document, abnormal cases 5-8: an invalid proposal is rejected, not applied."""
    schedule, violations = validate_proposal(rows, changes)
    return {'valid': not violations, 'violations': violations,
            'schedule': schedule if not violations else None}


def detection_counts(reported, truth):
    """Pairs reported by the system vs. reference pairs."""
    pairs, malformed = set(), 0
    for item in reported if isinstance(reported, list) else []:
        if isinstance(item, dict):
            item = [item.get('a'), item.get('b')]
        if (isinstance(item, (list, tuple)) and len(item) == 2
                and all(isinstance(v, str) for v in item) and item[0] != item[1]):
            pairs.add(tuple(sorted(item)))
        else:
            malformed += 1
    return {'tp': len(pairs & truth), 'fp': len(pairs - truth), 'fn': len(truth - pairs),
            'malformed': malformed}


def is_tight(row, schedule):
    """A moved vessel is tight if it starts exactly when a vessel on a shared module leaves."""
    mods = modules_as_set(row['modules'])
    return any(o['vessel_id'] != row['vessel_id'] and o['etd'] == row['eta']
               and mods & modules_as_set(o['modules']) for o in schedule)


def score_proposal(case, changes):
    """Schedule-level metrics of one proposed change list."""
    rows = rows_from_case(case)
    truth = {tuple(p) for p in case['ground_truth']['reference_conflicts']}
    final, violations = validate_proposal(rows, changes)
    final_pairs = find_conflicts(final)
    delays = [minutes_between(f['eta'], r['eta']) for f, r in zip(final, rows)]
    moved = [d for d in delays if d != 0]
    delayed = [d for d in delays if d > 0]
    valid = not violations
    initial, remaining = len(truth), len(final_pairs)
    optimum = case['ground_truth']['optimal_total_delay_min']
    total_delay = sum(moved)
    # With no conflict to resolve, the correct answer is to move nothing.
    solved = valid and remaining == 0 and (bool(truth) or not moved)
    tight = all(is_tight(f, final) for f, d in zip(final, delays) if d != 0)
    return {
        'initial_conflicts': initial,
        'remaining_conflicts': remaining,
        'original_remaining': len(truth & final_pairs),
        'new_conflicts': len(final_pairs - truth),
        'crr': 100 * (initial - remaining) / initial if initial else None,
        # An invalid proposal is rejected, so nothing is resolved under the strict view.
        'strict_remaining': remaining if valid else initial,
        'moved_vessels': len(moved),
        'total_delay_min': total_delay,
        # Earlier arrivals are violations, not negative delay, so added delay counts only later starts.
        'added_delay_min': sum(delayed),
        'delayed_vessels': len(delayed),
        'abs_deviation_sum_min': sum(abs(d) for d in delays),
        'vessels': len(rows),
        'deviation_min': sum(abs(d) for d in delays) / len(rows),
        'delay_ratio': (total_delay / optimum if optimum else (1.0 if total_delay == 0 else None))
                       if solved and optimum is not None else None,
        'tight': tight,
        'valid': valid,
        'violations': violations,
        'solved': solved,
    }


def request_problems(rows, changes, expected):
    """Language cases (M7): the expected effects of the requests that a change list does not meet."""
    start = {r['vessel_id']: r['eta'] for r in rows}
    for c in changes if isinstance(changes, list) else []:
        if isinstance(c, dict) and c.get('vessel_id') in start and parse_time(c.get('new_eta')):
            start[c['vessel_id']] = parse_time(c['new_eta'])
    original = {r['vessel_id']: r['eta'] for r in rows}
    problems = [f'{v} was delayed' for v in expected.get('no_delay', []) if start.get(v) != original.get(v)]
    problems += [f'{v} starts before {t}' for v, t in expected.get('not_before', {}).items()
                 if start.get(v) is None or start[v] < parse_time(t)]
    return problems


def score_run(case, run):
    """All metrics of one logged run, including trajectory metrics."""
    truth = {tuple(p) for p in case['ground_truth']['reference_conflicts']}
    rounds = run.get('rounds') or []
    final_changes = rounds[-1]['changes'] if rounds else []
    failed = run['status'] != 'ok'

    result = score_proposal(case, final_changes)
    expected = case.get('expected')
    unmet = request_problems(rows_from_case(case), final_changes, expected) if expected else []
    detection = detection_counts(run.get('reported_conflicts'), truth)
    per_round = [score_proposal(case, r['changes']) for r in rounds]
    if expected:
        for s, r in zip(per_round, rounds):
            s['solved'] = s['solved'] and not request_problems(rows_from_case(case), r['changes'], expected)
    calls = run.get('calls') or []

    first_solved = next((i + 1 for i, s in enumerate(per_round) if s['solved']), None)
    # The system stopped by claiming it was finished, but the schedule fails the checks.
    declared_done = run.get('terminated_by') in ('approved', 'no_conflicts')
    solved = result['solved'] and not failed and not unmet

    d = detection
    precision = d['tp'] / (d['tp'] + d['fp']) if d['tp'] + d['fp'] else float(not truth)
    recall = d['tp'] / (d['tp'] + d['fn']) if d['tp'] + d['fn'] else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    types = {t for t, _ in result['violations']}
    criteria = {
        1: f1 == 1,
        2: result['original_remaining'] == 0,
        3: result['original_remaining'] == 0 and result['tight'] and (bool(truth) or result['moved_vessels'] == 0),
        4: not failed and not types & {'malformed', 'unknown_vessel', 'duplicate_change', 'unparseable_time'},
        5: 'eta_not_before_etd' not in types,
        6: 'berth_or_modules_changed' not in types,
        7: 'duration_changed' not in types,
        8: result['new_conflicts'] == 0,
        9: 'earlier_eta' not in types,
    }
    criteria[10] = all(criteria[k] for k in (2, 4, 5, 6, 7, 8, 9))

    result.update({
        'case_id': case['case_id'], 'tier': case['tier'], 'status': run['status'],
        'provenance': case.get('provenance'),
        'optimal_delay_min': case['ground_truth']['optimal_total_delay_min'],
        'solved': solved,
        'requests_met': not unmet if expected else None,
        'unmet_requests': unmet,
        'kind': case.get('kind'),
        'detection': detection,
        'criteria': {str(k): bool(v) for k, v in criteria.items()},
        'criteria_passed': sum(bool(v) for v in criteria.values()),
        'rounds': len(rounds),
        'llm_calls': len(calls),
        'rounds_to_solved': first_solved,
        'false_termination': declared_done and not solved,
        'terminated_by': run.get('terminated_by'),
        'remaining_by_round': [s['remaining_conflicts'] for s in per_round],
        'solved_by_round': [s['solved'] for s in per_round],
        'tokens_in': sum(c.get('tokens_in', 0) for c in calls),
        'tokens_out': sum(c.get('tokens_out', 0) for c in calls),
        'parse_retries': sum(c.get('parse_retries', 0) for c in calls),
        'latency_s': sum(c.get('latency_s', 0) for c in calls) if calls else run.get('wall_s', 0),
    })
    result['failure_labels'] = failure_labels(case, result)
    return result


def failure_labels(case, s):
    """Where the run went wrong. A run can have several labels."""
    labels = []
    if s['status'] != 'ok':
        labels.append('agent_failure')
    types = {t for t, _ in s['violations']}
    for name, group in [('invalid_earlier_eta', {'earlier_eta'}),
                        ('invalid_duration', {'duration_changed'}),
                        ('invalid_other', types - {'earlier_eta', 'duration_changed'})]:
        if types & group:
            labels.append(name)
    if s['original_remaining']:
        labels.append('unresolved_original')
    if s['new_conflicts']:
        labels.append('new_conflict')
    if not s['initial_conflicts'] and s['moved_vessels']:
        labels.append('moved_without_conflict')
    if s['detection']['fp']:
        labels.append('false_alarm')
    if s['detection']['fn']:
        labels.append('missed_conflict')
    if s.get('unmet_requests'):
        labels.append('request_not_met')
    if s['false_termination']:
        labels.append('false_termination')
    if s['solved'] and s['delay_ratio'] and s['delay_ratio'] > 1.001:
        labels.append('above_optimal_delay')
    return labels
