"""Tools the LLM agents can call (M7, feedback point 1: "let the tools do the arithmetic").

Every tool works on the case's own table, which Python holds; the agent passes only vessel ids,
times and constraints. The LLM decides which tool to call and with which arguments. The tools are the
same code that builds the ground truth, so a tool answer is always exact.

    find_conflicts(changes)              conflicts in the schedule after the changes ([] = original)
    check_schedule(changes)              hard-rule violations, remaining conflicts and total delay
    fcfs_schedule(priority)              first-come-first-served, optionally placing some vessels first
    optimal_schedule(no_delay, not_before)  minimum total delay (exact MILP), with optional constraints
"""
import itertools
import json
from collections import defaultdict

from berth_core import (apply_changes, find_conflicts as conflict_pairs, format_time, minutes_between,
                        modules_as_set, parse_time)

MILP_TIME_LIMIT = 60


# ---- the computations ------------------------------------------------------------------
def shared(rows, a, b):
    by_id = {r['vessel_id']: r for r in rows}
    return sorted(modules_as_set(by_id[a]['modules']) & modules_as_set(by_id[b]['modules']))


def conflicts_after(rows, changes):
    schedule = apply_changes(rows, changes or [])
    return [{'a': a, 'b': b, 'shared_modules': shared(rows, a, b)} for a, b in sorted(conflict_pairs(schedule))]


def rule_violations(rows, changes):
    """The hard rules of the task, as in score.validate_proposal, in words an agent can act on."""
    original = {r['vessel_id']: r for r in rows}
    problems, seen = [], set()
    for change in changes if isinstance(changes, list) else []:
        vessel = change.get('vessel_id') if isinstance(change, dict) else None
        if vessel not in original:
            problems.append(f'unknown vessel {vessel!r}')
            continue
        if vessel in seen:
            problems.append(f'{vessel} is listed twice')
            continue
        seen.add(vessel)
        eta, etd = parse_time(change.get('new_eta')), parse_time(change.get('new_etd'))
        if eta is None or etd is None:
            problems.append(f'{vessel}: times must be "YYYY-MM-DD HH:MM"')
            continue
        old = original[vessel]
        if eta < old['eta']:
            problems.append(f'{vessel}: new_eta {format_time(eta)} is earlier than its original eta {format_time(old["eta"])}')
        if etd - eta != old['etd'] - old['eta']:
            problems.append(f'{vessel}: duration changed; new_etd must be {format_time(eta + (old["etd"] - old["eta"]))}')
    return problems


def total_delay(rows, changes):
    schedule = apply_changes(rows, changes or [])
    return round(sum(minutes_between(n['eta'], o['eta']) for n, o in zip(schedule, rows)), 1)


def fcfs(rows, priority=()):
    """First-come-first-served per berth; vessels in `priority` are placed first, in the given order."""
    first = {v: i for i, v in enumerate(priority or [])}
    changes, by_berth = [], defaultdict(list)
    for row in rows:
        by_berth[row['berth']].append(row)
    for group in by_berth.values():
        placed = []
        order = sorted(group, key=lambda r: (r['vessel_id'] not in first, first.get(r['vessel_id'], 0),
                                             r['eta'], r['etd'], r['vessel_id']))
        for row in order:
            mods, length, start = modules_as_set(row['modules']), row['etd'] - row['eta'], row['eta']
            while True:
                blocking = [end for s, end, m in placed if s < start + length and start < end and m & mods]
                if not blocking:
                    break
                start = max(blocking)
            placed.append((start, start + length, mods))
            if start != row['eta']:
                changes.append({'vessel_id': row['vessel_id'], 'new_eta': format_time(start),
                                'new_etd': format_time(start + length)})
    return changes


def optimal(rows, no_delay=(), not_before=None, time_limit=MILP_TIME_LIMIT):
    """Exact minimum total delay (scipy/HiGHS), with vessels that keep their eta and earliest starts.

    Returns (changes, total delay in minutes, status); status is 'optimal', 'time_limit' or 'infeasible'.
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix

    not_before = not_before or {}
    n = len(rows)
    origin = min(r['eta'] for r in rows)
    release = [minutes_between(r['eta'], origin) for r in rows]
    for i, r in enumerate(rows):
        t = parse_time(not_before.get(r['vessel_id'])) if r['vessel_id'] in not_before else None
        if t is not None:
            release[i] = max(release[i], minutes_between(t, origin))
    length = [minutes_between(r['etd'], r['eta']) for r in rows]
    big_m = max(release) + sum(length) + 1
    upper_start = [release[i] if rows[i]['vessel_id'] in set(no_delay or ()) else big_m * 2 for i in range(n)]
    if any(upper_start[i] < release[i] for i in range(n)):
        return [], None, 'infeasible'
    pairs = [(i, j) for i, j in itertools.combinations(range(n), 2)
             if rows[i]['berth'] == rows[j]['berth']
             and modules_as_set(rows[i]['modules']) & modules_as_set(rows[j]['modules'])]
    m = len(pairs)
    A = lil_matrix((max(2 * m, 1), n + m))
    upper = np.zeros(max(2 * m, 1))
    for k, (i, j) in enumerate(pairs):
        A[2 * k, i], A[2 * k, j], A[2 * k, n + k] = 1, -1, big_m
        upper[2 * k] = big_m - length[i]
        A[2 * k + 1, j], A[2 * k + 1, i], A[2 * k + 1, n + k] = 1, -1, -big_m
        upper[2 * k + 1] = -length[j]
    result = milp(c=np.concatenate([np.ones(n), np.zeros(m)]),
                  constraints=LinearConstraint(A.tocsr(), -np.inf, upper) if m else None,
                  integrality=np.concatenate([np.zeros(n), np.ones(m)]),
                  bounds=Bounds(np.concatenate([release, np.zeros(m)]),
                                np.concatenate([upper_start, np.ones(m)])),
                  options={'time_limit': time_limit})
    if result.x is None:
        return [], None, 'infeasible'
    changes = []
    for i, r in enumerate(rows):
        start = round(result.x[i])
        delay = start - minutes_between(r['eta'], origin)
        if delay > 0.5:
            new_eta = r['eta'] + _minutes(delay)
            changes.append({'vessel_id': r['vessel_id'], 'new_eta': format_time(new_eta),
                            'new_etd': format_time(new_eta + (r['etd'] - r['eta']))})
    return changes, total_delay(rows, changes), 'optimal' if result.status == 0 else 'time_limit'


def _minutes(value):
    from datetime import timedelta
    return timedelta(minutes=round(value))


# ---- the tool interface the agents see -------------------------------------------------
CHANGES_SCHEMA = {
    'type': 'array', 'description': 'Moved vessels only. Use [] for the original schedule.',
    'items': {'type': 'object', 'properties': {
        'vessel_id': {'type': 'string'},
        'new_eta': {'type': 'string', 'description': 'YYYY-MM-DD HH:MM'},
        'new_etd': {'type': 'string', 'description': 'YYYY-MM-DD HH:MM'}},
        'required': ['vessel_id', 'new_eta', 'new_etd']}}

SPECS = {
    'find_conflicts': {
        'description': 'List every conflicting pair (same berth, shared module, overlapping stay) in the '
                       'schedule after applying the given changes to the original table.',
        'parameters': {'type': 'object', 'properties': {'changes': CHANGES_SCHEMA}, 'required': ['changes']}},
    'check_schedule': {
        'description': 'Check a list of changes: hard-rule violations (earlier eta, changed duration, unknown '
                       'vessel), conflicts that remain after the changes, and the total added delay in minutes.',
        'parameters': {'type': 'object', 'properties': {'changes': CHANGES_SCHEMA}, 'required': ['changes']}},
    'fcfs_schedule': {
        'description': 'First-come-first-served schedule: vessels in arrival order each take the earliest '
                       'conflict-free start. Vessels listed in priority are placed first, in that order. '
                       'Returns the changes and their total delay.',
        'parameters': {'type': 'object', 'properties': {
            'priority': {'type': 'array', 'items': {'type': 'string'},
                         'description': 'vessel ids to place before all others (may be empty)'}},
            'required': ['priority']}},
    'optimal_schedule': {
        'description': 'Exact minimum-total-delay schedule (mixed-integer program). no_delay: vessels that must '
                       'keep their original eta. not_before: earliest allowed start per vessel '
                       '{"vessel_id": "YYYY-MM-DD HH:MM"}. Returns the changes, total delay and status '
                       '(infeasible if the constraints cannot all hold).',
        'parameters': {'type': 'object', 'properties': {
            'no_delay': {'type': 'array', 'items': {'type': 'string'}},
            'not_before': {'type': 'object', 'additionalProperties': {'type': 'string'}}},
            'required': ['no_delay', 'not_before']}},
}


def specs(names):
    return [{'type': 'function', 'function': {'name': name, **SPECS[name]}} for name in names]


def run_tool(rows, name, arguments):
    """Execute one tool call. Errors are returned to the agent as data, never raised."""
    try:
        args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
        if name == 'find_conflicts':
            result = {'conflicts': conflicts_after(rows, args.get('changes') or [])}
        elif name == 'check_schedule':
            changes = args.get('changes') or []
            result = {'rule_violations': rule_violations(rows, changes),
                      'remaining_conflicts': conflicts_after(rows, changes) if not rule_violations(rows, changes)
                      else 'not checked: fix the rule violations first',
                      'total_delay_min': total_delay(rows, changes)}
        elif name == 'fcfs_schedule':
            known = {r['vessel_id'] for r in rows}
            priority = [v for v in args.get('priority') or [] if v in known]
            changes = fcfs(rows, priority)
            result = {'changes': changes, 'total_delay_min': total_delay(rows, changes)}
        elif name == 'optimal_schedule':
            known = {r['vessel_id'] for r in rows}
            no_delay = [v for v in args.get('no_delay') or [] if v in known]
            not_before = {v: t for v, t in (args.get('not_before') or {}).items() if v in known and parse_time(t)}
            changes, delay, status = optimal(rows, no_delay, not_before)
            result = {'status': status, 'changes': changes, 'total_delay_min': delay}
        else:
            result = {'error': f'unknown tool {name}'}
    except Exception as exc:  # a malformed call is the agent's error, reported back to it
        result = {'error': f'{type(exc).__name__}: {exc}'}
    return result
