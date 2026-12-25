# R-5 How fast do the numbers in the documentation of research software age?

**Pilot. In ten packages drawn at random, <!-- evidence:r5-hold -->131 of 252 printed numbers<!-- /evidence --> still come out with the current release. Most of the others are not wrong: the
example cannot be run from the page at all.** The packages differ so much that ten of them say little about the rest. The pilot fixes the
rules and the size of a study that would.

It has no hypothesis. The [declaration](declaration.json) says what was drawn, what counts as a claim and what counts as equal. It was committed before the
first run.

## What came out

Drawn: <!-- evidence:r5-drawn -->6215 names, 73 packages of these fields<!-- /evidence --> with documentation to look at, until ten of them printed at least five decimal numbers.

<!-- evidence:r5-numbers -->
|  | Packages | Printed numbers that can be tried | Hold | Share, % (95 % interval) |
|---|---|---|---|---|
| current documentation, current release | 10 | 252 | 131 | 52 (12 … 76) |
| documentation of 2023, current release | 8 | 165 | 120 | 73 (31 … 89) |
| documentation of 2023, releases of 2023 | 7 | 157 | 120 | 76 (40 … 91) |
<!-- /evidence -->

The interval comes from draws of whole packages, because the claims of one package share their fate.

<!-- evidence:r5-causes -->
| Outcome | current documentation, current release | documentation of 2023, current release | documentation of 2023, releases of 2023 |
|---|---|---|---|
| holds, the same text | 122 | 109 | 111 |
| holds, other text | 9 | 11 | 9 |
| **another number** | 30 | 29 | 29 |
| **another number of numbers** | 3 | 0 | 0 |
| cannot be run: fails for another reason | 0 | 1 | 1 |
| cannot be run: needs a file that is not there | 8 | 8 | 1 |
| cannot be run: needs a package that it does not name as an extra | 26 | 0 | 0 |
| cannot be run: needs a service or a login | 1 | 1 | 0 |
| cannot be run: uses a name that the page sets up in another form | 53 | 6 | 6 |
| not tried: needs the network | 52 | 54 | 55 |
| not tried: marked by the authors | 20 | 60 | 60 |
<!-- /evidence -->

<!-- evidence:r5-packages -->
| Package | Release | Uploaded | Numbers that hold |
|---|---|---|---|
| tblite | 0.8.0 | 2026-10-29 | 0 of 24 |
| numpy-quaternion | 2024.0.13 | 2025-11-24 | 2 of 5 |
| sympy | 1.14.0 | 2025-04-27 | 51 of 57 |
| thermo | 0.6.1 | 2026-07-13 | 6 of 21 |
| pennylane-lightning | 0.45.0 | 2026-05-12 | 0 of 6 |
| regions | 0.13 | 2026-10-17 | 32 of 35 |
| uproot | 5.7.9 | 2026-12-08 | 0 of 1 |
| astroquery | 0.4.12 | 2026-11-30 | 0 of 39 |
| silx | 3.1.3 | 2026-10-06 | 0 of 7 |
| sunpy | 8.0.2 | 2026-12-17 | 40 of 57 |
<!-- /evidence -->

## What stands behind the numbers

- **`thermo`: old numbers.** 15 of 21 printed results differ by 0.01 to 14 %. They already differed with the release of December 2023, so the page is
  older than the data in the package. This is the ageing that the question is about, and only one package of ten shows it clearly.
- **`numpy-quaternion`: random numbers without a seed.** Three printed arrays can never come out again.
- **`sunpy`, `regions`, `sympy`: fewer digits.** At least seven of the twelve results with another number are the same value printed with fewer digits. The rule of the
  declaration takes the last digit of the page as the tolerance and counts them as different. A reader would not.
- **Examples that cannot be run.** In five packages no printed number comes out when the examples are typed in as they stand. Imports stand in another kind of block, a file is not
  in the archive, or a further package is needed that is not among the extras.

No decline with age is visible: pages of 2023 do no worse with the current release than pages of today. With eight packages this is no result.

## What a main study needs

- About <!-- evidence:r5-size -->58<!-- /evidence --> packages for an interval of ten points on either side.
- The coarser last digit of the two as the tolerance.
- The code of the other blocks of a page, run in their order. Without it the study measures how a page is written, not how its numbers age.
- Two people who sort the same causes. Here one reader looked at what a rule had sorted, which the plan does not accept as a result.

## Faults of the earlier runs

The history of this folder holds three runs with the same rules and different programs.

1. In the first, examples that need the network were counted as failures, because the message of the blocked port was not recognised.
2. In the second, version numbers were read as decimal numbers, and files with an option that `doctest` does not know were lost without a message.
3. The third is the result above. It draws from the same order. Without version numbers `igraph` has too few printed numbers and drops out; `sunpy` takes its place.

## Limits

- Packages of PyPI with a classifier for physics, chemistry, astronomy, atmospheric science or hydrology, among the 15 000 most downloaded. Packages that ship no documentation in
  their archive cannot be drawn.
- Only examples in the form `>>>`, at most 60 per package. Notebooks, figures and tables are not tried.
- One system: Linux, Python 3.12, one processor type.
- The search for earlier work had two queries. Studies of notebooks exist and find 3 to 4 % with equal results; none was found that asks this question.

Repeat with `PYTHONPATH=src python -m research.r5_ageing.pilot run --folder NEW_FOLDER` (20 to 60 minutes, needs PyPI, runs foreign code: use a container).
`tests/test_research_ageing.py` checks the rules on made-up pages.
