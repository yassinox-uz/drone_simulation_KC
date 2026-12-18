"""flight_state_panel.py - the "AI flight state" card.

While the link is CONNECTED it:
    1. pulls 50 IMU samples per second from the simulated MPU6050 (imu_sim.py)
    2. every 64 new samples (1.28 s), takes the last 128 (2.56 s) -> features.py
    3. asks the trained linear SVM (flight_model.joblib) which state the drone is in
    4. shows the prediction next to the truth from the scripted flight, and a running score

The drone follows FLIGHT_PLAN in a loop so you can watch the detector follow it.
"""

import collections
import os

import joblib
import numpy as np
import pandas as pd
import tkinter as tk

import config
import features
import imu_sim

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flight_model.joblib")

# (state, seconds): a short demo flight
FLIGHT_PLAN = [("LANDED", 6), ("CLIMB", 6), ("HOVER", 6), ("FORWARD", 8),
               ("YAW_TURN", 6), ("HOVER", 5), ("DESCEND", 6), ("LANDED", 5)]

STATE_COLOURS = {"LANDED": config.TEXT_DIM, "HOVER": config.ACCENT, "CLIMB": config.GREEN,
                 "DESCEND": config.AMBER, "FORWARD": "#b07cff", "YAW_TURN": "#25c2c2"}


class FlightStatePanel:
    def __init__(self, root, parent):
        self.root = root
        bundle = joblib.load(MODEL_PATH)
        self.model, self.columns = bundle["model"], bundle["columns"]
        self.imu = imu_sim.DroneImu("LANDED")
        self.buf_acc = collections.deque(maxlen=features.WINDOW)
        self.buf_gyr = collections.deque(maxlen=features.WINDOW)
        self.truth_buf = collections.deque(maxlen=features.WINDOW)
        self._timer = None
        self._reset_flight()

        bg = config.PANEL
        self.pred_lbl = tk.Label(parent, text="—", bg=bg, fg=config.TEXT, font=("Segoe UI", 26, "bold"))
        self.pred_lbl.pack(pady=(4, 0))
        self.conf_lbl = tk.Label(parent, text="connect to start", bg=bg, fg=config.TEXT_DIM, font=config.FONT_SMALL)
        self.conf_lbl.pack()
        self.truth_lbl = tk.Label(parent, text="", bg=bg, fg=config.TEXT_DIM, font=config.FONT_BODY)
        self.truth_lbl.pack(pady=(8, 0))
        self.acc_lbl = tk.Label(parent, text="", bg=bg, fg=config.TEXT_DIM, font=config.FONT_SMALL)
        self.acc_lbl.pack()
        self.imu_lbl = tk.Label(parent, text="", bg=bg, fg=config.TEXT_DIM, font=("Consolas", 9))
        self.imu_lbl.pack(pady=(8, 0))

    # ---- start / stop, called by the window when the link changes -------
    def start(self):
        if self._timer is None:
            self._reset_flight()
            self._tick()

    def stop(self):
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        self.pred_lbl.config(text="—", fg=config.TEXT)
        self.conf_lbl.config(text="connect to start")

    def _reset_flight(self):
        self.leg, self.leg_samples, self.since_pred = 0, 0, 0
        self.correct = self.total = 0
        self.imu.set_state(FLIGHT_PLAN[0][0])
        for b in (self.buf_acc, self.buf_gyr, self.truth_buf):
            b.clear()

    # ---- the 100 ms loop ------------------------------------------------
    def _tick(self):
        n = imu_sim.FS * config.SENSOR_PERIOD_MS // 1000      # 5 samples per 100 ms
        for _ in range(n):
            self._advance_plan()
            acc, gyr = self.imu.step()
            self.buf_acc.append(acc)
            self.buf_gyr.append(gyr)
            self.truth_buf.append(self.imu.state)
            self.since_pred += 1
        self.imu_lbl.config(text="acc g  {:+.2f} {:+.2f} {:+.2f}\ngyro   {:+.2f} {:+.2f} {:+.2f}".format(*acc, *gyr))
        self.truth_lbl.config(text=f"actual (simulated): {self.imu.state}")
        if len(self.buf_acc) == features.WINDOW and self.since_pred >= features.STEP:
            self.since_pred = 0
            self._predict()
        self._timer = self.root.after(config.SENSOR_PERIOD_MS, self._tick)

    def _advance_plan(self):
        self.leg_samples += 1
        if self.leg_samples > FLIGHT_PLAN[self.leg][1] * imu_sim.FS:
            self.leg = (self.leg + 1) % len(FLIGHT_PLAN)
            self.leg_samples = 0
            self.imu.set_state(FLIGHT_PLAN[self.leg][0])

    def _predict(self):
        feats = features.extract(np.array(self.buf_acc), np.array(self.buf_gyr))
        x = pd.DataFrame([feats])[self.columns]
        scores = self.model.decision_function(x)[0]
        classes = self.model.classes_
        best = int(np.argmax(scores))
        pred = classes[best]
        # softmax of the SVM scores: a rough "how sure", not a calibrated probability
        p = np.exp(scores - scores.max())
        p /= p.sum()
        self.pred_lbl.config(text=pred, fg=STATE_COLOURS[pred])
        self.conf_lbl.config(text=f"relative score {p[best]:.0%}")

        # truth for the window = the state that filled most of it; skip windows that straddle a change
        states = collections.Counter(self.truth_buf)
        truth, count = states.most_common(1)[0]
        if count == features.WINDOW:
            self.total += 1
            self.correct += pred == truth
            self.acc_lbl.config(text=f"clean windows correct: {self.correct}/{self.total}")
