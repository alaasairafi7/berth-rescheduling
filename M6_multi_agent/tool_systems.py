"""M7 conditions with tools, after the M5 feedback (points 1-3 and 5).

    mip             the exact minimum-delay schedule (MILP), no LLM; it cannot read requests
    mip_requests    the same MILP given the expected constraints written in the case (reference only)
    single_tools    one LLM agent with all four tools
    multi_tools     five LLM agents with the same tools: Detection, Berth (terminal side),
                    Vessel (vessel side), Resolution and Coordinator
    multi_tools_*   ablations: one tool or one role removed at a time

The single agent and the team get the same tools, the same model, the same requests, the same rules and
the same budget of answers (MAX_ROUNDS), so the only difference is one agent versus five. The LLM decides
which tool to call and with which arguments; Python only runs the tool on the case's table.
"""
import json
import time

import tools
from berth_core import rows_to_csv
from llm import AgentFailure
from systems import (CONFLICT_RULE, MAX_ROUNDS, MOVE_RULES, REQUEST_POLICY, ROLE_LLM, TABLE_NOTE, _record,
                     check_changes, check_conflicts, check_decision, check_single, seeded_order, with_requests)

ALL_TOOLS = ['find_conflicts', 'check_schedule', 'fcfs_schedule', 'optimal_schedule']
MAX_TOOL_CALLS = 8

TOOL_NOTE = """Tools do exact time arithmetic on the original table: use them instead of computing times
yourself. Changes are always relative to the original table and list moved vessels only."""

CONSTRAINTS_JSON = '{"no_delay": ["vessel_id"], "not_before": {"vessel_id": "YYYY-MM-DD HH:MM"}}'


# ---- single agent with tools --------------------------------------------------------------
SINGLE_TOOLS_PROMPT = f"""You are a vessel berth scheduling agent.
You receive: {TABLE_NOTE}
Then a list of requests (possibly none).

{CONFLICT_RULE}
{MOVE_RULES}

{REQUEST_POLICY}

{TOOL_NOTE}
TASK: list every conflicting pair in the ORIGINAL schedule, decide which requests create constraints, and give
changes so that the final schedule has no conflict, breaks no rule, meets the constraints, and has minimal
total delay. Check your final changes with a tool before you answer.

Reply with ONLY this JSON:
{{"conflicts": [{{"a": "vessel_id_A", "b": "vessel_id_B", "shared_modules": [3, 4]}}],
 "constraints": {CONSTRAINTS_JSON},
 "changes": [{{"vessel_id": "ID", "new_eta": "YYYY-MM-DD HH:MM", "new_etd": "YYYY-MM-DD HH:MM"}}],
 "approved": false,
 "notes": "one short sentence"}}
Use empty lists when there are no conflicts and no constraints."""

SINGLE_TOOLS_REVIEW = """Now validate your own answer with the tools: the conflicts, the constraints from the
requests, and every change. Reply with the same JSON, complete and corrected. Set "approved" to true only if
your schedule has no conflict, breaks no rule and meets every constraint."""


def run_single_tools(rows, llm, case_id, seed, requests=None, tool_names=ALL_TOOLS, **_):
    start = time.perf_counter()
    calls, rounds, reported = [], [], []
    messages = [{'role': 'user', 'content': with_requests(rows_to_csv(seeded_order(rows, case_id, seed)), requests)}]
    terminated_by = 'max_rounds'
    try:
        for round_no in range(1, MAX_ROUNDS + 1):
            answer = llm.call_tools('single', SINGLE_TOOLS_PROMPT, messages, calls, round_no, rows, tool_names,
                                    check_single, MAX_TOOL_CALLS)
            reported = answer['conflicts']
            rounds.append({'round': round_no, 'changes': answer['changes'], 'constraints': answer.get('constraints'),
                           'declared_ok': answer.get('approved') is True})
            if round_no == 1 and not answer['conflicts'] and not answer['changes']:
                terminated_by = 'no_conflicts'
                break
            if round_no > 1 and answer.get('approved') is True:
                terminated_by = 'approved'
                break
            messages += [{'role': 'assistant', 'content': calls[-1]['raw']},
                         {'role': 'user', 'content': SINGLE_TOOLS_REVIEW}]
    except AgentFailure as exc:
        return _record('agent_failure', 'agent_failure', reported, rounds, calls, start, str(exc))
    return _record('ok', terminated_by, reported, rounds, calls, start)


# ---- five agents with tools --------------------------------------------------------------
DETECTION_TOOLS_PROMPT = f"""You are the CONFLICT DETECTION AGENT.
You receive: {TABLE_NOTE}
{CONFLICT_RULE}
{TOOL_NOTE}
Report every conflicting pair in the ORIGINAL schedule, once, with its shared modules. Do not propose changes.
Reply with ONLY this JSON:
{{"conflicts": [{{"a": "vessel_id_A", "b": "vessel_id_B", "shared_modules": [3, 4]}}]}}"""

BERTH_TOOLS_PROMPT = f"""You are the BERTH AGENT and you represent the TERMINAL in a negotiation about the schedule.
You receive the table and the requests.
{REQUEST_POLICY}
State the terminal's position: for which vessels the terminal cannot start service before a given time
(cargo, crane, pilot or inspection not ready). Only the terminal's side; the Vessel Agent speaks for the vessels.
Reply with ONLY this JSON:
{{"not_before": {{"vessel_id": "YYYY-MM-DD HH:MM"}}, "notes": "one short sentence per constraint, with its reason"}}
Use an empty object when the terminal has no constraint."""

VESSEL_TOOLS_PROMPT = f"""You are the VESSEL AGENT and you represent the VESSELS in a negotiation about the schedule.
You receive the table and the requests.
{REQUEST_POLICY}
State the vessels' position: which vessels must keep their scheduled time (urgent cargo, timetable, emergency).
Only the vessels' side; the Berth Agent speaks for the terminal.
Reply with ONLY this JSON:
{{"no_delay": ["vessel_id"], "notes": "one short sentence per vessel, with its reason"}}
Use an empty list when no vessel must keep its time."""

COORDINATOR_AGREE_PROMPT = f"""You are the COORDINATOR AGENT. The Berth Agent (terminal) and the Vessel Agent (vessels)
have stated their positions. Agree the constraints the schedule must meet.
{REQUEST_POLICY}
If a vessel appears in both positions, keep its not_before and drop it from no_delay.
Reply with ONLY this JSON:
{{"constraints": {CONSTRAINTS_JSON}, "notes": "one short sentence"}}"""

RESOLUTION_TOOLS_PROMPT = f"""You are the CONFLICT RESOLUTION AGENT. You propose a delayed timetable.
You receive the original table, the conflicts, the agreed constraints, and possibly your previous proposal with
the Coordinator's feedback.
{CONFLICT_RULE}
{MOVE_RULES}
- Meet every agreed constraint.
{TOOL_NOTE}
Always give the COMPLETE proposal relative to the original table: all moved vessels.
Reply with ONLY this JSON:
{{"changes": [{{"vessel_id": "ID", "new_eta": "YYYY-MM-DD HH:MM", "new_etd": "YYYY-MM-DD HH:MM"}}],
 "notes": "one short sentence"}}"""

COORDINATOR_TOOLS_PROMPT = f"""You are the COORDINATOR AGENT and you make the final decision on a proposal.
You receive the proposal and the agreed constraints.
{TOOL_NOTE}
Approve only when the proposal breaks no rule, leaves no conflict and meets every agreed constraint.
Otherwise ask for a revision with concrete feedback: which vessels, which rule, conflict or constraint.
Reply with ONLY this JSON:
{{"decision": "approve", "feedback": "one short paragraph"}}
where decision is "approve" or "revise"."""

# Resolution reads the requests itself when there is no negotiation (ablations without Berth and Vessel).
RESOLUTION_READS_REQUESTS = f"\n\nThe requests are also given to you.\n{REQUEST_POLICY}"


def check_constraints(answer):
    c = answer.get('constraints')
    if not isinstance(c, dict) or not isinstance(c.get('no_delay', []), list) \
            or not isinstance(c.get('not_before', {}), dict):
        raise ValueError('"constraints" must be {"no_delay": [...], "not_before": {...}}')


def check_not_before(answer):
    if not isinstance(answer.get('not_before'), dict):
        raise ValueError('"not_before" must be an object')


def check_no_delay(answer):
    if not isinstance(answer.get('no_delay'), list):
        raise ValueError('"no_delay" must be a list')


def run_multi_tools(rows, llm, case_id, seed, requests=None, drop_tools=(), drop_role=None, **_):
    """Detection -> negotiation (Berth, Vessel, Coordinator) -> Resolution <-> Coordinator, up to MAX_ROUNDS."""
    start = time.perf_counter()
    calls, rounds, reported = [], [], []
    table = rows_to_csv(seeded_order(rows, case_id, seed))
    available = [t for t in ALL_TOOLS if t not in drop_tools]

    def ask(agent, prompt, content, round_no, check, tool_names=()):
        model = ROLE_LLM.get(agent, llm)
        message = [{'role': 'user', 'content': content}]
        tool_names = [t for t in tool_names if t in available]
        if tool_names:
            return model.call_tools(agent, prompt, message, calls, round_no, rows, tool_names, check, MAX_TOOL_CALLS)
        return model.call(agent, prompt, message, calls, round_no, check)

    try:
        # 1. Detection
        if drop_role != 'detection':
            reported = ask('detection', DETECTION_TOOLS_PROMPT, table, 0, check_conflicts, ['find_conflicts'])['conflicts']
        # 2. Negotiation of the requests
        constraints = {'no_delay': [], 'not_before': {}}
        negotiated = bool(requests) and drop_role not in ('berth_and_vessel',)
        if negotiated:
            text = with_requests(table, requests)
            positions = {}
            if drop_role != 'berth':
                positions['terminal'] = ask('berth', BERTH_TOOLS_PROMPT, text, 0, check_not_before)
            if drop_role != 'vessel':
                positions['vessels'] = ask('vessel', VESSEL_TOOLS_PROMPT, text, 0, check_no_delay)
            constraints = ask('coordinator', COORDINATOR_AGREE_PROMPT, json.dumps(positions), 0,
                              check_constraints)['constraints']
        if drop_role != 'detection' and not reported and not constraints.get('no_delay') \
                and not constraints.get('not_before') and not (requests and not negotiated):
            rounds.append({'round': 1, 'changes': [], 'constraints': constraints, 'declared_ok': True})
            return _record('ok', 'no_conflicts', reported, rounds, calls, start)

        # 3. Resolution <-> Coordinator
        resolution_prompt = RESOLUTION_TOOLS_PROMPT + (RESOLUTION_READS_REQUESTS if requests and not negotiated else '')
        resolution_tools = ['optimal_schedule', 'fcfs_schedule', 'check_schedule'] + \
                           (['find_conflicts'] if drop_role == 'detection' else [])
        feedback = None
        for round_no in range(1, MAX_ROUNDS + 1):
            brief = {'original_table': table, 'detected_conflicts': reported if drop_role != 'detection'
                     else 'not given: find them with the tool', 'agreed_constraints': constraints}
            if requests and not negotiated:
                brief['requests'] = requests
            if feedback:
                brief.update(previous_proposal=rounds[-1]['changes'], coordinator_feedback=feedback)
            changes = ask('resolution', resolution_prompt, json.dumps(brief), round_no, check_changes,
                          resolution_tools)['changes']
            if drop_role == 'coordinator':
                rounds.append({'round': round_no, 'changes': changes, 'constraints': constraints, 'declared_ok': True})
                return _record('ok', 'approved', reported, rounds, calls, start)
            summary = {'proposed_changes': changes, 'agreed_constraints': constraints}
            decision = ask('coordinator', COORDINATOR_TOOLS_PROMPT, json.dumps(summary), round_no, check_decision,
                           ['check_schedule', 'find_conflicts'])
            approved = decision['decision'] == 'approve'
            rounds.append({'round': round_no, 'changes': changes, 'constraints': constraints, 'declared_ok': approved})
            if approved:
                return _record('ok', 'approved', reported, rounds, calls, start)
            feedback = decision.get('feedback')
    except AgentFailure as exc:
        return _record('agent_failure', 'agent_failure', reported, rounds, calls, start, str(exc))
    return _record('ok', 'max_rounds', reported, rounds, calls, start)


# ---- exact solver, no LLM --------------------------------------------------------------
def run_mip(rows, llm=None, case_id=None, seed=None, **_):
    start = time.perf_counter()
    ordered = seeded_order(rows, case_id, seed)
    changes, _, status = tools.optimal(ordered)
    reported = [[c['a'], c['b']] for c in tools.conflicts_after(ordered, [])]
    return _record('ok', 'approved', reported, [{'round': 1, 'changes': changes}], [], start)


def run_mip_requests(rows, llm=None, case_id=None, seed=None, expected=None, **_):
    """Reference: the MILP told the constraints the requests should produce (an oracle, not a system)."""
    start = time.perf_counter()
    ordered = seeded_order(rows, case_id, seed)
    expected = expected or {}
    changes, _, status = tools.optimal(ordered, expected.get('no_delay', []), expected.get('not_before', {}))
    reported = [[c['a'], c['b']] for c in tools.conflicts_after(ordered, [])]
    return _record('ok', 'approved', reported, [{'round': 1, 'changes': changes}], [], start)


def _ablation(**options):
    def run(rows, llm, case_id, seed, requests=None, **_):
        return run_multi_tools(rows, llm, case_id, seed, requests=requests, **options)
    return run


CONDITIONS = {
    'mip': run_mip,
    'mip_requests': run_mip_requests,
    'single_tools': run_single_tools,
    'multi_tools': run_multi_tools,
    'multi_tools_no_conflict_tool': _ablation(drop_tools=('find_conflicts',)),
    'multi_tools_no_check_tool': _ablation(drop_tools=('check_schedule',)),
    'multi_tools_no_solver_tools': _ablation(drop_tools=('optimal_schedule', 'fcfs_schedule')),
    'multi_tools_no_detection_agent': _ablation(drop_role='detection'),
    'multi_tools_no_berth_agent': _ablation(drop_role='berth'),
    'multi_tools_no_vessel_agent': _ablation(drop_role='vessel'),
    'multi_tools_no_coordinator': _ablation(drop_role='coordinator'),
    'multi_tools_role_swap': run_multi_tools,
}
LLM_CONDITIONS = tuple(c for c in CONDITIONS if c not in ('mip', 'mip_requests'))
