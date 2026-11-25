"""M7 tools, the tool-calling loop and request scoring, without any API call."""
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import tools
import tool_systems
from berth_core import rows_from_case
from llm import LLM
from score import request_problems, score_run

HERE = Path(__file__).resolve().parent.parent
GOLDEN = {c['case_id']: c for c in json.loads((HERE / 'golden_set' / 'golden_set.json').read_text())}
LANGUAGE = {c['case_id']: c for c in json.loads((HERE / 'golden_set' / 'language_set.json').read_text())}


class FakeClient:
    """Replays scripted replies: a tool call, then a final JSON answer."""
    def __init__(self, script):
        self.script, self.seen = list(script), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.seen.append(kw)
        content, calls = self.script.pop(0)
        message = NS(content=content, tool_calls=[NS(id=f'c{i}', function=NS(name=n, arguments=json.dumps(a)))
                                                  for i, (n, a) in enumerate(calls)])
        return NS(usage=NS(prompt_tokens=10, completion_tokens=5), model='fake',
                  choices=[NS(message=message)])


def fake_llm(script):
    llm = LLM.__new__(LLM)
    llm.client, llm.model, llm.temperature = FakeClient(script), 'fake', 0.2
    llm.max_attempts, llm.max_tokens, llm.gate = 3, 100, threading.Semaphore(1)
    return llm


class Tools(unittest.TestCase):
    def test_optimal_matches_golden_optimum(self):
        for case_id in ('R01', 'R12', 'R35', 'S02'):
            case = GOLDEN[case_id]
            _, delay, status = tools.optimal(rows_from_case(case))
            self.assertEqual(status, 'optimal')
            self.assertAlmostEqual(delay, case['ground_truth']['optimal_total_delay_min'], delta=1)

    def test_check_reports_rule_violations(self):
        rows = rows_from_case(GOLDEN['R01'])
        v = rows[0]['vessel_id']
        result = tools.run_tool(rows, 'check_schedule', {'changes': [{'vessel_id': v, 'new_eta': '2020-01-01 00:00',
                                                                      'new_etd': '2020-01-01 01:00'}]})
        self.assertTrue(any('earlier' in p for p in result['rule_violations']))

    def test_bad_tool_arguments_return_an_error(self):
        result = tools.run_tool(rows_from_case(GOLDEN['R01']), 'find_conflicts', '{not json')
        self.assertIn('error', result)


class ToolLoop(unittest.TestCase):
    def test_tool_call_then_answer(self):
        rows = rows_from_case(GOLDEN['R01'])
        llm = fake_llm([('', [('find_conflicts', {'changes': []})]), ('{"conflicts": []}', [])])
        trace = []
        answer = llm.call_tools('detection', 'p', [{'role': 'user', 'content': 'x'}], trace, 0, rows,
                                ['find_conflicts'])
        self.assertEqual(answer, {'conflicts': []})
        self.assertEqual(trace[0]['tool_calls'][0]['result']['conflicts'][0]['a'], '72596-1')
        self.assertEqual(trace[0]['tokens_in'], 20)
        self.assertIn('tools', llm.client.seen[0])

    def test_tool_not_given_to_the_agent_is_refused(self):
        rows = rows_from_case(GOLDEN['R01'])
        llm = fake_llm([('', [('optimal_schedule', {'no_delay': [], 'not_before': {}})]), ('{"conflicts": []}', [])])
        trace = []
        llm.call_tools('detection', 'p', [{'role': 'user', 'content': 'x'}], trace, 0, rows, ['find_conflicts'])
        self.assertIn('not available', trace[0]['tool_calls'][0]['result']['error'])


class Requests(unittest.TestCase):
    def test_oracle_meets_requests_and_fcfs_does_not_on_binding_cases(self):
        for case in LANGUAGE.values():
            rows = rows_from_case(case)
            oracle, _, _ = tools.optimal(rows, case['expected']['no_delay'], case['expected']['not_before'])
            self.assertEqual(request_problems(rows, oracle, case['expected']), [])
            if case['kind'] in ('urgent', 'not_ready', 'clash'):
                self.assertNotEqual(request_problems(rows, tools.fcfs(rows), case['expected']), [])

    def test_unmet_request_is_not_solved(self):
        case = LANGUAGE['L01']
        rows = rows_from_case(case)
        plain, _, _ = tools.optimal(rows)
        run = {'status': 'ok', 'terminated_by': 'approved', 'reported_conflicts': [], 'calls': [],
               'rounds': [{'round': 1, 'changes': plain}]}
        s = score_run(case, run)
        self.assertFalse(s['solved'])
        self.assertIn('request_not_met', s['failure_labels'])


class MultiTools(unittest.TestCase):
    def test_no_conflict_and_no_request_stops_after_detection(self):
        rows = rows_from_case(GOLDEN['N01'])
        llm = fake_llm([('', [('find_conflicts', {'changes': []})]), ('{"conflicts": []}', [])])
        run = tool_systems.run_multi_tools(rows, llm, 'N01', 11)
        self.assertEqual(run['terminated_by'], 'no_conflicts')
        self.assertEqual(len(run['calls']), 1)


if __name__ == '__main__':
    unittest.main()
