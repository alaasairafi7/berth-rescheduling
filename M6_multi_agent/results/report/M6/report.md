# M6: experimental condition and results

## Setup
- Golden set: 50 cases, SHA-256 `fd342bbebf934304…`
- Seeds: [11, 23, 47]. The seed sets the row order of the table given to the system; all conditions get the same order.
- Model requested: `deepseek-chat`; model reported by the API: `deepseek-flash`
- Temperature 0.2, at most 3 rescheduling attempts, tools: none
- Prices: 0.15 / 0.6 USD per 1M input / output tokens, the official off-peak list price (cache discounts ignored)
- Last run: 2026-11-07 16:14:40

Cells show mean ± sample SD across seeds [min–max]. With three seeds, the SD is a rough spread, not a precise estimate.

## Results by condition
| Metric | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| Solved cases: valid and conflict-free (%) | 16.0 ± 0.0 [16.0–16.0] | 100.0 ± 0.0 [100.0–100.0] | 33.3 ± 3.1 [30.0–36.0] | 52.0 ± 3.5 [50.0–56.0] |
| Solved, cases with conflicts (%) | 0.0 ± 0.0 [0.0–0.0] | 100.0 ± 0.0 [100.0–100.0] | 34.9 ± 3.6 [31.0–38.1] | 42.9 ± 4.1 [40.5–47.6] |
| Solved, cases without conflicts (%) | 100.0 ± 0.0 [100.0–100.0] | 100.0 ± 0.0 [100.0–100.0] | 25.0 ± 0.0 [25.0–25.0] | 100.0 ± 0.0 [100.0–100.0] |
| CRR, schedule as proposed (%) | 0.0 ± 0.0 [0.0–0.0] | 100.0 ± 0.0 [100.0–100.0] | 48.4 ± 16.5 [30.2–62.3] | 52.2 ± 15.3 [43.4–69.8] |
| CRR, invalid proposals rejected (%) | 0.0 ± 0.0 [0.0–0.0] | 100.0 ± 0.0 [100.0–100.0] | 32.4 ± 17.3 [18.9–51.9] | 50.6 ± 16.8 [38.7–69.8] |
| CRR, as proposed, real cases only (%) | 0.0 ± 0.0 [0.0–0.0] | 100.0 ± 0.0 [100.0–100.0] | 5.8 ± 19.5 [-15.4–23.1] | 41.0 ± 2.9 [38.5–44.2] |
| CRR, invalid rejected, real cases only (%) | 0.0 ± 0.0 [0.0–0.0] | 100.0 ± 0.0 [100.0–100.0] | -1.3 ± 4.0 [-5.8–1.9] | 37.8 ± 8.0 [28.8–44.2] |
| Remaining conflicts (total) (pairs) | 106.0 ± 0.0 [106.0–106.0] | 0.0 ± 0.0 [0.0–0.0] | 54.7 ± 17.5 [40.0–74.0] | 50.7 ± 16.2 [32.0–60.0] |
| Remaining conflicts, real cases only (pairs) | 52.0 ± 0.0 [52.0–52.0] | 0.0 ± 0.0 [0.0–0.0] | 49.0 ± 10.1 [40.0–60.0] | 30.7 ± 1.5 [29.0–32.0] |
| New conflicts (total) (pairs) | 0.0 ± 0.0 [0.0–0.0] | 0.0 ± 0.0 [0.0–0.0] | 36.0 ± 9.5 [27.0–46.0] | 1.3 ± 1.2 [0.0–2.0] |
| Runs with no constraint violation (%) | 100.0 ± 0.0 [100.0–100.0] | 100.0 ± 0.0 [100.0–100.0] | 55.3 ± 3.1 [52.0–58.0] | 99.3 ± 1.2 [98.0–100.0] |
| Average added delay per delayed vessel (AAD) (min) | n/a | 1,317.8 ± 0.0 [1,317.8–1,317.8] | 2,677.2 ± 379.8 [2,340.1–3,088.7] | 1,303.4 ± 180.6 [1,097.4–1,435.0] |
| Total added delay (later starts only) (h) | 0.0 ± 0.0 [0.0–0.0] | 1,625.2 ± 0.0 [1,625.2–1,625.2] | 7,486.0 ± 1,365.1 [6,630.4–9,060.3] | 829.8 ± 57.4 [789.2–895.5] |
| Schedule deviation (min) | 0.0 ± 0.0 [0.0–0.0] | 217.7 ± 0.0 [217.7–217.7] | 1,062.5 ± 152.2 [958.5–1,237.1] | 111.1 ± 7.7 [105.7–119.9] |
| Total delay / total optimal delay, solved cases (ratio) | n/a | 1.32 ± 0.00 [1.32–1.32] | 1.92 ± 0.77 [1.15–2.68] | 2.13 ± 0.31 [1.78–2.34] |
| Median per-case delay / optimal, solved cases (ratio) | n/a | 1.00 ± 0.00 [1.00–1.00] | 1.00 ± 0.00 [1.00–1.00] | 1.00 ± 0.00 [1.00–1.00] |
| Detection precision | n/a | 1.000 ± 0.000 [1.000–1.000] | 0.243 ± 0.014 [0.230–0.258] | 0.873 ± 0.104 [0.765–0.971] |
| Detection recall | 0.000 ± 0.000 [0.000–0.000] | 1.000 ± 0.000 [1.000–1.000] | 0.852 ± 0.054 [0.792–0.896] | 0.453 ± 0.155 [0.358–0.632] |
| Detection F1 | 0.000 ± 0.000 [0.000–0.000] | 1.000 ± 0.000 [1.000–1.000] | 0.378 ± 0.020 [0.357–0.397] | 0.591 ± 0.152 [0.497–0.766] |
| Detection precision, real cases | n/a | 1.000 ± 0.000 [1.000–1.000] | 0.133 ± 0.006 [0.127–0.138] | 0.799 ± 0.118 [0.677–0.913] |
| Detection recall, real cases | 0.000 ± 0.000 [0.000–0.000] | 1.000 ± 0.000 [1.000–1.000] | 0.776 ± 0.011 [0.769–0.788] | 0.404 ± 0.000 [0.404–0.404] |
| Success criteria passed (of 10) | 6.64 ± 0.00 [6.64–6.64] | 10.00 ± 0.00 [10.00–10.00] | 7.07 ± 0.12 [6.94–7.18] | 7.99 ± 0.17 [7.88–8.18] |

## Process and trajectory metrics
| Metric | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| Rescheduling attempts per case | 1.00 ± 0.00 [1.00–1.00] | 1.00 ± 0.00 [1.00–1.00] | 2.23 ± 0.05 [2.18–2.28] | 1.22 ± 0.10 [1.10–1.28] |
| LLM calls per case | 0.00 ± 0.00 [0.00–0.00] | 0.00 ± 0.00 [0.00–0.00] | 2.23 ± 0.05 [2.18–2.28] | 5.10 ± 0.44 [4.60–5.40] |
| Attempts until first solved proposal | 1.00 ± 0.00 [1.00–1.00] | 1.00 ± 0.00 [1.00–1.00] | 1.04 ± 0.07 [1.00–1.12] | 1.12 ± 0.04 [1.07–1.16] |
| False termination (claimed done, not solved) (%) | 84.0 ± 0.0 [84.0–84.0] | 0.0 ± 0.0 [0.0–0.0] | 46.7 ± 1.2 [46.0–48.0] | 46.0 ± 2.0 [44.0–48.0] |
| Invalid replies retried per case | 0.000 ± 0.000 [0.000–0.000] | 0.000 ± 0.000 [0.000–0.000] | 0.007 ± 0.012 [0.000–0.020] | 0.000 ± 0.000 [0.000–0.000] |

## Cost and latency per condition
| Metric | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| Latency per case (s) | 0.0000 ± 0.0000 [0.0000–0.0000] | 0.0000 ± 0.0000 [0.0000–0.0000] | 5.4877 ± 0.2159 [5.2405–5.6389] | 14.8617 ± 1.2028 [13.5065–15.8023] |
| Tokens per case | 0 ± 0 [0–0] | 0 ± 0 [0–0] | 4,429 ± 195 [4,205–4,562] | 9,362 ± 761 [8,494–9,909] |
| Cost per case at list price, no cache (USD) | 0.00000 ± 0.00000 [0.00000–0.00000] | 0.00000 ± 0.00000 [0.00000–0.00000] | 0.00123 ± 0.00005 [0.00117–0.00128] | 0.00300 ± 0.00024 [0.00273–0.00317] |
| Cost of one full pass of the golden set (USD) | 0.0000 ± 0.0000 [0.0000–0.0000] | 0.0000 ± 0.0000 [0.0000–0.0000] | 0.0616 ± 0.0027 [0.0585–0.0638] | 0.1501 ± 0.0118 [0.1366–0.1586] |
| Solved cases per 1K tokens | n/a | n/a | 0.076 ± 0.010 [0.066–0.086] | 0.056 ± 0.009 [0.050–0.066] |

## Cost at list price and as billed
| Condition | Input tokens | Output tokens | Output share of list cost | List cost, all 150 runs (USD) | List cost per case (USD) | Billed by DeepSeek (USD) |
|---|---|---|---|---|---|---|
| Single agent | 474,909 | 189,438 | 61% | 0.185 | 0.00123 | 0.13 (2 Nov 2026) |
| Multi-agent | 871,979 | 532,390 | 71% | 0.450 | 0.00300 | 0.40 (7 Nov 2026) |

List price: deepseek-flash (V4.1-Flash-1017), off-peak, 0.15 / 0.6 USD per 1M uncached input / output tokens (cache hits 0.003). Both runs were off-peak; peak hours cost twice as much. Billed amounts are from the DeepSeek usage page for each run day and include a 3-run trial.

## Paired comparison by case
Each case is averaged over seeds first, so the unit of analysis is the case. McNemar uses the majority over seeds as the per-case outcome. The four primary tests are Holm-adjusted together.

| Multi-agent minus single agent | Cases | Mean difference | Bootstrap 95% CI | Test | p | Holm p | Effect size |
|---|---|---|---|---|---|---|---|
| Solved (0/1), all cases | 50 | 0.187 | [0.047, 0.340] | McNemar | 0.0963 | 0.0963 | 13 gained / 5 lost, OR 2.60 |
| Remaining conflicts after rejection, conflict cases | 42 | -0.444 | [-1.103, 0.238] | Wilcoxon | 0.0258 | 0.0517 | r = -0.47 |
| Tokens per case | 50 | 4,933.480 | [3,126.833, 7,012.860] | Wilcoxon | 0.0000 | 0.0000 | r = 0.79 |
| Latency per case (s) | 50 | 9.374 | [6.662, 12.479] | Wilcoxon | 0.0000 | 0.0000 | r = 0.92 |

**Exploratory subsets** (chosen after the M5 results were seen; not adjusted):

| Multi-agent minus single agent | Cases | Mean difference | Bootstrap 95% CI | Test | p | Adjusted | Effect size |
|---|---|---|---|---|---|---|---|
| Solved, conflict cases | 42 | 0.079 | [-0.056, 0.214] | McNemar | 0.7744 | n/a | 7 gained / 5 lost, OR 1.40 |
| Solved, real conflict cases | 40 | 0.092 | [-0.050, 0.233] | McNemar | 0.5488 | n/a | 7 gained / 4 lost, OR 1.75 |
| Solved, cases without conflicts | 8 | 0.750 | [0.375, 1.000] | McNemar | 0.0312 | n/a | 6 gained / 0 lost, OR inf |
| Solved, without case R35 (near-duplicate of R36) | 49 | 0.177 | [0.034, 0.320] | McNemar | 0.1435 | n/a | 12 gained / 5 lost, OR 2.40 |
| Remaining conflicts after rejection, real conflict cases | 40 | -0.492 | [-0.858, -0.167] | Wilcoxon | 0.0121 | n/a | r = -0.54 |
| Remaining conflicts as proposed, real conflict cases | 40 | -0.425 | [-0.908, 0.033] | Wilcoxon | 0.1887 | n/a | r = -0.27 |

Delay on the 27 case-seed pairs with conflicts that both systems solved: single 1,176.1 min, multi 1,194.3 min per case. This is the fair delay comparison, because each system solved different cases.

## pass@k and pass^k
| Condition | pass@1 | pass@2 | pass@3 | pass^2 | pass^3 |
|---|---|---|---|---|---|
| Do-nothing | 0.160 | 0.160 | 0.160 | 0.160 | 0.160 |
| Non-agent (FCFS) | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Single agent | 0.333 | 0.413 | 0.460 | 0.253 | 0.220 |
| Multi-agent | 0.520 | 0.613 | 0.680 | 0.427 | 0.400 |

## Ablation: one proposal instead of three
| Variant | Solved (%) | Change (points) | Tokens per case | Change (%) |
|---|---|---|---|---|
| Single agent, up to 3 proposals (as run) | 33.3 ± 3.1 | – | 4,429 | – |
| Single agent, 1 proposal | 34.0 ± 2.0 | +0.7 | 1,355 | -69 |
| Multi-agent, up to 3 proposals (as run) | 52.0 ± 3.5 | – | 9,362 | – |
| Multi-agent, 1 proposal | 47.3 ± 4.2 | -4.7 | 7,432 | -21 |

The one-proposal variant is read from the saved runs: a run limited to one proposal ends with the same first proposal, because later rounds cannot change it. Its tokens are those of the calls up to the first proposal.

## Multi-agent cost by role
| Agent | Calls | Tokens | Share of tokens (%) | Total latency (s) | Invalid replies retried |
|---|---|---|---|---|---|
| berth | 243 | 637,320 | 45.4 | 1623.7 | 0 |
| detection | 243 | 557,575 | 39.7 | 256.0 | 0 |
| resolution | 93 | 100,578 | 7.2 | 128.4 | 0 |
| vessel | 93 | 68,622 | 4.9 | 102.0 | 0 |
| coordinator | 93 | 40,274 | 2.9 | 119.2 | 0 |

## Conflicts by attempt
| Condition | Attempt | Solved (%) | Remaining conflicts |
|---|---|---|---|
| Single agent | 1 | 34.0 | 55.7 |
| Single agent | 2 | 33.3 | 57.7 |
| Single agent | 3 | 33.3 | 54.7 |
| Multi-agent | 1 | 47.3 | 62.3 |
| Multi-agent | 2 | 51.3 | 52.0 |
| Multi-agent | 3 | 52.0 | 50.7 |

## Failure analysis
### By tier
| Tier (solved %) | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| easy | 0.0 ± 0.0 | 100.0 ± 0.0 | 77.1 ± 3.6 | 56.2 ± 6.2 |
| hard | 0.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 12.1 ± 5.2 |
| medium | 0.0 ± 0.0 | 100.0 ± 0.0 | 10.3 ± 4.4 | 53.8 ± 7.7 |
| negative | 100.0 ± 0.0 | 100.0 ± 0.0 | 25.0 ± 0.0 | 100.0 ± 0.0 |
| stress | 0.0 ± 0.0 | 100.0 ± 0.0 | 50.0 ± 50.0 | 33.3 ± 28.9 |

### By failure label
A run can carry several labels.

| Failure label (share of runs, %) | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| above_optimal_delay | 0.0 | 14.0 | 8.0 | 11.3 |
| false_alarm | 0.0 | 0.0 | 66.7 | 8.0 |
| false_termination | 84.0 | 0.0 | 46.7 | 46.0 |
| invalid_duration | 0.0 | 0.0 | 12.7 | 0.7 |
| invalid_earlier_eta | 0.0 | 0.0 | 36.7 | 0.0 |
| missed_conflict | 84.0 | 0.0 | 20.0 | 48.0 |
| moved_without_conflict | 0.0 | 0.0 | 12.0 | 0.0 |
| new_conflict | 0.0 | 0.0 | 26.0 | 2.7 |
| unresolved_original | 84.0 | 0.0 | 22.0 | 45.3 |

### Example run per failure label
| Failure label | Do-nothing | Non-agent (FCFS) | Single agent | Multi-agent |
|---|---|---|---|---|
| above_optimal_delay | – | R01 seed 11 | R03 seed 11 | R02 seed 11 |
| false_alarm | – | – | N01 seed 11 | R26 seed 11 |
| false_termination | R01 seed 11 | – | N01 seed 11 | R01 seed 11 |
| invalid_duration | – | – | R20 seed 11 | R35 seed 47 |
| invalid_earlier_eta | – | – | N02 seed 11 | – |
| missed_conflict | R01 seed 11 | – | R01 seed 11 | R01 seed 11 |
| moved_without_conflict | – | – | N01 seed 11 | – |
| new_conflict | – | – | N01 seed 11 | R30 seed 23 |
| unresolved_original | R01 seed 11 | – | R01 seed 11 | R01 seed 11 |

### Multi-agent failures by role
**How the 72 unsolved multi-agent runs on cases with conflicts ended:** no_conflicts 66 (92%), approved 3 (4%), max_rounds 3 (4%).

**Berth or Detection?** In 66 of the 66 runs that stopped with no conflicts, every reference conflict was visible in the Berth agent's timeline (both vessels under a shared module with overlapping times), and the Berth timeline matched the input exactly in 55. The Detection agent returned no conflict in all of them.

**Checks inside each proposal round** (all multi-agent proposals):

| Role | Case | Count |
|---|---|---|
| Vessel | objected to an invalid proposal | 6 |
| Vessel | did not object to an invalid proposal | 0 |
| Vessel | objected to a valid proposal (false objection) | 37 |
| Vessel | did not object to a valid proposal | 50 |
| Detection (re-check) | found conflicts that remained | 20 |
| Detection (re-check) | missed conflicts that remained | 4 |
| Detection (re-check) | reported conflicts in a conflict-free proposal | 2 |
| Coordinator | approved a solved proposal | 51 |
| Coordinator | approved an unsolved proposal | 3 |
| Coordinator | asked to revise a solved proposal | 16 |
| Coordinator | asked to revise an unsolved proposal | 23 |

### Do the cases separate the systems?
- separates conditions or seeds: 33 cases
- solved by every LLM condition in every seed: 8 cases
- failed by every LLM condition in every seed: 9 cases
- Cases no LLM condition solved: R12, R17, R20, R21, R25, R27, R29, R34, R36
