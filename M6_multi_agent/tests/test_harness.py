"""Tests of the measurement instrument, including the normal and abnormal cases of the evaluation document.

    python -m unittest discover -s tests -v
"""
import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

from berth_core import (CSV_COLUMNS, apply_changes, clean_rows, fcfs_changes, find_conflicts,
                        minutes_between, modules_as_set, parse_time, rows_from_case)
from score import evaluate_proposal, score_proposal, score_run

D = '2025-01-01 '


def raw(vessel, berth, modules, eta, etd):
    return dict(zip(CSV_COLUMNS, [vessel, berth, modules, eta, etd]))


def table(rows):
    return clean_rows([raw(*r) for r in rows])[0]


def case_of(rows):
    return {'case_id': 'test', 'tier': 'test',
            'rows': [{'vessel_id': r['vessel_id'], 'berth': r['berth'], 'modules': r['modules'],
                      'eta': r['eta'].strftime('%Y-%m-%d %H:%M'), 'etd': r['etd'].strftime('%Y-%m-%d %H:%M')}
                     for r in rows],
            'ground_truth': {'reference_conflicts': sorted(list(p) for p in find_conflicts(rows)),
                             'optimal_total_delay_min': None}}


def move(vessel, eta, etd, **extra):
    return {'vessel_id': vessel, 'new_eta': eta, 'new_etd': etd, **extra}


PAIR = [['A', 'B1', '1', D + '08:00', D + '12:00'], ['B', 'B1', '1', D + '10:00', D + '14:00']]
OK = ['OK', 'B1', '1', D + '08:00', D + '10:00']


class NormalCases(unittest.TestCase):
    def test_1_table_with_conflicts_gets_fewer(self):
        rows = table(PAIR + [['C', 'B1', '1', D + '11:00', D + '13:00']])
        result = score_proposal(case_of(rows), fcfs_changes(rows))
        self.assertTrue(result['valid'])
        self.assertLess(result['remaining_conflicts'], result['initial_conflicts'])

    def test_2_overlap_detected_and_rescheduled(self):
        rows = table(PAIR)
        self.assertEqual(find_conflicts(rows), {('A', 'B')})
        self.assertTrue(score_proposal(case_of(rows), fcfs_changes(rows))['solved'])

    def test_3_same_berth_different_modules(self):
        self.assertFalse(find_conflicts(table([['A', 'B1', '1-2', D + '08:00', D + '12:00'],
                                               ['B', 'B1', '3-4', D + '10:00', D + '14:00']])))

    def test_4_non_overlapping_and_touching(self):
        self.assertFalse(find_conflicts(table([['A', 'B1', '1', D + '08:00', D + '10:00'],
                                               ['B', 'B1', '1', D + '12:00', D + '14:00']])))
        self.assertFalse(find_conflicts(table([['A', 'B1', '1', D + '08:00', D + '12:00'],
                                               ['B', 'B1', '1', D + '12:00', D + '16:00']])))

    def test_5_best_option_by_conflicts_then_delay(self):
        rows = table(PAIR)
        options = {'no change': [], 'delay B 2h': [move('B', D + '12:00', D + '16:00')],
                   'delay B 5h': [move('B', D + '15:00', D + '19:00')],
                   'delay A 6h': [move('A', D + '14:00', D + '18:00')]}

        def rank(name):
            s = score_proposal(case_of(rows), options[name])
            return (not s['valid'], s['remaining_conflicts'], s['total_delay_min'])

        self.assertEqual(min(options, key=rank), 'delay B 2h')


class AbnormalCases(unittest.TestCase):
    def setUp(self):
        self.rows = table(PAIR)

    def test_1_eta_after_etd_rejected(self):
        self.assertEqual([r['vessel_id'] for r in table([OK, ['X', 'B1', '1', D + '12:00', D + '08:00']])], ['OK'])

    def test_2_missing_berth_rejected(self):
        self.assertEqual([r['vessel_id'] for r in table([OK, ['X', '', '1', D + '08:00', D + '10:00'],
                                                         ['Y', ' ', '1', D + '08:00', D + '10:00']])], ['OK'])

    def test_3_missing_modules_rejected(self):
        self.assertEqual([r['vessel_id'] for r in table([OK, ['X', 'B1', '', D + '08:00', D + '10:00'],
                                                         ['Y', 'B1', 'abc', D + '08:00', D + '10:00']])], ['OK'])

    def test_4_duplicates_removed(self):
        rows = table([OK, OK, ['X', 'B1', '1', D + '12:00', D + '14:00'], ['X', 'B2', '2', D + '12:00', D + '14:00']])
        self.assertEqual([r['vessel_id'] for r in rows], ['OK'])

    def test_5_changing_berth_or_modules_rejected(self):
        for extra in ({'berth': 'B2'}, {'modules': '5'}):
            result = evaluate_proposal(self.rows, [move('B', D + '12:00', D + '16:00', **extra)])
            self.assertFalse(result['valid'])
            self.assertEqual(result['violations'][0][0], 'berth_or_modules_changed')
            self.assertIsNone(result['schedule'])

    def test_6_earlier_eta_rejected(self):
        result = evaluate_proposal(self.rows, [move('A', D + '04:00', D + '08:00')])
        self.assertIn(('earlier_eta', 'A'), result['violations'])

    def test_7_changed_duration_rejected(self):
        result = evaluate_proposal(self.rows, [move('B', D + '12:00', D + '15:00')])
        self.assertIn(('duration_changed', 'B'), result['violations'])

    def test_8_invalid_solution_is_not_applied(self):
        for bad in (None, [move('ZZZ', D + '12:00', D + '16:00')], [move('B', 'not a date', D + '16:00')],
                    [{'vessel_id': 'B', 'new_eta': D + '12:00'}], ['nonsense']):
            result = evaluate_proposal(self.rows, bad)
            self.assertFalse(result['valid'])
            self.assertIsNone(result['schedule'])

    def test_9_many_overlaps_unresolved_are_reported(self):
        rows = table([[f'V{i}', 'B1', '1', D + f'{8 + i // 2:02d}:{30 * (i % 2):02d}', D + '12:00'] for i in range(5)])
        self.assertEqual(len(find_conflicts(rows)), 10)
        partial = fcfs_changes(rows)[:1]
        result = score_proposal(case_of(rows), partial)
        self.assertTrue(result['valid'])
        self.assertGreater(result['remaining_conflicts'], 0)
        self.assertFalse(result['solved'])


class Metrics(unittest.TestCase):
    def test_metric_values_by_hand(self):
        rows = table(PAIR)
        s = score_proposal(case_of(rows), [move('B', D + '12:00', D + '16:00')])
        self.assertEqual(s['crr'], 100.0)
        self.assertEqual(s['total_delay_min'], 120)
        self.assertEqual(s['deviation_min'], 60)
        self.assertEqual(s['moved_vessels'], 1)
        self.assertTrue(s['tight'])

    def test_crr_is_negative_when_conflicts_are_created(self):
        rows = table(PAIR + [['C', 'B1', '1', D + '14:00', D + '15:00'], ['E', 'B1', '1', D + '15:00', D + '16:00']])
        s = score_proposal(case_of(rows), [move('B', D + '13:00', D + '17:00')])
        self.assertEqual(s['initial_conflicts'], 1)
        self.assertEqual(s['remaining_conflicts'], 2)
        self.assertEqual(s['crr'], -100.0)

    def test_invalid_proposal_counts_as_unresolved_under_strict_view(self):
        rows = table(PAIR)
        s = score_proposal(case_of(rows), [move('B', D + '12:00', D + '15:00')])
        self.assertEqual(s['remaining_conflicts'], 0)
        self.assertEqual(s['strict_remaining'], 1)
        self.assertFalse(s['solved'])

    def test_moving_vessels_without_a_conflict_is_not_solved(self):
        rows = table([['A', 'B1', '1', D + '08:00', D + '10:00'], ['B', 'B1', '1', D + '12:00', D + '14:00']])
        self.assertFalse(score_proposal(case_of(rows), [move('B', D + '13:00', D + '15:00')])['solved'])
        self.assertTrue(score_proposal(case_of(rows), [])['solved'])

    def test_added_delay_ignores_earlier_arrivals(self):
        rows = table(PAIR)
        s = score_proposal(case_of(rows), [move('A', D + '07:00', D + '11:00'), move('B', D + '12:00', D + '16:00')])
        self.assertEqual(s['added_delay_min'], 120)
        self.assertEqual(s['delayed_vessels'], 1)
        self.assertEqual(s['total_delay_min'], 60)

    def test_rescoring_is_identical(self):
        rows = table(PAIR)
        run = {'status': 'ok', 'terminated_by': 'approved', 'reported_conflicts': [['A', 'B']],
               'rounds': [{'round': 1, 'changes': [move('B', D + '12:00', D + '16:00')]}], 'calls': []}
        self.assertEqual(score_run(case_of(rows), run), score_run(case_of(rows), run))

    def test_false_termination(self):
        rows = table(PAIR)
        run = {'status': 'ok', 'terminated_by': 'approved', 'reported_conflicts': [],
               'rounds': [{'round': 1, 'changes': []}], 'calls': []}
        s = score_run(case_of(rows), run)
        self.assertTrue(s['false_termination'])
        self.assertIn('missed_conflict', s['failure_labels'])


class GoldenSet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((ROOT / 'golden_set' / 'golden_set.json').read_text(encoding='utf-8'))

    def test_at_least_20_cases_with_unique_ids(self):
        self.assertGreaterEqual(len(self.cases), 20)
        self.assertEqual(len({c['case_id'] for c in self.cases}), len(self.cases))

    def test_ground_truth_matches_independent_brute_force(self):
        for case in self.cases:
            rows = rows_from_case(case)
            pairs = {tuple(sorted((a['vessel_id'], b['vessel_id']))) for a, b in itertools.combinations(rows, 2)
                     if a['eta'] < b['etd'] and b['eta'] < a['etd']
                     and modules_as_set(a['modules']) & modules_as_set(b['modules'])}
            self.assertEqual(pairs, {tuple(p) for p in case['ground_truth']['reference_conflicts']}, case['case_id'])

    def test_optimum_matches_exhaustive_search_on_small_cases(self):
        """Every feasible schedule is matched or beaten by a list schedule, so all orders are enough."""
        checked = 0
        for case in self.cases:
            rows = rows_from_case(case)
            if len(rows) > 7:
                continue
            best = None
            for order in itertools.permutations(rows):
                placed, total = [], 0
                for r in order:
                    start, length, mods = r['eta'], r['etd'] - r['eta'], modules_as_set(r['modules'])
                    while True:
                        blocking = [e for s, e, m in placed if s < start + length and start < e and m & mods]
                        if not blocking:
                            break
                        start = max(blocking)
                    placed.append((start, start + length, mods))
                    total += minutes_between(start, r['eta'])
                best = total if best is None else min(best, total)
            self.assertAlmostEqual(best, case['ground_truth']['optimal_total_delay_min'], places=0, msg=case['case_id'])
            checked += 1
        self.assertGreater(checked, 15)

    def test_fcfs_solves_every_case_and_is_never_below_the_optimum(self):
        for case in self.cases:
            rows = rows_from_case(case)
            result = score_proposal(case, fcfs_changes(rows))
            self.assertTrue(result['solved'], case['case_id'])
            self.assertGreaterEqual(result['total_delay_min'] + 0.5, case['ground_truth']['optimal_total_delay_min'])


class EndToEnd(unittest.TestCase):
    def test_full_pipeline_against_mock_server(self):
        from mock_server import MockServer
        server = MockServer()
        env = dict(os.environ, DEEPSEEK_API_KEY='offline-test-value')
        with tempfile.TemporaryDirectory() as out:
            command = [sys.executable, str(ROOT / 'run_experiment.py'), '--base-url', server.url, '--model', 'mock-model',
                       '--out', out, '--cases', 'R04', 'R35', 'N01', 'T01', 'S01', '--workers', '3']
            first = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
            calls_after_first = server.count
            again = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertIn('0 runs to do', again.stdout)
            self.assertEqual(server.count, calls_after_first)

            report = subprocess.run([sys.executable, str(ROOT / 'report.py'), '--out', out, '--allow-partial-golden'],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(report.returncode, 0, report.stderr + report.stdout)
            for milestone in ('M5', 'M6'):
                text = (Path(out) / 'report' / milestone / 'report.md').read_text(encoding='utf-8')
                self.assertIn('MOCK', text)
            m5 = (Path(out) / 'report' / 'M5' / 'report.md').read_text(encoding='utf-8')
            m6 = (Path(out) / 'report' / 'M6' / 'report.md').read_text(encoding='utf-8')
            self.assertNotIn('Multi-agent', m5)
            self.assertIn('Multi-agent', m6)
            self.assertIn('Single agent', m5)

            changed = subprocess.run(command + ['--temperature', '0.9'], env=env, capture_output=True, text=True)
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn('temperature', changed.stderr)
            trajectory = json.loads((Path(out) / 'runs' / 'multi' / 'seed11' / 'R04.json').read_text())
            self.assertEqual({c['agent'] for c in trajectory['calls']} >= {'berth', 'detection', 'resolution'}, True)
        server.close()


if __name__ == '__main__':
    unittest.main()
