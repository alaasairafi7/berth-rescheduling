"""Run the conditions on the golden set. Every case x seed x condition saves a trajectory file.

Safe to stop and restart: finished runs are skipped.

    python run_experiment.py                               # everything (needs DEEPSEEK_API_KEY)
    python run_experiment.py --conditions do_nothing fcfs  # the non-LLM conditions only
"""
import argparse
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import systems
import tool_systems
from berth_core import rows_from_case
from llm import LLM, InfrastructureFailure

HERE = Path(__file__).parent
GOLDEN = HERE / 'golden_set' / 'golden_set.json'
SETS = {'main': GOLDEN, 'language': HERE / 'golden_set' / 'language_set.json'}
CONDITIONS = {**systems.CONDITIONS, **tool_systems.CONDITIONS}
LLM_CONDITIONS = systems.LLM_CONDITIONS + tool_systems.LLM_CONDITIONS
SWAP_CONDITIONS = ('multi_role_swap', 'multi_tools_role_swap')
SEEDS = [11, 23, 47]


def load_golden(path=GOLDEN):
    body = path.read_text(encoding='utf-8')
    expected = path.with_suffix('.sha256').read_text().strip()
    digest = hashlib.sha256(body.encode()).hexdigest()
    if digest != expected:
        raise SystemExit(f'{path.name} does not match its sha256 file: the set has been changed.')
    return json.loads(body), digest


def run_path(out, condition, seed, case_id):
    return Path(out) / 'runs' / condition / f'seed{seed}' / f'{case_id}.json'


def run_one(condition, seed, case, llm, out):
    path = run_path(out, condition, seed, case['case_id'])
    run = CONDITIONS[condition](rows_from_case(case), llm, case['case_id'], seed,
                                requests=case.get('requests'), expected=case.get('expected'))
    run.update(condition=condition, seed=seed, case_id=case['case_id'])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(run, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(temporary, path)
    return run['status']


def save_config(args, digest):
    """Module 6 reproducibility checklist: model, temperature, seeds, prompts, step limit, task set."""
    config_path = Path(args.out) / 'run_config.json'
    config = json.loads(config_path.read_text()) if config_path.exists() else {}
    settings = dict(
        model=args.model, base_url=args.base_url, temperature=args.temperature, seeds=args.seeds,
        max_rounds=systems.MAX_ROUNDS, price_in_per_m=args.price_in, price_out_per_m=args.price_out,
        golden_set_sha256=digest, tools='none',
        detection_model=args.detection_model,
        swap_role=args.swap_role if args.detection_model else None,
        max_tokens=args.max_tokens, detection_max_tokens=args.detection_max_tokens,
        prompts={name: getattr(systems, name) for name in
                 ['SINGLE_PROMPT', 'SINGLE_REVIEW', 'BERTH_PROMPT', 'DETECTION_PROMPT',
                  'RESOLUTION_PROMPT', 'VESSEL_PROMPT', 'COORDINATOR_PROMPT']})
    if args.set == 'language' or any(c in tool_systems.CONDITIONS for c in args.conditions):
        settings['request_policy'] = systems.REQUEST_POLICY
        settings['tool_prompts'] = {name: getattr(tool_systems, name) for name in
                                    ['SINGLE_TOOLS_PROMPT', 'SINGLE_TOOLS_REVIEW', 'DETECTION_TOOLS_PROMPT',
                                     'BERTH_TOOLS_PROMPT', 'VESSEL_TOOLS_PROMPT', 'COORDINATOR_AGREE_PROMPT',
                                     'RESOLUTION_TOOLS_PROMPT', 'COORDINATOR_TOOLS_PROMPT', 'TOOL_NOTE']}
        settings['max_tool_calls'] = tool_systems.MAX_TOOL_CALLS
        settings['tools'] = tool_systems.ALL_TOOLS
        settings['case_set'] = args.set
    # M5 and M6 are run separately but must stay comparable.
    # Running more seeds later is allowed: the folder records every seed it holds.
    settings['seeds'] = sorted(set(config.get('seeds', [])) | set(args.seeds))
    changed = [key for key, value in settings.items() if key in config and config[key] != value and key != 'seeds']
    if changed:
        raise SystemExit(f'These settings differ from the runs already in {args.out}: {changed}. '
                         f'Use the same settings, or a new --out folder for a separate experiment.')
    config.update(settings)
    config.setdefault('started', time.strftime('%Y-%m-%d %H:%M:%S'))
    config['last_run'] = time.strftime('%Y-%m-%d %H:%M:%S')
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=1, ensure_ascii=False), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--conditions', nargs='+', default=['do_nothing', 'fcfs', 'single', 'multi'],
                        choices=list(CONDITIONS))
    parser.add_argument('--set', default='main', choices=list(SETS),
                        help='main: the 50-case golden set; language: the 16 cases with free-text requests')
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--cases', nargs='+', help='only these case ids (for a quick trial)')
    parser.add_argument('--workers', type=int, default=5, help='keep at or below the API concurrency limit')
    parser.add_argument('--model', default='deepseek-chat')
    parser.add_argument('--base-url', default='https://api.deepseek.com')
    parser.add_argument('--temperature', type=float, default=0.2)
    parser.add_argument('--price-in', type=float, default=0.28, help='USD per 1M input tokens')
    parser.add_argument('--price-out', type=float, default=0.42, help='USD per 1M output tokens')
    parser.add_argument('--max-tokens', type=int, default=8192,
                        help='reply limit per call; thinking models need more, because thinking counts')
    parser.add_argument('--detection-max-tokens', type=int,
                        help='reply limit for the Detection model only (default: --max-tokens)')
    parser.add_argument('--detection-model', help='a different model for one agent, Detection unless --swap-role '
                        'says otherwise (condition multi_role_swap); use a new --out folder')
    parser.add_argument('--swap-role', nargs='+', default=['detection'],
                        choices=['berth', 'detection', 'resolution', 'vessel', 'coordinator'],
                        help='the agent that gets --detection-model (default: detection)')
    parser.add_argument('--out', default=str(HERE / 'results'))
    args = parser.parse_args()

    if any(c in SWAP_CONDITIONS for c in args.conditions) != bool(args.detection_model):
        raise SystemExit('Use --detection-model together with a role-swap condition, and only then.')
    cases, digest = load_golden(SETS[args.set])
    if args.cases:
        cases = [c for c in cases if c['case_id'] in args.cases]
    save_config(args, digest)

    needs_llm = any(c in LLM_CONDITIONS for c in args.conditions)
    llm = (LLM(args.model, args.base_url, args.temperature, max_tokens=args.max_tokens, max_workers=args.workers)
           if needs_llm else None)
    if args.detection_model:
        role_llm = LLM(args.detection_model, args.base_url, args.temperature,
                       max_tokens=args.detection_max_tokens or args.max_tokens, max_workers=args.workers)
        for role in args.swap_role:
            systems.ROLE_LLM[role] = role_llm

    jobs = [(condition, seed, case) for condition in args.conditions for seed in args.seeds for case in cases
            if not run_path(args.out, condition, seed, case['case_id']).exists()]
    print(f'{len(jobs)} runs to do ({len(args.conditions)} conditions x {len(args.seeds)} seeds x '
          f'{len(cases)} cases, finished runs skipped)')

    done, infrastructure = 0, []
    with ThreadPoolExecutor(args.workers) as pool:
        futures = {pool.submit(run_one, *job[:3], llm, args.out): job for job in jobs}
        for future in as_completed(futures):
            condition, seed, case = futures[future]
            try:
                status = future.result()
            except InfrastructureFailure as exc:
                infrastructure.append(f'{condition}/seed{seed}/{case["case_id"]}: {exc}')
                continue
            done += 1
            if done % 25 == 0 or status != 'ok':
                print(f'  {done}/{len(jobs)}  last: {condition} seed {seed} {case["case_id"]} -> {status}', flush=True)

    print(f'Finished {done}/{len(jobs)} runs.')
    if infrastructure:
        print(f'{len(infrastructure)} runs stopped by API problems and were NOT saved. '
              f'Fix the problem and run this command again. First error:\n  {infrastructure[0]}')
        raise SystemExit(1)


if __name__ == '__main__':
    main()
