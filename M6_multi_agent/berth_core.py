"""Shared definitions: cleaning, the conflict rule and the FCFS reference.

Cleaning and conflict rule are the same as in the M4 notebooks
(10,309 raw rows -> 8,675 port calls -> 47 reference conflicts).
Only the standard library is used, so scoring has no version-dependent behaviour.
"""
import csv
import io
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from functools import lru_cache

TIME_FORMAT = '%Y-%m-%d %H:%M'
CSV_COLUMNS = ['ESCALANUM', 'MOLLCODI', 'MOLLMODULS', 'ETA', 'ETD']


@lru_cache(maxsize=None)
def modules_as_set(value):
    """'3-6' -> {3,4,5,6};  '1,4' -> {1,4}"""
    s = str(value).replace(' ', '')
    if not re.fullmatch(r'\d+(-\d+)?([,;]\d+(-\d+)?)*', s):
        raise ValueError(f'Invalid modules: {value}')
    result = set()
    for piece in re.split('[,;]', s):
        a, _, b = piece.partition('-')
        a, b = int(a), int(b or a)
        if a > b or b - a > 200:
            raise ValueError(f'Invalid module range: {value}')
        result.update(range(a, b + 1))
    return frozenset(result)


def valid_modules(value):
    try:
        return bool(modules_as_set(value))
    except ValueError:
        return False


def parse_time(value):
    """Parse 'YYYY-MM-DD HH:MM[:SS]', flooring to the minute. Returns None if invalid."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip()[:16], TIME_FORMAT)
    except ValueError:
        return None


def format_time(value):
    return value.strftime(TIME_FORMAT)


def duration_min(row):
    return int((row['etd'] - row['eta']).total_seconds() // 60)


def clean_rows(raw_rows):
    """Apply the M4 cleaning rules. Returns (rows, counts of rejected records)."""
    rejected = Counter()
    rows, seen = [], set()
    for raw in raw_rows:
        vessel_id, berth, modules, eta, etd = [(raw.get(c) or '').strip() for c in CSV_COLUMNS]
        eta, etd = parse_time(eta), parse_time(etd)
        if not vessel_id:
            rejected['missing vessel id'] += 1
        elif not berth:
            rejected['missing berth'] += 1
        elif not modules or not valid_modules(modules):
            rejected['missing or invalid modules'] += 1
        elif eta is None or etd is None:
            rejected['missing or invalid time'] += 1
        elif etd <= eta:
            rejected['ETA not before ETD'] += 1
        else:
            key = (vessel_id, berth, modules, eta, etd)
            if key in seen:
                rejected['exact duplicate'] += 1
            else:
                seen.add(key)
                rows.append({'vessel_id': vessel_id, 'berth': berth, 'modules': modules,
                             'eta': eta, 'etd': etd})
    counts = Counter(r['vessel_id'] for r in rows)
    kept = [r for r in rows if counts[r['vessel_id']] == 1]
    rejected['conflicting duplicate id'] = len(rows) - len(kept)
    return sorted(kept, key=lambda r: (r['berth'], r['eta'], r['vessel_id'])), rejected


def load_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return clean_rows(csv.DictReader(f))


def find_conflicts(rows):
    """All pairs on the same berth that share a module and overlap in time (touching is OK)."""
    pairs = set()
    by_berth = defaultdict(list)
    for row in rows:
        by_berth[row['berth']].append(row)
    for group in by_berth.values():
        active = []
        for row in sorted(group, key=lambda r: r['eta']):
            active = [old for old in active if old['etd'] > row['eta']]
            for old in active:
                if modules_as_set(row['modules']) & modules_as_set(old['modules']):
                    pairs.add(tuple(sorted((old['vessel_id'], row['vessel_id']))))
            active.append(row)
    return pairs


def fcfs_changes(rows):
    """First-come-first-served: each vessel takes the earliest conflict-free start >= its ETA."""
    changes = []
    by_berth = defaultdict(list)
    for row in rows:
        by_berth[row['berth']].append(row)
    for group in by_berth.values():
        placed = []
        for row in sorted(group, key=lambda r: (r['eta'], r['etd'], r['vessel_id'])):
            mods = modules_as_set(row['modules'])
            length = row['etd'] - row['eta']
            start = row['eta']
            while True:
                blocking = [end for s, end, m in placed
                            if s < start + length and start < end and m & mods]
                if not blocking:
                    break
                start = max(blocking)
            placed.append((start, start + length, mods))
            if start != row['eta']:
                changes.append({'vessel_id': row['vessel_id'], 'new_eta': format_time(start),
                                'new_etd': format_time(start + length)})
    return changes


def rows_from_case(case):
    return [{'vessel_id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'],
             'eta': parse_time(r['eta']), 'etd': parse_time(r['etd'])} for r in case['rows']]


def rows_to_csv(rows):
    """The table every agent receives. Modules are written out, as in the M4 baseline."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator='\n')
    writer.writerow(['vessel_id', 'berth', 'modules', 'eta', 'etd', 'duration_min'])
    for r in rows:
        writer.writerow([r['vessel_id'], r['berth'],
                         ','.join(map(str, sorted(modules_as_set(r['modules'])))),
                         format_time(r['eta']), format_time(r['etd']), duration_min(r)])
    return buf.getvalue()


def apply_changes(rows, changes):
    """Mechanically apply well-formed changes. Nothing is repaired or validated here."""
    by_id = {r['vessel_id']: dict(r) for r in rows}
    for change in changes if isinstance(changes, list) else []:
        if not isinstance(change, dict) or change.get('vessel_id') not in by_id:
            continue
        eta, etd = parse_time(change.get('new_eta')), parse_time(change.get('new_etd'))
        if eta is not None and etd is not None:
            by_id[change['vessel_id']].update(eta=eta, etd=etd)
    return [by_id[r['vessel_id']] for r in rows]


def minutes_between(later, earlier):
    return (later - earlier) / timedelta(minutes=1)
