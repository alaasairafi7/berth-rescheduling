# M6 and M7: Multi-Agent Treatment, Tools and Results

> **M7 (after the M5 feedback):** tools for the agents (`tools.py`, `tool_systems.py`), the request set (`language_set.py`, `golden_set/language_set.json`), seven ablations and a second LLM. All runs are in the `results_*` folders and `python final_report.py` rebuilds every table of the paper (`results/report/final/report.md`). The rest of this README describes M6.

Five LLM agents, compared with the M5 baselines on the same 50 golden-set cases and the same three seeds (11, 23, 47).
All 600 runs are saved in `results/runs/`, so every number below can be regenerated without an API key.

## How to run

Re-score the saved runs and write the report (no API calls, no cost):

```bash
pip install -r requirements.txt
python report.py --milestone M6
```

The report goes to `results/report/M6/report.md`, with figures and per-case and per-seed CSV files. `M6_multi_agent.ipynb` does the same on Google Colab; it contains all the code and gives the identical report. To repeat the experiment from scratch, set `DEEPSEEK_API_KEY` and run `python run_experiment.py --conditions do_nothing fcfs single multi --out results_new`, then `python report.py --out results_new --milestone M6`.

Tests (no key needed): `python -m unittest discover -s tests -v`.

## The multi-agent system

| Agent | Responsibility | Receives | Returns |
|---|---|---|---|
| Berth | Occupancy timeline of each quay module | The schedule table | Timeline per module |
| Conflict Detection | Conflicting pairs, module by module | The module timelines | Conflict pairs |
| Conflict Resolution | Proposal of delayed times | Table, detected conflicts, feedback | Changes |
| Vessel | Checks each moved vessel: no earlier ETA, same duration | Original table, proposal | Objections |
| Coordinator | Approves, or asks for a revision with feedback | Proposal, objections, remaining conflicts | Decision |

- **Topology:** supervisor. The Coordinator holds the decision.
- **Collaboration:** a fixed sequence (Berth → Detection → Resolution → Vessel → Berth → Detection → Coordinator) with a revision loop.
- **Protocol:** JSON messages. Python checks that each reply has its expected top-level field, retries an invalid reply up to 3 times, applies the proposed changes to the table before the re-check, and passes the messages on.
- **Termination:** the first of: no conflicts detected in the original table; the Coordinator approves; 3 proposals; an agent never produces a valid reply.

All LLM calls use `deepseek-flash` (V4.1-Flash-1017, released 17 October 2026) at temperature 0.2. The single agent and the five agents share the same conflict rule and constraint text.

## Results (mean ± SD across three seeds)

| Metric | Do-nothing | FCFS | Single agent | Multi-agent |
|---|---|---|---|---|
| **Solved cases (%)** | 16.0 ± 0.0 | 100.0 ± 0.0 | 33.3 ± 3.1 | **52.0 ± 3.5** |
| Solved, cases with conflicts (%) | 0.0 ± 0.0 | 100.0 ± 0.0 | 34.9 ± 3.6 | 42.9 ± 4.1 |
| Solved, cases without conflicts (%) | 100.0 ± 0.0 | 100.0 ± 0.0 | 25.0 ± 0.0 | 100.0 ± 0.0 |
| CRR, real cases (%) | 0.0 ± 0.0 | 100.0 ± 0.0 | 5.8 ± 19.5 | 41.0 ± 2.9 |
| New conflicts (pairs) | 0.0 ± 0.0 | 0.0 ± 0.0 | 36.0 ± 9.5 | 1.3 ± 1.2 |
| Runs with no constraint violation (%) | 100.0 ± 0.0 | 100.0 ± 0.0 | 55.3 ± 3.1 | 99.3 ± 1.2 |
| Detection precision / recall, real cases | n/a / 0.000 | 1.000 / 1.000 | 0.133 / 0.776 | 0.799 / 0.404 |
| pass@3 / pass^3 | 0.16 / 0.16 | 1.00 / 1.00 | 0.46 / 0.22 | 0.68 / 0.40 |
| Tokens per case | 0 | 0 | 4,429 ± 195 | 9,362 ± 761 |
| Latency per case (s) | ≈ 0 | ≈ 0 | 5.5 ± 0.2 | 14.9 ± 1.2 |
| Billed cost, full run (USD) | 0 | 0 | 0.13 | 0.40 |

**Paired tests by case** (multi-agent minus single agent; the four primary tests are Holm-adjusted):

| Measure | Difference | 95% CI | Test | p | Holm p |
|---|---|---|---|---|---|
| Solved, all 50 cases | +0.187 | [0.047, 0.340] | McNemar (13 gained / 5 lost) | 0.096 | 0.096 |
| Remaining conflicts after rejection, 42 conflict cases | −0.444 | [−1.103, 0.238] | Wilcoxon | 0.026 | 0.052 |
| Tokens per case | +4,933 | [3,127, 7,013] | Wilcoxon | < 0.001 | < 0.001 |
| Latency per case (s) | +9.37 | [6.66, 12.48] | Wilcoxon | < 0.001 | < 0.001 |

## Findings

- **The multi-agent system solved more cases, but the difference is not significant** after Holm adjustment. Most of the gain comes from the 8 cases without conflicts, where the single agent moved vessels for no reason; on cases with conflicts the difference is +7.9 points [−5.6, 21.4].
- **It removed the single agent's invalid moves and false alarms:** new conflicts fell from 36.0 to 1.3 pairs, and runs without constraint violations rose from 55.3% to 99.3%.
- **Its weak step is the Detection agent.** 66 of the 72 failed runs on cases with conflicts ended because Detection reported no conflict in the original table, although every conflict was visible in the Berth agent's timeline in all 66.
- **The checking roles are imperfect:** Vessel raised false objections on 37 of 87 valid proposals, and the Coordinator sent 16 solved proposals back for revision.
- **Delay did not improve:** on the 27 runs that both systems solved, delay was 1,176 against 1,194 minutes per case.
- **It cost more:** 2.1 times the tokens, 3.1 times the billed cost and 2.7 times the time per case.
- **Plain code did best:** FCFS solved every case at no token cost, with total delay 1.32 times the optimum.
- **Ablation (from the logs):** stopping after one proposal lowers the multi-agent system from 52.0% to 47.3% and saves 21% of its tokens; the single agent's self-review adds nothing (34.0% after one answer, 33.3% after review).

## Corrections since M5

- **Scoring.** A case without conflicts now counts as solved only if no vessel is moved, which is the stated correct answer. In M5 five single-agent runs that moved vessels were counted as solved; the single agent's score changes from 36.7% to 33.3%. The test `test_moving_vessels_without_a_conflict_is_not_solved` covers this.
- **Average added delay** now counts only later starts; earlier arrivals are reported as violations instead of reducing the delay.
- **Cost** uses the official deepseek-flash list price (0.15 / 0.60 USD per 1M input / output tokens, off-peak) and the amount actually billed, instead of the assumed price used in M5.

## Limitations

- **Not a single factor.** Python applies each proposal to the table before the multi-agent re-check, while the single agent must apply its own changes mentally; and the multi-agent system may make up to 17 calls per case against 3.
- **No tools.** Both LLM conditions do date arithmetic and conflict checks themselves.
- **Seeds** set the row order of the table; the seed is not sent to the API, so sampling is not fixed.
- **The golden set is not disjoint from development:** the 47 conflicts were seen by the M4 agent, and its lessons shaped the prompts.
- **Near-duplicate cases:** R35 and R36 share 11 vessels and the same 5 conflict pairs.
- **One model, one task, 50 cases, three seeds.** The results do not generalise to multi-agent systems in general.
