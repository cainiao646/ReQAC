# ReQAC

**ReQAC: Preserving Credential Renewal Options in Data Access Control With Hidden Policies and Blockchain-Recorded Grants**

ReQAC (Renewal-Aware Qualification for Access Control) addresses a problem that arises when holders can test renewed credentials against old policies. A credential that preserves every current decision may distinguish two rules that previously looked identical. The implementation checks these archived constraints, synthesizes compatible policies and decides which renewals can stay in an existing key domain.

## Reproduce the results

Download the entire repository or clone it. From the repository root, run the following with **CPython 3.12** and assertions enabled. The default checks use the standard library and run offline. Choose a new output directory.

```sh
python -B reproduce.py all --output results
python -B plot_results.py results
```

The first command verifies the archive digests, prepares the sources and inputs, and checks the main and supplementary tables. Omit `--output results` to use a temporary directory. The second command writes `archive.svg` (Fig. 3), `admissions.svg` (Fig. 4a), `synthesis.svg` (Fig. 5a), `rolling.svg` (Table V), and `qualification.svg` (all three panels of Fig. 7) to `results/plots/`. These plots reproduce the indicated comparisons in a simplified layout.

For the Fig. 6 three-panel PDF, install ReportLab and use `python -B plot_results.py results --figure6-pdf`. The regular SVG plots use the standard library. Fig. 4b–c and Fig. 5b–c have separate data and commands in `results/planning/README.md`.

| Command | What runs |
| --- | --- |
| `python -B reproduce.py coverage` | Archived conflicts, mask synthesis, exhaustive enumeration, coverage certificates, routing and publication deadlines |
| `python -B reproduce.py edits` | Eligible profile edits on primary and held-out schedules with one- and two-fact controls |
| `python -B reproduce.py planning` | Fixed-branch selection, recorded solver and time-budget comparisons, and rolling replay on 198 trajectories |
| `python -B reproduce.py native` | Workload regeneration and verification of the archived qualification, installation, delivery, signed-table and Groth16 observations |
| `python -B reproduce.py supplemental` | Checks for the fixed-history, edited-list, screened-menu and FC queue controls |
| `python -B check_tables.py results` | Check Tables I–V and S1–S5 in a completed `all` output directory |
| `python -B reproduce.py unpack --output inputs` | Prepare the source trees and data for individual experiments |

## Evidence by experiment

| Study | Reproduction target | Code and inputs |
| --- | --- | --- |
| Archived decisions · Fig. 3 | Of 832 tag changes, 395 preserve current decisions and ties under own-result disclosure. Of those, 128 split an archived tie. | [Archive replay](archive_scope.py) and the synthetic histories in `coverage.zip` |
| Joint coverage · Tables I, IV, S1–S3 | In 768 conditions, 756 have a jointly covering encoding. The greatest masks cover 753, and the sufficient test certifies 752. On the 400 scale cases, full inference certifies 385 with two synthesis rounds and 388 after convergence. | [Synthesis](selection.py), [certificate](certificate.py), [exhaustive check](whole_space.py), [table checks](check_tables.py), and `coverage.zip` |
| Known lists · Fig. 4 | With four candidates and the specified archive, exact selection admits 14 of 15 star targets and 11 of 15 path targets. The greatest masks admit seven in either case. | [List selection](list_selection.py) and the boundary, budget and solver controls in `planning.zip` |
| Fixed histories, screened menus and edited lists | In the fixed-history comparison, full synthesis admits 471 of 648 renewals and common guard admits 454. In the edited-list control, no fixed encoding is optimal for every allowed list in 10 primary and 5 holdout conditions. | `supplemental.zip` |
| Solver cost · Fig. 5 | For 4, 8 and 16 candidates, the queue reduces archived median synthesis time by 98.7%, 96.4% and 81.9% relative to explicit Horn propagation. | [Solver benchmark](solver.py) and the per-seed measurements in `planning.zip` |
| Publication timing · Table II | At a deadline of 16 ticks, prefix selection and certified prefix selection each admit 3,784 requests. Their mean decision times are 8.922 and 0.182 ticks. | [Deadline replay](deadline.py) and the scheduling inputs in `coverage.zip`. Readiness uses a local JSON replacement projection. |
| Retention · Tables III–IV | With retention prioritized, ReQAC and checked fallback keep 481 and 441 of 1,604 eligible observations, respectively. Both use 2,283 operations. Conditions with an empty candidate approval set account for 34 of the 40 additional stays. | [Placement accounting](placement.py) and the request, routing and edit experiments in `coverage.zip` |
| Rolling service · Fig. 6 and Table V | With cost prioritized and 16 attempts per domain, full synthesis keeps 2,573 renewals and checked fallback keeps 2,488 out of 5,389 per arm. Two checked rounds also keep 2,573. | [Planner](planner.py) and the trajectories, matched controls and bootstrap scripts in `planning.zip` |
| Qualification and delivery · Fig. 7 and Tables S4–S5 | In the archived runs, ReQAC qualifies all 88 eligible requests within the shared one-second deadlines in both modes. Functional Credentials qualifies 61 with preinstallation and 57 on demand. The record-bound variant qualifies 57 and 47, respectively. | [Grant registry](AtomicGrantRegistry.sol), `native.zip`, `fc_source.zip`, `native_extra.zip` and the reduced delivery records in `coverage.zip` |

The 768 conditions cross 192 synthetic schedules with two histories and two disclosure views. Another 64 schedules use separate seeds from the same generator. Public policy examples inform the synthetic workloads. The repository contains no individual research subject records.

## Source trees and fresh measurements

Historical directory numbers in the bundles identify experiments. Use the table above for the current figure and table numbers. The runner checks the root planner, selector, solver and contract against their packaged copies. It stages the remaining root modules directly into the coverage study.

- **Planning.** After extraction, see `planning/README.md` for individual commands, the paired intervals, fresh timing runs and optional dependencies including NumPy, Python-SAT and Z3. See `supplemental/README.md` for the supplemental Boolean controls.
- **Qualification and grants.** See `native/README.md` for the Rust M8 crate, reference Solidity contract, local Py-EVM adapter and a SQLite grant and decryption example. With Python's `cryptography` package installed, run `python -B results/native/event_registry/grant_receipt.py` for the local example. It generates disposable keys.
- **Functional Credentials.** See `fc_source/README.md` for the pairing backend, workload builder and measurement drivers. Fresh measurements require a Linux toolchain and separately obtained dependencies. Keep the extracted `native` and `fc_source` directories side by side. See `native_extra/README.md` for the single-core FC queue control and local installation measurements.

The default run recomputes deterministic outcomes and checks the recorded measurements. Runtime and one-second deadline counts can vary when benchmarks are remeasured. Qualification, installation and delivery use separate clocks. The chain prototype uses Py-EVM locally. Table S5 includes normalized per-request observations and recalculation code for all five methods. Fresh measurement drivers for the four external controls in that table are outside this public artifact. The manuscript's separate R120 experiment archive contains additional experiment records, code and timing logs.
