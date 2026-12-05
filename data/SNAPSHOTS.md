# Local data snapshots

Both normalized NVDA snapshots are available to collaborators on the private repository. The default DVC remote is the content-addressed `data-store/` directory in the checkout. GitHub repository access is sufficient to retrieve it. The original multi-stock CSV remains local.

```sh
uvx --from dvc==3.67.1 dvc pull
sha256sum -c data/SHA256SUMS
```

The same commands work with an installed DVC 3.67.1 by running `dvc pull` directly. Keep `.dvc/cache` and the two checked-out CSV files out of Git. To publish a reviewed snapshot update on a task branch, run `dvc add`, `dvc push`, and commit its pointer, new object under `data-store/files/`, and the updated checksums together. Retain the earlier objects while supported revisions reference them. The remote is intentionally small and belongs in this private repo.

To regenerate from the supplied original for an independent check:

```sh
python -m src.data data/all_stocks_5yr.csv data/nvda-initial.csv --prefix 1000
python -m src.data data/all_stocks_5yr.csv data/nvda.csv
dvc commit -f data/nvda-initial.csv.dvc data/nvda.csv.dvc
dvc status
```

Compare each printed SHA-256 with the table. These file hashes are distinct from the DVC object hashes and the canonical JSON hashes used in replay evidence.

| File | Rows | Last session | SHA-256 |
|---|---:|---|---|
| `all_stocks_5yr.csv` | | | `6aea253cd19de60b568143991aaf1fa482456565c389205658d236e595e716cf` |
| `nvda-initial.csv` | 1000 | 2017-01-27 | `97f3e034be0f5deca56d32e47f10ab51bd24e6a5f8153ba2d6e28835e5484f24` |
| `nvda.csv` | 1259 | 2018-02-07 | `7d6111d0d9ec78b6b310038e1a65dd78ac76769dde5d3c96e46cdef531e17d48` |
