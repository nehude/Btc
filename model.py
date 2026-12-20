"""
Models + purged walk-forward validation.

Purging: a training label at time s depends on prices up to s + horizon.
If s + horizon reaches into the test period, the model has peeked at the future.
We drop those training rows. Most "90% accurate" bots skip this step.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

try:
    import lightgbm as lgb
except ImportError:
    lgb = None


def make_model(name, seed=0):
    if name == "logit":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(C=0.05, max_iter=2000))
    if name == "gbm":
        # Heavily regularized on purpose: shallow trees, big leaves, slow learning.
        return HistGradientBoostingClassifier(
            learning_rate=0.03, max_iter=250, max_leaf_nodes=8, min_samples_leaf=400,
            l2_regularization=5.0, max_features=0.6, early_stopping=False, random_state=seed)
    if name == "lgbm":
        if lgb is None:
            raise SystemExit("lightgbm not installed: pip install lightgbm  (or use --model gbm)")
        return lgb.LGBMClassifier(
            n_estimators=300, learning_rate=0.02, num_leaves=8, min_child_samples=400,
            subsample=0.7, subsample_freq=1, colsample_bytree=0.6, reg_lambda=5.0,
            random_state=seed, verbose=-1)
    raise ValueError(name)


def training_mask(y, fwd, vol, deadzone):
    """Optionally drop tiny moves from TRAINING ONLY (they're mostly noise).
    Evaluation always uses every bar."""
    m = y.notna()
    if deadzone > 0:
        m &= (fwd.abs() > deadzone * vol).fillna(False)
    return m


def walk_forward(X, y, fwd, vol, *, model_name, interval_min, horizon_bars,
                 train_days, test_days, min_train_days, expanding=False, deadzone=0.0,
                 verbose=True):
    times = X.index
    bar = pd.Timedelta(minutes=interval_min)
    purge = horizon_bars * bar
    p = pd.Series(np.nan, index=times)
    folds = []

    t = times[0] + pd.Timedelta(days=min_train_days)
    i = 0
    while t < times[-1]:
        t_end = t + pd.Timedelta(days=test_days)
        test = (times >= t) & (times < t_end)
        # label of row s uses close at s+horizon (row s closes at s+bar)
        train_hi = t - purge
        train_lo = times[0] if expanding else t - pd.Timedelta(days=train_days)
        train = (times >= train_lo) & (times < train_hi)
        tm = train & training_mask(y, fwd, vol, deadzone).values
        if tm.sum() < 2000 or test.sum() == 0:
            t = t_end
            continue
        model = make_model(model_name, seed=i)
        model.fit(X[tm], y[tm].astype(int))
        p[test] = model.predict_proba(X[test])[:, 1]
        folds.append({"fold": i, "train_start": train_lo, "train_end": train_hi,
                      "test_start": t, "test_end": min(t_end, times[-1]), "n_train": int(tm.sum())})
        if verbose:
            print(f"\r  fold {i + 1}: test {t.date()} .. {min(t_end, times[-1]).date()}  "
                  f"(train n={int(tm.sum()):,})", end="")
        i += 1
        t = t_end
    if verbose:
        print()
    return p, pd.DataFrame(folds), model  # last model returned for inspection


def logit_coefs(model, cols):
    lr = model.named_steps["logisticregression"]
    return pd.Series(lr.coef_[0], index=cols).sort_values(key=np.abs, ascending=False)
