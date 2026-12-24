"""Reproduce the ReQAC experiments in a fresh working directory (Python 3.12)."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
PACKAGES = ("coverage", "planning", "native", "fc_source", "supplemental", "native_extra",
            "table_controls")
SOURCES = {
    "archive_scope.py": "archive",
    "selection.py": "experiments/r64-selection",
    "whole_space.py": "experiments/r65-certificate",
    "certificate.py": "experiments/r85-certificate",
    "deadline.py": "experiments/timing",
    "placement.py": "experiments/r100-submission-audit",
}
MIRRORS = {
    "planner.py": "planning/experiments/scale/frozen_planner.py",
    "list_selection.py": "planning/experiments/joint/selection.py",
    "solver.py": "planning/solver/bench.py",
    "AtomicGrantRegistry.sol": "native/event_registry/reference/AtomicGrantRegistry.sol",
}


def unpack(work):
    expected = {}
    for line in (ROOT / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split()
        expected[name] = digest
    for package in PACKAGES:
        archive = ROOT / (package + ".zip")
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected[archive.name]:
            raise ValueError(f"Unexpected digest for {archive.name}")
        with ZipFile(archive) as bundle:
            bundle.extractall(work / package)
    for name, folder in SOURCES.items():
        target = work / "coverage" / folder
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target / name)
    for name, target in MIRRORS.items():
        if (ROOT / name).read_text(encoding="utf8") != (work / target).read_text(encoding="utf8"):
            raise ValueError(f"Source differs from its packaged copy: {name}")


def run(folder, script, *arguments):
    command = [sys.executable, "-B", "-X", "utf8", script, *arguments]
    result = subprocess.run(command, cwd=folder, text=True, encoding="utf8", capture_output=True)
    if result.returncode:
        sys.stderr.write(result.stdout + result.stderr)
        raise RuntimeError(f"Failed check in {folder.name}/{script}")
    return result.stdout


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_coverage(root):
    archive = root / "archive"
    exp = root / "experiments"
    scope = json.loads(run(archive, "archive_scope.py"))["all"]
    fields = ("successor_issues", "local_passes_current", "local_archive_only_vs_current",
              "count_archive_only_vs_current", "roster_archive_only_vs_current")
    assert [scope.get(field, 0) for field in fields] == [832, 395, 128, 3, 0]
    print("Fig. 3: 832 changes, 395 current-valid, 128 archived conflicts.", flush=True)

    examples = exp / "r61-audit"
    assert json.loads(run(examples, "round_check.py")) == read_json(examples / "rounds.json")
    run(exp / "r64-selection", "verify.py")
    run(exp / "r65-certificate", "verify.py")
    run(exp / "r85-certificate", "certificate.py")
    counts = read_json(exp / "r65-certificate/whole_space.json")["all"]
    assert [counts[k] for k in ("n", "certified", "all_achievable_by_U", "union_possible")] == [768, 752, 753, 756]
    print("Coverage: 752 certificates, 753 covered by U, 756 jointly feasible in 768.", flush=True)

    route = exp / "r78-review-audit"
    run(route, "continuation.py")
    run(route, "reassign.py")
    run(exp / "r93-scheduling", "replay.py", "--verify")
    run(exp / "timing", "deadline.py")
    outcomes = read_json(exp / "timing/independent_results.json")["outcomes"]
    deadlines = {r["rule"]: r for r in outcomes if r["cohort"] == "fresh" and r["D"] == 16}
    for policy, mean in (("prefix", 8.922), ("full_prefix", 0.182)):
        assert deadlines[policy]["admissions"] == 3784
        assert round(deadlines[policy]["mean_ticks"], 3) == mean
    print("Archived JSON prefix projection (Supplement II-B): 3,784 admissions. Prefix 8.922 ticks, certified prefix 0.182.", flush=True)

    placement = exp / "r100-submission-audit"
    original = (placement / "placement.csv").read_bytes()
    report = json.loads(run(placement, "placement.py"))
    assert (placement / "placement.csv").read_bytes() == original
    assert report["depth"]["scale"]["full"] == 388
    retention = json.loads(run(exp / "r120-review", "recount.py"))
    assert retention == read_json(exp / "r120-review/empty-stratum.json")
    print("Table I: 325 two-step and 388 full certificates after convergence (400 cases).")
    print("Table IV: 481 vs 441 eligible stays at 2,283 operations per arm.", flush=True)
    run(exp / "r93-public-replay", "public_check.py")


def check_edits(root):
    exp = root / "experiments"
    run(exp / "r97-renewal-sensitivity", "outside_radius.py")
    study = exp / "r98-neighborhood"
    expected = read_json(study / "radius-results.json")
    run(study, "radius_check.py")
    actual = read_json(study / "radius-results.json")
    assert actual["alter"] == expected["alter"]
    print("Table S6: neighborhood controls and eligible profile edits verified.", flush=True)


def check_delivery(root):
    totals = defaultdict(Counter)
    traffic = Counter()
    with (root / "delivery.csv").open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["signing"], row["backend"], row["selector"]
            assert int(row["decrypted"]) == int(row["eligible"])
            totals[key]["decrypted"] += int(row["decrypted"])
            if row["epoch"] != "0":
                totals[key]["eligible"] += int(row["eligible"])
                totals[key]["timely"] += int(row["timely"])
                traffic[(*key, row["fixture"], row["phase"])] += int(row["bytes"])
    selectors = ("Greatest Masks", "Checked Fallback", "Fixed Scan", "Exact")
    shared = {"py_evm": [134, 137, 132, 139], "qa_py_evm": [121, 123, 127, 129]}
    assert len(totals) == 20
    for (signing, backend, method), counts in totals.items():
        assert counts["decrypted"] == 240 and counts["eligible"] == 180
        expected = 180
        if signing == "shared" and backend in shared:
            expected = shared[backend][selectors.index(method)]
        assert counts["timely"] == expected
    fixtures = ("u", "v", "edge", "all", "u-then-v")
    for signing, single, sequential in (("shared", 8250, 13369), ("per_holder", 5726, 8321)):
        for phase in ("0", "1", "2", "3"):
            for fixture, delta in zip(fixtures, (single, single, -single, 0, sequential)):
                values = [traffic[signing, "py_evm", m, fixture, phase] for m in selectors]
                assert min(values) > 0
                assert values[0] - values[3] == values[1] - values[2] == delta
    print("Table S4: post-launch traffic differences and delivery counts verified.")
    outage = root / "experiments/qualification-outage"
    run(outage, "paired/bench/verify_ledger.py")
    run(outage, "groth_replay/verify.py")
    print("Signed tables and Groth16: timing and byte accounting verified.")


def main():
    if not __debug__:
        raise RuntimeError("Checks require Python assertions. Remove -O and PYTHONOPTIMIZE.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("all", "coverage", "planning", "native", "edits",
                                          "supplemental", "unpack"),
                        default="all", nargs="?")
    parser.add_argument("--output", type=Path, help="Keep the extracted files in a new directory.")
    args = parser.parse_args()
    if args.study == "unpack" and not args.output:
        parser.error("unpack requires --output NEW_DIRECTORY")
    with TemporaryDirectory(prefix="reqac-") as temporary:
        work = Path(temporary)
        if args.output:
            work = args.output.resolve()
            work.mkdir(parents=True, exist_ok=False)
        unpack(work)
        if args.study in ("all", "coverage"):
            check_coverage(work / "coverage")
        if args.study in ("all", "edits"):
            check_edits(work / "coverage")
        if args.study in ("all", "planning"):
            print(run(work / "planning", "verify.py"), flush=True)
        if args.study in ("all", "native"):
            check_delivery(work / "coverage")
            run(work / "fc_source/ins_fc_comparison_20261129", "prepare_workload.py", "--check")
            native = run(work / "native", "verify.py")
            for line in native.splitlines():
                if line.startswith("{"):
                    row = json.loads(line)
                    if "by_deadline" in row:
                        print(f"{row['method']} ({row['cache']}): {row['by_deadline']}/{row['eligibles']} on time.")
                else:
                    print(line)
            print("Table S5: archived credential summaries recalculated.")
        if args.study in ("all", "supplemental"):
            for name in ("supplemental", "native_extra", "table_controls"):
                print(run(work / name, "verify.py"), end="", flush=True)
            print(run(ROOT / "replay_evidence", "verify.py"), end="", flush=True)
            print(run(ROOT / "replay_evidence/recorded_controls", "verify.py",
                      "--root", str(work)), end="", flush=True)
            print(run(ROOT / "replay_evidence/disclosure_checks", "verify.py",
                      "--root", str(work)), end="", flush=True)
        if args.study == "all":
            print(run(ROOT, "check_tables.py", str(work)), end="", flush=True)
        print(f"Completed {args.study}.")
        if args.output:
            print(f"Outputs: {work}")


if __name__ == "__main__":
    main()
