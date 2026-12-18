"""train_flight_model.py - builds the drone dataset and trains the flight-state model.

Same method as ../activity_model.py, transposed to the drone:
    30 simulated drones (instead of 30 volunteers), 70 % for training, 30 % for test
    every drone flies every state for 40 s, cut into 2.56 s windows
    StandardScaler -> linear SVM, C chosen by cross-validation grouped by drone

Run:  py -3.12 train_flight_model.py
Writes: drone_train.csv, drone_test.csv, flight_model.joblib, flight_results.json
"""

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

import features
import imu_sim

N_DRONES, SECONDS_PER_STATE, SEED = 30, 40, 0


def build_dataset():
    rng = np.random.default_rng(SEED)
    rows = []
    for drone in range(1, N_DRONES + 1):
        drone_rng = np.random.default_rng(rng.integers(1 << 32))
        for state in imu_sim.STATES:
            acc, gyr = imu_sim.record(state, SECONDS_PER_STATE, drone_rng)
            for wa, wg in features.windows(acc, gyr):
                row = features.extract(wa, wg)
                row["drone"], row["State"] = drone, state
                rows.append(row)
    df = pd.DataFrame(rows)
    test_ids = rng.choice(np.arange(1, N_DRONES + 1), size=int(0.3 * N_DRONES), replace=False)
    is_test = df["drone"].isin(test_ids)
    return df[~is_test], df[is_test]


def main():
    train, test = build_dataset()
    train.to_csv("drone_train.csv", index=False)
    test.to_csv("drone_test.csv", index=False)

    X_tr, y_tr, g_tr = train.drop(columns=["drone", "State"]), train["State"], train["drone"]
    X_te, y_te = test.drop(columns=["drone", "State"]), test["State"]
    print(f"train {X_tr.shape}, test {X_te.shape}")

    pipe = Pipeline([("scale", StandardScaler()), ("clf", LinearSVC(max_iter=20000))])
    gs = GridSearchCV(pipe, {"clf__C": [0.001, 0.01, 0.1, 1]}, cv=GroupKFold(5), n_jobs=-1)
    gs.fit(X_tr, y_tr, groups=g_tr)
    pred = gs.predict(X_te)

    labels = imu_sim.STATES
    cm = pd.DataFrame(confusion_matrix(y_te, pred, labels=labels), index=labels, columns=labels)
    print("best C:", gs.best_params_, "cv acc:", round(gs.best_score_, 4),
          "test acc:", round(accuracy_score(y_te, pred), 4))
    print(classification_report(y_te, pred, digits=3))
    print(cm.to_string())

    joblib.dump({"model": gs.best_estimator_, "columns": list(X_tr.columns)}, "flight_model.joblib")
    with open("flight_results.json", "w") as f:
        json.dump({"best_params": gs.best_params_, "cv_acc": gs.best_score_,
                   "test_acc": accuracy_score(y_te, pred),
                   "report": classification_report(y_te, pred, output_dict=True),
                   "confusion": cm.to_dict()}, f, indent=2)


if __name__ == "__main__":
    main()
