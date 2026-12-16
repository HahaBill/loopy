# The Loopy report

The final report for COMS E6998-007 (Columbia, fall 2026): [`main.pdf`](main.pdf). the IEEE conference template
(`IEEEtran`, `conference`), kept at its default layout, fonts and citation style, as the course asks. This folder is the
report's source: the text, the scripts that recount every number and draw every figure, and the slides' build scripts.

## How it is built

Nothing in the report is typed by hand if it can be counted.

```
results/**/runs.jsonl, teach.jsonl, analysis_*.json      the committed rows and the results of record
        |
report/build/compute.py      recounts every number from the rows with the experiments' own unit code,
        |                    stops if any recount differs from a result file, then writes:
        |-- report/build/data.json    what the figures draw
        |-- report/numbers.tex        one macro per number in the text (\WeakFn, \DACI, ...)
        |-- report/tables/*.tex       every generated table
        |
report/build/figures.py      draws report/figures/*.pdf from data.json
report/figures/method.tex    Figure 1 (how help is built and tested), drawn in TikZ
report/figures/assistant.tex Figure 3 (the assistant shown in the demonstration), drawn in TikZ
report/main.tex              the text; it only \input's the files above
```

Rebuild everything from the repository root (needs `pip install -e ".[analysis]"` for matplotlib, and a LaTeX with
`IEEEtran`, `newtx` and `inconsolata`; on Windows use `py` for `python`):

```
python report/build/compute.py     # prints "ok: every recount matches the result files"
python report/build/figures.py     # redraws the four data figures
python report/build/check.py       # no \todo left, every macro defined, every figure and table present
cd report && latexmk -pdf main.tex
```

`compute.py` reads the rows of stages 1, 2A, 2B, 3, 3b and 3c under `results/pilot/` and the spend ledger. One count
needs files that are not in the repository: where the first execution error of a function run happened is read from
the runs' trajectories, which AppWorld's license keeps private. `build/trajectory_counts.json` holds those counts on
record. If you have the trajectories, pass `--raw-root <folder holding stage1/raw_large and stage2a/raw_large>` and the
counts are redone and compared.

`notebooks/results_walkthrough.ipynb` runs the same recount and shows the headline tables and figures.

The bibliography: `build/bib_from_arxiv.py` writes entries from arXiv's own metadata with full author lists, and
`build/manual.bib` holds the rest. `refs.bib` is the two joined. Every entry was checked against arXiv or Crossref
(`build/refs_arxiv.json` lists the identifiers); 30 of 30 arXiv entries and both DOIs verified on Dec 3, 2026.

## Review

Before a version goes to the team, a fresh reviewer (a subagent with no access to the drafting conversation) grades it
against the course rubric with the protocols in hand, and every finding is checked against the data before it is
fixed. The Dec 3 round found claims stronger than the evidence and method details that differed from the protocols;
the fixes added intervals to the cost curves, the self-forecast analysis and scenario-level tests for the teacher
comparison.

## Figure style

`build/paperstyle.py` sets one style for every figure:

- Text is set by LaTeX with the template's fonts (Times, newtxmath), at 7 to 8 pt, so labels match the paper.
- Sizes are the template's: a column is 3.33 in, the text block 7.0 in. Figures are vector PDFs.
- Each form of help keeps one color and one marker everywhere: function blue circle, checked note vermillion square,
  function as text green diamond, generic note gray triangle. The palette is Okabe and Ito's, checked with the dataviz
  skill's validator (color-blind separation, normal-vision separation and 3:1 contrast all pass). Markers differ too, so
  the figures read in grayscale.
- Intervals are the protocols' bootstrap over scenarios. No dual axes; hairline grids; legends plus direct labels where
  they fit.

## Rules

- **Numbers.** Every result in the text is a macro from `numbers.tex`. To change one, change the rows or the script.
- **AppWorld's license.** No task text, note, function body or trajectory in the report, the figures or this folder.
  Ids, counts, rates, dollars and times are fine.
- **Voice.** Plain, precise, short sentences. No em dashes. Say what was measured, what was decided before the run and
  what was looked at after it.
- **Placeholders.** `\todo{...}` marks an open item while drafting (`\drafttrue` shows them). The submitted version
  has none; `check.py` fails if one is left.

## Compiling

Overleaf compiles it as is (upload this folder without `build/` and `presentation/`). Locally, MiKTeX also needs the
`amscls` package (acmart loads `amsart`).

## Slides

`presentation/build_figures.py` and `presentation/build_deck.py` build the study's slides and their figures from the
same numbers (they need Windows fonts and PowerPoint's layout sizes). The deck the team presented on Dec 7, with the
demo slides and the closing slide, is in [`docs/presentation/`](../docs/presentation/).
