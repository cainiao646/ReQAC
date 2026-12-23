# ReQAC

**ReQAC: Preserving Credential Renewal Options in Data Access Control With Hidden Policies and Blockchain-Recorded Grants**

ReQAC (Renewal-Aware Qualification for Access Control) addresses a problem that arises when holders can test renewed credentials against old policies. A credential that preserves every current decision may distinguish two rules that previously looked identical. The implementation checks these archived constraints, synthesizes compatible policies and decides which renewals can stay in an existing key domain.

## Reproduce the results

Download the entire repository or clone it. From the repository root, run the following with **CPython 3.12** and assertions enabled. The default checks use the standard library and run offline. Choose a new output directory.

```sh
python -B reproduce.py all --output results
python -B plot_results.py results
```

The first command verifies the four archive digests, stages the sources alongside their inputs, runs the checks and retains the working files. Omit `--output results` to use a temporary directory. The second command renders five SVG charts under `results/plots/` from selected comparisons in Figs. 3–7. These plots share the underlying observations with the paper and use a simplified layout.

| Command | What runs |
| --- | --- |
| `python -B reproduce.py coverage` | Archived conflicts, mask synthesis, exhaustive enumeration, coverage certificates, routing and publication deadlines |
| `python -B reproduce.py edits` | Eligible profile edits on primary and held-out schedules with one- and two-fact controls |
| `python -B reproduce.py planning` | Fixed-branch selection, recorded solver and time-budget comparisons, and rolling replay on 198 trajectories |
| `python -B reproduce.py native` | Workload regeneration and verification of the archived qualification, installation, delivery, signed-table and Groth16 observations |
| `python -B reproduce.py unpack --output inputs` | Prepare the source trees and data for individual experiments |

## Evidence by experiment

| Study | Reproduction target | Code and inputs |
| --- | --- | --- |
| Archived decisions · Fig. 3 | Of 832 tag changes, 395 preserve current decisions and ties under own-result disclosure. Of those, 128 split an archived tie. | [Archive replay](archive_scope.py) and the synthetic histories in `coverage.zip` |
| Joint coverage · Tables I, IV, S1–S3 | In 768 conditions, 756 have a jointly covering encoding. The greatest masks cover 753, and the sufficient test certifies 752. Full inference certifies 388 of 400 scale cases after convergence. | [Synthesis](selection.py), [certificate](certificate.py), [exhaustive check](whole_space.py) and `coverage.zip` |
| Known lists · Fig. 4 | With four candidates and the specified archive, exact selection admits 14 of 15 star targets and 11 of 15 path targets. The greatest masks admit seven in either case. | [List selection](list_selection.py) and the boundary, budget and solver controls in `planning.zip` |
| Solver cost · Fig. 5 | For 4, 8 and 16 candidates, the queue reduces archived median synthesis time by 98.7%, 96.4% and 81.9% relative to explicit Horn propagation. | [Solver benchmark](solver.py) and the per-seed measurements in `planning.zip` |
| Publication timing · Table II | At a deadline of 16 ticks, prefix selection and certified prefix selection each admit 3,784 requests. Their mean decision times are 8.922 and 0.182 ticks. | [Deadline replay](deadline.py) and the scheduling inputs in `coverage.zip`. Readiness uses a local JSON replacement projection. |
| Retention · Tables III–IV | With retention prioritized, ReQAC and checked fallback keep 481 and 441 of 1,604 eligible observations, respectively. Both use 2,283 operations. Conditions with an empty candidate approval set account for 34 of the 40 additional stays. | [Placement accounting](placement.py) and the request, routing and edit experiments in `coverage.zip` |
| Rolling service · Fig. 6 and Table V | With cost prioritized and 16 attempts per domain, full synthesis keeps 2,573 renewals and checked fallback keeps 2,488 out of 5,389 per arm. Two checked rounds also keep 2,573. | [Planner](planner.py) and the trajectories, matched controls and bootstrap scripts in `planning.zip` |
| Qualification and delivery · Fig. 7 and Tables S4–S5 | ReQAC qualifies 88 eligible requests within the shared one-second deadlines in both modes. Functional Credentials qualifies 61 with preinstallation and 57 on demand. Delivery and installation have separate clocks. | [Grant registry](AtomicGrantRegistry.sol), `native.zip`, `fc_source.zip` and the reduced delivery records in `coverage.zip` |

The 768 conditions cross 192 synthetic schedules with two histories and two disclosure views. Another 64 schedules use separate seeds from the same generator. Public policy examples inform the synthetic workloads. The repository contains no individual research subject records.

## Source trees and fresh measurements

Historical directory numbers in the bundles identify experiments. Use the table above for the current figure and table numbers. The runner checks the root planner, selector, solver and contract against their packaged copies. It stages the remaining root modules directly into the coverage study.

- **Planning.** After extraction, see `planning/README.md` for individual commands, the paired intervals, fresh timing runs and optional dependencies including NumPy, Python-SAT and Z3.
- **Qualification and grants.** See `native/README.md` for the Rust M8 crate, reference Solidity contract, local Py-EVM adapter and a SQLite grant and decryption example. With Python's `cryptography` package installed, run `python -B results/native/event_registry/grant_receipt.py` for the local example. It generates disposable keys.
- **Functional Credentials.** See `fc_source/README.md` for the pairing backend, workload builder and measurement drivers. Fresh measurements require a Linux toolchain and the separately obtained dependencies. Keep the extracted `native` and `fc_source` directories side by side.

The default run computes deterministic outcomes and rechecks recorded timings. Fresh timing depends on the machine and software environment. The measurements cover local prototypes, including SQLite and Py-EVM. The default checks do not deploy a public blockchain. The supplementary credential comparisons use per-request observations and the associated accounting code.

The [earlier measurement dataset](https://github.com/cainiao646/reqac-experimental-data/tree/71aaf16ad2d5e9c35269d366906371c042504983) has its own figure numbering. All inputs for the default workflow are included here.
