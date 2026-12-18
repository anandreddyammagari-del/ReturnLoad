# Contributing

Keep planning independent of network availability and model files. Add regression tests for each new operational rule. Include a failing case and a feasible boundary case. Run pytest in backend, Vitest and the production build in frontend, and the isolated verify-browser.ps1 script at the root. Use a disposable rl_validation database for PostgreSQL tests.

Record workload, seeds, elapsed time and proof status for changes to algorithm claims. Update the [test report](docs/TEST_REPORT.md) and [development status](DEVELOPMENT_STATUS.md). Never commit .env, private documents, personal records, backups or secrets.
