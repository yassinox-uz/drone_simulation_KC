# Detecting Human Movements from Smartphone Sensors

**Code:** [activity_model.py](activity_model.py) · **Saved model:** `activity_model.joblib` · **Raw numbers:** `results.json`

---

## 1. The model in general terms

### What it does
A phone strapped to the waist records how it accelerates and rotates. Every 2.56 s of recording becomes one row of 561 numbers (averages, spreads, frequencies, angles…). The model reads one row and answers: **is this person WALKING, WALKING_UPSTAIRS, WALKING_DOWNSTAIRS, SITTING, STANDING or LAYING?**

### How it was built
1. **Data.** `train.csv` holds 7 352 windows from 21 volunteers; `test.csv` holds 2 947 windows from 9 *different* volunteers. Each row has the 561 features, the `subject` id and the `Activity` label.
2. **Rescaling.** Each feature is shifted and stretched so it has mean 0 and spread 1, so no feature dominates just because of its units.
3. **Classifier.** A **linear Support Vector Machine (SVM)**: for each activity it learns a flat boundary (a hyperplane) that separates "this activity" from "everything else", keeping as wide a safety margin as possible.
4. **Tuning without cheating.** The one setting to choose (`C`, how hard it punishes mistakes) was picked by 5-fold cross-validation **grouped by volunteer**: a person is never in the training and validation folds at the same time. This mimics the real question: "does it work on someone it has never seen?" Logistic regression was tried too and came second.
5. **Final check.** The chosen model was scored once on `test.csv`.

### Results

| Model | Best `C` | Cross-validation accuracy (train volunteers) | Test accuracy (new volunteers) |
|---|---|---|---|
| **Linear SVM (selected)** | 0.1 | 93.8 % | **96.2 %** |
| Logistic regression | 0.1 | 93.5 % | 95.0 % |

Per activity on the test set (linear SVM):

| Activity | Precision | Recall | F1 |
|---|---|---|---|
| LAYING | 1.000 | 0.980 | 0.990 |
| SITTING | 0.964 | 0.868 | 0.913 |
| STANDING | 0.878 | 0.972 | 0.922 |
| WALKING | 0.972 | 0.996 | 0.984 |
| WALKING_DOWNSTAIRS | 1.000 | 0.983 | 0.992 |
| WALKING_UPSTAIRS | 0.979 | 0.975 | 0.977 |

Confusion matrix (rows = true activity, columns = predicted):

| true \ predicted | LAY | SIT | STAND | WALK | DOWN | UP |
|---|---|---|---|---|---|---|
| LAYING | **526** | 0 | 11 | 0 | 0 | 0 |
| SITTING | 0 | **426** | 61 | 0 | 0 | 4 |
| STANDING | 0 | 15 | **517** | 0 | 0 | 0 |
| WALKING | 0 | 0 | 0 | **494** | 0 | 2 |
| WALKING_DOWNSTAIRS | 0 | 1 | 0 | 2 | **413** | 4 |
| WALKING_UPSTAIRS | 0 | 0 | 0 | 12 | 0 | **459** |

**Reading it:** moving activities are almost never confused with still ones. The one real weakness is **SITTING vs STANDING** (76 of the 109 test errors). Both are still, and a waist-mounted phone tilts only slightly between them, so the gravity direction (the main clue) differs little.

---

## 2. The maths behind it

### 2.1 From raw signals to the 561 features (done by the dataset authors)

**Sampling and windowing.** The accelerometer gives $\mathbf a(t)=(a_x,a_y,a_z)$ and the gyroscope $\boldsymbol\omega(t)=(\omega_x,\omega_y,\omega_z)$, sampled at $f_s=50$ Hz, so $\Delta t = 0.02$ s. A window holds $N=128$ samples, i.e. $128\times0.02=2.56$ s, and consecutive windows overlap by 50 % (64 samples).

**Gravity / body separation.** The measured acceleration is the sum
$$\mathbf a(t)=\mathbf g(t)+\mathbf b(t),$$
where $\mathbf g$ is gravity (slow: it only changes when the phone tilts) and $\mathbf b$ is body motion (fast). A Butterworth low-pass filter of order $n$ with cutoff $f_c=0.3$ Hz has gain
$$|H(f)| = \frac{1}{\sqrt{1+(f/f_c)^{2n}}}.$$
Below 0.3 Hz the gain is ≈1 (passes), above it falls quickly to 0. So $\mathbf g = \text{LPF}(\mathbf a)$ and $\mathbf b = \mathbf a - \mathbf g$. This is why the columns come as `tGravityAcc-…` and `tBodyAcc-…`.

**Derived signals.**
- *Jerk* (rate of change of acceleration), by finite difference: $j[k] = \dfrac{b[k]-b[k-1]}{\Delta t}$ → `tBodyAccJerk-…`.
- *Magnitude*: $\|\mathbf b[k]\| = \sqrt{b_x^2+b_y^2+b_z^2}$ → `…Mag-…`.
- *Frequency domain* via the Fast Fourier Transform,
  $$X[m] = \sum_{k=0}^{N-1} x[k]\,e^{-2\pi i\,mk/N},\qquad m=0,\dots,N-1,$$
  whose bin $m$ corresponds to frequency $m\,f_s/N \approx 0.39\,m$ Hz → the `f…` columns.

**Statistics per window.** For a signal $x[1..N]$ in one window:

| Column suffix | Formula |
|---|---|
| `mean()` | $\bar x = \frac1N\sum_k x[k]$ |
| `std()` | $\sigma = \sqrt{\frac1N\sum_k (x[k]-\bar x)^2}$ |
| `mad()` | median of $\lvert x[k]-\operatorname{median}(x)\rvert$ |
| `energy()` | $\frac1N\sum_k x[k]^2$ |
| `iqr()` | $Q_3 - Q_1$ (75th minus 25th percentile) |
| `sma()` | $\frac1N\sum_k (\lvert x_x[k]\rvert+\lvert x_y[k]\rvert+\lvert x_z[k]\rvert)$ |
| `entropy()` | $-\sum_j p_j\log p_j$ over a histogram of values |
| `meanFreq()` | $\sum_m f_m\lvert X[m]\rvert \big/ \sum_m \lvert X[m]\rvert$ |
| `angle(u,v)` | $\arccos\!\dfrac{\mathbf u\cdot\mathbf v}{\lVert\mathbf u\rVert\,\lVert\mathbf v\rVert}$ |

All 561 values were then scaled by the authors into $[-1,1]$.

Intuition for which features matter: walking shows up as large `std`/`energy` of body acceleration and a peak near 1–2 Hz in the FFT; stairs change the vertical (`-X` on this phone orientation) component; still postures have near-zero body motion and are told apart mainly by the **gravity direction**, e.g. `angle(X,gravityMean)`. Laying is easy (gravity points along a completely different axis); sitting vs standing is hard (the tilt changes only a few degrees).

### 2.2 Standardisation

For each feature $j$, using the **training** set only:
$$z_j = \frac{x_j-\mu_j}{s_j},\qquad \mu_j=\text{mean of }x_j,\; s_j=\text{std of }x_j .$$
The same $\mu_j, s_j$ are reused on the test set, so no test information leaks into training.

### 2.3 Linear SVM for two classes

Let $\mathbf z_i\in\mathbb R^{561}$ be a window and $y_i\in\{-1,+1\}$ its label ("is / is not this activity"). The model is a hyperplane
$$f(\mathbf z)=\mathbf w^\top\mathbf z + b,\qquad \text{predict } +1 \text{ if } f(\mathbf z)>0 .$$
$\mathbf w$ (561 weights) is the direction perpendicular to the boundary and $b$ shifts it.

**Margin.** The distance from a point to the hyperplane is $|f(\mathbf z)|/\lVert\mathbf w\rVert$. If we ask every point to satisfy $y_i f(\mathbf z_i)\ge 1$, the empty band around the boundary has width $2/\lVert\mathbf w\rVert$. Maximising that width = minimising $\lVert\mathbf w\rVert^2$.

**Soft margin.** Real data overlaps (sitting/standing!), so each point gets a slack $\xi_i\ge0$ measuring how far it violates the margin:
$$\min_{\mathbf w,b,\boldsymbol\xi}\;\tfrac12\lVert\mathbf w\rVert^2 + C\sum_{i=1}^{n}\xi_i^{\,2}\quad\text{s.t.}\quad y_i(\mathbf w^\top\mathbf z_i+b)\ge 1-\xi_i,\;\xi_i\ge0 .$$
Equivalently, without constraints, using the **squared hinge loss** (scikit-learn's `LinearSVC` default):
$$\min_{\mathbf w,b}\;\tfrac12\lVert\mathbf w\rVert^2 + C\sum_{i=1}^{n}\max\!\big(0,\,1-y_i(\mathbf w^\top\mathbf z_i+b)\big)^2 .$$

- A point well on the right side ($y_if\ge1$) costs **nothing**: only points near or across the boundary (the *support vectors*) shape it.
- $C$ trades the two goals: small $C$ → wide margin, tolerates mistakes (less overfitting); large $C$ → fits training points harder. Grouped cross-validation chose $C=0.1$, a fairly strong regularisation, which makes sense with 561 correlated features and only 21 training volunteers.

The problem is convex, so the solver (LIBLINEAR, a coordinate-descent method) reaches the single global minimum.

### 2.4 From two classes to six: one-vs-rest

Six binary SVMs are trained, one per activity $k$, each giving a score $f_k(\mathbf z)=\mathbf w_k^\top\mathbf z+b_k$. The prediction is the activity with the highest score:
$$\hat y = \arg\max_{k\in\{1..6\}} f_k(\mathbf z).$$
Geometrically, the 561-dimensional space is cut into six convex regions.

### 2.5 The runner-up: multinomial logistic regression

It also uses linear scores $f_k$ but turns them into probabilities with the softmax,
$$P(y=k\mid\mathbf z)=\frac{e^{f_k(\mathbf z)}}{\sum_{l}e^{f_l(\mathbf z)}},$$
and minimises cross-entropy $-\sum_i\log P(y_i\mid\mathbf z_i) + \frac{1}{2C}\sum_k\lVert\mathbf w_k\rVert^2$. It penalises *every* point a little (no zero-loss zone), whereas the SVM ignores easy points and concentrates on the hard boundary cases; that is a plausible reason for its slightly lower score here.

### 2.6 Evaluation measures

For a class $k$, with $TP$ true positives, $FP$ false positives, $FN$ false negatives:
$$\text{precision}=\frac{TP}{TP+FP},\qquad \text{recall}=\frac{TP}{TP+FN},\qquad F_1 = \frac{2\cdot\text{precision}\cdot\text{recall}}{\text{precision}+\text{recall}},$$
and accuracy $=\frac{\text{correct predictions}}{\text{all predictions}} = 2835/2947 \approx 96.2\%$.

**Grouped cross-validation.** The 21 training volunteers are split into 5 groups. Five times, the model trains on 4 groups and is scored on the 5th; the mean score picks $C$. Splitting by *window* instead would put near-identical overlapping windows of the same person on both sides and inflate the score.

---

## 3. Limitations and next steps
- **Sitting vs standing** is the main error source. Adding context (smoothing predictions over several consecutive windows, or a sequence model on the raw 128-sample signals) is the usual fix.
- The features are hand-crafted for a phone *on the waist*; a phone in a pocket or hand would need retraining.
- A non-linear model (RBF-kernel SVM, gradient boosting) might gain about one point but loses the simple "one hyperplane per activity" interpretation.

## 4. Reproduce
```powershell
py -3.12 activity_model.py
```
