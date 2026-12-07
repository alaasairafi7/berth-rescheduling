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
| `M6_multi_agent/` | M6 and M7: experiments and results | The five-agent system (M6); tools, request cases, ablations and a second LLM (M7); all saved runs and reports |
| `paper/` | M7: final paper | LaTeX source of the final report (IEEE), `references.bib`, generated prompt appendix |
| `demo/` | M8: demo | Web demo (`python demo/web_demo.py`, then http://localhost:8765): pick a case and see how the single agent, the five agents with tools and FCFS solve it, with a plain explanation of each, live or from the saved runs; `demo/adapter.py` scores runs with the M6 harness (tests: `python -m unittest discover -s demo/tests`); online copy with the saved runs: https://alaasairafi7.github.io/berth-rescheduling/demo/ (rebuild with `python demo/build_web_static.py`); `demo/replay.html` is the offline replay |
| `docs/` | | The project's success criteria, test cases and metric definitions |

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
| Success criteria passed | 3 / 10 | 10 / 10 |
| Original conflicts resolved | 40 / 47 | 47 / 47 |
| New conflicts created | 381 | 0 |
| Detection | 32 / 47 found, 3,147 false alarms | 47 / 47, no false alarms |
| Moved vessels | 2,269 | 58 |
| Total added delay | 52,563 h | 1,378 h (82,706 min) |
| Constraint violations | 599 | 0 |
| Runtime and cost | 276 s, about 0.22 USD | about 5 s, no cost |

**What we learned.** On busy berths many vessels are at the quay at the same time on different modules. The single agent treated many of these as conflicts, moved vessels that were never in conflict, and its date arithmetic was unreliable (earlier ETAs, changed durations). The rule-based model solved every conflict but always delays the later vessel, so its total delay is not guaranteed to be the lowest. Details are in the README of each folder.

**Correction after the M5 feedback.** The single-agent notebook had an old cell after the agent run that ran the agent again on whole berths and overwrote `answer`, so its validation scored only the last berth (6/10 printed, 2/10 in the README). The cell was removed and the notebook re-run from start to end on 26 Nov 2026; the numbers above are its saved output, so the notebook and the README now agree.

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

## Phase 3: M6, multi-agent treatment and results

The treatment splits the single agent's work across five LLM agents in a supervisor topology: Berth (module timelines), Conflict Detection, Conflict Resolution, Vessel (checks each moved vessel) and Coordinator (approves or asks for a revision, up to 3 proposals). Both LLM conditions use the same model, temperature, conflict rule and constraint text, on the same 50 cases and three seeds.

| Metric | FCFS | Single agent | Multi-agent |
|---|---|---|---|
| **Solved cases (%)** | 100.0 ± 0.0 | 33.3 ± 3.1 | **52.0 ± 3.5** |
| Conflict resolution rate, real cases (%) | 100.0 ± 0.0 | 5.8 ± 19.5 | 41.0 ± 2.9 |
| New conflicts (pairs) | 0.0 ± 0.0 | 36.0 ± 9.5 | 1.3 ± 1.2 |
| Tokens per case | 0 | 4,429 ± 195 | 9,362 ± 761 |
| Billed cost, full run (USD) | 0 | 0.13 | 0.40 |

**What we learned.** The multi-agent system removed most invalid moves and false alarms, but its gain in solved cases is not significant after Holm adjustment (McNemar p = 0.096), and most of it comes from the cases without conflicts. Its weak step is the Detection agent: 66 of its 72 failed runs on cases with conflicts stopped because Detection reported no conflict, although every conflict was visible in the Berth agent's timeline. Delay did not improve, cost rose 3.1 times, and the rule-based FCFS still solved every case. Details, paired tests, pass@k, an ablation and the limitations are in `M6_multi_agent/README.md`.

**Correction to M5.** A case without conflicts now counts as solved only if no vessel is moved. In M5 five single-agent runs that moved vessels were counted as solved, so the single agent's score changes from 36.7% to 33.3%. The submitted M5 folder is kept unchanged.

**How to run.** `cd M6_multi_agent` and `python report.py --milestone M6`, or open `M6_multi_agent.ipynb` on Colab. Both re-score the saved runs without an API key.

---

## Phase 4: M7, tools, free-text requests, ablations and a second LLM

After the M5 feedback, the agents get **tools** and the cases get **free-text requests**.

- **Four tools** (`M6_multi_agent/tools.py`) work on the case table: `find_conflicts`, `check_schedule`, `fcfs_schedule` and `optimal_schedule` (the exact MILP). The LLM decides which tool to call; the single agent and the team get the same tools (`tool_systems.py`).
- **Request set** (`language_set.py`, 18 real schedules): urgent vessels, cargo not ready, clashes between the two, a master asking to berth earlier, a vessel asking for another berth, and three prompt injections. The expected effect of each request is written into the case and scored.
- **Team with tools:** Detection (conflict tool), Berth (terminal side) and Vessel (vessel side) state the positions on the requests, the Coordinator agrees the constraints, Resolution (solver and check tools) proposes, and the Coordinator decides.
- **Ablations:** each tool and each role removed one at a time. **Second LLM:** `deepseek-v4-pro` for every condition, and in the negotiating roles only.

| Condition | Main set solved (%) | Request set solved (%) | USD per case (main) |
|---|---|---|---|
| FCFS / MIP (no LLM) | 100 / 100 | 38.9 / 38.9 | 0 |
| LLM only: one agent | 33.3 ± 3.1 | 38.9 ± 14.7 | 0.0012 |
| LLM only: five agents | 52.0 ± 3.5 | – | 0.0030 |
| **One agent + tools** | **100.0 ± 0.0** | **100.0 ± 0.0** | 0.0022 |
| **Five agents + tools** | **100.0 ± 0.0** | **100.0 ± 0.0** | 0.0014 |
| Five agents + tools, without the Vessel agent | 100.0 | 72.2 | 0.0017 |
| One agent, `deepseek-v4-pro`, no tools | 96.7 ± 1.2 | – | 0.0365 |

**What we learned.** The errors of the LLM-only agents were exact arithmetic; tools removed all of them. With tools, one agent and five agents both solved everything, the team at 41% fewer tokens. Agents beat the solvers only where the input was text, and the role that reads the vessels' requests was the one the team could not lose. All 3,468 runs cost 21.81 USD at list price.

**How to run.** `cd M6_multi_agent` and `python final_report.py`: rebuilds every table of the paper from the saved runs, without an API key (`results/report/final/report.md`). Tests: `python -m unittest discover -s tests -v`.

---

## Notes

- **Credentials.** No API key is stored in this repository. The notebooks read `DEEPSEEK_API_KEY` from Colab Secrets or the environment, and only when a run has to call the model.
- **Model.** All LLM runs use DeepSeek through its OpenAI-compatible API. A hosted model can change over time, so the model name returned by the API is logged with every call.
- **Data.** The data file is the Port of Barcelona 2025 port-call dataset (CC BY-SA 4.0, see `DATA_LICENSE.md`); the case sets store only call IDs, berths, modules, times and, in the request set, the team's synthetic request texts.
