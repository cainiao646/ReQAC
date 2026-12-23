# Reproduce Supplementary Table S5

Run from the root of the public repository with CPython 3.12 and assertions enabled.

```sh
python -B reproduce.py all --output results
python -B results/native/s5/credential_table.py
python -B check_tables.py results
```

Use an unused output directory. The table script reads `results/native/s5/credential-requests.csv`, which contains 288 rows per method for 36 activations with eight synthetic requests each. It verifies that all methods have the same activation and record identifiers and the same eligibility labels. It then summarizes the 88 eligible requests per method. Time is in milliseconds. The table reports the median and inclusive first and third quartiles. It reports the median, minimum and maximum for explicitly transmitted fact fields. Serials and public metadata are excluded from the field count.

## Recorded measurement configurations

| Method | Historical implementation | Local time used in the table |
| --- | --- | --- |
| ReQAC | Native M8, with the archived qualification ledger bundled in `coverage.zip` under `experiments/qualification-outage/paired/bench/` | Dispatch through completion of the qualification check |
| Coconut | [Nym Coconut Go snapshot ba877c4](https://github.com/nymtech/coconut/tree/ba877c42324bd419bbeabae7a62264f384d87cf7/coconutGo), Go 1.26.8 on Linux with one worker | Presentation generation and serialization plus verifier parsing and the public rule check |
| BBS | [Digital Bazaar BBS Signatures 3.0.0](https://github.com/digitalbazaar/bbs-signatures/tree/a757872da69bdd68d8c76e38ea3a25aef8e638a4), Node.js 22.15.0 with one request in flight | From challenge construction through the checker’s public rule decision |
| zk-creds | [Author implementation at 197e46f](https://github.com/rozbb/zkcreds-rs/tree/197e46f70e95fe16e73ddb917b187a106742d037), Rust 1.100.1 for Windows GNU in release mode with four Rayon threads | Holder proof and context preparation plus linked-proof verification, with serialization timed separately |
| Macaroons | [PyMacaroons 0.13.0](https://pypi.org/project/pymacaroons/0.13.0/), CPython 3.10.12 under WSL2 | Holder token processing plus the verifier’s caveat and public rule checks |

The table uses local service intervals. Installation, queueing, transport and grant delivery are outside these intervals. Obtaining new timings for the four external methods requires the historical adapters and their separate environments. The upstream implementations alone do not reproduce the workload and timing boundaries. The public artifact includes the normalized observations, the common synthetic workload, and code to verify the table without native dependencies. The review archive records the input file names and digests in `experiments/r55-analysis/credential-sources.json`.
