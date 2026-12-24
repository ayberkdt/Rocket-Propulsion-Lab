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
magnitude below which its size means nothing.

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

## Platforms

| Stage | When | What runs |
|---|---|---|
| Quick | every push and pull request | lint, types, evidence check and the quick tests on Linux |
| Full | every push and pull request | all tests on Linux with Python 3.11 and on Windows with 3.13 |
| Nightly | once a day | all tests on Linux, Windows and macOS with Python 3.11 to 3.14; the property tests draw new inputs |
| Weekly | on Sundays | the random comparisons with new cases (`scripts/new_cases.py`), OpenTURNS and CoolProp, and the times of the benchmarks |

Each run writes the answers of all HTTP routes to a file. The last job of the pipeline compares the
files by class and lists every difference:

```powershell
python -m scripts.platform_fingerprint write mine.json
python -m scripts.platform_fingerprint compare mine.json theirs.json
```

