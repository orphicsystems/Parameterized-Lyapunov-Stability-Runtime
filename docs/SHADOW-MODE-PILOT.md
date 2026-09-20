# Shadow-mode servo pilot

**Not executed.** Every companion record says
`physical_validation: not_started`, and nothing in this repository has been
connected to a plant. This is the design, written down before the fact so
that the experiment cannot be redefined after seeing its results.

The unresolved scientific question is not whether the mathematics is sound.
It is whether a declared `A(theta)` adequately represents a physical plant.
No amount of additional computational validation answers that.

## Test the quantity the monitor actually observes

Use the **discrete-time** form even though the axis is continuous. The
monitor sees sampled encoder data, so the object to test is the sampled
transition:

```text
x_{k+1} = A(theta_k) x_k + r_k
```

and the exact decomposition of what `V` actually did between samples:

```text
Delta V = x_k^T (A^T P A - P) x_k          <- the runtime's prediction
        + 2 r_k^T P A x_k                  <- the model residual's cross term
        + r_k^T P r_k                      <- the residual's own term
```

The first term is `evaluate(...).decrease` for a discrete plant. The other
two are the measured model residual's effect, and they are the whole point:
they convert a physical measurement into a bound on how wrong the prediction
can be, which is the only honest route to a `required_margin` and later to
an ISS certificate.

This also avoids differentiating a noisy `V(t)`, which would manufacture the
agreement it claims to test.

## The filter is part of the observation instrument

The state is position error and velocity error, and velocity is almost
certainly estimated rather than measured. That estimator is not
preprocessing; it is part of the instrument, and it changes the observation
model.

If the estimator is a linear temporal filter `F`, then the comparison is
against `F H Phi dz_0 + F eta` with covariance `F R F^T`, **not** `R`.
Filtering introduces temporal correlation even when the raw measurement
noise was independent, so a residual bound computed from the raw sensor
covariance understates the uncertainty and would make the monitor look
better than it is.

`F R F^T` is necessary and **not sufficient**. A causal filter adds memory,
delay, and usually a new effective state, so a filtered estimate `xhat_k`
does not in general satisfy

```text
xhat_{k+1} = A(theta_k) xhat_k + white residual
```

even when the underlying physical state does. Left alone, the residual bound
absorbs filter lag as if it were plant-model error, and the monitor is then
calibrated against its own estimator rather than against the plant. One of
these three is required:

1. **Identify `A(theta)` from states produced by exactly the same frozen
   estimator pipeline used in validation.** Cheapest, and it makes the
   estimator part of the model's definition rather than a detail beside it.
2. **Augment the model with the filter or observer state**, so the thing
   being certified is the closed estimator-plant system.
3. **Compare in observation space**, using the estimator's complete dynamic
   model.

Expect, and design the analysis around: correlation between `r_k` and
`xhat_k`; correlation across successive `r_k`; initialization transients;
time-varying uncertainty after a dropped sample; and group delay shifting
parameter and time alignment.

Because of all of that, calibrate and validate the residual bound on
**held-out contiguous trajectory blocks**, never on randomly shuffled
individual samples. Shuffling destroys exactly the correlation structure
that decides whether the bound is honest.

Consequences for this pilot:

- The residual bound on `r_k` must be derived from `F R F^T`, not `R`.
- A causal filter for anything claimed as real-time. An offline smoother
  (Rauch-Tung-Striebel, or a robust spline where timestamps are reliable) is
  legitimate for offline analysis and must be labelled as such. A zero-phase
  or future-looking smoother in a claimed real-time run is not.
- Filter identity, version, parameters, initialization, input and output
  rates, group delay, the calibration set it was tuned on, its output
  covariance, and the rejected-sample mask all belong in the record.
- Filter parameters are tuned on identification data only. Never on
  validation trials, and never chosen to improve agreement with the
  prediction.

None of this lives in `lyapunov`. The package receives `x` as numbers and
has no sensor and no clock; that boundary is why `MODEL_MISMATCH`,
`STALE_STATE` and `INVALID_SENSOR_DATA` are refused by name here. The filter
belongs to the host, and so does its uncertainty.

## Rig

A single-axis rotary servo or linear stage with a high-resolution position
encoder, independently characterized timing, a motor current or torque
proxy, adjustable inertia and controller gains, temperature measurement,
and optionally an external position reference. Document how velocity is
estimated: differentiation and filtering error may dominate the state
uncertainty, and if it does, that is the finding.

## Four datasets, kept apart

1. **Identification** -- fit `A(theta)`. Filter tuning happens here or
   nowhere.
2. **Certificate construction** -- if separate tuning is needed.
3. **Held-out validation** -- trajectories and parameter settings never seen
   during fitting.
4. **Challenge** -- never used during fitting, and designed to break things:
   nominal operation; operation near the predicted margin; changed load
   inertia; friction, backlash and saturation; the parameter and rate-box
   boundaries; sensor delay and dropped or stale samples; external
   disturbances; a deliberately poor model fit; and safe, shadow-mode
   weakly damped or unstable configurations.

The runtime never controls the axis during any of this.

## Evidence, per sample

Raw sensor readings and timestamps; state-estimator version and output;
parameter estimate and its provenance; model and certificate digest;
`runtime-status-v1` version; `V_k`, the predicted decrease and the numerical
resolution; the declared physical margin; the observed `V_{k+1} - V_k`; the
residual `r_k = x_{k+1} - A(theta_k) x_k`; and the host-owned sensor,
freshness and model-validity statuses.

Preserve three levels for every run: raw observations, calibrated but
unfiltered observations, and the final filtered trajectory. Report agreement
at all three. If agreement appears only after aggressive filtering, that is
evidence about the filter, not about the plant.

## What would falsify it

A **physical contradiction** is a sample where the runtime reported
`operationally_acceptable` and the measured transition increased `V` by more
than the combined measurement and residual uncertainty allows. That is the
false-acceptance metric, and it is the one that matters.

Also measure false refusals, status frequency, and detection latency.
Passing trajectories cannot prove global stability. One contradicting
held-out transition falsifies the model or the margin.

## Deriving the margin, rather than choosing it

`required_margin` is not a convenient number. It is derived from
state-estimation uncertainty (through `F R F^T`), parameter uncertainty,
held-out model residuals, sample-time variation, quantization, unmodelled
friction and saturation, and the numerical resolution the runtime already
reports. The `Delta V` decomposition above is what turns a bound on `r_k`
into a bound on its contribution, and that is the bridge into ISS.

## Where the pieces live

```text
model identification
        v
certificate issuer
        v
immutable model / certificate artifact
        v
online evaluator          <- this repository, and only this
        v
host validity gates and evidence record
```

The immutable artifact binds `A0` and the `A_i`, the parameter and rate
boxes, `P` and the certificate type, the continuous/discrete convention and
sample period, the state definition with ordering and units, the derivation
of the required margin, the numerical-policy and schema versions, and the
model-data and construction-report digests.

It must also bind **the estimator's identity and version**. The filter runs
in the host, but changing it changes the meaning of `x`, the fitted
`A(theta)`, the residual distribution and therefore the physical margin --
all without a single line changing in the numerical kernel. An artifact that
does not name its estimator is not reproducible, and a margin derived under
one estimator is not evidence about another.

The host owns clocks, sensor validity, certificate expiry, model drift,
authorization and append-only records. This repository stays the general
mathematical evaluator. `consumer/shadow_monitor.py` is what a host looks
like from here: it composes the host statuses itself and imports nothing
private.

## Order

ISS comes after the residual is measured, not before. Implementing
`xdot = A(theta) x + E w` first would be respectable mathematics and
empirically ungrounded -- the measured residual is what says which
disturbance model is needed.
