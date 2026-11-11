# Multi-Agent Berth Rescheduling and Conflict Resolution

Group project, Advanced Artificial Intelligence (CPCS683), University of Jeddah.
Team: Alaa Al Sairafi, Lama Alhazmi, Samar Qadi. Supervised by Dr. Basmah Al-Harbi.

**Research question (M2).** Does a multi-agent berth rescheduling system resolve more potential scheduling conflicts with lower rescheduling delay than a single-agent baseline?

**Task.** Two port calls are in conflict when they are at the same berth, share at least one quay module, and their stays overlap in time (`eta_A < etd_B` and `eta_B < etd_A`; touching stays are not conflicts). A system must resolve conflicts by delaying vessels only: berth, modules and service duration stay the same, and no vessel may arrive earlier than planned.

**Data.** Port of Barcelona port calls for 2025 (10,309 records). After cleaning (missing fields, ETD not after ETA, invalid modules, duplicates): 8,675 port calls on 36 berths, with 47 conflicting pairs.

The project is built in phases, one per milestone. Each phase has its own folder and its own section below.

| Folder | Milestone | Contents |
|---|---|---|
| `M4_baseline/` | M4: baseline running | The single-agent baseline and the rule-based (non-agent) model on the full dataset |
| `M5_evaluation_harness/` | M5: evaluation harness | Golden set of 50 cases, automated scoring, and baseline scores with variance across three seeds |
| `docs/` | | The project's success criteria, test cases and metric definitions |

The milestone M6 (multi-agent treatment and results) will be added as its own folder and section.

---

## Phase 1: M4, baselines that run

Two systems were built, each in one Google Colab notebook.

| System | Folder | What it does |
|---|---|---|
| **Single LLM agent** | `M4_baseline/single_agent/` | One DeepSeek agent (`deepseek-chat`) receives the port calls of each conflict-affected berth in batches of 25 vessels, finds the conflicts itself and proposes a delayed timetable. Python only prepares the data and checks the result afterwards. |
| **Rule-based, first-come-first-served (FCFS)** | `M4_baseline/rule_based/` | Plain code, no LLM. For each berth, vessels are taken in order of arrival, and each starts at the earliest time when none of its modules is occupied. |

**Results on the full dataset (47 conflicts):**

| | Single agent | Rule-based FCFS |
|---|---|---|
| Success criteria passed | 2 / 10 | 10 / 10 |
| Original conflicts resolved | 34 / 47 | 47 / 47 |
| New conflicts created | 452 | 0 |
| Detection | 30 / 47 found, 2,617 false alarms | 47 / 47, no false alarms |
| Moved vessels | 1,905 | 58 |
| Total added delay | 68,093 h | 1,378 h (82,706 min) |
| Constraint violations | 264 | 0 |
| Runtime and cost | 315 s, about 0.20 USD | about 5 s, no cost |

**What we learned.** On busy berths many vessels are at the quay at the same time on different modules. The single agent treated many of these as conflicts, moved vessels that were never in conflict, and its date arithmetic was unreliable (earlier ETAs, changed durations). The rule-based model solved every conflict but always delays the later vessel, so its total delay is not guaranteed to be the lowest. Details are in the README of each folder.

**Known issue in the single-agent notebook.** The code cell right after the agent run (it creates `agent_replies = []` and loops over `df.groupby('berth')`) is older code. It runs the agent again on whole berths and overwrites the variable `answer`, so the independent validation scores only the last berth's reply. Skip that cell when running the notebook. The saved outputs of the notebook were cleared for this repository because they came from a run affected by this issue; the results above are from the folder's README.

**How to run.** Open a notebook in Google Colab, add the key `DEEPSEEK_API_KEY` under Colab Secrets (single agent only), and upload the data file `escales_arribades_2025 3.csv` when asked.

---

## Phase 2: M5, evaluation harness

M5 builds the measurement instrument used for every later comparison.

**What changed from M4:**
- **A golden set instead of the full year.** 50 cases with computed ground truth: 40 real conflict clusters covering all 47 conflicts, 6 real windows without conflicts, 2 touching stays and 2 synthetic stress cases. The minimum possible delay of each case is computed exactly (MILP).
- **Automated, reproducible scoring.** Every run is saved as a trajectory file and scored by the same rules; scoring the saved runs again gives the same numbers.
- **Variance.** Every system runs every case with three seeds (11, 23, 47); results are reported as mean ± SD across seeds.
- **Trajectory-level metrics.** Rescheduling attempts, attempts until the first solved proposal, false termination (the system said it was finished but the case is not solved), and conflicts left after each attempt.
- **A do-nothing condition**, to show the score a system gets without doing any work.
- **Single-agent changes:** it may review its own answer up to 3 times, each case is one table, and the temperature is 0.2 (M4 used 0), so that sampling variation is visible. The model returned by the API was `deepseek-flash` (V4.1-Flash-1017).

**Results (mean ± SD across three seeds):**

| Metric | Do-nothing | FCFS | Single agent |
|---|---|---|---|
| **Solved cases (%)** | 16.0 ± 0.0 | 100.0 ± 0.0 | **36.7 ± 4.2** |
| Solved, cases without conflicts (%) | 100.0 ± 0.0 | 100.0 ± 0.0 | 45.8 ± 7.2 |
| Conflict resolution rate, real cases (%) | 0.0 ± 0.0 | 100.0 ± 0.0 | 5.8 ± 19.5 |
| New conflicts (pairs) | 0.0 ± 0.0 | 0.0 ± 0.0 | 36.0 ± 9.5 |
| Runs with no constraint violation (%) | 100.0 ± 0.0 | 100.0 ± 0.0 | 55.3 ± 3.1 |
| Detection precision / recall | n/a / 0.000 | 1.000 / 1.000 | 0.243 / 0.852 |
| False termination (%) | 84.0 ± 0.0 | 0.0 ± 0.0 | 44.0 ± 2.0 |
| Tokens per case | 0 | 0 | 4,429 ± 195 |

**What we learned.** Plain code outperformed the single agent on solved cases, validity and cost. The single agent solved 77.1% of easy cases but none of the hard ones, over-reported conflicts, and on real cases created about as many new conflicts as it resolved. Its self-review did not help (37.3% solved after the first attempt, 36.7% after the last). The actual cost of the full M5 run was 0.13 USD.

**How to run.** Upload `M5_evaluation_harness/M5_baseline.ipynb` to Google Colab and choose **Runtime → Run all**. The notebook contains all the code, and the golden set and the 450 saved runs are stored inside it, so it needs no other file and no API key, and it reproduces `results/report/M5/report.md`. The written report is `M5_Report.docx`, and the folder's README describes the golden set and every metric.

---

## Notes

- **Credentials.** No API key is stored in this repository. The notebooks read `DEEPSEEK_API_KEY` from Colab Secrets or the environment, and only when a run has to call the model.
- **Model.** All LLM runs use DeepSeek through its OpenAI-compatible API. A hosted model can change over time, so the model name returned by the API is logged with every call.
- **Data.** The data file is the Port of Barcelona 2025 port-call dataset; the golden set stores only call IDs, berths, modules and times.
