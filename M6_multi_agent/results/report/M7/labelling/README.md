# Labelling check: two members, 20 runs (template, Error Analysis step 2)

20 unsolved runs, sampled with seed 2026: 10 single agent and 10 multi-agent (flash, M6).

1. Two members (Lama Alhazmi and Alaa Al Sairafi) labelled the 20 runs on the labelling page (claude.ai artifact), each on their own, **without looking at the other's labels or at `automatic_labels_paper_codebook.csv`**.
2. Their labels are saved as `labels_<name>.csv` in this folder.
3. `python agreement.py labels_<A>.csv labels_<B>.csv` reports percent agreement and Cohen's kappa per category, between the two members and between each member and the automatic labels.

The six categories are those of Table `tab:fail` in the paper, without "delay above the optimum", which applies only to solved runs.


**Result (28 Nov 2026).** Lama vs Alaa: 115 of 120 decisions agree (95.8%, pooled Cohen's kappa 0.92). Lama vs rules: 119/120 (99.2%, kappa 0.98). Alaa vs rules: 114/120 (95.0%, kappa 0.90). In each of the 7 disagreements with the rules, the run log supports the rule's label (checked with `score_run`).
