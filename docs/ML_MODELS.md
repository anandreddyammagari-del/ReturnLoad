# Forecasting and validation

Generate records with python backend/scripts/generate_synthetic.py and run python backend/app/ml/train_forecast.py. The dataset has 500 fictitious shipments from 10 January 2024 through 30 December 2025. Training version daily-v2-5bc2fcf2cb62 used seed 42. See [metadata](../artifacts/metadata.json).

```mermaid
flowchart LR
 CSV --> Dates[Normalize creation dates]
 Dates --> Split[Split by calendar date]
 Split --> Cities[Learn cities on training data]
 Cities --> Grid[Include zero-demand days]
 Grid --> Train[Fit mean and trees]
 Train --> Test[Score later dates]
 Test --> Bundle[Store metadata and trusted models]
```

The target is the shipment count per city per day. Features are training city code, days since the first day, month and weekday. Each date belongs to only one partition. Holdout starts on 8 August 2025. There were 7,488 training and 1,885 evaluation rows. No unknown city rows were excluded here. The models operate on an encoded city index, which can introduce artificial ordering.

| Model | MAE | RMSE |
|---|---:|---:|
| Training mean | 0.10086 | 0.22649 |
| Random Forest | 0.12456 | 0.26408 |
| XGBoost | 0.11180 | 0.23209 |

The mean won both metrics. Zero-heavy synthetic counts make small absolute error possible without useful market prediction. Real deployment would need audited data, temporal backtesting and drift checks. Artifact predictions count days from dataset end. The operational historical_average API separately reports mean activity per nonempty pickup day. It is a descriptive statistic and differs from the training baseline. Missing or incompatible bundles return available=false. Core planning requires no model. Pricing uses a cost formula. Fraud flags use thresholds reviewed by a human.

