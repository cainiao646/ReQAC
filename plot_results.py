"""Plot selected comparisons from the unpacked artifact with Python's standard library."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape

from reproduce import run


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def bars(path, title, unit, labels, series):
    """Write a grouped horizontal bar chart with a zero baseline and direct values."""
    group_height = len(series) * 24 + 16
    height = 112 + len(labels) * group_height
    maximum = max(max(values) for _, values in series)
    colors = ["#204a72", "#bd5f26", "#548376"]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 {height}" width="760" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="15" fill="black">',
        f'<text x="20" y="28" font-size="19" font-weight="bold">{escape(title)}</text>',
        f'<text x="20" y="53">{escape(unit)}</text>',
    ]
    for i, (name, values) in enumerate(series):
        x = 20 + 239 * i
        lines.append(f'<rect x="{x}" y="70" width="17" height="12" fill="{colors[i]}"/>')
        lines.append(f'<text x="{x + 24}" y="82">{escape(name)}</text>')
        for j, value in enumerate(values):
            y = 102 + group_height * j + 24 * i
            if i == 0:
                lines.append(f'<text x="169" y="{y + 12 * len(series)}" text-anchor="end">{escape(labels[j])}</text>')
            width = 460 * value / maximum if maximum else 0
            lines.append(f'<rect x="181" y="{y}" width="{width:.3f}" height="17" fill="{colors[i]}"/>')
            lines.append(f'<text x="{188 + width:.3f}" y="{y + 14}">{value:,}</text>')
    lines.append("</g></svg>")
    path.write_text("\n".join(lines), encoding="utf8")


def plot(root):
    out = root / "plots"
    out.mkdir(exist_ok=True)
    archive = root / "coverage/archive"
    scope = json.loads(run(archive, "archive_scope.py"))["source"]
    conflicts = [(label, [r.get(key + "_archive_only_vs_current", 0) for r in scope.values()])
                 for key, label in (("local", "Own result"), ("count", "Approval count"), ("roster", "Full roster"))]
    bars(out / "archive.svg", "Conflicts with archived rules", "Current-valid changes that split an archived tie",
         list(scope), conflicts)

    exp = root / "planning/experiments"
    fixed = [r for r in rows(exp / "r54-independent-review/figure4-conditions.csv") if r["extra_archive"] == "1"]
    labels = [r["graph"].title() + ", " + r["candidates"] + " rules" for r in fixed]
    bars(out / "admissions.svg", "Fixed-branch admissions", "Admitted targets out of 15", labels,
         [("Greatest masks", [int(r["greatest"]) for r in fixed]), ("Exact selection", [int(r["optimum"]) for r in fixed])])

    raw = rows(root / "planning/solver/raw.csv")
    times = []
    for method, label in (("work", "ReQAC queue"), ("horn", "Explicit Horn")):
        values = []
        for count in ("4", "8", "16"):
            sample = [float(r["median_us"]) for r in raw if r["n"] == count and r["method"] == method
                      and r["d"] == "7" and r["history"] == "1"]
            assert len(sample) == 10
            values.append(round(median(sample), 2))
        times.append((label, values))
    bars(out / "synthesis.svg", "Policy synthesis", "Median time in microseconds across ten seeds",
         ["4 candidates", "8 candidates", "16 candidates"], times)

    capacity = rows(exp / "r53-sensitivity/capacity-summary.csv")
    methods = [("uniform", "Common guard"), ("common_if_possible", "Feasible guard"),
               ("check_then_revert", "Checked fallback"), ("1", "One round"), ("2", "Two rounds"), ("protected", "Full synthesis")]
    kept = {(r["method"], r["cap"]): int(r["keep"]) for r in capacity}
    bars(out / "rolling.svg", "Rolling placement at unit prices", "Stays among 5,389 renewals per arm",
         [name for _, name in methods], [(label, [kept[key, cap] for key, _ in methods])
                                        for cap, label in (("0", "Uncapped"), ("16", "16 attempts per domain"))])

    reports = run(root / "native/fc", "verify_results.py")
    deadline = {(r["method"], r["cache"]): r["by_deadline"] for r in map(json.loads, reports.splitlines())}
    names = ["ReQAC", "FC", "FC with record binding"]
    bars(out / "qualification.svg", "Local qualification", "Eligible requests verified within one second out of 88",
         ["On demand", "Preinstalled"], [(m, [deadline[m, c] for c in ("cold", "warm")]) for m in names])
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory created by reproduce.py --output")
    plot(parser.parse_args().directory.resolve())
