import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

HORIZON = 14
LOOKBACK = 28
MIN_TRAINING = 30
MIN_WINDOWS = 3
MODELS = ("Recent average", "Linear regression", "Random forest")
FEATURE_SCHEMA_VERSION = 1


def feature_names(categories):
    """Ordered schema shared by artifact publication and serving validation."""
    return [f'{category}:mean_{window}d' for window in (7, 14, 28)
            for category in categories] + ['day', 'day_of_week', 'first_half']


def training_origins(origin):
    return list(range(LOOKBACK, origin - HORIZON + 1))


def features(daily, origin):
    if origin < LOOKBACK or origin > len(daily):
        raise ValueError(
            f"origin must be between {LOOKBACK} and {len(daily)}; got {origin}."
        )

    trailing_means = [
        np.round(daily.iloc[origin - window : origin].mean().to_numpy(dtype=float), 8)
        for window in (7, 14, 28)
    ]
    origin_date = daily.index[0] + pd.Timedelta(days=int(origin))
    calendar = np.array(
        [
            float(origin_date.day),
            float(origin_date.day_of_week),
            1.0 if origin_date.day <= 15 else 0.0,
        ],
        dtype=float,
    )
    return np.concatenate(trailing_means + [calendar])


def metrics(errors):
    arr = np.asarray(errors, dtype=float)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError("errors must be a nonempty array of finite numbers.")
    return {
        "MAE": float(np.mean(np.abs(arr))),
        "RMSE": float(np.sqrt(np.mean(arr ** 2))),
        "Bias": float(np.mean(arr)),
    }


def _training_matrices(daily, origin):
    if origin > len(daily):
        raise ValueError(
            f"origin ({origin}) cannot exceed available data length ({len(daily)})."
        )
    origins = training_origins(origin)
    if len(origins) < MIN_TRAINING:
        raise ValueError(
            f"Need at least {MIN_TRAINING} training examples; found {len(origins)}."
        )
    X_train = np.vstack([features(daily, t) for t in origins])
    y_train = np.vstack(
        [
            np.round(daily.iloc[t : t + HORIZON].sum().to_numpy(dtype=float), 2)
            for t in origins
        ]
    )
    x_pred = features(daily, origin).reshape(1, -1)
    return X_train, y_train, x_pred, origins


def _category_feature_indices(category_idx, n_categories):
    """Select one category's 7/14/28-day means and the three calendar fields."""
    calendar_start = 3 * n_categories
    return [
        category_idx,
        category_idx + n_categories,
        category_idx + 2 * n_categories,
        calendar_start,
        calendar_start + 1,
        calendar_start + 2,
    ]


def validate_daily(daily):
    """Require complete, ordered daily totals and finite expense magnitudes."""
    if not isinstance(daily, pd.DataFrame) or daily.empty or daily.shape[1] == 0:
        raise ValueError('Provide a nonempty daily totals table')
    if not isinstance(daily.index, pd.DatetimeIndex) or daily.index.tz is not None:
        raise ValueError('Daily totals require timezone-free calendar dates')
    expected = pd.date_range(daily.index[0], periods=len(daily), freq='D')
    if not daily.index.equals(expected) or not daily.index.equals(daily.index.normalize()):
        raise ValueError('Daily dates must be unique, ordered and continuous')
    if not daily.columns.is_unique or any(not isinstance(c, str) or not c.strip() for c in daily.columns):
        raise ValueError('Category names must be nonempty unique strings')
    if any(not pd.api.types.is_numeric_dtype(d) or pd.api.types.is_bool_dtype(d) for d in daily.dtypes):
        raise ValueError('Daily totals must be numeric amounts')
    values = daily.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError('Daily totals must be finite nonnegative amounts')


def train_models(daily, origin=None):
    """Fit the baseline/OLS/forest bundle offline using labels before origin."""
    validate_daily(daily)
    origin = len(daily) if origin is None else origin
    X_train, y_train, _, origins = _training_matrices(daily, origin)
    n_categories = len(daily.columns)
    linear_models = []
    for category_idx in range(n_categories):
        columns = _category_feature_indices(category_idx, n_categories)
        linear_model = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", LinearRegression()),
            ]
        )
        linear_model.fit(X_train[:, columns], y_train[:, category_idx])
        linear_models.append(linear_model)

    forest_model = RandomForestRegressor(
        n_estimators=80,
        max_depth=4,
        min_samples_leaf=5,
        random_state=42,
    )
    forest_model.fit(X_train, y_train)
    return {
        'format_version': 1,
        'categories': list(daily.columns),
        'training_end': daily.index[origin - 1].date().isoformat(),
        'training_examples': len(origins),
        'linear_models': linear_models,
        'forest_model': forest_model,
    }


def predict_fitted(bundle, daily, origin=None):
    """Predict with an already fitted bundle; never fit or update an estimator."""
    validate_daily(daily)
    origin = len(daily) if origin is None else origin
    categories = bundle['categories']
    if set(daily.columns) != set(categories):
        raise ValueError('Daily categories must match the trained model')
    daily = daily.reindex(columns=categories)
    if not LOOKBACK <= origin <= len(daily):
        raise ValueError(f'Provide at least {LOOKBACK} days before the forecast origin')
    if daily.index[origin - 1] < pd.Timestamp(bundle['training_end']):
        raise ValueError('Forecast history cannot end before the model training cutoff')
    x_pred = features(daily, origin).reshape(1, -1)
    n_categories = len(categories)
    linear_pred = np.array([
        float(model.predict(x_pred[:, _category_feature_indices(i, n_categories)])[0])
        for i, model in enumerate(bundle['linear_models'])
    ])
    linear_pred = np.clip(linear_pred, 0.0, None)
    forest_pred = np.clip(bundle['forest_model'].predict(x_pred)[0], 0.0, None)
    recent_avg = np.clip(daily.iloc[origin - HORIZON:origin].mean().to_numpy(dtype=float) * HORIZON, 0.0, None)

    predictions = {
        "Recent average": pd.Series(recent_avg, index=daily.columns, dtype=float),
        "Linear regression": pd.Series(linear_pred, index=daily.columns, dtype=float),
        "Random forest": pd.Series(forest_pred, index=daily.columns, dtype=float),
    }
    return predictions, bundle['training_examples']


def predict(daily, origin):
    """Legacy offline train-and-predict helper used by chronological backtests.

    The production API uses predict_fitted with a persisted bundle instead.
    """
    return predict_fitted(train_models(daily, origin), daily, origin)


def linear_diagnostics(daily, origin):
    """Aggregate diagnostics across the separate six-feature category fits.

    centered_rank is the minimum category rank; constant_features sums constant
    input columns across fits (so it can exceed six); max_abs_standardized is
    the largest absolute transformed forecast input across all fits. A deficient
    category, including one with zero history, sets rank_deficient to True.
    """
    X_train, _, x_pred, origins = _training_matrices(daily, origin)
    n_categories = len(daily.columns)
    feature_count = 6
    ranks = []
    constant_features = 0
    max_abs_standardized = 0.0
    for category_idx in range(n_categories):
        columns = _category_feature_indices(category_idx, n_categories)
        category_train = X_train[:, columns]
        category_pred = x_pred[:, columns]
        centered = category_train - category_train.mean(axis=0)
        ranks.append(int(np.linalg.matrix_rank(centered)))
        constant_features += int(np.sum(np.ptp(category_train, axis=0) == 0.0))

        scaler = StandardScaler().fit(category_train)
        z_current = scaler.transform(category_pred)[0]
        max_abs_standardized = max(
            max_abs_standardized, float(np.max(np.abs(z_current)))
        )
    centered_rank = min(ranks)

    return {
        "training_examples": len(origins),
        "feature_count": feature_count,
        "centered_rank": centered_rank,
        "constant_features": constant_features,
        "max_abs_standardized": max_abs_standardized,
        "rank_deficient": bool(centered_rank < feature_count),
    }


def evaluate(daily):
    n_days = len(daily)
    min_origin = LOOKBACK + HORIZON + MIN_TRAINING - 1
    min_days = min_origin + MIN_WINDOWS * HORIZON
    if n_days < min_days:
        raise ValueError(
            f"At least {min_days} covered days are required for evaluation; got {n_days}."
        )

    first_origin = min(
        max(min_origin, int(np.floor(0.65 * n_days))),
        n_days - MIN_WINDOWS * HORIZON,
    )
    test_origins = list(range(first_origin, n_days - HORIZON + 1, HORIZON))

    audit_rows = []
    error_rows = []

    for origin in test_origins:
        origins = training_origins(origin)
        origin_ts = daily.index[origin]
        last_target_end = daily.index[max(origins) + HORIZON - 1]
        audit_rows.append(
            {
                "origin": origin_ts,
                "training_examples": len(origins),
                "last_training_target_end": last_target_end,
            }
        )

        actual_by_cat = daily.iloc[origin : origin + HORIZON].sum()
        preds, _ = predict(daily, origin)

        for model_name in MODELS:
            pred_series = preds[model_name]
            for cat in daily.columns:
                actual_val = float(actual_by_cat[cat])
                pred_val = float(pred_series[cat])
                err = pred_val - actual_val
                error_rows.append(
                    {
                        "origin": origin_ts,
                        "model": model_name,
                        "category": cat,
                        "actual": actual_val,
                        "predicted": pred_val,
                        "error": err,
                        "absolute_error": abs(err),
                    }
                )

            actual_total = float(actual_by_cat.sum())
            pred_total = float(pred_series.sum())
            err_total = pred_total - actual_total
            error_rows.append(
                {
                    "origin": origin_ts,
                    "model": model_name,
                    "category": "Household total",
                    "actual": actual_total,
                    "predicted": pred_total,
                    "error": err_total,
                    "absolute_error": abs(err_total),
                }
            )

    audit = pd.DataFrame(audit_rows)
    errors = pd.DataFrame(error_rows)

    categories_with_total = list(daily.columns) + ["Household total"]
    score_rows = []
    for model_name in MODELS:
        for cat in categories_with_total:
            subset = errors[(errors["model"] == model_name) & (errors["category"] == cat)]
            score_rows.append(
                {
                    "model": model_name,
                    "category": cat,
                    **metrics(subset["error"]),
                }
            )
    scores = pd.DataFrame(score_rows)

    final_preds, final_training = predict(daily, n_days)
    future = pd.DataFrame(
        {model_name: final_preds[model_name] for model_name in MODELS},
        index=daily.columns,
    )
    future.loc["Household total"] = future.sum(axis=0)

    return scores, errors, audit, future, int(final_training)
