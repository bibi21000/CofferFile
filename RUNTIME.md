

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 10 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  1m 57s |  2m 04s |  1m 56s |  2m 31s |  2m 15s |  1m 32s |
| FernetFile |   43.4s |   42.4s |   40.6s |   52.6s |   51.2s |   35.1s |
| TinkFile   |   27.0s |   28.0s |   26.3s |   32.0s |   29.4s |   25.5s |
| AesFile    |   34.6s |   37.1s |   33.5s |   47.5s |   44.5s |   31.2s |
| NaclFile   |   21.1s |   19.9s |   19.1s |   24.5s |   23.1s |   16.6s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  2m 52s |  2m 50s |  2m 40s |  3m 18s |  2m 59s |  2m 18s |
| FernetFile |  1m 12s |  1m 10s |  1m 06s |  1m 20s |  1m 19s |  1m 03s |
| TinkFile   |  1m 04s |  1m 02s |  1m 02s |  1m 05s |  1m 07s |   58.9s |
| AesFile    |  1m 21s |  1m 16s |  1m 08s |  1m 26s |  1m 17s |  1m 16s |
| NaclFile   |   54.1s |   50.2s |   45.5s |   56.4s |   58.7s |   44.4s |
