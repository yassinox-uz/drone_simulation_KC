# Applying the Movement Detector to the Drone

Companion to [activity_model_report.md](activity_model_report.md). That report explains the method on people; this one explains how the same method was moved onto the drone.

**Code (all in `ground_station/`):**
[imu_sim.py](ground_station/imu_sim.py) · [features.py](ground_station/features.py) · [train_flight_model.py](ground_station/train_flight_model.py) · [flight_state_panel.py](ground_station/flight_state_panel.py) · [app_window.py](ground_station/app_window.py) (card wired in)

---

## 1. The idea in general terms

The phone study and the drone share the same sensors. The telemetry board carries an **MPU6050**, a 3-axis accelerometer and a 3-axis gyroscope, exactly what the Galaxy S II used. So the recipe carries over unchanged:

| | Phone study | Drone |
|---|---|---|
| Sensor | phone accelerometer + gyroscope, on the waist | MPU6050 on the telemetry board (I2C 0x68) |
| Sampling | 50 Hz | 50 Hz |
| Window | 128 samples = 2.56 s, 50 % overlap | same |
| Gravity split | Butterworth low-pass 0.3 Hz | same |
| Features | 561 time and frequency statistics | 197 of the same kind, same names |
| Classes | WALKING, …, LAYING | **LANDED, HOVER, CLIMB, DESCEND, FORWARD, YAW_TURN** |
| Who is "unseen" at test time | 9 new volunteers | 9 new drones |
| Model | standardise → linear SVM, one-vs-rest | same |

What could **not** carry over is the trained model itself. It learned what a *human waist* does when walking, not what a quadcopter does. The drone needs its own labelled data, and none exists yet, so the IMU is **simulated**.

### The simulator (`imu_sim.py`)
Each "drone" gets its own motor vibration frequency (14–23 Hz once sampled), vibration strength and sensor noise, just as each volunteer walks differently. Each flight state has a physical signature:

| State | What the MPU6050 sees |
|---|---|
| LANDED | motors off: gravity straight down, almost no vibration |
| HOVER | motor vibration, small wobble |
| CLIMB | stronger vibration (more throttle) + upward acceleration |
| DESCEND | weaker vibration + downward acceleration |
| FORWARD | nose tilted 4–15° down, so gravity leans onto the X axis; gusts |
| YAW_TURN | steady rotation rate on the gyro Z axis |

### Results on simulated data
30 drones × 6 states × 40 s; 21 drones for training, 9 for testing.

| | |
|---|---|
| Best `C` (grouped CV) | 0.01 |
| Cross-validation accuracy | 98.0 % |
| Test accuracy (unseen drones) | **99.3 %** |

| true \ predicted | LANDED | HOVER | CLIMB | DESCEND | FORWARD | YAW_TURN |
|---|---|---|---|---|---|---|
| LANDED | **270** | 0 | 0 | 0 | 0 | 0 |
| HOVER | 1 | **269** | 0 | 0 | 0 | 0 |
| CLIMB | 0 | 7 | **263** | 0 | 0 | 0 |
| DESCEND | 0 | 2 | 0 | **268** | 0 | 0 |
| FORWARD | 0 | 0 | 0 | 0 | **270** | 0 |
| YAW_TURN | 0 | 1 | 0 | 0 | 0 | **269** |

The only real confusion is **gentle climb vs hover**. It mirrors sitting vs standing in the phone study: two states whose sensor readings differ only a little.

> **Be careful with this number.** The data came from my own simulator, so the model is only learning rules I wrote. A first version scored 100 %, which showed the states were too easy to tell apart; I widened the ranges so they overlap. Real flights will score lower. The value of this stage is a working pipeline that is ready for real data, not proof of accuracy.

### In the ground station
The old "Telemetry (stage 4)" placeholder is now the **AI flight state (MPU6050)** card. Press *Connect* and the drone flies a looping demo plan (landed → climb → hover → forward → yaw turn → hover → descend → landed). The card shows the predicted state in colour, a relative score, the true simulated state, a running count of correct "clean" windows and the live IMU values. Predictions lag each change by up to one window (2.56 s), because the window still holds the previous manoeuvre. In a 50 s test run every steady segment was recognised.

---

## 2. The maths specific to the drone

The SVM, standardisation, metrics and FFT are identical to section 2 of the first report. What is new is the physics that generates the signals and why the features can separate them.

### 2.1 What an accelerometer actually measures
An accelerometer measures *specific force*: real acceleration minus gravity, expressed in the sensor's own axes. In units of g, with the body tilted by roll $\phi$ and pitch $\theta$:
$$\mathbf a_{\text{meas}} = \underbrace{\begin{pmatrix}-\sin\theta\\ \sin\phi\cos\theta\\ \cos\phi\cos\theta\end{pmatrix}}_{\text{gravity in body axes}} + \mathbf a_{\text{lin}} + \mathbf v(t) + \boldsymbol\varepsilon .$$
- Flat and still ($\phi=\theta=0$): $\mathbf a=(0,0,1)$.
- **FORWARD**: a quadcopter tilts to fly forward, so $\theta\neq0$ and gravity leaks onto X. The low-pass filter keeps that slow part, so `tGravityAcc-mean()-X` and `angle(X,gravityMean)` reveal it. This is the same trick that separated LAYING from the other postures.
- **CLIMB / DESCEND**: $\mathbf a_{\text{lin},z} = \pm a_v\,(1+0.3\sin 2\pi\,0.5\,t)$. It is slow, so the low-pass filter lumps it into "gravity", and the magnitude of the gravity part becomes $\approx 1\pm a_v$.
- $\mathbf v(t)=A\,(\sin\psi,\ \sin(\psi+2.1),\ 0.6\sin(\psi+4.2))$ with $\psi=2\pi f_{\text{vib}}t$ is motor vibration. $A$ scales with throttle, so it rises from descend to hover to climb.
- $\boldsymbol\varepsilon\sim\mathcal N(0,\sigma^2)$ is sensor noise.

### 2.2 Why vibration shows up in the frequency features
Real motors spin at roughly 100–300 Hz, far above the Nyquist limit $f_s/2 = 25$ Hz. When sampled at 50 Hz a tone at $f$ appears at the aliased frequency
$$f_{\text{alias}} = \left| f - k f_s \right|,\quad k=\text{round}(f/f_s),$$
which always lands in $[0, 25]$ Hz. That is why the simulator places vibration at 14–23 Hz. Body motion lives below about 3 Hz, so `fBodyAcc-meanFreq()` and `fBodyAcc-maxInds()` jump from near 0 (LANDED) to near $f_{\text{alias}}$ once the motors run. `tBodyAcc-energy()` $= \frac1N\sum x^2 \approx A^2/2$ then measures throttle.

### 2.3 Gyroscope
The gyro reads the rotation rate $\boldsymbol\omega$. Roll and pitch rates come from the wobble,
$$\omega_x \approx \frac{\phi_k-\phi_{k-1}}{\Delta t},\qquad \omega_y \approx \frac{\theta_k-\theta_{k-1}}{\Delta t},$$
and in YAW_TURN $\omega_z=r$ is constant ($0.2 \le |r| \le 1.0$ rad/s). A constant in a window gives a large `tBodyGyro-mean()-Z` with a small `std()`, which is the opposite of vibration (mean ≈ 0, large std). That pairing is why a *linear* boundary is enough.

### 2.4 The attitude wobble model
Each sample, the pitch moves towards its target and receives a random kick:
$$\theta_{k+1} = \theta_k + 0.1\,(\theta^\ast-\theta_k) + \eta_k,\qquad \eta_k\sim\mathcal N(0,\ (0.3\,w)^2).$$
This is a discrete Ornstein–Uhlenbeck process: it wanders but is always pulled back, like a stabilised drone. Its stationary spread is $\sigma_\theta = 0.3w/\sqrt{1-0.9^2}\approx0.69\,w$, a fraction of a degree to about 2°.

### 2.5 Live inference cost
For each window the panel computes one 3rd-order filtfilt, two FFTs of 128 points ($O(N\log N)$) and a 197 × 6 matrix product $\mathbf W\mathbf z+\mathbf b$. That takes microseconds, so the same model could run **on the ESP32** itself: the six weight vectors are 6 × 197 floats ≈ 4.7 kB.

---

## 3. From simulation to the real drone

1. **Collect real labels.** Log the MPU6050 at 50 Hz over I2C (GPIO21/22, see `telemetry_board/DESIGN.md`) and record the pilot's stick inputs or flight-controller mode as the label, the drone version of the video in the phone study.
2. **Mount the IMU as the design notes say:** rigid, near the centre, away from the motors. Vibration is a *feature* here, but the board must not saturate (±2 g range clips, so ±4 g or ±8 g is safer).
3. **Retrain** with `train_flight_model.py`, replacing `build_dataset()` with a reader for the logged CSV. Everything downstream stays the same.
4. **Fuse the barometer.** The BMP280 already on the board measures altitude change, which splits CLIMB from HOVER far better than vibration does. Add `d(altitude)/dt` mean and std per window as features.
5. Optionally, **port to the ESP32**: export `scaler.mean_`, `scaler.scale_`, `coef_` and `intercept_` and do the dot products in C.

## 4. Reproduce
```powershell
cd ground_station
py -3.12 train_flight_model.py
py -3.12 main.py
```
