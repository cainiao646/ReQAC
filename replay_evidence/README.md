# Selected evaluation replays

Run `python -B verify.py` with Python 3.10 or later. The checker reads the three CSVs beside it, uses only the standard library, and prints the verified counts as JSON.

| Comparison | Input and check | Result |
| --- | --- | --- |
| Matched fixed histories | `fixed_publications.csv` contains one row per publication after initialization. Sum scheduled renewals and recorded admissions, and count joint conflicts among three-candidate publications. | Common guard admits 454 of 648. Two checked rounds and full synthesis each admit 471 of 648. The 226 three-candidate publications record zero joint conflicts. |
| GitHub Actions rolling histories | `actions_rolling.csv` contains one row per method and update with recorded admissions, retentions, and operation counts. Count scheduled holders from `actions_workload.csv` and add setups, extra issues, and publications at unit prices. | Across 48 histories, feasible guard, two checked rounds, and full synthesis admit 343, 348, and 348 of 442 scheduled renewals, respectively. Each retains 124 and costs 291 operations. |
| GitHub Actions fixed launches | `actions_workload.csv` contains the six synthetic profiles and scheduling mask at each epoch. For each of the two announcements, launch the new menu with the preceding roster, enumerate legal conjunctive strengthenings, and check that the admission envelope equals the admissions under the coordinatewise union `U`. | All 96 launches certify. `U` and checked fallback admit 257 and 250, respectively, and 151 and 147 among the 211 requests matching the added capability. In the 45 cases with distinct nonempty approval lists, both admit 108 overall and 79 matching. |
| UK Biobank routes | The checker enumerates every assignment to six Boolean flags and evaluates the modeled route conditions. | Among 64 synthetic profiles, 16 qualify for continuing local use and four each for platform use and extension. |

Fixed-publication identifiers are local row numbers. Those rows project the matched-history and joint-admission records and extend the public fixed-publication table with the two-round and joint-conflict fields. The fixed-history and rolling checks recompute counts from recorded outputs. The underlying fixed-history synthesis, joint-conflict tests, and rolling placement solver would require their original inputs and implementations.

In the workload, epochs 0, 1, and 2 correspond to the 2019, 2020, and 2025 GitHub announcements. The profile masks encode Local, Selected, Pinned, and Unblocked at bits 0 through 3, followed by three synthetic attributes at bits 4 through 6. Bit 0 of `scheduled_mask` corresponds to `profile_1`. The histories and routes are synthetic models of public capabilities and requirements.
