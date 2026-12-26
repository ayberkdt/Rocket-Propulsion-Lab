"""HTTP route for the error of a model in an experiment that nobody has made yet.

The handler translates JSON to :mod:`rocket_propulsion.studies.model_error`, which documents the statistics; ``docs/MODEL_ERRORS.md`` shows what it gives for the models of this
library. The answer is strict JSON.
"""

from __future__ import annotations

from math import exp, fsum, log
from typing import Any

from rocket_propulsion.api.acoustics_routes import _about, _table
from rocket_propulsion.api.aero_routes import _clean, _linspace, _number, _positive, _text
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.studies.model_error import (
    ComparedValue,
    fit_model_error,
    leave_one_experiment_out,
)

#: Invented campaign: experiment, computed value, measured value, place in the domain.
_COMPARISONS = [[1, 10.0, 10.8, 0.1], [1, 12.0, 13.1, 0.5], [1, 15.0, 15.7, 0.9], [2, 9.0, 8.6, 0.1], [2, 11.0, 10.1, 0.6], [2, 14.0, 13.6, 0.95], [3, 10.0, 10.4, 0.2],
                [3, 13.0, 14.2, 0.7], [4, 12.0, 11.5, 0.3], [4, 16.0, 16.4, 0.8], [5, 11.0, 11.9, 0.4], [5, 14.0, 14.8, 0.85]]
#: Compared values that one request may bring, with a constant error and with one that changes over the place. Either takes well below a minute.
_MOST, _MOST_VARYING = 400, 150


@numeric_range_guard("comparison_table")
def model_error_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Range of a measurement in a new experiment, from the experiments that a model was compared with [1]_.

    Parameters
    ----------
    payload : dict
        comparison_table : list of [experiment, computed, measured, place]
            At most 400 rows, 150 if the error varies. Experiments are numbers; values of one experiment share their error. The place is where in the domain a value belongs, any
            number that rises along it. By default an invented campaign of five experiments.
        varying : {"true", "false"}, default "false"
            Whether the error may change over the place; takes some ten times as long.
        computed_value, new_place : float, default 12, 0.5
            What the model gives for the new experiment, and where; the place is used if the error varies.
        coverage : float, default 0.95

    Returns
    -------
    dict
        ``factor``, measured over computed, and ``measured_value`` with median and range; ``experiments`` with the mean error of each and how many of its values lie inside the range
        predicted from the others, ``inside_share`` over all of them, ``deviations`` between and inside experiments, and ``curve`` over the place.

    References
    ----------
    .. [1] RASMUSSEN-WILLIAMS-2006. https://gaussianprocess.org/gpml/
    """
    columns = _table(payload if "comparison_table" in payload else {"comparison_table": _COMPARISONS}, "comparison_table", ("experiment", "computed", "measured", "place"))
    asked = _text(payload, "varying", "false").lower()
    if asked not in ("true", "false"):
        raise InputError("varying must be true or false.", field="varying")
    varying = asked == "true"
    most = _MOST_VARYING if varying else _MOST
    if len(columns[0]) > most:
        raise InputError(f"One request may bring {most} compared values{' if the error varies' if varying else ''}.", field="comparison_table")
    with _about("comparison_table"):
        values = [ComparedValue(f"{number:g}", computed, measured, place) for number, computed, measured, place in zip(*columns, strict=True)]
        model = fit_model_error(values, varying=varying)
    computed, place, coverage = _positive(payload, "computed_value", 12.0), _number(payload, "new_place", 0.5), _number(payload, "coverage", 0.95)
    found = model.factor(place if varying else None, coverage=coverage)
    curve = []
    if varying and model.places is not None:
        for at in _linspace(*model.places, 41):
            there = model.factor(at, coverage=coverage)
            curve.append({"place": at, "median": there.median, "lower": there.lower, "upper": there.upper})
    names = list(dict.fromkeys(value.experiment for value in values))
    groups = {name: [log(value.measured / value.computed) for value in values if value.experiment == name] for name in names}
    # With three experiments, two are left when one is taken out, and two do not show a scatter.
    tested = leave_one_experiment_out(values, varying=varying, coverage=coverage) if len(names) > 3 else ()
    inside = {item.experiment: item for item in tested}
    return _clean({
        "factor": {"median": found.median, "lower": found.lower, "upper": found.upper, "coverage": found.coverage},
        "measured_value": {"median": computed * found.median, "lower": computed * found.lower, "upper": computed * found.upper},
        "experiments": [{"experiment": name, "count": len(logs), "mean_factor": exp(fsum(logs) / len(logs)),
                         "inside": inside[name].inside if name in inside else None} for name, logs in groups.items()],
        "values": [{"experiment": value.experiment, "place": value.place, "factor": value.measured / value.computed} for value in values],
        "inside_share": fsum(item.inside for item in tested) / fsum(item.count for item in tested) if tested else None,
        "deviations": model.deviations, "curve": curve, "warnings": []})


MODEL_ERROR_ROUTES = {"/api/v1/model-error": model_error_route}
