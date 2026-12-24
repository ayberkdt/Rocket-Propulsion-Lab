# Research questions

Studies whose outcome was open when they were declared. Each folder holds a `declaration.json` with the question, the
hypothesis, the rule that decides and what was known before. It is committed before the calculation; the history of the
folder shows the order. A refuted hypothesis is reported like a supported one.

These are not validations of the library ([validation](../validation/README.md)) and no features of it. The code needs NumPy
and SciPy, the proofs also python-flint (`pip install -e .[dev]`).

| Question | Folder | State |
|---|---|---|
| R-1 How far does a calibrated low-order stability model carry? | [`r1_transfer`](r1_transfer/declaration.json) | declared |
| R-4 How often do common searches miss modes of acoustic networks? | [`r4_mode_searches`](r4_mode_searches/declaration.json) | declared |
