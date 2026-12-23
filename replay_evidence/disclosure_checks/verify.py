"""Check the additional protection, disclosure and five-holder results offline."""
import argparse
import csv
import json
from collections import Counter
from itertools import product
from pathlib import Path

import options
import protection
import table_i_continuations

HERE = Path(__file__).resolve().parent


def check_views(data):
    def schedules(stage):
        path = data / "r64-selection" / (stage + ".json")
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        return {r["case"]: r for r in rows if r["case"].startswith("fresh-")}

    pre, later = schedules("prepublication"), schedules("later")
    assert len(pre) == 192 and pre.keys() == later.keys()
    remaining = set(product(pre, ("empty", "prior"), ("own_count", "linked_count", "full")))
    totals = {"plus_count": Counter(), "full_roster": Counter()}
    with (HERE / "option-cells.csv").open(encoding="utf-8", newline="") as records:
        for saved in csv.DictReader(records):
            case, archive, view = key = tuple(saved[k] for k in ("case", "archive", "view"))
            remaining.remove(key)
            observed = options.options_cell(case, pre[case], later[case], archive, view)
            assert {k: str(v) for k, v in observed.items()} == saved, key
            group = totals["full_roster" if view == "full" else "plus_count"]
            group["conditions"] += 1
            group.update({k: v for k, v in observed.items() if isinstance(v, int)})
    assert not remaining, "Missing disclosure conditions"
    return totals


def verify(root):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled.")
    data = Path(root) / "coverage" / "experiments"
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    result = {
        "protection": protection.reproduce(data),
        "continuations": table_i_continuations.reproduce(data),
    }
    for key in result:
        assert result[key] == expected[key], (key, result[key])
    result["disclosure"] = check_views(data)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Output of reproduce.py all")
    print(json.dumps(verify(parser.parse_args().root), indent=2))
