# The slides' build scripts

- `build_figures.py` draws the figures of the study's slides from `report/build/data.json` and the analysis files of
  stages 3, 3b and 3c.
- `build_deck.py` builds the study's nine slides and four backup slides with python-pptx, with the speakers' scripts in
  the notes.

Both need Windows (Segoe UI) and `pip install python-pptx pillow matplotlib`. The deck the team presented on Dec 7, 2026
adds the assistant's slides and a closing slide with the repository link; it is in
[`docs/presentation/`](../../docs/presentation/) as `.pptx` and `.pdf`.
