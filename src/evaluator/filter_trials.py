"""Candidate filters for tuning only. All selection metrics come from score_sensors."""

import numpy as np
from scipy import signal
from scipy.linalg import solve_discrete_are

from src.algorithm.predictive import PredictiveFIR, MotionBlend
from src.algorithm.filter import FilterSpec, filter_dataset
from src.evaluator.metrics import baseline_b1


def causal(sos, x):
    zi = signal.sosfilt_zi(sos)[:, :, None] * x[0]
    return signal.sosfilt(sos, x, axis=0, zi=zi)[0]


def kalman(x, fs, ratio):
    # Steady-state constant velocity estimator, driven by white acceleration.
    A = np.array([[1, 1/fs], [0, 1]])
    H = np.array([[1., 0]])
    G = np.array([[0.5/fs**2], [1/fs]])
    P = solve_discrete_are(A.T, H.T, ratio * G @ G.T, np.eye(1))
    K = P @ H.T / (P[0, 0] + 1)
    F = (np.eye(2) - K @ H) @ A
    b, a = signal.ss2tf(F, K, H @ F, H @ K)
    return causal(signal.tf2sos(b[0], a), x)


def nlms(d, step):
    # Track the fundamental of each rotor using quadrature LMS references.
    speed = d.motor_speed
    idx = np.maximum.accumulate(np.where(speed > 0, np.arange(len(speed))[:, None], 0), axis=0)
    phase = np.cumsum(np.take_along_axis(speed, idx, axis=0), axis=0) / d.fs
    basis = np.column_stack((np.sin(phase), np.cos(phase)))
    hp = causal(signal.butter(2, 65, 'high', fs=d.fs, output='sos'), np.column_stack((basis, d.samples)))
    w = np.zeros((8, 6))
    y = np.empty_like(d.samples)
    for i, row in enumerate(hp):
        y[i] = d.samples[i] - basis[i] @ w
        ref = row[:8]
        w += (step / (ref @ ref + 0.1)) * np.outer(ref, row[8:] - ref @ w)
    return y


def block_rls(d):
    """Exponentially weighted normal equations, regularized every 10 ms."""
    x, fs = d.samples, d.fs
    theta = np.cumsum(d.motor_speed, axis=0)[:, :, None] * np.arange(1, 4) / fs
    ref = np.column_stack((np.sin(theta), np.cos(theta))).reshape(len(x), -1)
    hp = causal(signal.butter(2, 50, 'high', fs=fs, output='sos'), np.column_stack((ref, x)))
    gram, cross = np.zeros((24, 24)), np.zeros((24, 6))
    y = np.empty_like(x)
    block = round(.01 * fs)
    for start in range(0, len(x), block):
        rows = slice(start, start + block)
        y[rows] = x[rows] - ref[rows] @ np.linalg.solve(gram + np.eye(24), cross)
        u = hp[rows, :24]
        gram = .90 * gram + u.T @ u
        cross = .90 * cross + u.T @ hp[rows, 24:]
    return causal(signal.butter(2, 100, fs=fs, output='sos'), y)


def candidate(method, d):
    x, fs = d.samples, d.fs
    if method == 'B0':
        return x
    if method == 'B1':
        return baseline_b1(x, fs)
    if method == 'rls100':
        return filter_dataset(d, FilterSpec('rls', cutoff_hz=100, ridge=.1))
    if method == 'ewrls':
        return block_rls(d)
    if method == 'nlms':
        return causal(signal.butter(2, 100, fs=fs, output='sos'), nlms(d, .03))
    kind, *params = method.split('_')
    args = list(map(float, params))
    if kind == "blend":
        return MotionBlend(fs, *args).process(x)
    if kind == 'fir':
        return PredictiveFIR(fs, *args).process(x)
    if kind == 'kalman':
        return kalman(x, fs, args[0])
    if kind == 'notch':
        sections = [signal.tf2sos(*signal.iirnotch(k*150, 5, fs)) for k in (1,2,3) if k*150 < fs/2]
        return causal(np.vstack(sections + [signal.butter(2, args[0], fs=fs, output='sos')]), x)
    if kind == 'lead':
        lp = causal(signal.butter(2, args[0], fs=fs, output='sos'), x)
        return lp + (fs/(np.pi*np.sqrt(2)*args[0])) * np.diff(lp, axis=0, prepend=lp[:1])
    return causal(signal.iirfilter(int(args[0]), args[1], rp=.2, rs=35, btype='low', ftype=kind, fs=fs, output='sos'), x)


SCREEN = ['B0', 'B1', 'rls100', 'butter_3_115', 'bessel_3_110', 'cheby1_3_105',
          'ellip_3_100', 'kalman_1e9', 'kalman_1e10', 'notch_120', 'lead_35',
          'fir_15_4_20', 'fir_25_4_20', 'fir_15_6_20', 'fir_25_6_20', 'nlms']

COARSE = [f'fir_{corner}_{order}_{penalty}_0.15_48'
          for corner in (15, 22, 30) for order in (6, 8) for penalty in (10, 60, 300)]

FINE = [f'fir_{corner}_{order}_4_0.15_48_{boost}_0.25'
        for corner, order in [(14, 7), (16, 7), (18, 7), (15, 8), (17, 8), (19, 8)]
        for boost in (20, 100, 400)]

BLEND = [f'blend_{slow}_{fast}_{level}' for slow in (6, 10) for fast in (15, 18, 21)
         for level in (.01, .1, .4)]

ADAPT = [f'blend_6_{fast}_0.004_0_{mid}_{high}' for fast in (20, 24)
         for mid in (12, 15) for high in (.1, .35, .7)]
ADAPT += [f'blend_{slow}_18_0.004_{clip}' for slow in (6, 9) for clip in (0, .5, 2)]

REFINE = [f'blend_6_21_0.003_0_13_0.35_{edge}_{lead}_{boost}'
          for edge in (40, 48) for lead in (0, .25, .5) for boost in (10, 60, 180)]

FINALISTS = ['ewrls'] + [f'blend_6_{fast}_0.002_0_13_0.35_{edge}_0.25_{boost}'
                         for edge in (30, 35, 40) for fast in (21, 25) for boost in (10, 40)]

LOCAL = [f'blend_6_{fast}_0.002_0_{mid}_0.35_{edge}_0.25_40'
         for fast in (25, 29, 33) for mid in (14, 16) for edge in (25, 30)]
TRIALS = SCREEN + COARSE + FINE + BLEND + ADAPT + REFINE + FINALISTS + LOCAL

ABLATION = ['fir_16_7_4_0.15_30_40_0.25', 'fir_25_7_4_0.15_30_40_0.25',
            'blend_6_25_0.002_0_0_0_30_0.25_40', 'blend_6_25_0.002_0_16_0.35_30_0_40',
            'blend_6_25_0.002_0_16_0.35_30_0.25_0']
TRIALS += ABLATION
