"""Timing and deterministic replay of the isolated Boolean Horn certificate."""
import argparse
import csv
import json
import os
import platform
import random
import statistics
from collections import defaultdict
from pathlib import Path
from time import get_clock_info, perf_counter_ns

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
REPEATS = 11
AXES = [
    (16, 4, 8, 1), (32, 4, 8, 1), (64, 4, 8, 1),
    (16, 8, 8, 1), (16, 16, 8, 1),
    (16, 4, 32, 1), (16, 4, 128, 1),
    (16, 4, 8, 8), (16, 4, 8, 32), (32, 8, 32, 8),
]


def group_pairs(menu, observed):
    groups = defaultdict(list)
    for index, term in enumerate(menu):
        groups[tuple(term & profile == term for profile in observed)].append(index)
    return tuple((left, right) for group in groups.values()
                 for left in group for right in group if left != right)


def prepare(base, roster, archive, linked):
    state = []
    for index, profile in enumerate(roster):
        observed = (profile, roster[(index + 1) % len(roster)]) if linked else (profile,)
        prefix = tuple((menu[left], menu[right]) for menu in archive
                       for left, right in group_pairs(menu, observed))
        state.append((profile, prefix, group_pairs(base, observed)))
    return state


def close(seed, rules):
    while True:
        previous = seed
        for antecedent, consequent in rules:
            if antecedent & seed == antecedent:
                seed |= consequent
        if seed == previous:
            return seed


def derive(base, roster, width, state):
    greatest = [(1 << width) - 1 for _ in base]
    for index, term in enumerate(base):
        for profile in roster:
            if term & profile == term:
                greatest[index] &= profile

    references = [prefix + tuple((base[left], base[right]) for left, right in pairs)
                  for _, prefix, pairs in state]
    while True:
        previous = greatest[:]
        for (profile, _, pairs), reference in zip(state, references):
            bounds = {}
            for left, right in pairs:
                if left not in bounds:
                    seed = greatest[left]
                    bound = close(seed, reference)
                    bounds[left] = bound & profile if seed & profile == seed else bound
                greatest[right] &= bounds[left]
        if greatest == previous:
            assert all(term & mask == term for term, mask in zip(base, greatest))
            return tuple(greatest)


def construct(base, greatest, state):
    return [prefix + tuple((greatest[left], base[right]) for left, right in pairs)
            for _, prefix, pairs in state]


def check(greatest, state, envelopes):
    passed = True
    for (_, _, pairs), envelope in zip(state, envelopes):
        closures = {}
        for left, right in pairs:
            seed = greatest[left]
            if seed not in closures:
                closures[seed] = close(seed, envelope)
            if greatest[right] & closures[seed] != greatest[right]:
                passed = False
    return passed


def csv_rows(name):
    with (EXPERIMENTS / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def case_key(row):
    return row["case"], row["archive"], row["view"]


def frozen_cases():
    records = json.loads((EXPERIMENTS / "r64-selection/prepublication.json")
                         .read_text(encoding="utf-8-sig"))
    inputs = {row["case"]: row for row in records if row["cohort"] == "fresh"}
    expected = {(*case_key(row), row["method"]): tuple(map(int, row["masks"].split()))
                for row in csv_rows("r64-selection/outcomes.csv")
                if row["cohort"] == "fresh" and row["method"] in {"greatest", "two_checked"}}
    truth = {case_key(row): row for row in csv_rows("r65-certificate/whole_space.csv")}
    compared = {case_key(row) for row in csv_rows("r71-validation/conditions.csv")}
    assert len(inputs) == 192 and len(truth) == 768 and truth.keys() == compared
    for key, row in truth.items():
        name, archive, view = key
        case = inputs[name]
        yield (f"frozen-{archive}", name, view, case["width"], case["menu"],
               case["roster"], [case["old"]] if archive == "prior" else [],
               expected[(*key, "greatest")], expected[(*key, "two_checked")],
               bool(int(row["certified"])))


def stress_cases():
    for width, candidates, observers, length in AXES:
        label = f"stress-{width}-{candidates}-{observers}-{length}"
        for trial in range(40):
            rng = random.Random(77243 + trial)

            def mask(count):
                return sum(1 << bit for bit in rng.sample(range(width), count))

            def menu():
                terms = []
                while len(terms) < candidates:
                    term = mask(rng.randint(1, 3))
                    if term not in terms:
                        terms.append(term)
                return terms

            roster = [mask(width // 2) for _ in range(observers)]
            base = menu()
            archive = [menu() for _ in range(length)]
            yield (label, str(trial), "linked" if trial % 2 else "own", width,
                   base, roster, archive, None, None, None)


def evaluate(case, timed):
    label, name, view, width, base, roster, archive, expected, checked, truth = case
    state = prepare(base, roster, archive, view == "linked")
    greatest = derive(base, roster, width, state)
    envelope = construct(base, greatest, state)
    passed = check(greatest, state, envelope)
    if truth is not None:
        assert greatest == expected == checked, case[:4]
        assert passed == truth, case[:4]
    row = dict(cohort=label, case=name, view=view, facts=width, candidates=len(base),
               observers=len(roster), archive_length=len(archive), masks=list(greatest),
               passed=passed, prefix_rules=sum(len(prefix) for _, prefix, _ in state),
               tied_pairs=sum(len(pairs) for _, _, pairs in state),
               closure_calls=sum(len({greatest[left] for left, _ in pairs})
                                 for _, _, pairs in state))
    if timed:
        build_ns = []
        check_ns = []
        for _ in range(REPEATS):
            # Drop previous envelopes outside the timed phase.
            envelope = None
            start = perf_counter_ns()
            envelope = construct(base, greatest, state)
            built = perf_counter_ns()
            result = check(greatest, state, envelope)
            finished = perf_counter_ns()
            assert result == passed
            build_ns.append(built - start)
            check_ns.append(finished - built)
        row.update(build_ns=build_ns, check_ns=check_ns)
    return row


def summary(rows):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row["cohort"]].append(row)
    result = {}
    for cohort, cases in buckets.items():
        stats = dict(conditions=len(cases), passed=sum(row["passed"] for row in cases))
        phase_samples = {
            "construct": [row["build_ns"] for row in cases],
            "check": [row["check_ns"] for row in cases],
            "total": [[a + b for a, b in zip(row["build_ns"], row["check_ns"])] for row in cases],
        }
        for phase, samples in phase_samples.items():
            medians = [statistics.median(row) / 1000 for row in samples]
            stats[phase] = dict(median_us=round(statistics.median(medians), 3),
                                p95_us=round(statistics.quantiles(
                                    medians, n=100, method="inclusive")[94], 3))
        result[cohort] = stats
    return result


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path, metavar="OUTPUT_DIRECTORY",
                        help="write new measurement files into a separate directory")
    args = parser.parse_args()
    output = args.fresh
    cases = [*frozen_cases(), *stress_cases()]
    rows = [evaluate(case, timed=output is not None) for case in cases]
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        raw = output / "raw.jsonl"
        with raw.open("x", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
        clock = get_clock_info("perf_counter")
        settings = dict(python=platform.python_version(), implementation=platform.python_implementation(),
                        system=platform.platform(), machine=platform.machine(),
                        cpu=os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()),
                        logical_processors=os.cpu_count(), repeats=REPEATS, warmups_per_condition=1,
                        clock=clock.implementation, resolution_seconds=clock.resolution)
        save(output / "summary.json", dict(settings=settings, cohorts=summary(rows)))
    else:
        saved = [json.loads(line) for line in (HERE / "raw.jsonl").read_text(
            encoding="utf-8").splitlines()]
        assert len(rows) == len(saved)
        for row, measured in zip(rows, saved):
            untimed = measured.copy()
            for phase in ("build_ns", "check_ns"):
                durations = untimed.pop(phase)
                assert len(durations) == REPEATS and all(type(t) is int and t >= 0 for t in durations)
            assert row == untimed, (row["cohort"], row["case"], row["view"])
        saved_summary = json.loads((HERE / "summary.json").read_text(encoding="utf-8"))
        assert saved_summary["settings"]["repeats"] == REPEATS
        assert saved_summary["cohorts"] == summary(saved)
        print("Verified 768 frozen conditions, 400 stress conditions and saved timing summaries.")


if __name__ == "__main__":
    main()

