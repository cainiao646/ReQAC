# Policy-update experiment records

Run the offline checks from the repository root with CPython 3.12 and assertions enabled. Choose a new output directory.

```sh
python -B policy_update_experiments/verify_policy_updates.py . policy-update-results
```

The checker verifies the file digests and uses the pinned copies of `coverage.zip`, `planning.zip` and `native.zip` in this repository. It recomputes the decision and retention tables, checks the activation timestamps and choices against the held-out schedules, and reproduces the budget projection. It saves recomputed outputs in the directory you specify.

## Where to find the data

| Manuscript item | Records |
| --- | --- |
| Table II, decision and admission | [Per-policy summaries](decision_timing_D16.csv), computed from the 768 primary and 256 holdout conditions in `coverage.zip` |
| Table III, local activation and read-back | [Eighth-arrival comparison](holdout-20ms/) and [installation-budget comparison](holdout-prefix-20ms/). Each folder contains the SQLite and local Py-EVM measurements and platform metadata. |
| Table IV, fixed-list retention | [Counts grouped by schedule](fixed_list_by_schedule.csv) |
| Fig. 5(a), matched synthesis runs | [Timings and comparisons at each candidate count](solver_matched_medians.csv) |
| Supplement II-C, installation budget projection | [Timing budgets](training_p95.csv) and [crossed schedule and duration results](paired_sensitivity.csv) |
| Supplement Table S6, eligible profile edits | Existing inputs in `coverage.zip`. The root checker recomputes the table. |

## What was timed

There are 256 paired conditions in each comparison on each backend, for 2,048 timed activations after warm-up. Each pair shares a synthetic schedule, archive condition and disclosure view. Each run starts with prepared masks, tuples and ties. The clock includes selection, any wait for scheduled arrivals and one warm policy installation through verified read-back. Qualification is checked separately. Read-back must finish strictly before the first scheduled arrival or by the announced close, depending on the column.

Arrivals follow a 20 ms tick. The first baseline waits for the eighth request. The second uses only requests through a cutoff that allows for the archived warm installation p95 and 1 ms of selection time. On certification, the corresponding ReQAC arm starts at tick zero. If the test is inconclusive, ReQAC follows the corresponding baseline. The cutoff limits which requests inform mask selection. In both comparisons, we evaluate the selected masks on the complete scheduled request lists.

| Backend | Cutoff | Before first, baseline | Before first, ReQAC | By closure, baseline | By closure, ReQAC |
| --- | --- | ---: | ---: | ---: | ---: |
| SQLite | Eighth arrival | 0 | 238 | 168 | 253 |
| SQLite | Installation budget | 0 | 247 | 256 | 256 |
| Local Py-EVM | Eighth arrival | 0 | 97 | 0 | 137 |
| Local Py-EVM | Installation budget | 35 | 191 | 249 | 250 |

On local Py-EVM, all 256 installation-budget cutoffs preceded the first request, including 60 at tick zero. With no requests available, both arms selected the same masks (U). The difference in readiness reflects when installation began. Each arm admitted 1,314 requests on the complete lists in each comparison. The accompanying [eighth-arrival summary](native_summary.json) and [installation-budget summary](prefix_summary.json) show paired percentile intervals with 10,000 draws over 64 schedules. Each draw keeps the four matched conditions of a schedule together.

These are single-host measurements on a warmed prototype under variable host load. Compare arms within each matched series. The intervals reflect variation across the synthetic schedules. Remote ledger, transport and key delivery time are outside this clock. The budget projection uses archived installation durations and an assumed tick length and selection allowance. The public scripts recompute the reported results from the captured records. Collecting fresh Table III timings requires the original native runtime and hardware setup.

