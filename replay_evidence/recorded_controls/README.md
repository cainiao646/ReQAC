# Archived observations and control inputs

| Files | Check |
| --- | --- |
| `archive-outcomes.json` | Confirm the outcomes of the four local observations behind the two archive cases in Fig. 3. |
| `rotation-outcomes.csv` | Recount eligible and timely requests across the 72 rotations in Supplementary Section II-C. Times are elapsed nanoseconds. |
| `confirmation-fixture.json` | Recompute the one- and two-confirmer admission counts for all 720 orders of the six relevant holders. |
| `changed-profiles.csv` | Join the eight synthetic profile changes to the delivery observations in the extracted `native_extra` directory. |
| `presentation-outcomes.csv` | Verify the accepted and rejected outcomes by presentation type for ReQAC and zk-creds. |
| `serialized-records.csv` | Recalculate the two signed-record sizes in the Framingham example from the archived component totals. |
| `bounded-scan.csv` | Recount the admissions from the recorded 70-candidate scan, repair, and exact runs, separately for each batch of 72 cases. |
| `earlier-disclosure.csv` | Recount the changes in retained grants and masks when mover outcomes are available earlier. |
| `sensitivity-records.json` | Compare the archived rolling extrema, priority range, and placement objective summaries with the supplement. |

Run `python -B verify.py` here with Python 3.12. Pass `--root /path/to/results` to include the delivery join. Use an output directory created by the repository's `reproduce.py all` or `reproduce.py unpack` command.

These files contain selected fields from experiments with synthetic inputs. The checks recount recorded native outcomes and timings, and enumerate the confirmation orders from the fixture. Collecting new native timing measurements requires the original environments.
