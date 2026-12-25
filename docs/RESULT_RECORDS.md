# Records of results

Every answer of an HTTP route has three parts: `data` with the numbers, `meta` with the description of the
model, and `record`. The record says which calculation produced the numbers, so that a result can be
traced and repeated later. Its cost is about 0.1 ms.

```python
from rocket_propulsion.api.answers import answer

body = answer("/api/v1/nozzle-contour", {"throat_area_m2": 0.01, "area_ratio": 20})
body["record"]["record_key"]        # the same for the same calculation, on every machine
body["record"]["model"]             # name, revision and digest of the source files
body["record"]["uncertainty"]       # what is known about the error, source by source
```

## Content

| Field | Meaning |
|---|---|
| `record_key` | SHA-256 over model, revision, source files, data sets, inputs and earlier results. Equal keys mean equal calculations. |
| `model` | `id` and `revision` from the [registry](MODEL_REGISTRY.md), `source_digest` of the files behind the model, version of the library. `modified` is true when a file differs from the one the revision was decided for. |
| `inputs`, `defaults` | What the request held, and what the model filled in. Writing out a default does not change the key. |
| `unread_inputs` | Names in the request that the calculation did not use. A name the model does not know also gives the warning `unknown_input`; most often it is misspelt. |
| `data` | Name and digest of every property data set. |
| `upstream` | Keys of results from which inputs were taken. |
| `output_digest` | Digest of the numbers. It is valid together with `environment` only, because the last digit may differ between machines. |
| `uncertainty` | For each output five entries: `numerical`, `parameter`, `measurement`, `data` and `model`. `*` stands for all outputs without an entry of their own. |
| `warnings` | Code, origin and level of every warning, also for inputs outside a range that is not enforced. |
| `assumptions` | Code and sentence. Equal codes in two models mean the same assumption. |
| `environment` | Python, system, processor and optional packages. |

The schema is [`result_record.schema.json`](../src/rocket_propulsion/models/result_record.schema.json). Version 1 is
fixed; another meaning of a field needs another version.

## What is known about the error

Each entry has a status:

- `quantified`: a number with its form (`interval`, `standard_uncertainty` or `difference`), and `relative` if it is a
  fraction of the output. `see` names a place in `data` that holds the numbers.
- `unknown`: nobody has a number, and `basis` says why. The size of an unknown error may be large.
- `not_applicable`: this source of error does not exist for the result.
- `not_stated_by_source`: data or a correlation come without a statement by their authors.

No total is computed. A sum over five sources of which two are unknown would look like a bound and be none.

## Digests

Digests are taken over JSON text after [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785): names in order, no
spaces, the shortest text for each number. `7000000` and `7e6` are the same number and give the same digest. A program in
another language can check a key with any implementation of that standard. Source files are read with
line ends counted as one character, so a checkout on Windows has the same digest.

## Repeating a calculation

```
python -m scripts.replay answer.json
```

takes an answer, a record alone or a workspace. If the source files behind the model are still those of the record, the script
calculates here. Otherwise it looks for the commit of the repository that has them and calculates with the library of that commit
in a temporary worktree. It needs a clone with its history.

| Outcome | Meaning |
|---|---|
| `bitwise` | the same key and the same bits |
| `rounding` | the same key; the numbers differ by at most 1e-12, as between machines or Python versions |
| `different` | the same key and other numbers; `largest_difference` says by how much |
| `digest_differs` | the same key and another digest; the file holds no numbers to compare |
| `other_calculation` | the inputs or data sets are not those of the key |
| `changed_record` | the key does not belong to the content of the record |
| `no_source` | no commit has the source files; the result came from a changed copy of the library |

## Where a number comes from

```
python -m scripts.replay answer.json --provenance origin.jsonld
```

writes the records of an answer or a workspace as one document in the terms of
[PROV](https://www.w3.org/TR/prov-o/), a recommendation of the World Wide Web Consortium [W3C-PROV-O-2013]. Programs that know nothing about this library can follow it
from a result to its inputs, data sets, model and the results behind them. From Python the same is `rocket_propulsion.core.provenance.provenance(records)`.
A result whose record is missing appears with its key alone and says so. No vocabulary is published for the names that start with `rpl:`.

## Workspaces

A workspace file (schema version 3) keeps the record of every case. When a file is opened, `case_states` tells for each
case whether the library would still use the same model:

| State | Meaning |
|---|---|
| `same` | same revision and same source files |
| `same_revision` | files changed, and it was decided that the results stay the same |
| `other_revision` | the results may differ; solve again |
| `unknown_model` | the library has no model of this name |
| `no_record` | the case was saved before version 3 |

Files of versions 1 and 2 open as before.
