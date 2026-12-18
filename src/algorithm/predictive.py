"""Causal FIR motion estimator with a vibration-band penalty."""

import numpy as np
from scipy.linalg import toeplitz, solve
from scipy.signal import lfilter, butter, sosfilt, sosfilt_zi


def coefficients(fs, corner, order, penalty, duration=0.1, edge=100, shoulder=0, lead_ms=0):
    """Minimize motion distortion and transmitted noise over a causal tap basis.

    The complex target approximates a small phase lead in the movement
    band. Only filter design uses the FFT, no future measurements enter.
    """
    if fs <= 2 * edge:
        raise ValueError("The FIR noise band must start below Nyquist")
    taps = round(fs * duration) + 1
    bins = 2 ** int(np.ceil(np.log2(max(4096, 4 * taps))))
    f = np.fft.rfftfreq(bins, 1 / fs)
    motion = (corner / np.maximum(f, 1.5)) ** order
    noise = 1.0 + penalty * (f >= edge)
    noise += shoulder * (f >= edge) / (1 + (f / 85) ** 8) ** 2
    r = np.fft.irfft(motion + noise)[:taps]
    target = np.fft.irfft(motion * np.exp(2j * np.pi * f * lead_ms / 1000))[:taps]
    # Enforce exact DC gain to preserve constant gravity and angular rate.
    h, dc = solve(toeplitz(r), np.column_stack((target, np.ones(taps))), assume_a="pos").T
    return h + dc * ((1 - h.sum()) / dc.sum())


class PredictiveFIR:
    def __init__(self, fs, corner, order, penalty, duration=0.1, edge=100, shoulder=0, lead_ms=0):
        self.h = coefficients(fs, corner, order, penalty, duration, edge, shoulder, lead_ms)
        self.state = None

    def process(self, values, motor_speed=None):
        if self.state is None:
            self.state = np.cumsum(self.h[:0:-1])[::-1, None] * values[0]
        output, self.state = lfilter(self.h, [1.0], values, axis=0, zi=self.state)
        return output


class MotionBlend:
    """Adjust bandwidth independently on each axis using past motion energy."""

    def __init__(self, fs, slow, fast, level, clip=0, middle=0, high=0, edge=48, lead=.25, boost=30):
        self.middle = PredictiveFIR(fs, middle, 7., 4., .15, edge, boost, lead) if middle else None
        self.high = high * np.array([1., 1., 1., 10., 10., 10.])
        self.slow = PredictiveFIR(fs, slow, 6., 10., .20, 48., 50., .25)
        self.fast = PredictiveFIR(fs, fast, 7., 4., .15, edge, boost, lead)
        self.band = butter(3, (2, 18), fs=fs, output="sos", btype="bandpass")
        self.alpha = -np.expm1(-1 / (.025 * fs))
        self.level = level * np.array([1., 1., 1., 10., 10., 10.])
        self.clip = clip
        self.state = None
        self.power = np.zeros((1, 6))

    def process(self, values, motor_speed=None):
        if self.state is None:
            self.state = sosfilt_zi(self.band)[:, :, None] * values[0]
        motion, self.state = sosfilt(self.band, values, axis=0, zi=self.state)
        energy, self.power = lfilter([self.alpha], [1., self.alpha - 1], motion**2, axis=0, zi=self.power)
        gain = energy / (energy + self.level**2)
        slow = self.slow.process(values)
        fast = self.fast.process(values)
        if self.middle:
            mid = self.middle.process(values)
            fast = mid + (fast - mid) * (energy / (energy + self.high**2))
        difference = fast - slow
        if self.clip:
            bound = self.clip * np.sqrt(energy + self.level**2)
            difference = np.clip(difference, -bound, bound)
        return slow + gain * difference


# Fixed on the ten tuning cases. Thresholds are in rad/s for gyro,
# multiplied by ten for accelerometer channels in m/s².
SELECTED = dict(slow=6, middle=16, fast=25, level=0.002, high=0.35,
                edge=30, lead=0.25, boost=40)
