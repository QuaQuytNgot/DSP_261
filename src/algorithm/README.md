# Algorithms

The [filter entry point](filter.py) implements raw passthrough, causal
Butterworth low-pass, motor-tracked IIR notches, and regularized harmonic RLS.
In RLS mode, a shared 24-element reference tracks the rotor harmonics while
each of the six channels gets its own weights. Both the reference and the
measured signal are high-passed for the fit. The raw reference and previous
weights estimate vibration for the current sample.

See [usage](../../docs/usage.md) for commands and [the interface](../../docs/interface.md)
for the NPZ contract.
