"""Check evidence from the archived control experiments."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import permutations
import json
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def check_archive():
    records = json.loads((HERE / "archive-outcomes.json").read_text(encoding="utf8"))
    views = {"GitHub": "local", "BigQuery": "count"}
    assert len(records) == 4
    assert {(record["backend"], record["source"]) for record in records} == {
        (backend, source) for backend in ("sqlite", "py_evm") for source in views
    }
    for record in records:
        source = record["source"]
        assert record["view"] == views[source]
        decisions = record["decisions"]
        assert decisions["designated"] == dict(current=True, endpoints=True, full=True)
        assert decisions["alternate"] == dict(current=True, endpoints=source == "GitHub", full=False)
        assert all(record[k] for k in ("state_unchanged", "registry_absent", "qualified", "decrypted"))
    print("Archive examples: 4 local observations reject the alternate tag and deliver with the original tag.")


def check_presentations():
    arguments = rows(HERE / "presentation-outcomes.csv")
    counts = Counter()
    for row in arguments:
        assert row["expected"] == row["reqac"] == row["zk_creds"]
        category = "valid" if row["expected"] == "1" else (
            "old rule" if row["case"] == "prior_policy_proof" else "substituted"
        )
        counts[category] += 1
    assert counts == {"valid": 58, "old rule": 36, "substituted": 58}
    print("Designated presentations: both methods accept 58 valid inputs and reject 36 old-rule and 58 substituted inputs.")


def check_serialization():
    observations = rows(HERE / "serialized-records.csv")
    sizes = {}
    for record in observations:
        assert record["M"] == "32"
        assert int(record["hex_source_B"]) == 2 * int(record["binary_source_B"])
        size = sum(int(record[key]) for key in (
            "hex_source_B", "json_method_id_B", "json_method_params_ref_B", "other_json_B"
        ))
        assert size == int(record["signed_record_B"])
        sizes[record["method"]] = size
    assert sizes == {"ReQAC": 2445, "GS-T": 4340}
    probabilities = [round(100 * (1 - comb(2093, k) / comb(2115, k)), 2) for k in (8, 64, 268)]
    assert probabilities == [8.04, 49.31, 95.01]
    print("Calibration: 2445 B vs 4340 B and detection probabilities of 8.04%, 49.31%, and 95.01%.")


def check_confirmations():
    fixture = json.loads((HERE / "confirmation-fixture.json").read_text(encoding="utf8"))
    rosters = fixture["rosters"]
    membership = Counter(holder for roster in rosters for holder in roster)
    shared = {holder for holder, frequency in membership.items() if frequency > 1}
    relevant = sorted({holder for roster in rosters if shared.intersection(roster) for holder in roster})
    other = tuple(sorted(set(membership) - set(relevant)))
    observed = {}
    for n in (1, 2):
        counts = Counter()
        for prefix in permutations(relevant):
            order = prefix + other
            confirmations = [tuple(h for h in order if h in roster)[:n] for roster in rosters]
            admissions = []
            for masks in fixture["masks"].values():
                admitted = 0
                for h, profile in fixture["jobs"]:
                    outcomes = defaultdict(set)
                    for mask, roster, linked in zip(masks, rosters, confirmations, strict=True):
                        outcomes[(h in roster, len(roster), linked)].add(profile & mask == mask)
                    admitted += all(len(values) == 1 for values in outcomes.values())
                admissions.append(admitted)
            counts[tuple(admissions)] += 1
        observed[n] = counts
    assert list(fixture["masks"]) == ["Greatest Masks", "Fixed Scan", "Exact", "Checked Fallback"]
    assert observed[1] == {(3, 3, 3, 3): 576, (3, 2, 2, 3): 144}
    assert observed[2] == {(3, 3, 3, 3): 720}
    print("Identified confirmations: all four selectors admit three jobs in 576/720 orders with one confirmer and 720/720 with two.")


def check_rotation():
    observations = rows(HERE / "rotation-outcomes.csv")
    trials = set()
    eligible = Counter()
    distinct = set()
    for row in observations:
        trial = row["backend"], row["trial"]
        trials.add(trial)
        distinct.add((*trial, row["epoch"], row["holder"]))
        assert int(row["decision_ns"]) >= 0
        assert row["eligible"] in ("True", "False")
        if row["eligible"] == "True":
            assert int(row["decision_ns"]) <= int(row["decrypted_ns"]) <= 1_000_000_000
            eligible[trial] += 1
        else:
            assert not row["decrypted_ns"]
    assert len(observations) == len(distinct) == 2304
    assert len(trials) == len(eligible) == 72
    assert Counter(eligible.values()) == {4: 48, 16: 24}
    assert sum(eligible.values()) == 576
    print("Rotating policies: 576 eligible requests across 72 recorded trials decrypt within one second.")


def check_changed_profiles(root):
    changed = rows(HERE / "changed-profiles.csv")
    names = ("fixture", "epoch", "holder")
    keys = {tuple(row[k] for k in names) for row in changed}
    assert len(keys) == len(changed) == 8
    assert all(row["before"] != row["after"] for row in changed)
    measured = Counter()
    for row in rows(root / "native_extra/delivery-requests.csv"):
        if tuple(row[k] for k in names) not in keys:
            continue
        assert row["expected"] == row["decrypted"] == "1"
        assert 0 <= int(row["completed_ns"]) <= 1_000_000_000
        measured[row["backend"], row["selector"]] += 1
    assert len(measured) == 12 and set(measured.values()) == {32}
    print("Changed profiles: all 32 eligible requests in each of 12 backend and selector groups decrypt within one second.")


def check_scan():
    batches = defaultdict(Counter)
    names = ("m", "scan70", "scan70_repair", "exact")
    for row in rows(HERE / "bounded-scan.csv"):
        values = [int(row[f]) for f in ("scan70", "scan70_repair", "exact", "m")]
        assert values == sorted(values)
        batches[row["sample"]].update({field: int(row[field]) for field in names})
        batches[row["sample"]]["cases"] += 1
    names += ("cases",)
    assert tuple(batches["archived"][key] for key in names) == (2568, 2086, 2090, 2091, 72)
    assert tuple(batches["additional"][key] for key in names) == (2568, 2086, 2091, 2097, 72)
    print("Bounded scan: the two 2,568-target comparisons match the recorded solver totals.")


def check_disclosure_timing():
    cohorts = defaultdict(Counter)
    for row in rows(HERE / "earlier-disclosure.csv"):
        assert row["same_group_possible"] == "1"
        cohort = cohorts[row["cohort"]]
        cohort.update(trials=1, original=int(row["retained"]), early=int(row["retained_early"]),
                      masks_changed=int(row["masks_changed"]))
    assert cohorts == {
        "fresh": {"trials": 768, "original": 2962, "early": 3126, "masks_changed": 16},
        "holdout": {"trials": 256, "original": 997, "early": 1045, "masks_changed": 14},
    }
    summary = json.loads((HERE / "sensitivity-records.json").read_text(encoding="utf8"))
    assert summary["rolling"] == dict(per_update_min=-12, per_update_max=91,
                                       fixed_menu_min=7, fixed_menu_max=70)
    assert summary["priority"] == dict(min=33, max=48)
    assert summary["active_rule_extrema"] == dict(worst=-2, best=103)
    assert summary["objectives"] == {
        "fresh": dict(conditions=768, original_retained=2962, lexicographic_retained=2964, max_retained=2965),
        "holdout": dict(conditions=256, original_retained=997, lexicographic_retained=997, max_retained=997),
    }
    print("Earlier disclosures: retained grants 2962 to 3126 (primary), 997 to 1045 (holdout).")
    print("Rolling sensitivity and placement objective totals match the archived summaries.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Directory made by reproduce.py unpack or all")
    args = parser.parse_args()
    assert __debug__, "Enable Python assertions"
    check_archive()
    check_presentations()
    check_serialization()
    check_confirmations()
    check_rotation()
    check_scan()
    check_disclosure_timing()
    if args.root is not None:
        check_changed_profiles(args.root)


if __name__ == "__main__":
    main()
