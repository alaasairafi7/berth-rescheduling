# M7: ablations and LLMs per role

Same 50 cases and seeds (11, 23, 47) as M6. Mean ± sample SD across seeds. Cost: off-peak list price of the model that answered each call (flash 0.15 / 0.60, pro 0.66 / 1.98 USD per 1M input / output tokens, no cache discount). Thinking models had a 32,768-token output limit; flash agents 8,192.

| Condition | Runs | Solved (%) | Solved, conflict cases (%) | Detection recall, real | False termination (%) | Tokens per case | Detection output tokens per call | Latency per case (s) | USD per case | Agent failures |
|---|---|---|---|---|---|---|---|---|---|---|
| Single agent, flash (M6) | 150 | 33.3 ± 3.1 | 34.9 ± 3.6 | 0.776 ± 0.011 | 46.7 ± 1.2 | 4,429 ± 195 | n/a | 5.5 ± 0.2 | 0.00123 ± 0.00005 | 0 |
| Multi-agent, all flash (M6) | 150 | 52.0 ± 3.5 | 42.9 ± 4.1 | 0.404 ± 0.000 | 46.0 ± 2.0 | 9,362 ± 761 | 37 ± 5 | 14.9 ± 1.2 | 0.00300 ± 0.00024 | 0 |
| Multi-agent, Detection by code (tool) | 150 | 94.7 ± 1.2 | 93.7 ± 1.4 | 1.000 ± 0.000 | 0.7 ± 1.2 | 2,814 ± 226 | n/a | 3.8 ± 0.3 | 0.00055 ± 0.00004 | 0 |
| Multi-agent, Detection flash with thinking | 150 | 90.0 ± 3.5 | 88.1 ± 4.1 | 1.000 ± 0.000 | 3.3 ± 1.2 | 18,208 ± 1,684 | 1,215 ± 90 | 30.6 ± 3.1 | 0.00650 ± 0.00061 | 0 |
| Multi-agent, Detection pro, others flash | 150 | 92.7 ± 2.3 | 91.3 ± 2.7 | 0.994 ± 0.011 | 1.3 ± 1.2 | 19,976 ± 373 | 2,159 ± 64 | 62.7 ± 7.9 | 0.01745 ± 0.00031 | 0 |
| Multi-agent, all pro | 150 | 94.7 ± 1.2 | 93.7 ± 1.4 | 1.000 ± 0.000 | 0.0 ± 0.0 | 29,868 ± 298 | 1,745 ± 109 | 168.1 ± 6.4 | 0.04982 ± 0.00054 | 8 |
| Single agent, pro | 41 | 100.0 | 100.0 | 1.000 | 0.0 | 15,080 | n/a | 104.6 | 0.02727 | 0 |

## Paired comparison with the M6 condition each variant changes

Solved: seed average per case, paired bootstrap 95% CI (10,000 resamples), exact McNemar on the majority over seeds; Holm-adjusted over the M7 comparisons, which are exploratory. Tokens: Wilcoxon signed-rank.

| Variant | Compared with | Δ solved | 95% CI | McNemar p | Holm p | Effect | Δ tokens per case | Wilcoxon p | Effect |
|---|---|---|---|---|---|---|---|---|---|
| Multi-agent, Detection by code (tool) | Multi-agent, all flash (M6) | +0.427 | [0.307, 0.547] | 0.0000 | 0.0000 | 25 gained / 1 lost, OR 25.00 | -6,548 | 0.0000 | r = -0.89 |
| Multi-agent, Detection flash with thinking | Multi-agent, all flash (M6) | +0.380 | [0.260, 0.500] | 0.0000 | 0.0000 | 22 gained / 1 lost, OR 22.00 | +8,846 | 0.0000 | r = 0.94 |
| Multi-agent, Detection pro, others flash | Multi-agent, all flash (M6) | +0.407 | [0.300, 0.513] | 0.0000 | 0.0000 | 22 gained / 0 lost, OR inf | +10,614 | 0.0000 | r = 0.94 |
| Multi-agent, all pro | Multi-agent, all flash (M6) | +0.427 | [0.293, 0.553] | 0.0000 | 0.0000 | 24 gained / 1 lost, OR 24.00 | +20,506 | 0.0000 | r = 1.00 |

## Trajectory: cost and time per agent

Per case, averaged over all runs of the condition. Share = share of the condition's tokens.

| Condition | Agent | Calls per case | Tokens per case | Share of tokens | USD per case | Latency per case (s) | Parse retries per case |
|---|---|---|---|---|---|---|---|
| Single agent, flash (M6) | single | 2.23 | 4,429 | 100% | 0.00123 | 5.5 | 0.01 |
| Multi-agent, all flash (M6) | berth | 1.62 | 4,249 | 45% | 0.00213 | 10.8 | 0.00 |
| Multi-agent, all flash (M6) | detection | 1.62 | 3,717 | 40% | 0.00058 | 1.7 | 0.00 |
| Multi-agent, all flash (M6) | resolution | 0.62 | 671 | 7% | 0.00014 | 0.9 | 0.00 |
| Multi-agent, all flash (M6) | vessel | 0.62 | 457 | 5% | 0.00008 | 0.7 | 0.00 |
| Multi-agent, all flash (M6) | coordinator | 0.62 | 268 | 3% | 0.00006 | 0.8 | 0.00 |
| Multi-agent, Detection by code (tool) | resolution | 1.29 | 1,368 | 49% | 0.00027 | 1.4 | 0.00 |
| Multi-agent, Detection by code (tool) | vessel | 1.29 | 962 | 34% | 0.00017 | 1.1 | 0.00 |
| Multi-agent, Detection by code (tool) | coordinator | 1.29 | 484 | 17% | 0.00011 | 1.3 | 0.00 |
| Multi-agent, Detection flash with thinking | berth | 2.37 | 6,603 | 36% | 0.00332 | 14.0 | 0.00 |
| Multi-agent, Detection flash with thinking | detection | 2.37 | 8,608 | 47% | 0.00259 | 12.3 | 0.00 |
| Multi-agent, Detection flash with thinking | resolution | 1.37 | 1,458 | 8% | 0.00029 | 1.6 | 0.00 |
| Multi-agent, Detection flash with thinking | vessel | 1.37 | 1,017 | 6% | 0.00018 | 1.2 | 0.00 |
| Multi-agent, Detection flash with thinking | coordinator | 1.37 | 523 | 3% | 0.00013 | 1.5 | 0.00 |
| Multi-agent, Detection pro, others flash | berth | 2.32 | 6,396 | 32% | 0.00321 | 13.8 | 0.00 |
| Multi-agent, Detection pro, others flash | detection | 2.32 | 10,672 | 53% | 0.01365 | 40.7 | 0.00 |
| Multi-agent, Detection pro, others flash | resolution | 1.32 | 1,409 | 7% | 0.00028 | 1.5 | 0.00 |
| Multi-agent, Detection pro, others flash | vessel | 1.32 | 986 | 5% | 0.00017 | 1.2 | 0.00 |
| Multi-agent, Detection pro, others flash | coordinator | 1.32 | 514 | 3% | 0.00012 | 5.5 | 0.01 |
| Multi-agent, all pro | berth | 1.81 | 11,671 | 39% | 0.02156 | 62.5 | 0.00 |
| Multi-agent, all pro | detection | 1.81 | 7,290 | 24% | 0.00897 | 24.1 | 0.00 |
| Multi-agent, all pro | resolution | 0.86 | 9,706 | 32% | 0.01801 | 77.0 | 0.11 |
| Multi-agent, all pro | vessel | 0.81 | 886 | 3% | 0.00099 | 3.0 | 0.01 |
| Multi-agent, all pro | coordinator | 0.81 | 315 | 1% | 0.00029 | 1.4 | 0.00 |

## Trajectory: solved after each proposal

Cumulative: a run counts as solved after proposal k if its last proposal up to k is solved (the run stops when it is approved). Mean over seeds.

| Condition | After proposal 1 | After proposal 2 | After proposal 3 (final) | Proposals per case |
|---|---|---|---|---|
| Single agent, flash (M6) | 34.0 ± 2.0 | 33.3 ± 2.3 | 33.3 ± 3.1 | 2.23 ± 0.05 |
| Multi-agent, all flash (M6) | 47.3 ± 4.2 | 51.3 ± 4.2 | 52.0 ± 3.5 | 1.22 ± 0.10 |
| Multi-agent, Detection by code (tool) | 77.3 ± 2.3 | 89.3 ± 3.1 | 94.7 ± 1.2 | 1.45 ± 0.06 |
| Multi-agent, Detection flash with thinking | 73.3 ± 6.1 | 86.7 ± 5.8 | 90.0 ± 3.5 | 1.53 ± 0.16 |
| Multi-agent, Detection pro, others flash | 74.0 ± 2.0 | 88.7 ± 1.2 | 92.7 ± 2.3 | 1.48 ± 0.02 |
| Multi-agent, all pro | 93.3 ± 1.2 | 94.7 ± 1.2 | 94.7 ± 1.2 | 0.97 ± 0.03 |

## Trajectory: where unsolved runs went wrong

Each unsolved run (all seeds) is assigned the step at which it stopped.

| Condition | Unsolved runs | Step where it went wrong (runs) |
|---|---|---|
| Single agent, flash (M6) | 100 | Self-review approved a wrong answer: 67; Ran out of proposals: 30; Agent said no conflict remained: 3 |
| Multi-agent, all flash (M6) | 72 | Detection said no conflict remained: 66; Coordinator approved a wrong proposal: 3; Ran out of proposals: 3 |
| Multi-agent, Detection by code (tool) | 8 | Ran out of proposals: 7; Coordinator approved a wrong proposal: 1 |
| Multi-agent, Detection flash with thinking | 15 | Ran out of proposals: 10; Coordinator approved a wrong proposal: 5 |
| Multi-agent, Detection pro, others flash | 11 | Ran out of proposals: 9; Coordinator approved a wrong proposal: 2 |
| Multi-agent, all pro | 8 | Resolution gave no usable reply: 8 |
