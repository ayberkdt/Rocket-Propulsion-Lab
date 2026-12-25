# When two results are equal

The same input gives slightly different numbers on another processor, with another mathematical
library or in another Python version. This page says which differences are accepted, where they come
from and how the tests judge them. `rocket_propulsion.core.equality` contains the rules as code.

## Four classes

| Class | Accepted difference | Used for |
|---|---|---|
| `bitwise` | none | exact arithmetic, digests of inputs, repeated runs on one platform and Python version |
| `rounding` | 1e-12 of the value | closed-form results across platforms and Python versions |
| `tolerance` | ten times the tolerance of the solver, which has to be stated | iterative and adaptive solvers |
| `physical` | a stated fraction | a deliberate approximation; it needs a new model revision |

```python
from rocket_propulsion.core.equality import differences, same

same(0.1 + 0.2, 0.3, "rounding")                       # True
same(1.0, 1.00002, "tolerance", tolerance=1e-6)        # False
for place in differences(stored, computed, "rounding", floor=1e-9):
    print(place.path, place.first, place.second, place.relative)
```

A number that should be zero, such as a residual, has no relative accuracy. `floor` gives the
magnitude below which its size means nothing. With `columns=True` a number in a list is judged by the
largest one in its column.

## Rules

1. **Sums.** The library adds floating-point numbers with `math.fsum`. Its result is correctly
   rounded and the same in every Python version. The builtin `sum` is not: from Python 3.12 on it
   carries a correction term, and from 3.14 on also for complex numbers. A test reads the source and
   refuses the builtin for anything but integers.
2. **Stored numbers** are compared by class, never as text.
3. **Digests** identify inputs, data, source files and models. A digest over computed numbers also
   names the platform and the Python version, because the last digit may differ.
4. **Output positions** are fixed. Where a step control chooses its own steps, the result is
   interpolated to stations that do not depend on it.
5. **A change beyond the class** of a result is a change of the model. It gets a new revision and a
   line in the [release notes](RELEASE_NOTES.md).
6. **An output that is constant up to rounding** is constant. Values that differ by less than 1e-12 of
   their size have no correlation, no rank and no sensitivity index, because these would describe the
   last digits of the machine.

## Two machines

`exp`, `sin` and powers come from the library of the operating system. Two libraries differ in the
last digit of some results, and the difference grows on the way to an answer.
`scripts/platform_fingerprint.py` compares the answers of all routes with these rules:

| Kind of number | Counts as equal |
|---|---|
| Result of a formula | difference up to 1e-11 of the largest number in its column |
| Result of an integration, a search or a compiled package: a route, or one number of it, listed in the script | ten times the accuracy that is stated there |
| What is left of two larger numbers: a residual, a closure, an error, the change between two solutions, the slope of a steady state | difference up to 1e-6, in the unit of the number |
| Digest that covers calculated numbers | always |
| What the answer says about installed packages | always |

The column matters where a table passes through zero. The lift of a body at zero angle is `0.0` on one
machine and `-1.4e-17` on the other, beside values of 50 in the same column. The place of a flat
maximum, such as the critical pressure of a flashing liquid, is known to about the square root of the
error of the function, here 1e-6, although the maximum itself is known to nearly all digits.

`python -m scripts.model_revisions --keep` uses the same rules and is stricter in one point. A number
has to agree with the stored one to 1e-8 of its own size, or the difference has to be rounding in its
column. A trace species that doubles is therefore noticed.

**To try another machine without having one,** put `scripts/other_machine` on the path:

```powershell
$env:PYTHONPATH = "scripts/other_machine;src"
python -m pytest --quick
```

Two of five results of every elementary function, of `**` and of `abs` of a complex number then move to
the neighbouring number, more often than between real libraries. `OTHER_MACHINE=2` moves other results,
and `OTHER_MACHINE=0` moves all of them up. A test that fails there demands more digits than machines
share. `tests/test_stored_answers.py` calculates all routes in this way.

## Platforms

| Stage | When | What runs |
|---|---|---|
| Quick | every push and pull request | lint, types, evidence check and the quick tests on Linux |
| Full | every push and pull request | all tests on Linux with Python 3.11 and on Windows with 3.13 |
| Nightly | once a day | all tests on Linux, Windows and macOS with Python 3.11 to 3.14; the property tests draw new inputs |
| Weekly | on Sundays | the random comparisons with new cases (`scripts/new_cases.py`), OpenTURNS and CoolProp, and the times of the benchmarks |

Each run writes the answers of all HTTP routes to a file. The last job of the pipeline compares the
files by the rules for two machines and lists every difference:

```powershell
python -m scripts.platform_fingerprint write mine.json
python -m scripts.platform_fingerprint compare mine.json theirs.json
```

