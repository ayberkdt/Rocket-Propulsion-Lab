# Architecture

The project follows a simple ports-and-adapters boundary:

```text
Browser UI -> JSON API -> domain packages -> core utilities

domain packages = compressible / thermochemistry / thermodynamics / geometry /
                  propulsion / studies / design / heat_transfer / aerodynamics /
                  injection / acoustics / integrations / examples
```

The domain packages never import the API or web layers. They accept plain Python
values and return immutable dataclasses. This keeps calculations reusable from a
notebook, test suite, command-line tool, or future desktop application.

`tests/test_architecture.py` reads the source tree with `ast` and checks five rules, and rule 9 below:

- No domain package imports `api` or `web`.
- A name with a leading underscore is imported inside its own package only.
- The packages stand in one order, and each imports only those in front of it: `core`, `flow_benchmarks`, `compressible`,
  `geometry`, `propulsion`, `thermochemistry`, `thermodynamics`, `heat_transfer`, `acoustics`, `injection`, `design`,
  `aerodynamics`, `studies`, `integrations`, `examples`, `api`.
- Code that belongs to one named test rig sits in `examples`, and only the API imports it.
- No object that a package exports hides a module of the same name.

One import breaks the order and is named in the test: `compressible.thermally_perfect_nozzle` takes a mixture of
`thermochemistry`, whose nozzle chain uses the ideal nozzle of `compressible`. The module belongs into `thermochemistry` and
stays where it is because its address is public.

## Shared numerics

| Module of `core` | What it holds |
|---|---|
| `numerics` | bracketed root finding, sums without an order effect |
| `linalg` | elimination of dense matrices with an estimate of the condition number, refinement with exact residuals, Cholesky and tridiagonal systems, singular values |
| `exact` | rational intermediates, enclosed logarithms, outputs that are rounded once |
| `special` | Bessel functions |
| `equality` | the four [classes of equality](NUMERICAL_POLICY.md) |
| `validation`, `errors` | reading of inputs and typed refusals |

Every dense elimination of the package goes through `core.linalg`. Three systems keep a solver next to their equations: the
banded matrix of the wall section, the block recursion of the nozzle admittance and the complex three-by-three slot matrix of the
chamber modes.

## Models in a chain

`core.graph` runs models one after the other. Each keeps its own inputs and results; what is handed on is declared as data:

- An *expression* says where a value comes from: an input or a result of the source, a constant, half of a value, the smaller of
  two, a sum, a ratio, a choice by a word, or a conversion with a name.
- A *step* fills inputs of one model from another one, under stated conditions.
- A *graph* orders the models and checks the declaration. It refuses a cycle with the names of the models, a value with another
  unit than its target, an unknown name, and two sources that disagree.

A run calculates only what has changed. A result is kept under the digest of model, revision and inputs, so a new revision
that gives the same numbers does not make the models behind it run again. Emptying the store changes the time and nothing else.

A graph is one-way transfer. Two models that need each other are declared as a `Coupled` block with start values, a tolerance and
a limit on the rounds; its result reports the residual, and an iteration that does not settle is an error. The cooling of a wall
and the feed-coupled stability stay single models that solve their coupling inside.

`api/chain.py` is the only chain of rocket models so far ([steady design chain](DESIGN_CHAIN.md#the-same-chain-from-python)).
`tests/test_graph.py` tests the mechanism on heat conduction and radiation with known answers.

## Design rules

1. Keep equations pure and deterministic.
2. Validate physical domains at module boundaries.
3. Put root finding in `core.numerics` and linear algebra in `core.linalg`.
4. Use SI units for dimensional inputs and explicit ratio names for dimensionless values.
5. Add reference-value tests with every new relation.
6. Keep the HTTP API versioned under `/api/v1`.
7. Keep propellant records immutable and label their values as screening ranges.
8. Generate plot data in Python; JavaScript only scales and renders returned values.
9. Keep external CEA behind the equilibrium provider protocol; never bundle or import it in ideal-gas modules.
10. Version saved workspaces and supply explicit migrations before changing their shape.

