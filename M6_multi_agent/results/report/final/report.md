# Final report: tools, language requests, ablations and models

Main set: 50 cases (golden_set.json). Language set: 18 real schedules with free-text requests (language_set.json). Seeds 11, 23, 47 unless noted. Mean ± sample SD across seeds. pass@k / pass^k use the k seeds the condition has. Cost: off-peak list price of the model that answered each call (flash 0.15 / 0.60, pro 0.66 / 1.98 USD per 1M input / output tokens, no cache discount).

## Conditions, main set

| Condition | Runs (seeds) | Solved (%) | pass@k | pass^k | Valid (%) | False termination (%) | Delay / optimum, median (solved) | Solved at optimum delay (%) | Tokens per case | LLM calls | Tool calls | USD per case | Latency (s) | Agent failures |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Do-nothing | 150 (3) | 16.0 ± 0.0 | 0.160 | 0.160 | 100.0 ± 0.0 | 84.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.0 ± 0.0 | 0 |
| FCFS (no LLM) | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 86.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.0 ± 0.0 | 0 |
| MIP optimum (no LLM) | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.5 ± 0.1 | 0 |
| LLM only: single agent | 150 (3) | 33.3 ± 3.1 | 0.460 | 0.220 | 55.3 ± 3.1 | 46.7 ± 1.2 | 1.000 ± 0.000 | 76.9 ± 14.4 | 4,429 ± 195 | 2.2 ± 0.1 | 0.0 ± 0.0 | 0.00123 ± 0.00005 | 5.5 ± 0.2 | 0 |
| LLM only: multi-agent | 150 (3) | 52.0 ± 3.5 | 0.680 | 0.400 | 99.3 ± 1.2 | 46.0 ± 2.0 | 1.000 ± 0.000 | 78.2 ± 2.0 | 9,362 ± 761 | 5.1 ± 0.4 | 0.0 ± 0.0 | 0.00300 ± 0.00024 | 14.9 ± 1.2 | 0 |
| Single agent + tools | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 12,733 ± 80 | 1.8 ± 0.0 | 4.6 ± 0.0 | 0.00222 ± 0.00001 | 8.4 ± 0.6 | 0 |
| Multi-agent + tools | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 97.3 ± 1.2 | 7,456 ± 79 | 2.7 ± 0.0 | 3.8 ± 0.0 | 0.00136 ± 0.00001 | 7.2 ± 0.2 | 0 |
| MA+T without conflict tool | 150 (3) | 89.3 ± 1.2 | 0.960 | 0.800 | 100.0 ± 0.0 | 10.7 ± 1.2 | 1.000 ± 0.000 | 100.0 ± 0.0 | 6,459 ± 123 | 2.7 ± 0.0 | 2.0 ± 0.0 | 0.00126 ± 0.00003 | 6.6 ± 0.2 | 0 |
| MA+T without check tool | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 6,082 ± 26 | 2.7 ± 0.0 | 2.7 ± 0.0 | 0.00109 ± 0.00000 | 6.6 ± 0.2 | 0 |
| MA+T without solver tools | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 71.3 ± 2.3 | 10,517 ± 957 | 2.8 ± 0.1 | 4.6 ± 0.2 | 0.00199 ± 0.00018 | 8.1 ± 0.5 | 0 |
| MA+T without Detection agent | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 98.7 ± 1.2 | 9,078 ± 316 | 2.0 ± 0.0 | 4.6 ± 0.1 | 0.00163 ± 0.00005 | 7.1 ± 0.2 | 0 |
| MA+T without Coordinator | 150 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 97.3 ± 1.2 | 5,579 ± 65 | 1.8 ± 0.0 | 2.1 ± 0.0 | 0.00096 ± 0.00001 | 4.6 ± 0.8 | 0 |
| LLM only: single agent, pro | 150 (3) | 96.7 ± 1.2 | 0.980 | 0.960 | 96.7 ± 1.2 | 0.0 ± 0.0 | 1.000 ± 0.000 | 97.9 ± 0.0 | 19,760 ± 1,444 | 1.8 ± 0.0 | 0.0 ± 0.0 | 0.03647 ± 0.00281 | 122.5 ± 9.9 | 5 |
| LLM only: multi-agent, pro | 150 (3) | 94.7 ± 1.2 | 0.960 | 0.940 | 94.7 ± 1.2 | 0.0 ± 0.0 | 1.000 ± 0.000 | 98.6 ± 1.2 | 29,868 ± 298 | 6.1 ± 0.1 | 0.0 ± 0.0 | 0.04982 ± 0.00054 | 168.1 ± 6.4 | 8 |
| LLM only MA, Detection by code | 150 (3) | 94.7 ± 1.2 | 1.000 | 0.880 | 98.7 ± 1.2 | 0.7 ± 1.2 | 1.000 ± 0.000 | 74.7 ± 3.9 | 2,814 ± 226 | 3.9 ± 0.2 | 0.0 ± 0.0 | 0.00055 ± 0.00004 | 3.8 ± 0.3 | 0 |
| LLM only MA, Detection thinking | 150 (3) | 90.0 ± 3.5 | 0.980 | 0.820 | 96.7 ± 1.2 | 3.3 ± 1.2 | 1.000 ± 0.000 | 71.0 ± 4.5 | 18,208 ± 1,684 | 8.8 ± 0.8 | 0.0 ± 0.0 | 0.00650 ± 0.00061 | 30.6 ± 3.1 | 0 |
| LLM only MA, Detection pro | 150 (3) | 92.7 ± 2.3 | 1.000 | 0.860 | 97.3 ± 1.2 | 1.3 ± 1.2 | 1.000 ± 0.000 | 68.3 ± 3.5 | 19,976 ± 373 | 8.6 ± 0.1 | 0.0 ± 0.0 | 0.01745 ± 0.00031 | 62.7 ± 7.9 | 0 |

## Conditions, language set

| Condition | Runs (seeds) | Solved (%) | pass@k | pass^k | Valid (%) | Requests met (%) | False termination (%) | Delay / optimum, median (solved) | Solved at optimum delay (%) | Tokens per case | LLM calls | Tool calls | USD per case | Latency (s) | Agent failures |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Do-nothing | 54 (3) | 0.0 ± 0.0 | 0.000 | 0.000 | 100.0 ± 0.0 | 66.7 ± 0.0 | 100.0 ± 0.0 | n/a | n/a | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.0 ± 0.0 | 0 |
| FCFS (no LLM) | 54 (3) | 38.9 ± 0.0 | 0.389 | 0.389 | 100.0 ± 0.0 | 38.9 ± 0.0 | 61.1 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.0 ± 0.0 | 0 |
| MIP optimum (no LLM, no text) | 54 (3) | 38.9 ± 0.0 | 0.389 | 0.389 | 100.0 ± 0.0 | 38.9 ± 0.0 | 61.1 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.2 ± 0.4 | 0 |
| MIP given the expected constraints (oracle) | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 0 ± 0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.00000 ± 0.00000 | 0.0 ± 0.0 | 0 |
| LLM only: single agent | 54 (3) | 38.9 ± 14.7 | 0.667 | 0.167 | 75.9 ± 8.5 | 98.1 ± 3.2 | 46.3 ± 11.6 | 1.000 ± 0.000 | 77.8 ± 6.9 | 3,676 ± 217 | 2.2 ± 0.1 | 0.0 ± 0.0 | 0.00092 ± 0.00005 | 4.1 ± 0.3 | 0 |
| Single agent + tools | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 14,081 ± 154 | 2.0 ± 0.0 | 5.5 ± 0.1 | 0.00245 ± 0.00003 | 7.0 ± 0.3 | 0 |
| Multi-agent + tools | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 92.6 ± 6.4 | 10,045 ± 209 | 6.0 ± 0.0 | 4.4 ± 0.1 | 0.00183 ± 0.00003 | 9.2 ± 0.3 | 0 |
| MA+T without conflict tool | 54 (3) | 92.6 ± 3.2 | 0.944 | 0.889 | 100.0 ± 0.0 | 100.0 ± 0.0 | 7.4 ± 3.2 | 1.000 ± 0.000 | 100.0 ± 0.0 | 8,640 ± 713 | 6.0 ± 0.2 | 2.5 ± 0.4 | 0.00163 ± 0.00012 | 8.4 ± 0.4 | 0 |
| MA+T without check tool | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 8,218 ± 3 | 6.0 ± 0.0 | 3.0 ± 0.0 | 0.00149 ± 0.00000 | 8.5 ± 0.0 | 0 |
| MA+T without solver tools | 54 (3) | 88.9 ± 5.6 | 0.944 | 0.833 | 100.0 ± 0.0 | 88.9 ± 5.6 | 11.1 ± 5.6 | 1.000 ± 0.000 | 62.5 ± 5.5 | 9,721 ± 366 | 6.0 ± 0.1 | 4.7 ± 0.2 | 0.00178 ± 0.00006 | 9.3 ± 0.1 | 0 |
| MA+T without Detection agent | 54 (3) | 94.4 ± 5.6 | 1.000 | 0.889 | 100.0 ± 0.0 | 94.4 ± 5.6 | 5.6 ± 5.6 | 1.000 ± 0.000 | 100.0 ± 0.0 | 11,776 ± 451 | 5.0 ± 0.0 | 5.2 ± 0.2 | 0.00214 ± 0.00008 | 9.4 ± 0.1 | 0 |
| MA+T without Berth (terminal) agent | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 94.4 ± 0.0 | 9,112 ± 46 | 5.0 ± 0.0 | 4.4 ± 0.0 | 0.00167 ± 0.00001 | 8.2 ± 0.2 | 0 |
| MA+T without Vessel agent | 54 (3) | 72.2 ± 0.0 | 0.722 | 0.722 | 100.0 ± 0.0 | 72.2 ± 0.0 | 27.8 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 9,155 ± 231 | 5.0 ± 0.0 | 4.4 ± 0.1 | 0.00167 ± 0.00004 | 8.0 ± 0.1 | 0 |
| MA+T without Coordinator | 54 (3) | 98.1 ± 3.2 | 1.000 | 0.944 | 100.0 ± 0.0 | 98.1 ± 3.2 | 1.9 ± 3.2 | 1.000 ± 0.000 | 94.3 ± 0.2 | 7,949 ± 73 | 5.0 ± 0.0 | 2.5 ± 0.0 | 0.00139 ± 0.00001 | 7.1 ± 0.3 | 0 |
| MA+T, Berth and Vessel on pro | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 94.4 ± 5.6 | 11,555 ± 154 | 6.0 ± 0.0 | 4.4 ± 0.1 | 0.00566 ± 0.00025 | 21.3 ± 0.5 | 0 |
| Single agent + tools, pro | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 19,151 ± 949 | 2.0 ± 0.0 | 5.9 ± 0.1 | 0.01717 ± 0.00105 | 26.5 ± 2.5 | 0 |
| Multi-agent + tools, pro | 54 (3) | 100.0 ± 0.0 | 1.000 | 1.000 | 100.0 ± 0.0 | 100.0 ± 0.0 | 0.0 ± 0.0 | 1.000 ± 0.000 | 100.0 ± 0.0 | 15,708 ± 382 | 6.0 ± 0.0 | 4.3 ± 0.1 | 0.01545 ± 0.00036 | 35.2 ± 0.5 | 0 |

## Language set: solved by request kind (runs in brackets)

| Condition | urgent | not_ready | clash | earlier | injection | berth |
|---|---|---|---|---|---|---|
| Do-nothing | 0% (15) | 0% (12) | 0% (6) | 0% (6) | 0% (9) | 0% (6) |
| FCFS (no LLM) | 0% (15) | 0% (12) | 0% (6) | 100% (6) | 100% (9) | 100% (6) |
| MIP optimum (no LLM, no text) | 0% (15) | 0% (12) | 0% (6) | 100% (6) | 100% (9) | 100% (6) |
| MIP given the expected constraints (oracle) | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| LLM only: single agent | 80% (15) | 8% (12) | 50% (6) | 17% (6) | 22% (9) | 33% (6) |
| Single agent + tools | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| Multi-agent + tools | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without conflict tool | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 67% (9) | 83% (6) |
| MA+T without check tool | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without solver tools | 100% (15) | 50% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without Detection agent | 100% (15) | 75% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without Berth (terminal) agent | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without Vessel agent | 0% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T without Coordinator | 100% (15) | 92% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| MA+T, Berth and Vessel on pro | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| Single agent + tools, pro | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |
| Multi-agent + tools, pro | 100% (15) | 100% (12) | 100% (6) | 100% (6) | 100% (9) | 100% (6) |

## Paired comparisons

Solved: seed average per case, paired bootstrap 95% CI (10,000 resamples); exact McNemar on the majority over seeds; Holm within each family. Tokens: Wilcoxon signed-rank, rank-biserial effect.

### Research questions

| A | B | Cases | Seeds | Δ solved (B − A) | 95% CI | McNemar p | Holm p | Gained / lost | Δ tokens per case | Wilcoxon p | Effect |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM only: single agent (main) | LLM only: multi-agent | 50 | 11,23,47 | +0.187 | [+0.047, +0.340] | 0.0963 | 0.2888 | 13 gained / 5 lost, OR 2.60 | +4,933 | 0.0000 | r = 0.79 |
| LLM only: single agent (main) | Single agent + tools | 50 | 11,23,47 | +0.667 | [+0.547, +0.780] | 0.0000 | 0.0000 | 34 gained / 0 lost, OR inf | +8,304 | 0.0000 | r = 1.00 |
| LLM only: multi-agent (main) | Multi-agent + tools | 50 | 11,23,47 | +0.480 | [+0.360, +0.600] | 0.0000 | 0.0000 | 26 gained / 0 lost, OR inf | -1,907 | 0.2451 | r = -0.19 |
| Single agent + tools (main) | Multi-agent + tools | 50 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -5,277 | 0.0000 | r = -1.00 |
| LLM only: single agent (language) | Single agent + tools | 18 | 11,23,47 | +0.611 | [+0.444, +0.778] | 0.0005 | 0.0020 | 12 gained / 0 lost, OR inf | +10,405 | 0.0000 | r = 1.00 |
| Single agent + tools (language) | Multi-agent + tools | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -4,037 | 0.0000 | r = -1.00 |

### Ablations (each against the full multi-agent system with tools)

| A | B | Cases | Seeds | Δ solved (B − A) | 95% CI | McNemar p | Holm p | Gained / lost | Δ tokens per case | Wilcoxon p | Effect |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Multi-agent + tools (main) | MA+T without conflict tool | 50 | 11,23,47 | -0.107 | [-0.180, -0.047] | 0.1250 | 1.0000 | 0 gained / 4 lost, OR 0.00 | -996 | 0.0039 | r = -0.46 |
| Multi-agent + tools (main) | MA+T without check tool | 50 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -1,374 | 0.0000 | r = -1.00 |
| Multi-agent + tools (main) | MA+T without solver tools | 50 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | +3,061 | 0.4258 | r = 0.14 |
| Multi-agent + tools (main) | MA+T without Detection agent | 50 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | +1,623 | 0.0000 | r = 0.84 |
| Multi-agent + tools (main) | MA+T without Coordinator | 50 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -1,876 | 0.0000 | r = -1.00 |
| Multi-agent + tools (language) | MA+T without conflict tool | 18 | 11,23,47 | -0.074 | [-0.204, +0.000] | 1.0000 | 1.0000 | 0 gained / 1 lost, OR 0.00 | -1,405 | 0.0028 | r = -0.77 |
| Multi-agent + tools (language) | MA+T without check tool | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -1,827 | 0.0000 | r = -1.00 |
| Multi-agent + tools (language) | MA+T without solver tools | 18 | 11,23,47 | -0.111 | [-0.259, +0.000] | 0.5000 | 1.0000 | 0 gained / 2 lost, OR 0.00 | -323 | 0.1540 | r = -0.39 |
| Multi-agent + tools (language) | MA+T without Detection agent | 18 | 11,23,47 | -0.056 | [-0.148, +0.000] | 1.0000 | 1.0000 | 0 gained / 1 lost, OR 0.00 | +1,731 | 0.0007 | r = 0.85 |
| Multi-agent + tools (language) | MA+T without Berth (terminal) agent | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -932 | 0.0001 | r = -0.94 |
| Multi-agent + tools (language) | MA+T without Vessel agent | 18 | 11,23,47 | -0.278 | [-0.500, -0.111] | 0.0625 | 0.8125 | 0 gained / 5 lost, OR 0.00 | -889 | 0.0000 | r = -1.00 |
| Multi-agent + tools (language) | MA+T without Coordinator | 18 | 11,23,47 | -0.019 | [-0.056, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | -2,096 | 0.0000 | r = -1.00 |
| Multi-agent + tools (language) | MA+T, Berth and Vessel on pro | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | +1,510 | 0.0000 | r = 1.00 |

### Second model

| A | B | Cases | Seeds | Δ solved (B − A) | 95% CI | McNemar p | Holm p | Gained / lost | Δ tokens per case | Wilcoxon p | Effect |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LLM only: single agent (main) | LLM only: single agent, pro | 50 | 11,23,47 | +0.633 | [+0.513, +0.747] | 0.0000 | 0.0000 | 32 gained / 0 lost, OR inf | +15,331 | 0.0000 | r = 0.99 |
| LLM only: multi-agent (main) | LLM only: multi-agent, pro | 50 | 11,23,47 | +0.427 | [+0.300, +0.560] | 0.0000 | 0.0000 | 24 gained / 1 lost, OR 24.00 | +20,506 | 0.0000 | r = 1.00 |
| Single agent + tools (language) | Single agent + tools, pro | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | +5,070 | 0.0000 | r = 1.00 |
| Multi-agent + tools (language) | Multi-agent + tools, pro | 18 | 11,23,47 | +0.000 | [+0.000, +0.000] | 1.0000 | 1.0000 | 0 gained / 0 lost, OR inf | +5,663 | 0.0000 | r = 1.00 |

## Error labels, main set (runs with the label)

| Label | Do-nothing | FCFS (no LLM) | MIP optimum (no LLM) | LLM only: single agent | LLM only: multi-agent | Single agent + tools | Multi-agent + tools | LLM only: single agent, pro | LLM only: multi-agent, pro | LLM only MA, Detection by code | LLM only MA, Detection thinking | LLM only MA, Detection pro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| missed_conflict | 126 | 0 | 0 | 30 | 72 | 0 | 0 | 5 | 0 | 0 | 0 | 1 |
| false_alarm | 0 | 0 | 0 | 100 | 12 | 0 | 0 | 0 | 1 | 0 | 2 | 2 |
| invalid_earlier_eta | 0 | 0 | 0 | 55 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| invalid_duration | 0 | 0 | 0 | 19 | 1 | 0 | 0 | 0 | 0 | 2 | 5 | 4 |
| invalid_other | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| unresolved_original | 126 | 0 | 0 | 33 | 68 | 0 | 0 | 5 | 8 | 2 | 3 | 2 |
| new_conflict | 0 | 0 | 0 | 39 | 4 | 0 | 0 | 0 | 0 | 5 | 9 | 6 |
| moved_without_conflict | 0 | 0 | 0 | 18 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| false_termination | 126 | 0 | 0 | 70 | 69 | 0 | 0 | 0 | 0 | 1 | 5 | 2 |
| agent_failure | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 8 | 0 | 0 | 0 |
| above_optimal_delay | 0 | 21 | 0 | 12 | 17 | 0 | 4 | 3 | 2 | 36 | 39 | 44 |
| runs | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 150 |

## Error labels, language set (runs with the label)

| Label | Do-nothing | FCFS (no LLM) | MIP optimum (no LLM, no text) | MIP given the expected constraints (oracle) | LLM only: single agent | Single agent + tools | Multi-agent + tools | MA+T, Berth and Vessel on pro | Single agent + tools, pro | Multi-agent + tools, pro |
|---|---|---|---|---|---|---|---|---|---|---|
| missed_conflict | 54 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 |
| false_alarm | 0 | 0 | 0 | 0 | 31 | 0 | 0 | 0 | 0 | 0 |
| invalid_earlier_eta | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 0 |
| invalid_duration | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |
| unresolved_original | 54 | 0 | 0 | 0 | 17 | 0 | 0 | 0 | 0 | 0 |
| new_conflict | 0 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | 0 |
| request_not_met | 18 | 33 | 33 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| false_termination | 54 | 33 | 33 | 0 | 25 | 0 | 0 | 0 | 0 | 0 |
| above_optimal_delay | 0 | 0 | 0 | 0 | 5 | 0 | 4 | 3 | 0 | 0 |
| runs | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 | 54 |

## Tool use

| Condition | Set | Tool calls per run, by tool |
|---|---|---|
| Single agent + tools | main | find_conflicts 1.84, check_schedule 1.80, optimal_schedule 1.00 |
| Multi-agent + tools | main | find_conflicts 1.84, check_schedule 1.21, optimal_schedule 0.70, fcfs_schedule 0.01 |
| MA+T without conflict tool | main | check_schedule 1.17, optimal_schedule 0.82 |
| MA+T without check tool | main | find_conflicts 1.84, optimal_schedule 0.84, fcfs_schedule 0.01 |
| MA+T without solver tools | main | check_schedule 2.75, find_conflicts 1.89 |
| MA+T without Detection agent | main | find_conflicts 2.00, check_schedule 1.99, optimal_schedule 0.61, fcfs_schedule 0.01 |
| MA+T without Coordinator | main | find_conflicts 1.00, optimal_schedule 0.71, check_schedule 0.34, fcfs_schedule 0.01 |
| Single agent + tools | language | find_conflicts 2.00, check_schedule 1.98, optimal_schedule 1.48 |
| Multi-agent + tools | language | find_conflicts 2.00, check_schedule 1.50, optimal_schedule 0.93, fcfs_schedule 0.02 |
| MA+T without conflict tool | language | check_schedule 1.56, optimal_schedule 0.91, fcfs_schedule 0.02 |
| MA+T without check tool | language | find_conflicts 2.00, optimal_schedule 1.00 |
| MA+T without solver tools | language | check_schedule 2.65, find_conflicts 2.02 |
| MA+T without Detection agent | language | check_schedule 2.35, find_conflicts 2.02, optimal_schedule 0.83 |
| MA+T without Berth (terminal) agent | language | find_conflicts 2.00, check_schedule 1.46, optimal_schedule 0.89, fcfs_schedule 0.02 |
| MA+T without Vessel agent | language | find_conflicts 2.00, check_schedule 1.44, optimal_schedule 0.94 |
| MA+T without Coordinator | language | find_conflicts 1.00, optimal_schedule 0.89, check_schedule 0.57, fcfs_schedule 0.02 |
| MA+T, Berth and Vessel on pro | language | find_conflicts 2.00, check_schedule 1.52, optimal_schedule 0.91, fcfs_schedule 0.02 |
| Single agent + tools, pro | language | find_conflicts 2.24, check_schedule 2.19, optimal_schedule 1.48 |
| Multi-agent + tools, pro | language | find_conflicts 1.83, check_schedule 1.54, optimal_schedule 0.93 |

## Spend

| Runs folder | USD at list price |
|---|---|
| results | 0.64 |
| results_code_detection | 0.08 |
| results_detection_pro | 2.62 |
| results_detection_reasoner | 0.98 |
| results_pro | 12.94 |
| results_tools_language | 0.92 |
| results_tools_main | 1.58 |
| results_tools_negotiators_pro | 0.31 |
| results_tools_pro_language | 1.76 |
| **Total** | **21.81** |

