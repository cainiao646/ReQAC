# Protection, disclosure and the five-holder example

Run the repository's `python -B reproduce.py all --output results` first. From this directory, supply the resulting directory as an absolute or relative path.

```sh
python -B verify.py --root /path/to/results
```

The verifier uses Python 3.12 with assertions enabled and the standard library. It reads synthetic inputs under `coverage/experiments`, compares the recalculated results with the local reference files and prints a JSON report. No additional downloads or output files are required.

## What the checks measure

- **Protection.** For the 768 primary conditions, `protection.py` enumerates encodings that preserve all base-admissible profiles, profiles within one fact of the issued review, or only issued profiles. Of 575 eligible base admissions, these choices lose 0, 33 and 63, respectively. After assigning slots in holder order they keep 632, 665 and 652 eligible requests. Of the 524 eligible requests assigned slots under the base rule, 12 lose a slot under full protection. Compared with checked fallback, full protection gains 59 eligible slots and loses six. These are slot counts before any change to group placement.
- **Disclosure.** `options.py` recomputes each row in `option-cells.csv`. Each key identifies a schedule, archive and disclosure view. For own and linked views with counts, checked fallback (`F`), one checked round (`one`) and full synthesis (`U`) achieve joint coverage in 686, 763 and 766 of 768 conditions. With full rosters, all three cover 384 of 384 conditions and fill 564 slots with eligible requests.
- **Continuation.** `table_i_continuations.py` uses the five-holder example from `r61-audit/rounds.json`. The two-round fallback covers 68 observer–profile pairs and the final encoding covers 126. For the next publication, 315 edits yield 472 eligible change–rule pairs. The two choices keep 50 and 128 of these pairs, including 7 and 12 of the 47 one-fact pairs.

## Data and code provenance

The scripts adapt the historical experiment modules `r76-audit/audit.py`, `r68-review/check_options.py` and `r73-validation/table_i_continuations.py`. They use the public `r64-selection`, `r71-validation` and `r61-audit` inputs. The CSV preserves the three additional disclosure views and the coverage and eligibility columns of the original `r68-review/option-cells.csv`. The protection fields in `expected.json` come from `r76-audit/expected_summary.json` under `totals.all`. The continuation counts and witnesses come from `r73-validation/table_i_continuations.json`. The verifier also checks the two reported coverage counts directly against the enumerated witness.
