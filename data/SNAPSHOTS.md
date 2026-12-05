# Local data snapshots

The supplied multi-stock CSV and normalized derivatives stay local per the project owner's instructions. The instructor can reproduce both snapshots from the supplied original and the versioned DVC pointers.

```sh
python -m src.data data/all_stocks_5yr.csv data/nvda-initial.csv --prefix 1000
python -m src.data data/all_stocks_5yr.csv data/nvda.csv
dvc commit -f data/nvda-initial.csv.dvc data/nvda.csv.dvc
dvc status
```

Compare each printed SHA-256 with the table. The two DVC pointers additionally bind paths, sizes, and DVC content hashes. Keep `.dvc/cache` only on the local machine. A clean checkout can regenerate the objects from the original supplied to the instructor without access to this machine.

Run `bash scripts/verify-dvc.sh` from the checkout with DVC available to build a local packaged cache in an isolated directory and recover both snapshots with `dvc checkout`.

| File | Rows | Last session | SHA-256 |
|---|---:|---|---|
| `all_stocks_5yr.csv` | | | `6aea253cd19de60b568143991aaf1fa482456565c389205658d236e595e716cf` |
| `nvda-initial.csv` | 1000 | 2017-01-27 | `97f3e034be0f5deca56d32e47f10ab51bd24e6a5f8153ba2d6e28835e5484f24` |
| `nvda.csv` | 1259 | 2018-02-07 | `7d6111d0d9ec78b6b310038e1a65dd78ac76769dde5d3c96e46cdef531e17d48` |
