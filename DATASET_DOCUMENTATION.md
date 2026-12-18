# Data sources

The transactional demo, forecasting CSV and benchmark workloads are distinct synthetic datasets. The application seeds timed corridor trips relative to first startup. It retains historical transactions on restart. The offline generator creates 500 shipments and 100 vehicles using seed 42. Run python backend/scripts/generate_synthetic.py before training on a fresh checkout. The benchmark uses five separate seeds and does not depend on the operational database.

## Historical CSV review

Use the administrator endpoint POST /api/v1/admin/history with a multipart file. Supply UTF-8, at most 2,000,000 bytes and this exact header.

```csv
id,pickup_city,delivery_city,weight_tonnes,volume_m3,price_inr,created_at,cargo_type
S001,Vijayawada,Hyderabad,1.5,4,3500,2025-02-01,general
```

The first call reports the SHA-256, valid rows, error count and first 50 invalid line numbers. Review the data and re-submit identical bytes with confirm_sha256 set to that digest. Duplicate IDs, invalid dates, nonpositive numeric values, missing fields and formula-like cell prefixes are rejected. Confirmed files use digest-based names under private storage/history. A valid file can still contain unreliable information. The digest only identifies the bytes.

No import overwrites bookings or model artifacts. Train offline only after checking permission, coverage, privacy and data quality. The training function needs at least five calendar days. Use a separate output directory and compare validation metrics before promoting a bundle. Never load a joblib file from an untrusted party.
