

# General benchmarks

| Class                | Data                 |  Chunk size |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|------------:|------------:|-----------:|------------:|-------:|-------:|
| DummyFile            | download.html        |          16 |          11 |         11 |     101.04% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          16 |        1755 |       1761 |     100.36% |   0.01 |   0.00 |
| DummyFile            | searchindex.js       |          16 |        3859 |       3873 |     100.36% |   0.01 |   0.01 |
| DummyFile            | library.pdf          |          16 |       11336 |      11376 |     100.35% |   0.03 |   0.03 |
| FernetFile           | download.html        |          16 |          11 |         15 |     136.09% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          16 |        1755 |       2356 |     134.26% |   0.03 |   0.01 |
| FernetFile           | searchindex.js       |          16 |        3859 |       5181 |     134.26% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |          16 |       11336 |      15219 |     134.25% |   0.06 |   0.05 |
| NaclFile             | download.html        |          16 |          11 |         11 |     101.76% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          16 |        1755 |       1766 |     100.61% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |          16 |        3859 |       3882 |     100.60% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |          16 |       11336 |      11404 |     100.60% |   0.05 |   0.04 |
| AesFile              | download.html        |          16 |          11 |         11 |     101.59% |   0.02 |   0.01 |
| AesFile              | genindex-all.html    |          16 |        1755 |       1765 |     100.55% |   0.02 |   0.02 |
| AesFile              | searchindex.js       |          16 |        3859 |       3880 |     100.55% |   0.02 |   0.02 |
| AesFile              | library.pdf          |          16 |       11336 |      11397 |     100.54% |   0.06 |   0.05 |
| TinkFile             | download.html        |          16 |          11 |         11 |     101.63% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          16 |        1755 |       1765 |     100.56% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |          16 |        3859 |       3881 |     100.56% |   0.02 |   0.02 |
| TinkFile             | library.pdf          |          16 |       11336 |      11399 |     100.56% |   0.04 |   0.03 |
| Bz2FernetFile        | download.html        |          16 |          11 |          4 |      41.12% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          16 |        1755 |        210 |      11.97% |   0.16 |   0.04 |
| Bz2FernetFile        | searchindex.js       |          16 |        3859 |        827 |      21.42% |   0.27 |   0.10 |
| Bz2FernetFile        | library.pdf          |          16 |       11336 |      14923 |     131.64% |   1.22 |   1.54 |
| LzmaFernetFile       | download.html        |          16 |          11 |          4 |      37.86% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          16 |        1755 |        220 |      12.54% |   0.37 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          16 |        3859 |        799 |      20.71% |   1.38 |   0.05 |
| LzmaFernetFile       | library.pdf          |          16 |       11336 |      14791 |     130.48% |   3.68 |   1.37 |
| ZstdFernetFile       | download.html        |          16 |          11 |          4 |      40.55% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          16 |        1755 |        325 |      18.51% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |          16 |        3859 |       1181 |      30.60% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |          16 |       11336 |      14845 |     130.95% |   0.11 |   0.76 |
| ZstdNaclFile         | download.html        |          16 |          11 |          3 |      30.04% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          16 |        1755 |        243 |      13.87% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          16 |        3859 |        885 |      22.93% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          16 |       11336 |      11123 |      98.13% |   0.10 |   0.75 |
| ZstdAesFile          | download.html        |          16 |          11 |          3 |      29.88% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          16 |        1755 |        243 |      13.86% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |          16 |        3859 |        884 |      22.92% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |          16 |       11336 |      11117 |      98.07% |   0.09 |   0.76 |
| ZstdTinkFile         | download.html        |          16 |          11 |          3 |      29.91% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          16 |        1755 |        243 |      13.86% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |          16 |        3859 |        884 |      22.92% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |          16 |       11336 |      11119 |      98.08% |   0.07 |   0.72 |
| DummyFile            | download.html        |          64 |          11 |         11 |     101.04% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          64 |        1755 |       1757 |     100.09% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |          64 |        3859 |       3863 |     100.09% |   0.00 |   0.00 |
| DummyFile            | library.pdf          |          64 |       11336 |      11346 |     100.09% |   0.01 |   0.01 |
| FernetFile           | download.html        |          64 |          11 |         15 |     136.09% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          64 |        1755 |       2344 |     133.58% |   0.01 |   0.01 |
| FernetFile           | searchindex.js       |          64 |        3859 |       5155 |     133.57% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |          64 |       11336 |      15141 |     133.57% |   0.04 |   0.04 |
| NaclFile             | download.html        |          64 |          11 |         11 |     101.76% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          64 |        1755 |       1758 |     100.16% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |          64 |        3859 |       3865 |     100.15% |   0.02 |   0.01 |
| NaclFile             | library.pdf          |          64 |       11336 |      11353 |     100.15% |   0.03 |   0.03 |
| AesFile              | download.html        |          64 |          11 |         11 |     101.59% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |          64 |        1755 |       1758 |     100.14% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |          64 |        3859 |       3864 |     100.14% |   0.02 |   0.02 |
| AesFile              | library.pdf          |          64 |       11336 |      11351 |     100.14% |   0.03 |   0.03 |
| TinkFile             | download.html        |          64 |          11 |         11 |     101.63% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          64 |        1755 |       1758 |     100.15% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |          64 |        3859 |       3865 |     100.14% |   0.01 |   0.01 |
| TinkFile             | library.pdf          |          64 |       11336 |      11352 |     100.14% |   0.02 |   0.02 |
| Bz2FernetFile        | download.html        |          64 |          11 |          4 |      41.12% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          64 |        1755 |        209 |      11.91% |   0.17 |   0.05 |
| Bz2FernetFile        | searchindex.js       |          64 |        3859 |        823 |      21.31% |   0.27 |   0.10 |
| Bz2FernetFile        | library.pdf          |          64 |       11336 |      14846 |     130.97% |   1.21 |   1.56 |
| LzmaFernetFile       | download.html        |          64 |          11 |          4 |      37.86% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          64 |        1755 |        219 |      12.47% |   0.37 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          64 |        3859 |        795 |      20.60% |   1.36 |   0.05 |
| LzmaFernetFile       | library.pdf          |          64 |       11336 |      14715 |     129.81% |   3.67 |   1.36 |
| ZstdFernetFile       | download.html        |          64 |          11 |          4 |      40.55% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          64 |        1755 |        323 |      18.40% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |          64 |        3859 |       1175 |      30.44% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |          64 |       11336 |      14768 |     130.28% |   0.09 |   0.71 |
| ZstdNaclFile         | download.html        |          64 |          11 |          3 |      30.04% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          64 |        1755 |        242 |      13.80% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          64 |        3859 |        881 |      22.83% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          64 |       11336 |      11074 |      97.69% |   0.07 |   0.73 |
| ZstdAesFile          | download.html        |          64 |          11 |          3 |      29.88% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          64 |        1755 |        242 |      13.80% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |          64 |        3859 |        881 |      22.82% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |          64 |       11336 |      11072 |      97.67% |   0.07 |   0.76 |
| ZstdTinkFile         | download.html        |          64 |          11 |          3 |      29.91% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          64 |        1755 |        242 |      13.80% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |          64 |        3859 |        881 |      22.82% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |          64 |       11336 |      11072 |      97.68% |   0.08 |   0.75 |
| DummyFile            | download.html        |         256 |          11 |         11 |     101.04% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |         256 |        1755 |       1755 |     100.03% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |         256 |        3859 |       3860 |     100.02% |   0.00 |   0.00 |
| DummyFile            | library.pdf          |         256 |       11336 |      11338 |     100.02% |   0.01 |   0.01 |
| FernetFile           | download.html        |         256 |          11 |         15 |     136.09% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |         256 |        1755 |       2341 |     133.40% |   0.01 |   0.01 |
| FernetFile           | searchindex.js       |         256 |        3859 |       5148 |     133.40% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |         256 |       11336 |      15121 |     133.39% |   0.04 |   0.04 |
| NaclFile             | download.html        |         256 |          11 |         11 |     101.76% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |         256 |        1755 |       1756 |     100.04% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |         256 |        3859 |       3861 |     100.04% |   0.01 |   0.01 |
| NaclFile             | library.pdf          |         256 |       11336 |      11340 |     100.04% |   0.03 |   0.02 |
| AesFile              | download.html        |         256 |          11 |         11 |     101.59% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |         256 |        1755 |       1756 |     100.04% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |         256 |        3859 |       3861 |     100.04% |   0.01 |   0.01 |
| AesFile              | library.pdf          |         256 |       11336 |      11340 |     100.04% |   0.02 |   0.02 |
| TinkFile             | download.html        |         256 |          11 |         11 |     101.63% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |         256 |        1755 |       1756 |     100.04% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |         256 |        3859 |       3861 |     100.04% |   0.01 |   0.01 |
| TinkFile             | library.pdf          |         256 |       11336 |      11340 |     100.04% |   0.02 |   0.02 |
| Bz2FernetFile        | download.html        |         256 |          11 |          4 |      41.12% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |         256 |        1755 |        209 |      11.89% |   0.16 |   0.04 |
| Bz2FernetFile        | searchindex.js       |         256 |        3859 |        821 |      21.28% |   0.27 |   0.10 |
| Bz2FernetFile        | library.pdf          |         256 |       11336 |      14827 |     130.80% |   1.21 |   1.48 |
| LzmaFernetFile       | download.html        |         256 |          11 |          4 |      37.86% |   0.02 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |         256 |        1755 |        219 |      12.45% |   0.38 |   0.02 |
| LzmaFernetFile       | searchindex.js       |         256 |        3859 |        794 |      20.58% |   1.40 |   0.05 |
| LzmaFernetFile       | library.pdf          |         256 |       11336 |      14696 |     129.64% |   3.72 |   1.28 |
| ZstdFernetFile       | download.html        |         256 |          11 |          4 |      40.55% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |         256 |        1755 |        323 |      18.38% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |         256 |        3859 |       1173 |      30.40% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |         256 |       11336 |      14749 |     130.11% |   0.11 |   0.69 |
| ZstdNaclFile         | download.html        |         256 |          11 |          3 |      30.04% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |         256 |        1755 |        242 |      13.78% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |         256 |        3859 |        880 |      22.80% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |         256 |       11336 |      11061 |      97.58% |   0.09 |   0.69 |
| ZstdAesFile          | download.html        |         256 |          11 |          3 |      29.88% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |         256 |        1755 |        242 |      13.78% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |         256 |        3859 |        880 |      22.80% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |         256 |       11336 |      11061 |      97.58% |   0.07 |   0.69 |
| ZstdTinkFile         | download.html        |         256 |          11 |          3 |      29.91% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |         256 |        1755 |        242 |      13.78% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |         256 |        3859 |        880 |      22.80% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |         256 |       11336 |      11061 |      97.58% |   0.07 |   0.70 |
| DummyFile            | download.html        |        1024 |          11 |         11 |     101.04% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |        1024 |        1755 |       1755 |     100.01% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |        1024 |        3859 |       3859 |     100.01% |   0.00 |   0.00 |
| DummyFile            | library.pdf          |        1024 |       11336 |      11336 |     100.01% |   0.02 |   0.01 |
| FernetFile           | download.html        |        1024 |          11 |         15 |     136.09% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |        1024 |        1755 |       2340 |     133.36% |   0.01 |   0.01 |
| FernetFile           | searchindex.js       |        1024 |        3859 |       5146 |     133.35% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |        1024 |       11336 |      15116 |     133.35% |   0.06 |   0.05 |
| NaclFile             | download.html        |        1024 |          11 |         11 |     101.76% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |        1024 |        1755 |       1755 |     100.02% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |        1024 |        3859 |       3860 |     100.01% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |        1024 |       11336 |      11337 |     100.01% |   0.04 |   0.03 |
| AesFile              | download.html        |        1024 |          11 |         11 |     101.59% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |        1024 |        1755 |       1755 |     100.01% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |        1024 |        3859 |       3860 |     100.01% |   0.01 |   0.01 |
| AesFile              | library.pdf          |        1024 |       11336 |      11337 |     100.01% |   0.03 |   0.02 |
| TinkFile             | download.html        |        1024 |          11 |         11 |     101.63% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |        1024 |        1755 |       1755 |     100.02% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |        1024 |        3859 |       3860 |     100.01% |   0.02 |   0.01 |
| TinkFile             | library.pdf          |        1024 |       11336 |      11337 |     100.01% |   0.03 |   0.03 |
| Bz2FernetFile        | download.html        |        1024 |          11 |          4 |      41.12% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |        1024 |        1755 |        209 |      11.89% |   0.17 |   0.04 |
| Bz2FernetFile        | searchindex.js       |        1024 |        3859 |        821 |      21.28% |   0.26 |   0.10 |
| Bz2FernetFile        | library.pdf          |        1024 |       11336 |      14822 |     130.76% |   1.19 |   1.43 |
| LzmaFernetFile       | download.html        |        1024 |          11 |          4 |      37.86% |   0.02 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |        1024 |        1755 |        219 |      12.45% |   0.37 |   0.02 |
| LzmaFernetFile       | searchindex.js       |        1024 |        3859 |        794 |      20.57% |   1.37 |   0.04 |
| LzmaFernetFile       | library.pdf          |        1024 |       11336 |      14691 |     129.60% |   3.68 |   1.32 |
| ZstdFernetFile       | download.html        |        1024 |          11 |          4 |      40.55% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |        1024 |        1755 |        323 |      18.38% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |        1024 |        3859 |       1173 |      30.39% |   0.04 |   0.02 |
| ZstdFernetFile       | library.pdf          |        1024 |       11336 |      14745 |     130.07% |   0.11 |   0.70 |
| ZstdNaclFile         | download.html        |        1024 |          11 |          3 |      30.04% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |        1024 |        1755 |        242 |      13.78% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |        1024 |        3859 |        880 |      22.79% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |        1024 |       11336 |      11058 |      97.55% |   0.10 |   0.70 |
| ZstdAesFile          | download.html        |        1024 |          11 |          3 |      29.88% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |        1024 |        1755 |        242 |      13.78% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |        1024 |        3859 |        880 |      22.79% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |        1024 |       11336 |      11058 |      97.55% |   0.07 |   0.71 |
| ZstdTinkFile         | download.html        |        1024 |          11 |          3 |      29.91% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |        1024 |        1755 |        242 |      13.78% |   0.02 |   0.01 |
| ZstdTinkFile         | searchindex.js       |        1024 |        3859 |        880 |      22.79% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |        1024 |       11336 |      11058 |      97.55% |   0.08 |   0.72 |
| TarBz2FernetFile     | html,js and pdf      |          16 |       16961 |      15978 |      94.21% |   1.69 |   1.86 |
| TarBz2FernetFile     | html,js and pdf      |         256 |       16961 |      15875 |      93.60% |   1.60 |   1.73 |
| TarBz2FernetFile     | html,js and pdf      |        1024 |       16961 |      15869 |      93.56% |   1.63 |   1.74 |
| TarZstdNaclFile      | html,js and pdf      |          16 |       16961 |      12253 |      72.24% |   0.15 |   0.94 |
| TarZstdNaclFile      | html,js and pdf      |         256 |       16961 |      12183 |      71.83% |   0.14 |   0.85 |
| TarZstdNaclFile      | html,js and pdf      |        1024 |       16961 |      12179 |      71.81% |   0.13 |   0.84 |
| TarZstdAesFile       | html,js and pdf      |          16 |       16961 |      12195 |      71.90% |   0.15 |   0.94 |
| TarZstdAesFile       | html,js and pdf      |         256 |       16961 |      12195 |      71.90% |   0.14 |   0.97 |
| TarZstdAesFile       | html,js and pdf      |        1024 |       16961 |      12195 |      71.90% |   0.15 |   0.94 |
| TarZstdTinkFile      | html,js and pdf      |          16 |       16961 |      12195 |      71.90% |   0.13 |   0.93 |
| TarZstdTinkFile      | html,js and pdf      |         256 |       16961 |      12195 |      71.90% |   0.13 |   0.92 |
| TarZstdTinkFile      | html,js and pdf      |        1024 |       16961 |      12195 |      71.90% |   0.13 |   0.98 |
| TarZstdFernetFile    | html,js and pdf      |          16 |       16961 |      16267 |      95.91% |   0.15 |   0.91 |
| TarZstdFernetFile    | html,js and pdf      |         256 |       16961 |      16267 |      95.91% |   0.15 |   0.91 |
| TarZstdFernetFile    | html,js and pdf      |        1024 |       16961 |      16267 |      95.91% |   0.15 |   0.94 |
| TarLzmaFernetFile    | html,js and pdf      |          16 |       16961 |      15802 |      93.17% |   5.60 |   1.55 |
| TarLzmaFernetFile    | html,js and pdf      |         256 |       16961 |      15694 |      92.53% |   5.57 |   1.45 |
| TarLzmaFernetFile    | html,js and pdf      |        1024 |       16961 |      15689 |      92.50% |   5.54 |   1.48 |
| TarFile              | html,js and pdf      |           0 |       16961 |      16970 |     100.05% |   0.02 |   0.02 |


# Benchmarks ZstdFernetFile

Tests with different compression level and workers

| Class                | Data                 | Lvl | Wrks |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|----:|-----:|------------:|-----------:|------------:|-------:|-------:|
| ZstdFernetFile       | genindex-all.html    |   9 |    2 |        1755 |        257 |      14.62% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |   9 |    8 |        1755 |        257 |      14.62% |   0.03 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |   9 |   12 |        1755 |        257 |      14.62% |   0.03 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    2 |        1755 |        216 |      12.32% |   0.79 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    8 |        1755 |        216 |      12.32% |   0.78 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |   12 |        1755 |        216 |      12.32% |   0.76 |   0.01 |
| ZstdFernetFile       | searchindex.js       |   9 |    2 |        3859 |        961 |      24.90% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |    8 |        3859 |        961 |      24.90% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |   12 |        3859 |        961 |      24.90% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    2 |        3859 |        836 |      21.66% |   1.48 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    8 |        3859 |        836 |      21.66% |   1.49 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |   12 |        3859 |        836 |      21.66% |   1.53 |   0.02 |
| ZstdFernetFile       | library.pdf          |   9 |    2 |       11336 |      14658 |     129.31% |   0.22 |   0.75 |
| ZstdFernetFile       | library.pdf          |   9 |    8 |       11336 |      14658 |     129.31% |   0.22 |   0.76 |
| ZstdFernetFile       | library.pdf          |   9 |   12 |       11336 |      14658 |     129.31% |   0.22 |   0.76 |
| ZstdFernetFile       | library.pdf          |  19 |    2 |       11336 |      14611 |     128.89% |   2.32 |   0.76 |
| ZstdFernetFile       | library.pdf          |  19 |    8 |       11336 |      14611 |     128.89% |   2.28 |   0.73 |
| ZstdFernetFile       | library.pdf          |  19 |   12 |       11336 |      14611 |     128.89% |   2.24 |   0.75 |
