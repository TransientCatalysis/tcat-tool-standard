"""Candidate experiments: a named protocol plus its parameters. WORKING (validation).

A candidate experiment is never a raw time series. Transient experiments make the
design space a function space rather than a vector -- one of the tunable knobs is
*when transients fire* -- but the general case is almost never needed, because
real transient experiments are parameterised. So the parameterisation is the
representation, and each protocol declares its own parameter space.

**The protocol object is also what gets stored alongside the executed data.** The
thing designed and the thing run are the same representation, which is what makes
closing the loop later a matter of plumbing rather than translation. This module
therefore validates against the data standard's protocol schema rather than
defining a second, design-side format that would inevitably drift.

Working in 0.1.0: constructing, validating, and describing a candidate, plus
enumerating a protocol's design space so a criterion has something to optimise
over. Not working: the criteria themselves (see ``criteria.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Mapping, Sequence

from tcat_data.validate import ValidationReport, validate_protocol

#: Per-protocol design space: which parameters a criterion may vary, and the
#: bounds within which varying them is physically meaningful. Bounds are
#: DELIBERATELY absent -- filling them in requires knowing the reactor, and a
#: guessed bound produces a designed experiment nobody can run.
DESIGN_SPACE: dict[str, dict[str, dict[str, Any]]] = {
    # PRBS waveform parameters are nested under `waveform`, and are named here
    # by the dotted path a design tool must write to. A design tool emits the
    # `lfsr` form: it is proposing a sequence, so it knows the generator state
    # by construction. The `recorded` and `reconstructed` forms describe what
    # happened, which is not something a criterion can vary.
    "prbs": {
        "waveform.bit_period_s": {"kind": "continuous", "bounds": None,
                                  "note": "lower bound is set by reactor residence time and "
                                          "detector sampling rate; upper by total run time"},
        "waveform.n_bits": {"kind": "integer", "bounds": None,
                            "note": "a full LFSR period is 2**register_length - 1; truncating "
                                    "loses the balanced-spectrum property that makes PRBS worth using"},
        "waveform.register_length": {"kind": "integer", "bounds": None,
                                     "note": "sets the sequence period and therefore the lowest "
                                             "frequency the experiment probes"},
        "high_mol_frac": {"kind": "continuous", "bounds": None,
                          "note": "bounded above by the MFC range and by staying in "
                                  "the kinetic regime"},
        "low_mol_frac": {"kind": "continuous", "bounds": None},
    },
    "pulse_train": {
        "period_s": {"kind": "continuous", "bounds": None},
        "width_s": {"kind": "continuous", "bounds": None,
                    "note": "must be < period_s; the criterion has to respect that"},
        "amplitude_mol_frac": {"kind": "continuous", "bounds": None},
        "count": {"kind": "integer", "bounds": None},
    },
    "temperature_ramp": {
        "start_K": {"kind": "continuous", "bounds": None},
        "rate_K_per_min": {"kind": "continuous", "bounds": None,
                           "note": "bounded by furnace capability and by whether the "
                                   "bed stays isothermal"},
        "hold_K": {"kind": "continuous", "bounds": None},
        "hold_s": {"kind": "continuous", "bounds": None},
    },
    "step_change": {
        "from_mol_frac": {"kind": "continuous", "bounds": None},
        "to_mol_frac": {"kind": "continuous", "bounds": None},
        "step_at_s": {"kind": "continuous", "bounds": None},
    },
    "multi_pulse": {
        "segments[].duration_s": {"kind": "continuous", "bounds": None,
                                  "note": "for chemical looping, the reduction segment "
                                          "duration is the interesting knob"},
        "segments[].mol_frac": {"kind": "continuous", "bounds": None},
        "cycles": {"kind": "integer", "bounds": None},
    },
    "steady_state": {},
    # A custom protocol (data standard 0.8.0) drives quantities the hub cannot
    # name in advance -- a potential, a cooling temperature. What a criterion can
    # vary is the programmed schedule of each input, the same hold/ramp segments
    # whatever the quantity; an input recorded only as a channel describes what
    # happened, which, like PRBS's `recorded` form, is not something to vary.
    "custom": {
        "inputs[].schedule[].duration_s": {"kind": "continuous", "bounds": None},
        "inputs[].schedule[].from": {"kind": "continuous", "bounds": None,
                                     "note": "in the input's own declared units"},
        "inputs[].schedule[].to": {"kind": "continuous", "bounds": None},
    },
}


@dataclass
class Candidate:
    """One candidate experiment: a protocol, its parameters, and base conditions."""

    protocol: str
    parameters: dict[str, Any]
    base_conditions: dict[str, Any]
    time_base: dict[str, Any] | None = None
    notes: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "protocol": self.protocol,
            "parameters": dict(self.parameters),
            "base_conditions": dict(self.base_conditions),
        }
        if self.time_base:
            out["time_base"] = dict(self.time_base)
        if self.notes:
            out["notes"] = self.notes
        if self.extensions:
            out["extensions"] = self.extensions
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Candidate":
        return cls(
            protocol=data["protocol"],
            parameters=dict(data.get("parameters", {})),
            base_conditions=dict(data.get("base_conditions", {})),
            time_base=dict(data["time_base"]) if data.get("time_base") else None,
            notes=data.get("notes"),
            extensions=dict(data.get("extensions", {})),
        )

    def validate(self) -> ValidationReport:
        """Validate against the DATA standard's protocol schema.

        Deliberately not a separate design-side schema. If design used its own
        format, the designed experiment and the executed experiment would be two
        representations that drift apart, and closing the loop would mean writing
        a translator -- which is the thing this design exists to avoid.
        """
        return validate_protocol(self.to_dict(), source=f"candidate:{self.protocol}")

    def design_space(self) -> dict[str, dict[str, Any]]:
        """Which parameters a criterion may vary for this protocol."""
        if self.protocol not in DESIGN_SPACE:
            raise KeyError(
                f"no design space declared for protocol {self.protocol!r}; known: "
                + ", ".join(sorted(DESIGN_SPACE))
            )
        return DESIGN_SPACE[self.protocol]

    def describe(self) -> str:
        """One line, for logs and for a human reading a design proposal."""
        params = ", ".join(f"{k}={v}" for k, v in sorted(self.parameters.items())
                           if not isinstance(v, (list, dict)))
        base = self.base_conditions
        conditions = f"{base.get('temperature_K', '?')} K, {base.get('pressure_kPa', '?')} kPa"
        return f"{self.protocol}({params}) at {conditions}"


def enumerate_grid(
    protocol: str,
    base_conditions: Mapping[str, Any],
    grid: Mapping[str, Sequence[Any]],
    *,
    fixed: Mapping[str, Any] | None = None,
) -> Iterator[Candidate]:
    """Enumerate candidates over a parameter grid.

    A grid, not an optimiser. Model-based design of experiments is deferred in
    0.1.0, but a criterion needs candidates to score, and enumerating a grid is
    both the simplest thing that works and a reasonable baseline to beat: it is
    what a human does by hand, so it is the thing a criterion has to outperform to
    justify itself.

    Candidates are NOT validated here -- validate them before proposing, since a
    grid can easily generate physically meaningless combinations such as a pulse
    wider than its own period.

    Keys may be dotted paths (``waveform.bit_period_s``), which is how a nested
    parameter is addressed. The names in ``DESIGN_SPACE`` are already written
    that way, so a criterion can iterate the design space and use its keys here
    directly.
    """
    import itertools

    keys = sorted(grid)
    for combo in itertools.product(*(grid[k] for k in keys)):
        params: dict[str, Any] = {}
        for key, value in (fixed or {}).items():
            _set_path(params, key, value)
        for key, value in zip(keys, combo):
            _set_path(params, key, value)
        yield Candidate(
            protocol=protocol,
            parameters=params,
            base_conditions=dict(base_conditions),
        )


def _set_path(target: dict[str, Any], dotted: str, value: Any) -> None:
    """Write ``value`` at a dotted path, creating intermediate dicts.

    Deep-copies nothing and mutates nothing it did not create: an intermediate
    that already exists is written into, so ``waveform.form`` passed as fixed
    and ``waveform.n_bits`` varied by the grid land in the same dict rather than
    one clobbering the other.
    """
    parts = dotted.split(".")
    for part in parts[:-1]:
        node = target.get(part)
        if not isinstance(node, dict):
            node = {}
            target[part] = node
        target = node
    target[parts[-1]] = value
