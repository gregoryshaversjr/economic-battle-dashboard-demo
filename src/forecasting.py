"""Direct 14-day category-total forecasts, expanding chronological backtest."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestRegressor

HORIZON = 14
LOOKBACK = 28


def features(daily, origin):
    if origin < LOOKBACK or origin > len(daily):
        raise ValueError('Origin needs 28 observed days')
    history = daily.iloc[:origin]
    day = daily.index[0] + pd.Timedelta(days=origin)
    return np.round(np.r_[history.tail(7).mean(), history.tail(14).mean(),
                 history.tail(28).mean(), day.day, day.day_of_week, int(day.day <= 15)], 8)


def training_origins(origin):
    # Target [t,t+14) must finish before forecast origin; no target crosses boundary.
    return list(range(LOOKBACK, origin - HORIZON + 1))


def predict(daily, origin):
    origins = training_origins(origin)
    if len(origins) < 30:
        raise ValueError('Need at least 30 usable training examples (71 covered days)')
    x = np.array([features(daily, i) for i in origins])
    y = np.array([daily.iloc[i:i+HORIZON].sum().round(2).to_numpy() for i in origins])
    current = features(daily, origin).reshape(1, -1)
    predictions = {'Recent average': daily.iloc[origin-14:origin].sum().to_numpy()}
    for name, model in [('Linear regression', make_pipeline(StandardScaler(), LinearRegression())),
                        ('Random forest', RandomForestRegressor(n_estimators=80, max_depth=4,
                                                                min_samples_leaf=5, random_state=42))]:
        model.fit(x, y)
        predictions[name] = np.maximum(0, model.predict(current)[0])
    return predictions, len(origins)


def metrics(errors):
    return {'MAE': float(np.mean(np.abs(errors))),
            'RMSE': float(np.sqrt(np.mean(np.square(errors)))),
            'Bias': float(np.mean(errors))}


def evaluate(daily):
    if len(daily) < 113:
        raise ValueError('Need 113 covered days for at least three nonoverlapping test windows')
    first = max(71, int(len(daily) * .65))
    origins = list(range(first, len(daily)-HORIZON+1, HORIZON))
    if len(origins) < 3:
        first = len(daily)-3*HORIZON
        origins = list(range(first, len(daily)-HORIZON+1, HORIZON))
    rows, audit = [], []
    for origin in origins:
        predictions, count = predict(daily, origin)
        actual = daily.iloc[origin:origin+HORIZON].sum().to_numpy()
        audit.append(dict(origin=str(daily.index[origin].date()), training_examples=count,
                          last_training_target_end=str(daily.index[origin-1].date())))
        for name, predicted in predictions.items():
            for category, observed, forecast in zip(daily.columns, actual, predicted):
                rows.append(dict(origin=daily.index[origin], model=name, category=category,
                                 actual=observed, predicted=forecast))
            rows.append(dict(origin=daily.index[origin], model=name, category='Household total',
                             actual=actual.sum(), predicted=predicted.sum()))
    errors = pd.DataFrame(rows)
    errors['error'] = errors.predicted - errors.actual
    errors['absolute_error'] = errors.error.abs()
    scores = pd.DataFrame([dict(model=model, category=category, **metrics(group.error))
                           for (model, category), group in errors.groupby(['model', 'category'])])
    forecast, count = predict(daily, len(daily))
    future = pd.DataFrame(forecast, index=daily.columns)
    future.loc['Household total'] = future.sum()
    return scores, errors, pd.DataFrame(audit), future, count
