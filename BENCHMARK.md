

# General benchmarks

| Class                | Data                 |  Chunk size |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|------------:|------------:|-----------:|------------:|-------:|-------:|
TrueTrue| DummyFile            | download.html        |          16 |          11 |         12 |     101.27% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          16 |        1929 |       1937 |     100.41% |   0.01 |   0.01 |
| DummyFile            | searchindex.js       |          16 |        3657 |       3671 |     100.41% |   0.01 |   0.01 |
| DummyFile            | library.pdf          |          16 |       11477 |      11523 |     100.40% |   0.04 |   0.04 |
| FernetFile           | download.html        |          16 |          11 |         16 |     137.23% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          16 |        1929 |       2597 |     134.66% |   0.03 |   0.02 |
| FernetFile           | searchindex.js       |          16 |        3657 |       4924 |     134.65% |   0.02 |   0.03 |
| FernetFile           | library.pdf          |          16 |       11477 |      15453 |     134.65% |   0.08 |   0.07 |
| NaclFile             | download.html        |          16 |          11 |         12 |     102.51% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          16 |        1929 |       1945 |     100.85% |   0.02 |   0.02 |
| NaclFile             | searchindex.js       |          16 |        3657 |       3688 |     100.85% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |          16 |       11477 |      11574 |     100.84% |   0.07 |   0.06 |
| AesFile              | download.html        |          16 |          11 |         12 |     101.80% |   0.02 |   0.01 |
| AesFile              | genindex-all.html    |          16 |        1929 |       1940 |     100.60% |   0.02 |   0.02 |
| AesFile              | searchindex.js       |          16 |        3657 |       3678 |     100.60% |   0.02 |   0.03 |
| AesFile              | library.pdf          |          16 |       11477 |      11545 |     100.59% |   0.07 |   0.07 |
| TinkFile             | download.html        |          16 |          11 |         12 |     101.84% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          16 |        1929 |       1941 |     100.61% |   0.02 |   0.02 |
| TinkFile             | searchindex.js       |          16 |        3657 |       3679 |     100.61% |   0.02 |   0.02 |
| TinkFile             | library.pdf          |          16 |       11477 |      11546 |     100.61% |   0.05 |   0.05 |
| Bz2FernetFile        | download.html        |          16 |          11 |          5 |      41.62% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          16 |        1929 |        236 |      12.23% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |          16 |        3657 |        875 |      23.93% |   0.23 |   0.10 |
| Bz2FernetFile        | library.pdf          |          16 |       11477 |      15157 |     132.06% |   1.27 |   0.91 |
| LzmaFernetFile       | download.html        |          16 |          11 |          4 |      38.50% |   0.02 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          16 |        1929 |        242 |      12.52% |   0.43 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          16 |        3657 |        833 |      22.77% |   1.34 |   0.05 |
| LzmaFernetFile       | library.pdf          |          16 |       11477 |      15016 |     130.84% |   3.73 |   0.72 |
| ZstdFernetFile       | download.html        |          16 |          11 |          5 |      41.24% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          16 |        1929 |        357 |      18.51% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |          16 |        3657 |       1183 |      32.36% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |          16 |       11477 |      15072 |     131.33% |   0.10 |   0.11 |
| ZstdNaclFile         | download.html        |          16 |          11 |          3 |      30.54% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          16 |        1929 |        267 |      13.86% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          16 |        3657 |        886 |      24.23% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          16 |       11477 |      11289 |      98.36% |   0.09 |   0.10 |
| ZstdAesFile          | download.html        |          16 |          11 |          3 |      29.83% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          16 |        1929 |        267 |      13.82% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |          16 |        3657 |        884 |      24.17% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |          16 |       11477 |      11260 |      98.11% |   0.10 |   0.12 |
| ZstdTinkFile         | download.html        |          16 |          11 |          3 |      29.87% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          16 |        1929 |        267 |      13.83% |   0.02 |   0.01 |
| ZstdTinkFile         | searchindex.js       |          16 |        3657 |        884 |      24.17% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |          16 |       11477 |      11262 |      98.13% |   0.09 |   0.09 |
| DummyFile            | download.html        |          64 |          11 |         12 |     101.27% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          64 |        1929 |       1931 |     100.11% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |          64 |        3657 |       3660 |     100.10% |   0.00 |   0.01 |
| DummyFile            | library.pdf          |          64 |       11477 |      11489 |     100.10% |   0.02 |   0.02 |
| FernetFile           | download.html        |          64 |          11 |         16 |     137.23% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          64 |        1929 |       2578 |     133.68% |   0.01 |   0.01 |
| FernetFile           | searchindex.js       |          64 |        3657 |       4888 |     133.67% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |          64 |       11477 |      15341 |     133.66% |   0.04 |   0.05 |
| NaclFile             | download.html        |          64 |          11 |         12 |     102.51% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          64 |        1929 |       1933 |     100.22% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |          64 |        3657 |       3664 |     100.22% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |          64 |       11477 |      11501 |     100.21% |   0.03 |   0.03 |
| AesFile              | download.html        |          64 |          11 |         12 |     101.80% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |          64 |        1929 |       1932 |     100.16% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |          64 |        3657 |       3662 |     100.15% |   0.02 |   0.02 |
| AesFile              | library.pdf          |          64 |       11477 |      11494 |     100.15% |   0.03 |   0.04 |
| TinkFile             | download.html        |          64 |          11 |         12 |     101.84% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          64 |        1929 |       1932 |     100.16% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |          64 |        3657 |       3662 |     100.16% |   0.01 |   0.02 |
| TinkFile             | library.pdf          |          64 |       11477 |      11494 |     100.15% |   0.03 |   0.03 |
| Bz2FernetFile        | download.html        |          64 |          11 |          5 |      41.62% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          64 |        1929 |        234 |      12.13% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |          64 |        3657 |        868 |      23.75% |   0.23 |   0.10 |
| Bz2FernetFile        | library.pdf          |          64 |       11477 |      15046 |     131.10% |   1.23 |   0.80 |
| LzmaFernetFile       | download.html        |          64 |          11 |          4 |      38.50% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          64 |        1929 |        240 |      12.43% |   0.39 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          64 |        3657 |        827 |      22.61% |   1.21 |   0.05 |
| LzmaFernetFile       | library.pdf          |          64 |       11477 |      14907 |     129.88% |   3.69 |   0.70 |
| ZstdFernetFile       | download.html        |          64 |          11 |          5 |      41.24% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          64 |        1929 |        354 |      18.37% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |          64 |        3657 |       1175 |      32.12% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |          64 |       11477 |      14962 |     130.37% |   0.09 |   0.10 |
| ZstdNaclFile         | download.html        |          64 |          11 |          3 |      30.54% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          64 |        1929 |        266 |      13.77% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          64 |        3657 |        881 |      24.08% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          64 |       11477 |      11218 |      97.74% |   0.08 |   0.08 |
| ZstdAesFile          | download.html        |          64 |          11 |          3 |      29.83% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          64 |        1929 |        265 |      13.76% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |          64 |        3657 |        880 |      24.06% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |          64 |       11477 |      11211 |      97.68% |   0.08 |   0.08 |
| ZstdTinkFile         | download.html        |          64 |          11 |          3 |      29.87% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          64 |        1929 |        265 |      13.76% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |          64 |        3657 |        880 |      24.06% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |          64 |       11477 |      11211 |      97.68% |   0.07 |   0.08 |
| DummyFile            | download.html        |         256 |          11 |         12 |     101.27% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |         256 |        1929 |       1929 |     100.03% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |         256 |        3657 |       3658 |     100.03% |   0.00 |   0.00 |
| DummyFile            | library.pdf          |         256 |       11477 |      11480 |     100.03% |   0.02 |   0.01 |
| FernetFile           | download.html        |         256 |          11 |         16 |     137.23% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |         256 |        1929 |       2574 |     133.43% |   0.01 |   0.02 |
| FernetFile           | searchindex.js       |         256 |        3657 |       4879 |     133.43% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |         256 |       11477 |      15312 |     133.42% |   0.05 |   0.05 |
| NaclFile             | download.html        |         256 |          11 |         12 |     102.51% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |         256 |        1929 |       1930 |     100.06% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |         256 |        3657 |       3659 |     100.06% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |         256 |       11477 |      11483 |     100.05% |   0.05 |   0.04 |
| AesFile              | download.html        |         256 |          11 |         12 |     101.80% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |         256 |        1929 |       1930 |     100.05% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |         256 |        3657 |       3658 |     100.04% |   0.01 |   0.01 |
| AesFile              | library.pdf          |         256 |       11477 |      11481 |     100.04% |   0.03 |   0.02 |
| TinkFile             | download.html        |         256 |          11 |         12 |     101.84% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |         256 |        1929 |       1930 |     100.05% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |         256 |        3657 |       3658 |     100.04% |   0.01 |   0.01 |
| TinkFile             | library.pdf          |         256 |       11477 |      11481 |     100.04% |   0.02 |   0.02 |
| Bz2FernetFile        | download.html        |         256 |          11 |          5 |      41.62% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |         256 |        1929 |        234 |      12.11% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |         256 |        3657 |        867 |      23.71% |   0.23 |   0.10 |
| Bz2FernetFile        | library.pdf          |         256 |       11477 |      15018 |     130.85% |   1.23 |   0.76 |
| LzmaFernetFile       | download.html        |         256 |          11 |          4 |      38.50% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |         256 |        1929 |        239 |      12.40% |   0.38 |   0.02 |
| LzmaFernetFile       | searchindex.js       |         256 |        3657 |        825 |      22.56% |   1.22 |   0.05 |
| LzmaFernetFile       | library.pdf          |         256 |       11477 |      14879 |     129.64% |   3.68 |   0.70 |
| ZstdFernetFile       | download.html        |         256 |          11 |          5 |      41.24% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |         256 |        1929 |        354 |      18.34% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |         256 |        3657 |       1172 |      32.06% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |         256 |       11477 |      14935 |     130.13% |   0.08 |   0.09 |
| ZstdNaclFile         | download.html        |         256 |          11 |          3 |      30.54% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |         256 |        1929 |        265 |      13.75% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |         256 |        3657 |        879 |      24.04% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |         256 |       11477 |      11200 |      97.59% |   0.09 |   0.08 |
| ZstdAesFile          | download.html        |         256 |          11 |          3 |      29.83% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |         256 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |         256 |        3657 |        879 |      24.04% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |         256 |       11477 |      11198 |      97.57% |   0.08 |   0.08 |
| ZstdTinkFile         | download.html        |         256 |          11 |          3 |      29.87% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |         256 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |         256 |        3657 |        879 |      24.04% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |         256 |       11477 |      11198 |      97.57% |   0.07 |   0.07 |
| DummyFile            | download.html        |        1024 |          11 |         12 |     101.27% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |        1024 |        1929 |       1929 |     100.01% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.00 |   0.01 |
| DummyFile            | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.02 |   0.02 |
| FernetFile           | download.html        |        1024 |          11 |         16 |     137.23% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |        1024 |        1929 |       2572 |     133.37% |   0.01 |   0.02 |
| FernetFile           | searchindex.js       |        1024 |        3657 |       4876 |     133.36% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |        1024 |       11477 |      15305 |     133.36% |   0.06 |   0.06 |
| NaclFile             | download.html        |        1024 |          11 |         12 |     102.51% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |        1024 |        1929 |       1929 |     100.02% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |        1024 |        3657 |       3657 |     100.02% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |        1024 |       11477 |      11479 |     100.02% |   0.05 |   0.04 |
| AesFile              | download.html        |        1024 |          11 |         12 |     101.80% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |        1024 |        1929 |       1929 |     100.02% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.01 |   0.02 |
| AesFile              | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.03 |   0.03 |
| TinkFile             | download.html        |        1024 |          11 |         12 |     101.84% |   0.02 |   0.01 |
| TinkFile             | genindex-all.html    |        1024 |        1929 |       1929 |     100.02% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.02 |   0.02 |
| TinkFile             | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.03 |   0.03 |
| Bz2FernetFile        | download.html        |        1024 |          11 |          5 |      41.62% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |        1024 |        1929 |        234 |      12.11% |   0.17 |   0.05 |
| Bz2FernetFile        | searchindex.js       |        1024 |        3657 |        866 |      23.69% |   0.23 |   0.10 |
| Bz2FernetFile        | library.pdf          |        1024 |       11477 |      15011 |     130.79% |   1.26 |   0.82 |
| LzmaFernetFile       | download.html        |        1024 |          11 |          4 |      38.50% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |        1024 |        1929 |        239 |      12.40% |   0.39 |   0.02 |
| LzmaFernetFile       | searchindex.js       |        1024 |        3657 |        825 |      22.55% |   1.24 |   0.05 |
| LzmaFernetFile       | library.pdf          |        1024 |       11477 |      14872 |     129.58% |   3.69 |   0.71 |
| ZstdFernetFile       | download.html        |        1024 |          11 |          5 |      41.24% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |        1024 |        1929 |        354 |      18.33% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |        1024 |        3657 |       1172 |      32.04% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |        1024 |       11477 |      14928 |     130.07% |   0.09 |   0.10 |
| ZstdNaclFile         | download.html        |        1024 |          11 |          3 |      30.54% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |        1024 |       11477 |      11196 |      97.55% |   0.08 |   0.08 |
| ZstdAesFile          | download.html        |        1024 |          11 |          3 |      29.83% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |        1024 |       11477 |      11195 |      97.55% |   0.08 |   0.07 |
| ZstdTinkFile         | download.html        |        1024 |          11 |          3 |      29.87% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |        1024 |       11477 |      11195 |      97.55% |   0.08 |   0.08 |
| TarBz2FernetFile     | html,js and pdf      |          16 |       17074 |      16287 |      95.39% |   1.61 |   1.09 |
| TarBz2FernetFile     | html,js and pdf      |         256 |       17074 |      16137 |      94.52% |   1.66 |   1.02 |
| TarBz2FernetFile     | html,js and pdf      |        1024 |       17074 |      16129 |      94.46% |   1.60 |   1.01 |
| TarZstdNaclFile      | html,js and pdf      |          16 |       17074 |      12451 |      72.93% |   0.16 |   0.16 |
| TarZstdNaclFile      | html,js and pdf      |         256 |       17074 |      12350 |      72.33% |   0.13 |   0.12 |
| TarZstdNaclFile      | html,js and pdf      |        1024 |       17074 |      12345 |      72.31% |   0.13 |   0.14 |
| TarZstdAesFile       | html,js and pdf      |          16 |       17074 |      12419 |      72.74% |   0.19 |   0.18 |
| TarZstdAesFile       | html,js and pdf      |         256 |       17074 |      12348 |      72.32% |   0.13 |   0.13 |
| TarZstdAesFile       | html,js and pdf      |        1024 |       17074 |      12345 |      72.30% |   0.12 |   0.13 |
| TarZstdTinkFile      | html,js and pdf      |          16 |       17074 |      12363 |      72.41% |   0.14 |   0.11 |
| TarZstdTinkFile      | html,js and pdf      |         256 |       17074 |      12363 |      72.41% |   0.14 |   0.13 |
| TarZstdTinkFile      | html,js and pdf      |        1024 |       17074 |      12363 |      72.41% |   0.14 |   0.12 |
| TarZstdFernetFile    | html,js and pdf      |          16 |       17074 |      16625 |      97.37% |   0.18 |   0.19 |
| TarZstdFernetFile    | html,js and pdf      |         256 |       17074 |      16468 |      96.45% |   0.15 |   0.14 |
| TarZstdFernetFile    | html,js and pdf      |        1024 |       17074 |      16461 |      96.41% |   0.14 |   0.14 |
| TarLzmaFernetFile    | html,js and pdf      |          16 |       17074 |      16084 |      94.20% |   5.55 |   0.82 |
| TarLzmaFernetFile    | html,js and pdf      |         256 |       17074 |      15927 |      93.29% |   5.45 |   0.78 |
| TarLzmaFernetFile    | html,js and pdf      |        1024 |       17074 |      15920 |      93.24% |   5.45 |   0.80 |
| TarFile              | html,js and pdf      |           0 |       17074 |      17090 |     100.10% |   0.02 |   0.03 |


# Benchmarks ZstdFernetFile

Tests with different compression level and workers

| Class                | Data                 | Lvl | Wrks |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|----:|-----:|------------:|-----------:|------------:|-------:|-------:|
| ZstdFernetFile       | genindex-all.html    |   9 |    2 |        1929 |        281 |      14.57% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |   9 |    8 |        1929 |        281 |      14.57% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |   9 |   12 |        1929 |        281 |      14.57% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    2 |        1929 |        236 |      12.24% |   0.82 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    8 |        1929 |        236 |      12.24% |   0.86 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |   12 |        1929 |        236 |      12.24% |   0.81 |   0.01 |
| ZstdFernetFile       | searchindex.js       |   9 |    2 |        3657 |        982 |      26.86% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |    8 |        3657 |        982 |      26.86% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |   12 |        3657 |        982 |      26.86% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    2 |        3657 |        869 |      23.76% |   1.37 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    8 |        3657 |        869 |      23.76% |   1.39 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |   12 |        3657 |        869 |      23.76% |   1.35 |   0.02 |
| ZstdFernetFile       | library.pdf          |   9 |    2 |       11477 |      14846 |     129.36% |   0.23 |   0.10 |
| ZstdFernetFile       | library.pdf          |   9 |    8 |       11477 |      14846 |     129.36% |   0.23 |   0.10 |
| ZstdFernetFile       | library.pdf          |   9 |   12 |       11477 |      14846 |     129.36% |   0.23 |   0.10 |
| ZstdFernetFile       | library.pdf          |  19 |    2 |       11477 |      14801 |     128.96% |   2.34 |   0.10 |
| ZstdFernetFile       | library.pdf          |  19 |    8 |       11477 |      14801 |     128.96% |   2.30 |   0.10 |
| ZstdFernetFile       | library.pdf          |  19 |   12 |       11477 |      14801 |     128.96% |   2.67 |   0.10 |
