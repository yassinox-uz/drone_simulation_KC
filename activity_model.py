"""Human activity recognition on the UCI HAR feature set (train.csv / test.csv).

Model: standardisation -> linear Support Vector Machine (one-vs-rest),
with C chosen by subject-grouped cross-validation on the training set.
"""
import json

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

train = pd.read_csv("train.csv")
test = pd.read_csv("test.csv")

X_tr = train.drop(columns=["subject", "Activity"])
y_tr = train["Activity"]
g_tr = train["subject"]
X_te = test.drop(columns=["subject", "Activity"])
y_te = test["Activity"]

cv = GroupKFold(n_splits=5)  # never split one volunteer across train/validation

candidates = {
    "linear_svm": (
        Pipeline([("scale", StandardScaler()), ("clf", LinearSVC(max_iter=20000))]),
        {"clf__C": [0.001, 0.01, 0.1, 1]},
    ),
    "logistic_regression": (
        Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(max_iter=5000))]),
        {"clf__C": [0.01, 0.1, 1]},
    ),
}

results = {}
best_name, best_model, best_cv = None, None, -1
for name, (pipe, grid) in candidates.items():
    gs = GridSearchCV(pipe, grid, cv=cv, n_jobs=-1)
    gs.fit(X_tr, y_tr, groups=g_tr)
    test_acc = accuracy_score(y_te, gs.predict(X_te))
    results[name] = {"best_params": gs.best_params_, "cv_acc": gs.best_score_, "test_acc": test_acc}
    print(name, results[name])
    if gs.best_score_ > best_cv:
        best_name, best_model, best_cv = name, gs.best_estimator_, gs.best_score_

pred = best_model.predict(X_te)
labels = sorted(y_tr.unique())
print("\nSelected:", best_name)
print(classification_report(y_te, pred, digits=3))
cm = pd.DataFrame(confusion_matrix(y_te, pred, labels=labels), index=labels, columns=labels)
print(cm)

joblib.dump(best_model, "activity_model.joblib")
with open("results.json", "w") as f:
    json.dump({"models": results, "selected": best_name,
               "report": classification_report(y_te, pred, output_dict=True),
               "confusion": cm.to_dict()}, f, indent=2)
