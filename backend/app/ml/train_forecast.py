"""Train chronological baseline, Random Forest and XGBoost demand models.

The script writes model artifacts and metadata. It is designed for synthetic
demonstrations now and imported historical CSVs later.
"""

import json
from pathlib import Path
import joblib, numpy as np, pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

try:
    from xgboost import XGBRegressor
except ImportError:
    XGBRegressor = None


def train(csv_path, output_dir=None):
    output = Path(output_dir or Path(__file__).resolve().parents[3] / "artifacts")
    output.mkdir(parents=True, exist_ok=True)
    import hashlib

    frame = pd.read_csv(csv_path, parse_dates=["created_at"])
    frame["date"] = frame.created_at.dt.normalize()
    days = pd.date_range(frame.date.min(), frame.date.max())
    if len(days) < 5 or len(days) > 10000:
        raise ValueError("Expected 5 to 10000 days")
    cutoff = days[int(len(days) * 0.8)]
    cats = {
        x: i
        for i, x in enumerate(sorted(frame[frame.date < cutoff].pickup_city.unique()))
    }
    if not cats or len(cats) * len(days) > 1000000:
        raise ValueError("Unsupported training size")
    grid = pd.MultiIndex.from_product([list(cats), days], names=["pickup_city", "date"])
    grouped = (
        frame.groupby(["pickup_city", "date"])
        .size()
        .reindex(grid, fill_value=0)
        .rename("demand")
        .reset_index()
    )
    grouped["day_index"] = (grouped.date - days[0]).dt.days
    grouped["month"] = grouped.date.dt.month
    grouped["dow"] = grouped.date.dt.dayofweek
    train, test = grouped[grouped.date < cutoff], grouped[grouped.date >= cutoff]
    info = dict(
        version="daily-v2-"
        + hashlib.sha256(Path(csv_path).read_bytes()).hexdigest()[:12],
        start=str(days[0].date()),
        end=str(days[-1].date()),
        test_from=str(cutoff.date()),
        train_rows=len(train),
        test_rows=len(test),
        unknown_city_rows=int((~frame.pickup_city.isin(cats)).sum()),
        synthetic=Path(csv_path).resolve()
        == (
            Path(__file__).resolve().parents[3]
            / "datasets"
            / "synthetic"
            / "shipments.csv"
        ).resolve(),
    )

    def x(df):
        return np.column_stack(
            [df.pickup_city.map(cats), df.day_index, df.month, df.dow]
        )

    baseline = np.repeat(train.demand.mean(), len(test))
    metrics = {
        "historical_average": {
            "mae": float(mean_absolute_error(test.demand, baseline)),
            "rmse": float(mean_squared_error(test.demand, baseline) ** 0.5),
        }
    }
    models = {"random_forest": RandomForestRegressor(n_estimators=100, random_state=42)}
    if XGBRegressor:
        models["xgboost"] = XGBRegressor(
            n_estimators=100,
            n_jobs=1,
            max_depth=4,
            learning_rate=0.05,
            objective="reg:squarederror",
            random_state=42,
        )
    for name, model in models.items():
        model.fit(x(train), train.demand)
        pred = model.predict(x(test))
        metrics[name] = {
            "mae": float(mean_absolute_error(test.demand, pred)),
            "rmse": float(mean_squared_error(test.demand, pred) ** 0.5),
        }
        joblib.dump(
            {"model": model, "cities": cats, **info}, output / f"demand_{name}.joblib"
        )
    (output / "metadata.json").write_text(
        json.dumps(
            {
                **info,
                "dataset": Path(csv_path).name,
                "rows": len(frame),
                "features": ["city", "day_index", "month", "day_of_week"],
                "metrics": metrics,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return metrics


if __name__ == "__main__":
    print(
        train(
            Path(__file__).resolve().parents[3]
            / "datasets"
            / "synthetic"
            / "shipments.csv"
        )
    )
