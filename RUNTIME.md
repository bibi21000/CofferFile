

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 10 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  2m 10s |  2m 04s |  2m 01s |  2m 24s |  2m 17s |  1m 34s |
| FernetFile |   43.4s |   42.4s |   40.6s |   52.6s |   51.2s |   35.1s |
| TinkFile   |   31.7s |   31.8s |   31.3s |   39.0s |   34.4s |   30.6s |
| AesFile    |   35.1s |   38.0s |   34.0s |   48.8s |   44.5s |   31.6s |
| NaclFile   |   23.0s |   23.3s |   20.7s |   27.6s |   27.4s |   17.5s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  2m 51s |  2m 46s |  2m 42s |  3m 05s |  3m 01s |  2m 19s |
| FernetFile |  1m 12s |  1m 10s |  1m 06s |  1m 20s |  1m 19s |  1m 03s |
| TinkFile   |  1m 04s |  1m 02s |  1m 04s |  1m 11s |  1m 09s |   58.9s |
| AesFile    |  1m 22s |  1m 16s |  1m 09s |  1m 26s |  1m 17s |  1m 10s |
| NaclFile   |   51.5s |   55.7s |   48.1s |   54.5s |   56.4s |   44.4s |
