# Working on Rocket Propulsion Lab

Open an issue before a larger change, so that model, source and evidence are agreed first. The terms of use stand in [LICENSE](LICENSE).

## Set up

```sh
python -m pip install -e ".[dev]"
python -m pytest -q -n auto --quick     # without the files that take long: two minutes on two processors
python -m pytest -q -n auto             # everything
python -m ruff check . && python -m mypy
```

Python 3.11 to 3.14 is supported. The library itself has no run-time dependency, and a change must not add one. Packages for a
special purpose are optional extras in `pyproject.toml`.

## Rules that the pipeline checks

| What you change | What has to follow |
|---|---|
| Source of a model | Decide about its revision: `python -m scripts.model_revisions --keep "why no number moved"`, or `--raise MODEL "what changed"`. See [MODEL_REGISTRY.md](docs/MODEL_REGISTRY.md). |
| Stored evidence | `python -m scripts.evidence` writes the numbers into the documents. Nobody types them. |
| A comparison with a measurement | Commit the declaration first, then calculate: [validation/README.md](validation/README.md). |
| A measured value from a report | Store it as printed, with its page, beside the comparison that uses it. `python -m scripts.measurement_data` writes the [open tables](data/README.md). |
| A reference | Add it to `docs/references.json` and run `python scripts/build_reference_index.py`. State honestly what was read. |
| A sum of floating-point numbers | `math.fsum`, never the builtin `sum`: [NUMERICAL_POLICY.md](docs/NUMERICAL_POLICY.md). |
| A test that compares calculated numbers | A tolerance of some units in the last place at least, because another machine rounds in another way. `PYTHONPATH=scripts/other_machine:src` [shows it](docs/NUMERICAL_POLICY.md#two-machines). |
| The amount of work of a calculation | `python -m benchmarks check`; store a growth that is wanted with `python -m benchmarks count --write`. |

## What a model needs

1. A source that you have opened, with page and equation. A formula from memory, or a coefficient without a source, is not merged.
2. A range with its basis. Outside a stated range the model refuses or warns; it never extrapolates silently.
3. A test against something independent: an exact solution, another program, or an integration written for the test. A test that
   repeats the formula of the code shows nothing.
4. An entry in the registry with its limits and with what is known about its errors. *Unknown* is a valid entry.
5. For a comparison with an experiment: the uncertainty of the measurement as its source states it. If the source states none,
   the comparison says so.

A result that contradicts a model is evidence and stays in the report.

## A release

`python -m scripts.physics_faults changed COMMIT --count 80 --write` puts small faults into what changed since the commit of the last release. A fault
that no test notices gets a test, or a reason why it changes nothing that matters ([how](docs/ADVERSARIAL_TESTING.md#faults-in-what-changed)).

`python -m scripts.release check` lists what is missing. `python -m scripts.release build` writes the packages and an archive with the
stored evidence, the revision of every model, the answers of all routes and their [origin](docs/RESULT_RECORDS.md#where-a-number-comes-from). Anyone
with the installed version can repeat them: `python -m scripts.release verify ARCHIVE`. It names the routes whose optional package is not installed and leaves them out.
With `--ykn ../YKN`, a clone of [YKN](https://github.com/ayberkdt/YKN), the
tests behind every claim run first, and the archive also holds the claims with this evidence as JSON, PROV and RO-Crate.
