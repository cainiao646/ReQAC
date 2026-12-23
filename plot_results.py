"""Render experimental plots from an unpacked ReQAC artifact."""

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


def label(x, y, value, anchor="start"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">{escape(str(value))}</text>'


def qualification_figure(root, output):
    """Reconstruct Fig. 7's qualification curves and traffic from both ledgers."""
    archive = root / "native/fc"
    reqac = json.loads((archive / "reqac-results.json").read_text(encoding="utf-8"))
    fc = json.loads((archive / "fc-results.json").read_text(encoding="utf-8"))
    summary = [json.loads(line) for line in run(archive, "verify_results.py").splitlines()]
    by_mode = {}
    methods = ("ReQAC", "FC", "FC with record binding")
    colors = ("#1b527a", "#855333", "#267664")
    dashes = ("none", "8 4", "2 4")
    for mode, profile in (("warm", "offline_fully_warm"), ("cold", "offline_cold")):
        native_times = [r["completed_ns"] for batch in reqac[mode] for r in batch["requests"] if r["eligible"]]
        controls = {}
        for entry in fc["runs"]:
            if entry["profile"] == profile:
                controls[entry["arm"]] = [r["activation_completion_ns"] for r in entry["queue"] if r["accepted"]]
        by_mode[mode] = (native_times, controls["plain"], controls["bound"])
    totals = {}
    for row in summary:
        mode = row["cache"]
        method = row["method"]
        eligible = by_mode[mode][methods.index(method)]
        assert len(eligible) == row["eligibles"] == 88
        assert sum(t <= 1_000_000_000 for t in eligible) == row["by_deadline"]
        totals[mode, method] = sum(row["mean_traffic_kB"].values())

    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="300" viewBox="0 0 1080 300">',
             '<title>ReQAC local qualification from archived observations</title>',
             '<rect width="1080" height="300" fill="white"/>',
             '<g font-family="Arial,sans-serif" font-size="14" fill="black">']
    for index, (name, color, pattern) in enumerate(zip(methods, colors, dashes, strict=True)):
        left = 270 + index * 190
        lines.extend([f'<path d="M {left},21 h 30" stroke="{color}" stroke-width="3" stroke-dasharray="{pattern}"/>',
                      label(left + 38, 26, name)])
    top, bottom, width = 64, 229, 275
    for pane, mode in enumerate(("warm", "cold", "traffic")):
        left = 52 + pane * 352
        right = left + width
        lines.append(label(left, 48, "Qualified requests" if mode != "traffic" else "kB per activation"))
        maximum = 88 if mode != "traffic" else 400

        def screen_y(value):
            return bottom - (bottom - top) * value / maximum

        for value in range(0, maximum + 1, maximum // 4):
            y = screen_y(value)
            lines.extend([f'<path d="M {left},{y:.2f} H {right}" stroke="#d8dcdf"/>',
                          label(left - 8, round(y + 5, 2), value, "end")])
        lines.append(f'<path d="M {left},{top} V {bottom} H {right}" fill="none" stroke="black"/>')
        if mode == "traffic":
            for index, (method, color) in enumerate(zip(methods, colors, strict=True)):
                amount = totals["cold", method]
                assert round(amount, 9) == round(totals["warm", method], 9)
                x = left + 44 + index * 95
                y = screen_y(amount)
                lines.extend([f'<rect x="{x - 21}" y="{y:.2f}" width="42" height="{bottom - y:.2f}" fill="{color}"/>',
                              label(x, round(y - 7, 2), f"{amount:.2f}", "middle"),
                              label(x, 250, ("ReQAC", "FC", "Bound FC")[index], "middle")])
        else:
            for duration in (0, .25, .5, .75, 1):
                x = left + duration * width
                lines.append(label(x, 250, f"{duration:g}", "middle"))
            for times, color, pattern in zip(by_mode[mode], colors, dashes, strict=True):
                pieces = [f"M {left},{bottom}"]
                count = 0
                for t in sorted(times):
                    if t > 1_000_000_000:
                        break
                    count += 1
                    pieces.append(f"H {left + width*t/1_000_000_000:.2f} V {screen_y(count):.2f}")
                pieces.append(f"H {right}")
                lines.append(f'<path d="{" ".join(pieces)}" fill="none" stroke="{color}" '
                             f'stroke-width="2.4" stroke-dasharray="{pattern}"/>')
            lines.append(label(left + width / 2, 272, "Time since activation (s)", "middle"))
        lines.append(label(left + width / 2, 292, ("(a) Preinstalled", "(b) On-demand install",
                                                   "(c) Application traffic")[pane], "middle"))
    lines.append("</g></svg>")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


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


def plot(root, figure6_pdf=False):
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
    bars(out / "rolling.svg", "Table V: rolling placement at unit prices", "Stays among 5,389 renewals per arm",
         [name for _, name in methods], [(label, [kept[key, cap] for key, _ in methods])
                                        for cap, label in (("0", "Uncapped"), ("16", "16 attempts per domain"))])

    qualification_figure(root, out / "qualification.svg")
    if figure6_pdf:
        run(root / "planning/plot-reproduction", "renewal_effects.py", str(out / "figure-6.pdf"))
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory created by reproduce.py --output")
    parser.add_argument("--figure6-pdf", action="store_true", help="also render Fig. 6 (requires ReportLab)")
    args = parser.parse_args()
    plot(args.directory.resolve(), args.figure6_pdf)
