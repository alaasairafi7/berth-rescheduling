"""Tests for the demo adapter. No API key and no network: LLM runs use a fake model that replays saved calls.

    python -m unittest discover -s demo/tests -v
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adapter as B  # noqa: E402
from score import score_run  # noqa: E402


def wait(job, seconds=60):
    end = time.time() + seconds
    while not job.done and time.time() < end:
        time.sleep(0.05)
    return job


class ReplayLLM:
    """Stands in for llm.LLM: returns the saved replies of one run, in order, through the same trace list."""
    def __init__(self, saved_calls, fail=False):
        self.saved, self.fail = list(saved_calls), fail

    def _next(self, trace):
        if self.fail:
            raise RuntimeError('simulated API failure')
        rec = dict(self.saved.pop(0))
        trace.append(rec)
        return json.loads(rec['raw'])

    def call(self, sender, system, messages, trace, *a, **k):
        return self._next(trace)

    def call_tools(self, sender, system, messages, trace, *a, **k):
        return self._next(trace)


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = B.load_cases()
        cls.tmp = tempfile.TemporaryDirectory()
        B.LIVE_DIR = Path(cls.tmp.name)
        os.environ.pop('DEEPSEEK_API_KEY', None)

    def test_case_sets(self):
        self.assertEqual(sum(c['set'] == 'main' for c in self.cases.values()), 50)
        self.assertEqual(sum(c['set'] == 'language' for c in self.cases.values()), 18)

    def test_configs_follow_the_code(self):
        self.assertNotIn('multi', B.configs_for('language'))      # run_multi takes no requests
        self.assertNotIn('mip_requests', B.configs_for('main'))   # oracle needs expected constraints
        self.assertIn('multi_tools_no_vessel_agent', B.configs_for('language', include_ablations=True))
        self.assertNotIn('multi_tools_no_vessel_agent', B.configs_for('main', include_ablations=True))

    def test_metrics_equal_scorer(self):
        for cid, cfg in [('R17', 'single'), ('R20', 'multi'), ('L01', 'multi_tools'), ('L10', 'fcfs')]:
            case = self.cases[cid]
            run, path = B.load_replay(cfg, case, 11)
            self.assertIsNotNone(run, path)
            s, m = score_run(case, run), B.metrics(case, run)
            self.assertEqual(m['solved'], s['solved'])
            self.assertEqual(m['conflicts_after'], s['remaining_conflicts'])
            self.assertEqual(m['total_delay_min'], s['total_delay_min'])
            self.assertEqual(m['tokens'], s['tokens_in'] + s['tokens_out'])

    def test_replay_reproduces_paper_solved_rates(self):
        for cfg, expected in [('single', 33.3), ('multi', 52.0), ('multi_tools', 100.0)]:
            solved = [B.metrics(c, B.load_replay(cfg, c, seed)[0])['solved']
                      for seed in B.SEEDS for c in self.cases.values() if c['set'] == 'main']
            self.assertAlmostEqual(100 * sum(solved) / len(solved), expected, places=1)

    def test_optimal_only_when_equal_to_milp(self):
        case = self.cases['R20']
        m = B.metrics(case, B.load_replay('fcfs', case, 11)[0])
        self.assertTrue(m['solved'])
        self.assertFalse(m['optimality'].startswith('optimal'))   # FCFS is feasible, above the minimum here

    def test_missing_replay(self):
        self.assertEqual(B.load_replay('multi', self.cases['L01'], 11), (None, None))

    def test_schedule_frame_conflicts_match_answer_key(self):
        for cid in ('R20', 'R35', 'N01', 'L10'):
            case = self.cases[cid]
            _, pairs = B.schedule_frame(case)
            self.assertEqual(sorted(map(tuple, case['ground_truth']['reference_conflicts'])), pairs)

    def test_make_case_validation_and_new_key(self):
        case = self.cases['R17']
        with self.assertRaises(ValueError):
            B.make_case(case, [{'vessel_id': '74376-1', 'eta': 'bad', 'etd': '2025-05-08 19:00'}])
        edited = B.make_case(case, [{'vessel_id': '74376-1', 'eta': '2025-05-06 08:00', 'etd': '2025-05-07 19:00'}])
        self.assertTrue(edited['edited'])
        self.assertEqual(len(edited['ground_truth']['reference_conflicts']), 3)
        self.assertEqual(edited['ground_truth']['optimal_total_delay_min'], 1908.0)
        same = B.make_case(case, case['rows'])
        self.assertNotIn('edited', same)
        req = B.make_case(case, None, {'from': 'vessel', 'text': 'keep 74340-1 on time'})
        self.assertTrue(req['custom_request'])

    def test_live_code_systems_need_no_key(self):
        for cfg in ('fcfs', 'mip'):
            job = wait(B.start_live(cfg, self.cases['R20']))
            self.assertIsNone(job.error)
            self.assertTrue(B.metrics(job.case, job.run)['solved'])
            self.assertTrue(Path(job.saved_to).exists())

    def test_live_llm_without_key_is_refused(self):
        with self.assertRaises(RuntimeError):
            B.start_live('multi_tools', self.cases['R17'])

    def test_unsupported_config_is_refused(self):
        with self.assertRaises(ValueError):
            B.start_live('multi', self.cases['L01'])

    def test_live_llm_trace_and_metrics(self):
        case = self.cases['L01']
        saved, _ = B.load_replay('multi_tools', case, 11)
        job = wait(B.start_live('multi_tools', case, 11, llm_factory=lambda job: ReplayLLM(saved['calls'])))
        self.assertIsNone(job.error)
        self.assertEqual([c['agent'] for c in job.trace], [c['agent'] for c in saved['calls']])
        self.assertEqual(B.metrics(case, job.run)['solved'], B.metrics(case, saved)['solved'])

    def test_live_llm_failure_is_reported(self):
        job = wait(B.start_live('single', self.cases['R17'], 11, llm_factory=lambda job: ReplayLLM([], fail=True)))
        self.assertIn('simulated API failure', job.error)
        self.assertIsNone(job.run)

    def test_results_tables(self):
        t = B.load_results()
        main = {r['Condition']: r for r in t['Conditions, main set']}
        self.assertEqual(B.mean_sd(main['LLM only: multi-agent']['Solved (%)']), (52.0, 3.5))
        self.assertEqual(B.mean_sd(main['LLM only: single agent']['Solved (%)']), (33.3, 3.1))
        self.assertEqual(B.mean_sd('n/a'), (None, None))


if __name__ == '__main__':
    unittest.main()
