#!/usr/bin/env python3
"""Measure tagdog against veraPDF, the reference PDF/UA validator.

    bench/setup.sh                       # once: veraPDF, profiles, corpus
    python bench/bench.py corpus         # veraPDF PDF/UA-1 corpus (labelled pass/fail files)
    python bench/bench.py corpus --ua 2  # PDF/UA-2 corpus folder (tagdog targets UA-1 today)
    REAL=200 bench/setup.sh && python bench/bench.py real   # real-world PDFs, auto-tag path

corpus mode, per labelled file:
  detection  - does `tagdog audit` report an error on files veraPDF fails?
  false pos. - does it report errors on files veraPDF passes?
  repair     - after `tagdog fix --lang en-US` (no plan), does veraPDF pass the output?
  regression - does a file that passed veraPDF fail after the fix?

real mode, per file: audit; untagged files go through layout -> autotag with the
unreviewed draft map -> fix; tagged files go through fix. Then veraPDF judges the
output, and the report counts files where tagdog reports 0 errors but veraPDF fails
("false confidence"), the most dangerous kind of miss.

Writes bench/out/<mode>/summary.json and prints a report. Needs Java for veraPDF.
"""
import argparse
import collections
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"
VERAPDF = Path(os.environ.get("VERAPDF", CACHE / "verapdf" / ("verapdf.bat" if os.name == "nt" else "verapdf")))


def tg(*args, timeout=300):
    try:
        p = subprocess.run([sys.executable, "-m", "tagdog", *map(str, args)],
                           capture_output=True, text=True, timeout=timeout)
        tail = (p.stderr.strip().splitlines() or [""])[-1][-300:]
        return p.returncode, tail
    except subprocess.TimeoutExpired:
        return "timeout", ""


def read_audit(path):
    rep = json.loads(Path(path).read_text())
    return rep["summary"]["errors"], sorted({f["id"] for f in rep["findings"] if f["severity"] == "error"})


def verapdf(files, flavour):
    """Return {path: (compliant, {rule: description})}, rule as '<clause>-<test>'."""
    out = {}
    files = [str(f) for f in files]
    for i in range(0, len(files), 200):
        p = subprocess.run([str(VERAPDF), "-f", flavour, "--format", "json", *files[i:i + 200]],
                           capture_output=True, text=True)
        for job in json.loads(p.stdout)["report"]["jobs"]:
            name = job["itemDetails"]["name"]
            vr = job.get("validationResult")
            if not vr:
                out[name] = (None, {})
                continue
            vr = vr[0] if isinstance(vr, list) else vr
            out[name] = (vr["compliant"], {f"{r['clause']}-{r['testNumber']}": r["description"]
                                           for r in vr["details"].get("ruleSummaries", [])})
    return out


def corpus(args):
    root = CACHE / "corpus" / f"PDF_UA-{args.ua}"
    out = HERE / "out" / f"corpus-ua{args.ua}"
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(root.rglob("*.pdf"))

    def one(f):
        r = {"file": str(f.relative_to(root)), "section": f.parent.name,
             "label": "fail" if "-fail-" in f.name else "pass"}
        a, fx = out / f"{f.stem}.audit.json", out / f"{f.stem}.fixed.pdf"
        rc, err = tg("audit", f, "--json", a)
        try:
            r["errors"], r["ids"] = read_audit(a)
        except Exception:
            r["audit_crash"] = f"{rc}: {err}"
        rc, err = tg("fix", f, fx, "--lang", "en-US")
        if rc != 0 or not fx.exists():
            r["fix_crash"] = f"{rc}: {err}"
        r["fixed"] = str(fx)
        return r

    with ThreadPoolExecutor(args.jobs) as ex:
        res = list(ex.map(one, files))
    flav = f"ua{args.ua}"
    before = verapdf(files, flav)
    after = verapdf([r["fixed"] for r in res if "fix_crash" not in r], flav)
    for f, r in zip(files, res):
        r["vera_before"], r["rules_before"] = before[str(f)][0], sorted(before[str(f)][1])
        if r["fixed"] in after:
            r["vera_after"], rules = after[r["fixed"]]
            r["rules_after"] = sorted(rules)

    failing = [r for r in res if r["vera_before"] is False]
    passing = [r for r in res if r["vera_before"] is True]
    s = {
        "files": len(res), "veraPDF_failing": len(failing), "veraPDF_passing": len(passing),
        "detected": sum(r.get("errors", 0) > 0 for r in failing),
        "false_positives": sum(r.get("errors", 0) > 0 for r in passing),
        "repaired_without_plan": sum(r.get("vera_after") is True for r in failing),
        "regressions": sum(r.get("vera_after") is False for r in passing),
        "crashes": sum(("audit_crash" in r) or ("fix_crash" in r) for r in res),
    }
    by = collections.defaultdict(lambda: [0, 0, 0])
    for r in failing:
        b = by[r["section"]]
        b[0] += 1
        b[1] += r.get("errors", 0) > 0
        b[2] += r.get("vera_after") is True
    s["by_section"] = {k: dict(zip(("failing", "detected", "repaired"), v)) for k, v in by.items()}
    s["undetected"] = {r["file"]: r["rules_before"] for r in failing if not r.get("errors")}
    s["false_positive_ids"] = collections.Counter(i for r in passing if r.get("errors") for i in r["ids"])
    s["still_failing_rules"] = collections.Counter(x for r in failing for x in r.get("rules_after", []))
    (out / "summary.json").write_text(json.dumps({"summary": s, "files": res}, indent=1))

    pct = lambda a, b: f"{a}/{b} ({100 * a // max(b, 1)}%)"  # noqa: E731
    print(f"PDF/UA-{args.ua} corpus: {s['files']} files, {len(failing)} fail veraPDF, {len(passing)} pass")
    print(f"  detection:              {pct(s['detected'], len(failing))}")
    print(f"  false positives:        {pct(s['false_positives'], len(passing))}  {dict(s['false_positive_ids'])}")
    print(f"  repaired, no plan:      {pct(s['repaired_without_plan'], len(failing))}")
    print(f"  regressions:            {s['regressions']}   crashes: {s['crashes']}")
    print(f"\n  {'section':30} failing detected repaired")
    for k in sorted(by, key=lambda x: [int(p) if p.isdigit() else 0 for p in x.split()[0].split(".")]):
        print(f"  {k[:30]:30} {by[k][0]:7} {by[k][1]:8} {by[k][2]:8}")


def real(args):
    src = CACHE / "real"
    out = HERE / "out" / "real"
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(src.glob("*.pdf"))

    def one(f):
        d = out / f.stem
        d.mkdir(exist_ok=True)
        r = {"file": f.name}
        rc, err = tg("audit", f, "--json", d / "a.json")
        try:
            r["errors_before"], ids = read_audit(d / "a.json")
        except Exception:
            r["unreadable"] = err
            return r
        r["untagged"] = "DOC-UNTAGGED" in ids
        target = f
        if r["untagged"]:
            for step, a in (("layout", (f, d / "lay", "--no-images")),
                            ("autotag", (f, d / "lay" / "layout.json", d / "lay" / "draft_map.json", d / "tagged.pdf"))):
                rc, err = tg(step, *a)
                if rc != 0:
                    r["crash"] = f"{step} {rc}: {err}"
                    return r
            target = d / "tagged.pdf"
        rc, err = tg("fix", target, d / "fixed.pdf", "--lang", "en-US")
        if rc != 0:
            r["crash"] = f"fix {rc}: {err}"
            return r
        tg("audit", d / "fixed.pdf", "--json", d / "a2.json")
        r["errors_after"], r["ids_after"] = read_audit(d / "a2.json")
        r["fixed"] = str(d / "fixed.pdf")
        return r

    with ThreadPoolExecutor(args.jobs) as ex:
        res = list(ex.map(one, files))
    v = verapdf([r["fixed"] for r in res if "fixed" in r], "ua1")
    for r in res:
        if "fixed" in r:
            r["vera"], rules = v[r["fixed"]]
            r["rules"] = sorted(rules)

    print(f"Real-world sample: {len(res)} files, {sum('unreadable' in r for r in res)} unreadable (corrupt), "
          f"{sum('crash' in r for r in res)} crashes")
    for r in res:
        if "crash" in r:
            print("   crash:", r["file"], r["crash"][:140])
    groups = {}
    for name, grp in (("untagged -> autotag (draft, unreviewed) -> fix", [r for r in res if r.get("untagged")]),
                      ("tagged -> fix", [r for r in res if r.get("untagged") is False])):
        done = [r for r in grp if "vera" in r]
        ok = sum(r["vera"] is True for r in done)
        clean = [r for r in done if r["errors_after"] == 0]
        false_conf = [r for r in clean if r["vera"] is not True]
        rules = collections.Counter(x for r in done if r["vera"] is False for x in r["rules"])
        silent = collections.Counter(x for r in false_conf for x in r["rules"])
        groups[name] = {"files": len(grp), "outputs": len(done), "veraPDF_pass": ok,
                        "tagdog_clean": len(clean), "false_confidence": len(false_conf),
                        "failing_rules": rules, "missed_rules": silent}
        print(f"\n{name}: {len(grp)} files")
        print(f"  veraPDF UA-1 pass:  {ok}/{len(done)}")
        print(f"  tagdog says clean:  {len(clean)}, of which veraPDF fails {len(false_conf)}  <- false confidence")
        print(f"  top failing rules:  {rules.most_common(8)}")
        print(f"  rules tagdog missed:{silent.most_common(8)}")
    (out / "summary.json").write_text(json.dumps({"groups": groups, "files": res}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["corpus", "real"])
    ap.add_argument("--ua", type=int, default=1, choices=[1, 2])
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    args = ap.parse_args()
    if not VERAPDF.exists():
        sys.exit(f"veraPDF not found at {VERAPDF}. Run bench/setup.sh first, or set VERAPDF.")
    corpus(args) if args.mode == "corpus" else real(args)


if __name__ == "__main__":
    main()
