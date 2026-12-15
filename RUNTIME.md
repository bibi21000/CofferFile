

# Runtime on CircleCI

Duration of the tests on CircleCI, by Python version : median of the last 5 successful runs of the workflow `ci` on the branch `main`.
Each version runs in its own job (`test-<version>`, resource class medium) and `-` means that there is no successful run.

## pytest step

Only the step running pytest.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  1m 40s |  1m 48s |  1m 34s |  2m 02s |  2m 02s |  1m 08s |
| FernetFile |   20.4s |   21.8s |   20.6s |   25.0s |   24.5s |   20.0s |
| TinkFile   |   20.1s |   23.1s |   21.0s |   25.8s |   23.4s |   20.8s |
| AesFile    |   20.6s |   22.3s |   21.5s |   25.2s |   25.3s |   24.3s |
| NaclFile   |   12.1s |   12.4s |   10.0s |    9.2s |    9.5s |    9.1s |

## Whole job

Checkout, installation of the dependencies, pytest and upload to codecov.

| Project    |     3.9 |    3.10 |    3.11 |    3.12 |    3.13 |    3.14 |
|:-----------|--------:|--------:|--------:|--------:|--------:|--------:|
| CofferFile |  2m 27s |  2m 29s |  2m 14s |  2m 44s |  2m 47s |  1m 48s |
| FernetFile |   57.0s |  1m 12s |   52.1s |   59.2s |   59.0s |   53.5s |
| TinkFile   |  1m 04s |  1m 04s |   55.5s |  1m 02s |  1m 03s |   58.2s |
| AesFile    |   53.2s |  1m 06s |   56.2s |   58.4s |  1m 09s |  1m 07s |
| NaclFile   |   51.2s |   46.8s |   43.5s |   38.8s |   40.8s |   50.4s |
