

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 5 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |   50.1s |  1m 14s |  1m 12s |  1m 11s |  1m 04s |   43.3s |
| FernetFile |   20.0s |   20.4s |   18.5s |   24.8s |   23.6s |   19.1s |
| TinkFile   |   20.1s |   23.1s |   21.0s |   25.8s |   23.4s |   20.8s |
| AesFile    |   20.6s |   22.3s |   20.2s |   25.1s |   25.3s |   24.0s |
| NaclFile   |    5.3s |    4.6s |    5.2s |    5.5s |    5.7s |    4.4s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  1m 48s |  2m 04s |  2m 02s |  1m 59s |  1m 50s |  1m 39s |
| FernetFile |   57.0s |  1m 12s |   49.6s |   59.2s |  1m 02s |   53.5s |
| TinkFile   |  1m 04s |  1m 04s |   55.5s |  1m 02s |  1m 03s |   58.2s |
| AesFile    |   53.8s |  1m 09s |   56.2s |   59.0s |  1m 09s |   58.9s |
| NaclFile   |   51.2s |   46.7s |   41.5s |   38.8s |   42.7s |   39.3s |
