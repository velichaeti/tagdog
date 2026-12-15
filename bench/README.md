# Benchmark: tagdog vs veraPDF

Measures tagdog against **veraPDF**, the open-source reference validator for
PDF/UA, on labelled and real-world files. Nothing here is committed except the
scripts: the validator and data download into `bench/.cache/`.

```bash
bench/setup.sh                    # veraPDF 1.30.4 (Maven Central), profiles, PDF/UA corpus
python bench/bench.py corpus      # PDF/UA-1 corpus: detection, repair, regressions
python bench/bench.py corpus --ua 2
REAL=200 bench/setup.sh           # add a real-world sample from the pdf.js test suite
python bench/bench.py real        # auto-tag + fix real files, judged by veraPDF
```

Needs Java 11+ for veraPDF. Results go to `bench/out/<mode>/summary.json`.

On Windows, run `setup.sh` from Git Bash. `bench.py` runs from any terminal
and finds `verapdf.bat` itself. If veraPDF is already installed elsewhere, set
`VERAPDF` to its launcher.

| Source | What it is | Licence |
|---|---|---|
| [veraPDF-corpus](https://github.com/veraPDF/veraPDF-corpus) `PDF_UA-1/`, `PDF_UA-2/` | One pass and one fail file per machine-checkable rule | CC BY 4.0 |
| [veraPDF-validation-profiles](https://github.com/veraPDF/veraPDF-validation-profiles) | The rules themselves (PDFUA-1: 106 rules, PDFUA-2: 92, WCAG-2-2-Machine: 103) | CC BY 4.0 |
| [pdf.js test PDFs](https://github.com/mozilla/pdf.js/tree/master/test/pdfs) | Real-world and malformed PDFs, mostly untagged | Various (test use) |

PAC 2024/2026 is Windows-only and has no Linux CLI, so it can't run here. Check
a sample of outputs in PAC by hand before each release.
