

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 10 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  2m 22s |  1m 44s |  2m 39s |  3m 07s |  2m 46s |  1m 48s |
| FernetFile |   46.3s |   45.4s |   42.8s |   58.2s |   53.6s |   39.1s |
| TinkFile   |   53.5s |   53.0s |   54.1s |   59.7s |   54.6s |   40.1s |
| AesFile    |   41.2s |   42.7s |   39.1s |   56.0s |   48.7s |   35.2s |
| NaclFile   |   31.5s |   33.5s |   33.5s |   39.3s |   36.3s |   27.3s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  3m 04s |  2m 31s |  3m 24s |  3m 48s |  3m 43s |  2m 31s |
| FernetFile |  1m 30s |  1m 20s |  1m 06s |  1m 24s |  1m 26s |  1m 09s |
| TinkFile   |  1m 38s |  1m 43s |  1m 19s |  1m 29s |  1m 37s |  1m 43s |
| AesFile    |  1m 35s |  1m 21s |  1m 15s |  1m 28s |  1m 19s |  1m 21s |
| NaclFile   |   58.1s |  1m 09s |   59.3s |  1m 06s |  1m 03s |   52.8s |
