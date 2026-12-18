"""imu_sim.py - a pretend MPU6050 strapped to the drone.

The real board (telemetry_board/) reads an MPU6050 = 3-axis accelerometer + 3-axis
gyroscope, exactly the two sensors the phone used in the human-activity dataset.
There is no real flight data yet, so this module SIMULATES what the chip would read.

Units, same convention as the phone dataset:
    acceleration in g (1 g = 9.81 m/s^2). At rest, flat: (0, 0, 1)
    angular velocity in rad/s
Sampling rate: 50 Hz, like the dataset (the MPU6050 can be set to that easily).

Every flight state has its own "signature":
    LANDED    motors off: almost no vibration, gravity straight down
    HOVER     motor vibration, small wobble
    CLIMB     strong vibration (more throttle) + upward acceleration
    DESCEND   weak vibration (less throttle) + downward acceleration
    FORWARD   nose tilted down 8-20 degrees, gusts
    YAW_TURN  sustained rotation around the vertical axis
These are simplified physics, good enough to exercise the pipeline, not a flight model.
"""

import numpy as np

FS = 50                     # samples per second
STATES = ["LANDED", "HOVER", "CLIMB", "DESCEND", "FORWARD", "YAW_TURN"]

# vibration amplitude (g) for each state: proxy for throttle
_VIB = {"LANDED": 0.0, "HOVER": 0.05, "CLIMB": 0.08, "DESCEND": 0.03, "FORWARD": 0.06, "YAW_TURN": 0.05}


class DroneImu:
    """Produces one (acc, gyro) sample per call to step(). Change .state at any time."""

    def __init__(self, state="LANDED", rng=None):
        self.rng = rng if rng is not None else np.random.default_rng()
        r = self.rng
        # per-drone constants (like one "volunteer" in the phone dataset)
        self.vib_freq = r.uniform(14, 23)          # Hz, motor vibration aliased below 25 Hz
        self.vib_gain = r.uniform(0.4, 1.8)
        self.noise = r.uniform(0.004, 0.008)
        self.t = 0.0
        self.roll = self.pitch = 0.0               # radians
        self._prev = (0.0, 0.0, 0.0)               # previous roll, pitch, yaw for gyro
        self.yaw = 0.0
        self.state = None
        self.set_state(state)

    def set_state(self, state):
        """Pick random parameters for this manoeuvre (each one is a bit different)."""
        r = self.rng
        self.state = state
        self.pitch_target = -np.radians(r.uniform(4, 15)) if state == "FORWARD" else 0.0
        self.yaw_rate = r.choice([-1, 1]) * r.uniform(0.2, 1.0) if state == "YAW_TURN" else 0.0
        self.vert_acc = {"CLIMB": r.uniform(0.02, 0.10), "DESCEND": -r.uniform(0.02, 0.10)}.get(state, 0.0)
        self.wobble = 0.0 if state == "LANDED" else np.radians(r.uniform(1, 3))

    def step(self):
        r, dt, s = self.rng, 1 / FS, self.state
        self.t += dt

        # attitude: relax towards the target, plus random wobble (a small random walk)
        self.pitch += 0.1 * (self.pitch_target - self.pitch) + r.normal(0, self.wobble * 0.3)
        self.roll += 0.1 * (0.0 - self.roll) + r.normal(0, self.wobble * 0.3)
        self.yaw += self.yaw_rate * dt

        # gravity seen in the body frame (z up when flat)
        g = np.array([-np.sin(self.pitch),
                      np.sin(self.roll) * np.cos(self.pitch),
                      np.cos(self.roll) * np.cos(self.pitch)])

        # linear acceleration of the body (g)
        lin = np.zeros(3)
        lin[2] = self.vert_acc * (1 + 0.3 * np.sin(2 * np.pi * 0.5 * self.t))
        if s == "FORWARD":
            lin[0] = 0.05 + r.normal(0, 0.03)          # gusts along the flight direction
        if s == "YAW_TURN":
            lin[1] = 0.03 * np.sign(self.yaw_rate)     # small centripetal push

        # motor vibration: a tone with random phase on each axis, + white noise
        a_vib = _VIB[s] * self.vib_gain
        ph = 2 * np.pi * self.vib_freq * self.t
        vib = a_vib * np.array([np.sin(ph), np.sin(ph + 2.1), 0.6 * np.sin(ph + 4.2)])
        acc = g + lin + vib + r.normal(0, self.noise, 3)

        # gyro: rate of change of the attitude + yaw rate + vibration leakage + noise
        pr, pp, _ = self._prev
        gyro = np.array([(self.roll - pr) / dt, (self.pitch - pp) / dt, self.yaw_rate])
        gyro += 4 * a_vib * np.array([np.cos(ph), np.cos(ph + 1.3), 0.3 * np.cos(ph + 2.6)])
        gyro += r.normal(0, 0.01, 3)
        self._prev = (self.roll, self.pitch, self.yaw)
        return acc, gyro


def record(state, seconds, rng):
    """Simulate `seconds` of one state and return arrays acc (N,3), gyro (N,3)."""
    imu = DroneImu(state, rng)
    n = int(seconds * FS)
    acc, gyr = zip(*(imu.step() for _ in range(n)))
    return np.array(acc), np.array(gyr)
