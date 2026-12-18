"""features.py - turns one 2.56 s window of IMU data into a feature vector.

This is the same recipe as the phone dataset (train.csv), applied to MPU6050 data:
    1. 128 samples at 50 Hz = 2.56 s per window, windows overlap by 50 %
    2. Butterworth low-pass at 0.3 Hz splits acceleration into gravity + body motion
    3. derive jerk (d/dt) and magnitudes, take the FFT
    4. compute statistics (mean, std, mad, max, min, energy, iqr, entropy, meanFreq...)
Feature names follow the dataset's style, e.g. "tBodyAcc-std()-X".
"""

import numpy as np
from scipy.signal import butter, filtfilt

FS = 50
WINDOW = 128
STEP = 64                                   # 50 % overlap
_B, _A = butter(3, 0.3, btype="low", fs=FS)


def _time_stats(x):
    q75, q25 = np.percentile(x, [75, 25])
    hist, _ = np.histogram(x, bins=10)
    p = hist[hist > 0] / len(x)
    return {
        "mean()": x.mean(), "std()": x.std(),
        "mad()": np.median(np.abs(x - np.median(x))),
        "max()": x.max(), "min()": x.min(),
        "energy()": np.mean(x ** 2), "iqr()": q75 - q25,
        "entropy()": -np.sum(p * np.log(p)),
    }


def _freq_stats(x):
    mag = np.abs(np.fft.rfft(x - x.mean()))
    freqs = np.fft.rfftfreq(len(x), 1 / FS)
    total = mag.sum() + 1e-12
    return {
        "mean()": mag.mean(), "std()": mag.std(), "max()": mag.max(),
        "energy()": np.mean(mag ** 2),
        "meanFreq()": np.sum(freqs * mag) / total,
        "maxInds()": freqs[np.argmax(mag)],
    }


def _angle(u, v):
    c = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-12)
    return np.arccos(np.clip(c, -1, 1))


def extract(acc, gyro):
    """acc, gyro: arrays (128, 3). Returns dict name -> value."""
    grav = filtfilt(_B, _A, acc, axis=0)
    body = acc - grav
    signals = {
        "tBodyAcc": body,
        "tGravityAcc": grav,
        "tBodyAccJerk": np.diff(body, axis=0) * FS,
        "tBodyGyro": gyro,
        "tBodyGyroJerk": np.diff(gyro, axis=0) * FS,
    }
    out = {}
    for name, sig in signals.items():
        for i, ax in enumerate("XYZ"):
            for k, v in _time_stats(sig[:, i]).items():
                out[f"{name}-{k}-{ax}"] = v
        for k, v in _time_stats(np.linalg.norm(sig, axis=1)).items():
            out[f"{name}Mag-{k}"] = v
    for name in ("tBodyAcc", "tBodyGyro"):
        sig = signals[name]
        for i, ax in enumerate("XYZ"):
            for k, v in _freq_stats(sig[:, i]).items():
                out[f"f{name[1:]}-{k}-{ax}"] = v
    g_mean = grav.mean(axis=0)
    for i, ax in enumerate("XYZ"):
        out[f"angle({ax},gravityMean)"] = _angle(np.eye(3)[i], g_mean)
    return out


def windows(acc, gyro):
    """Slide a 128-sample window with 50 % overlap over a long recording."""
    for start in range(0, len(acc) - WINDOW + 1, STEP):
        yield acc[start:start + WINDOW], gyro[start:start + WINDOW]
