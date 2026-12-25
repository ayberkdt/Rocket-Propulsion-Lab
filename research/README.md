# Research questions

Studies whose outcome was open when they were declared. Each folder holds a `declaration.json` with the question, the
hypothesis, the rule that decides and what was known before. It is committed before the calculation; the history of the
folder shows the order. A refuted hypothesis is reported like a supported one.

A stored result belongs to the files it was calculated with. `study check` fails when one of them has changed, and after a change of the
library `study confirm` repeats a part ([`repeated.py`](repeated.py)). A change of a declaration or of the code of a study needs a new run.

These are not validations of the library ([validation](../validation/README.md)) and no features of it. The code needs NumPy
and SciPy, the proofs also python-flint (`pip install -e .[dev]`).

| Question | Folder | State |
|---|---|---|
| R-1 How far does a calibrated low-order stability model carry? | [`r1_transfer`](r1_transfer/REPORT.md) | Hypothesis refuted, by a test that turned out to be nearly blind. The model beats rules without physics; the time lag and the flame length of another combustor stay open. |
| R-2 Do cold streams and hot gas move together in a transverse sound wave? | [`r2_common_motion`](r2_common_motion/NOTE.md) | The simplest closure is dropped: it needs twice the measured damping. Line widths of higher modes would reopen the question. |
| R-3 How should absorbers be tuned when the flame length is unknown? | [`r3_absorber_tuning`](r3_absorber_tuning/REPORT.md) | Hypothesis refuted by two engines of a hundred. Tubes 14 % above the mode are better in every engine with cold gas at the injector, but the gain of 20 % is not reached often enough. |
| R-4 How often do common searches miss modes of acoustic networks? | [`r4_mode_searches`](r4_mode_searches/REPORT.md) | Hypothesis supported: defaults of a contour-integral search miss more than half of the modes of hard networks, a counted search none. All modes are proven. |
| R-5 How fast do the numbers in the documentation of research software age? | [`r5_ageing`](r5_ageing/REPORT.md) | Pilot done: half of the printed numbers of ten packages still come out, and most others cannot be run from the page. A main study needs about 60 packages and a second reader. |
