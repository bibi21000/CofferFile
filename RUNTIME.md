

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 10 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |   59.0s |  1m 15s |  1m 15s |  1m 16s |  1m 16s |   47.1s |
| FernetFile |   20.2s |   21.1s |   19.6s |   24.9s |   24.1s |   19.6s |
| TinkFile   |   20.1s |   23.1s |   21.0s |   25.8s |   23.4s |   20.8s |
| AesFile    |   20.5s |   21.6s |   20.2s |   25.1s |   24.8s |   24.0s |
| NaclFile   |   12.1s |   12.4s |   10.0s |    9.2s |    7.6s |    6.7s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  1m 59s |  2m 19s |  2m 03s |  2m 09s |  2m 06s |  1m 43s |
| FernetFile |   55.6s |  1m 12s |   50.8s |   59.5s |  1m 01s |  1m 03s |
| TinkFile   |  1m 04s |  1m 04s |   55.5s |  1m 02s |  1m 03s |   58.2s |
| AesFile    |   53.6s |  1m 09s |   59.3s |  1m 00s |  1m 11s |  1m 07s |
| NaclFile   |   59.1s |   46.8s |   43.5s |   57.3s |   41.7s |   44.9s |
