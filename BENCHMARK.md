

# General benchmarks

| Class                | Data                 |  Chunk size |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|------------:|------------:|-----------:|------------:|-------:|-------:|
FalseFalse| DummyFile            | download.html        |          16 |          11 |         11 |     101.00% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          16 |        1929 |       1936 |     100.36% |   0.01 |   0.01 |
| DummyFile            | searchindex.js       |          16 |        3657 |       3670 |     100.36% |   0.01 |   0.01 |
| DummyFile            | library.pdf          |          16 |       11477 |      11518 |     100.35% |   0.04 |   0.03 |
| FernetFile           | download.html        |          16 |          11 |         16 |     136.68% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          16 |        1929 |       2595 |     134.54% |   0.02 |   0.02 |
| FernetFile           | searchindex.js       |          16 |        3657 |       4919 |     134.53% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |          16 |       11477 |      15439 |     134.52% |   0.07 |   0.06 |
| NaclFile             | download.html        |          16 |          11 |         12 |     102.23% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          16 |        1929 |       1944 |     100.80% |   0.02 |   0.01 |
| NaclFile             | searchindex.js       |          16 |        3657 |       3686 |     100.80% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |          16 |       11477 |      11568 |     100.80% |   0.06 |   0.05 |
| AesFile              | download.html        |          16 |          11 |         12 |     101.53% |   0.02 |   0.01 |
| AesFile              | genindex-all.html    |          16 |        1929 |       1939 |     100.55% |   0.02 |   0.02 |
| AesFile              | searchindex.js       |          16 |        3657 |       3677 |     100.55% |   0.03 |   0.03 |
| AesFile              | library.pdf          |          16 |       11477 |      11539 |     100.54% |   0.08 |   0.07 |
| TinkFile             | download.html        |          16 |          11 |         12 |     101.56% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          16 |        1929 |       1940 |     100.56% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |          16 |        3657 |       3677 |     100.56% |   0.02 |   0.02 |
| TinkFile             | library.pdf          |          16 |       11477 |      11541 |     100.56% |   0.05 |   0.04 |
| Bz2FernetFile        | download.html        |          16 |          11 |          5 |      41.07% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          16 |        1929 |        236 |      12.21% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |          16 |        3657 |        874 |      23.91% |   0.23 |   0.10 |
| Bz2FernetFile        | library.pdf          |          16 |       11477 |      15143 |     131.94% |   1.35 |   1.69 |
| LzmaFernetFile       | download.html        |          16 |          11 |          4 |      37.98% |   0.02 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          16 |        1929 |        241 |      12.51% |   0.43 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          16 |        3657 |        832 |      22.75% |   1.30 |   0.05 |
| LzmaFernetFile       | library.pdf          |          16 |       11477 |      15002 |     130.72% |   3.88 |   1.54 |
| ZstdFernetFile       | download.html        |          16 |          11 |          5 |      40.73% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          16 |        1929 |        357 |      18.49% |   0.02 |   0.02 |
| ZstdFernetFile       | searchindex.js       |          16 |        3657 |       1182 |      32.33% |   0.03 |   0.03 |
| ZstdFernetFile       | library.pdf          |          16 |       11477 |      15059 |     131.21% |   0.12 |   0.92 |
| ZstdNaclFile         | download.html        |          16 |          11 |          3 |      30.26% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          16 |        1929 |        267 |      13.85% |   0.02 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          16 |        3657 |        886 |      24.22% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          16 |       11477 |      11283 |      98.31% |   0.12 |   0.93 |
| ZstdAesFile          | download.html        |          16 |          11 |          3 |      29.56% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          16 |        1929 |        266 |      13.81% |   0.02 |   0.01 |
| ZstdAesFile          | searchindex.js       |          16 |        3657 |        883 |      24.16% |   0.04 |   0.03 |
| ZstdAesFile          | library.pdf          |          16 |       11477 |      11255 |      98.07% |   0.15 |   0.99 |
| ZstdTinkFile         | download.html        |          16 |          11 |          3 |      29.59% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          16 |        1929 |        266 |      13.82% |   0.02 |   0.02 |
| ZstdTinkFile         | searchindex.js       |          16 |        3657 |        883 |      24.16% |   0.04 |   0.02 |
| ZstdTinkFile         | library.pdf          |          16 |       11477 |      11256 |      98.08% |   0.08 |   0.95 |
| DummyFile            | download.html        |          64 |          11 |         11 |     101.00% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |          64 |        1929 |       1931 |     100.09% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |          64 |        3657 |       3660 |     100.09% |   0.01 |   0.01 |
| DummyFile            | library.pdf          |          64 |       11477 |      11487 |     100.09% |   0.02 |   0.02 |
| FernetFile           | download.html        |          64 |          11 |         16 |     136.68% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |          64 |        1929 |       2578 |     133.65% |   0.02 |   0.02 |
| FernetFile           | searchindex.js       |          64 |        3657 |       4887 |     133.64% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |          64 |       11477 |      15337 |     133.63% |   0.04 |   0.05 |
| NaclFile             | download.html        |          64 |          11 |         12 |     102.23% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |          64 |        1929 |       1933 |     100.21% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |          64 |        3657 |       3664 |     100.20% |   0.02 |   0.01 |
| NaclFile             | library.pdf          |          64 |       11477 |      11500 |     100.20% |   0.04 |   0.04 |
| AesFile              | download.html        |          64 |          11 |         12 |     101.53% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |          64 |        1929 |       1932 |     100.14% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |          64 |        3657 |       3662 |     100.14% |   0.02 |   0.02 |
| AesFile              | library.pdf          |          64 |       11477 |      11493 |     100.14% |   0.04 |   0.03 |
| TinkFile             | download.html        |          64 |          11 |         12 |     101.56% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |          64 |        1929 |       1932 |     100.15% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |          64 |        3657 |       3662 |     100.14% |   0.01 |   0.01 |
| TinkFile             | library.pdf          |          64 |       11477 |      11493 |     100.14% |   0.03 |   0.03 |
| Bz2FernetFile        | download.html        |          64 |          11 |          5 |      41.07% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |          64 |        1929 |        234 |      12.12% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |          64 |        3657 |        868 |      23.75% |   0.24 |   0.10 |
| Bz2FernetFile        | library.pdf          |          64 |       11477 |      15042 |     131.07% |   1.29 |   1.72 |
| LzmaFernetFile       | download.html        |          64 |          11 |          4 |      37.98% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |          64 |        1929 |        240 |      12.42% |   0.42 |   0.02 |
| LzmaFernetFile       | searchindex.js       |          64 |        3657 |        826 |      22.60% |   1.35 |   0.05 |
| LzmaFernetFile       | library.pdf          |          64 |       11477 |      14903 |     129.85% |   4.26 |   1.71 |
| ZstdFernetFile       | download.html        |          64 |          11 |          5 |      40.73% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |          64 |        1929 |        354 |      18.37% |   0.02 |   0.02 |
| ZstdFernetFile       | searchindex.js       |          64 |        3657 |       1174 |      32.11% |   0.04 |   0.03 |
| ZstdFernetFile       | library.pdf          |          64 |       11477 |      14959 |     130.34% |   0.15 |   0.96 |
| ZstdNaclFile         | download.html        |          64 |          11 |          3 |      30.26% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |          64 |        1929 |        266 |      13.77% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |          64 |        3657 |        880 |      24.08% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |          64 |       11477 |      11216 |      97.73% |   0.09 |   0.93 |
| ZstdAesFile          | download.html        |          64 |          11 |          3 |      29.56% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |          64 |        1929 |        265 |      13.76% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |          64 |        3657 |        880 |      24.06% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |          64 |       11477 |      11209 |      97.67% |   0.09 |   0.92 |
| ZstdTinkFile         | download.html        |          64 |          11 |          3 |      29.59% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |          64 |        1929 |        265 |      13.76% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |          64 |        3657 |        880 |      24.06% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |          64 |       11477 |      11210 |      97.67% |   0.08 |   0.92 |
| DummyFile            | download.html        |         256 |          11 |         11 |     101.00% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |         256 |        1929 |       1929 |     100.03% |   0.00 |   0.00 |
| DummyFile            | searchindex.js       |         256 |        3657 |       3657 |     100.02% |   0.00 |   0.00 |
| DummyFile            | library.pdf          |         256 |       11477 |      11480 |     100.02% |   0.02 |   0.01 |
| FernetFile           | download.html        |         256 |          11 |         16 |     136.68% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |         256 |        1929 |       2573 |     133.42% |   0.01 |   0.01 |
| FernetFile           | searchindex.js       |         256 |        3657 |       4878 |     133.42% |   0.02 |   0.02 |
| FernetFile           | library.pdf          |         256 |       11477 |      15311 |     133.41% |   0.05 |   0.05 |
| NaclFile             | download.html        |         256 |          11 |         12 |     102.23% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |         256 |        1929 |       1930 |     100.06% |   0.01 |   0.01 |
| NaclFile             | searchindex.js       |         256 |        3657 |       3659 |     100.06% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |         256 |       11477 |      11483 |     100.05% |   0.04 |   0.03 |
| AesFile              | download.html        |         256 |          11 |         12 |     101.53% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |         256 |        1929 |       1930 |     100.04% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |         256 |        3657 |       3658 |     100.04% |   0.01 |   0.01 |
| AesFile              | library.pdf          |         256 |       11477 |      11481 |     100.03% |   0.03 |   0.03 |
| TinkFile             | download.html        |         256 |          11 |         12 |     101.56% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |         256 |        1929 |       1930 |     100.04% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |         256 |        3657 |       3658 |     100.04% |   0.01 |   0.01 |
| TinkFile             | library.pdf          |         256 |       11477 |      11481 |     100.04% |   0.02 |   0.02 |
| Bz2FernetFile        | download.html        |         256 |          11 |          5 |      41.07% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |         256 |        1929 |        233 |      12.10% |   0.18 |   0.05 |
| Bz2FernetFile        | searchindex.js       |         256 |        3657 |        867 |      23.70% |   0.25 |   0.11 |
| Bz2FernetFile        | library.pdf          |         256 |       11477 |      15017 |     130.85% |   1.33 |   1.76 |
| LzmaFernetFile       | download.html        |         256 |          11 |          4 |      37.98% |   0.01 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |         256 |        1929 |        239 |      12.40% |   0.40 |   0.02 |
| LzmaFernetFile       | searchindex.js       |         256 |        3657 |        825 |      22.56% |   1.46 |   0.05 |
| LzmaFernetFile       | library.pdf          |         256 |       11477 |      14878 |     129.64% |   3.93 |   1.48 |
| ZstdFernetFile       | download.html        |         256 |          11 |          5 |      40.73% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |         256 |        1929 |        354 |      18.34% |   0.01 |   0.01 |
| ZstdFernetFile       | searchindex.js       |         256 |        3657 |       1172 |      32.06% |   0.03 |   0.02 |
| ZstdFernetFile       | library.pdf          |         256 |       11477 |      14934 |     130.12% |   0.09 |   0.81 |
| ZstdNaclFile         | download.html        |         256 |          11 |          3 |      30.26% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |         256 |        1929 |        265 |      13.75% |   0.02 |   0.01 |
| ZstdNaclFile         | searchindex.js       |         256 |        3657 |        879 |      24.04% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |         256 |       11477 |      11200 |      97.59% |   0.11 |   0.86 |
| ZstdAesFile          | download.html        |         256 |          11 |          3 |      29.56% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |         256 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdAesFile          | searchindex.js       |         256 |        3657 |        879 |      24.03% |   0.04 |   0.02 |
| ZstdAesFile          | library.pdf          |         256 |       11477 |      11198 |      97.57% |   0.10 |   0.81 |
| ZstdTinkFile         | download.html        |         256 |          11 |          3 |      29.59% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |         256 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdTinkFile         | searchindex.js       |         256 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |         256 |       11477 |      11198 |      97.57% |   0.10 |   0.83 |
| DummyFile            | download.html        |        1024 |          11 |         11 |     101.00% |   0.00 |   0.00 |
| DummyFile            | genindex-all.html    |        1024 |        1929 |       1929 |     100.01% |   0.01 |   0.00 |
| DummyFile            | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.01 |   0.00 |
| DummyFile            | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.03 |   0.01 |
| FernetFile           | download.html        |        1024 |          11 |         16 |     136.68% |   0.01 |   0.01 |
| FernetFile           | genindex-all.html    |        1024 |        1929 |       2572 |     133.36% |   0.02 |   0.01 |
| FernetFile           | searchindex.js       |        1024 |        3657 |       4876 |     133.36% |   0.03 |   0.03 |
| FernetFile           | library.pdf          |        1024 |       11477 |      15305 |     133.35% |   0.07 |   0.06 |
| NaclFile             | download.html        |        1024 |          11 |         12 |     102.23% |   0.01 |   0.01 |
| NaclFile             | genindex-all.html    |        1024 |        1929 |       1929 |     100.02% |   0.02 |   0.01 |
| NaclFile             | searchindex.js       |        1024 |        3657 |       3657 |     100.02% |   0.02 |   0.02 |
| NaclFile             | library.pdf          |        1024 |       11477 |      11479 |     100.01% |   0.06 |   0.05 |
| AesFile              | download.html        |        1024 |          11 |         12 |     101.53% |   0.01 |   0.01 |
| AesFile              | genindex-all.html    |        1024 |        1929 |       1929 |     100.01% |   0.01 |   0.01 |
| AesFile              | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.03 |   0.01 |
| AesFile              | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.05 |   0.05 |
| TinkFile             | download.html        |        1024 |          11 |         12 |     101.56% |   0.01 |   0.01 |
| TinkFile             | genindex-all.html    |        1024 |        1929 |       1929 |     100.01% |   0.01 |   0.01 |
| TinkFile             | searchindex.js       |        1024 |        3657 |       3657 |     100.01% |   0.03 |   0.02 |
| TinkFile             | library.pdf          |        1024 |       11477 |      11478 |     100.01% |   0.04 |   0.03 |
| Bz2FernetFile        | download.html        |        1024 |          11 |          5 |      41.07% |   0.01 |   0.01 |
| Bz2FernetFile        | genindex-all.html    |        1024 |        1929 |        233 |      12.10% |   0.17 |   0.05 |
| Bz2FernetFile        | searchindex.js       |        1024 |        3657 |        866 |      23.69% |   0.25 |   0.12 |
| Bz2FernetFile        | library.pdf          |        1024 |       11477 |      15011 |     130.79% |   1.45 |   1.77 |
| LzmaFernetFile       | download.html        |        1024 |          11 |          4 |      37.98% |   0.02 |   0.01 |
| LzmaFernetFile       | genindex-all.html    |        1024 |        1929 |        239 |      12.40% |   0.42 |   0.02 |
| LzmaFernetFile       | searchindex.js       |        1024 |        3657 |        825 |      22.55% |   1.36 |   0.05 |
| LzmaFernetFile       | library.pdf          |        1024 |       11477 |      14872 |     129.58% |   3.99 |   1.48 |
| ZstdFernetFile       | download.html        |        1024 |          11 |          5 |      40.73% |   0.01 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |        1024 |        1929 |        353 |      18.33% |   0.02 |   0.01 |
| ZstdFernetFile       | searchindex.js       |        1024 |        3657 |       1172 |      32.04% |   0.05 |   0.03 |
| ZstdFernetFile       | library.pdf          |        1024 |       11477 |      14928 |     130.07% |   0.16 |   0.84 |
| ZstdNaclFile         | download.html        |        1024 |          11 |          3 |      30.26% |   0.01 |   0.01 |
| ZstdNaclFile         | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.01 |   0.01 |
| ZstdNaclFile         | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdNaclFile         | library.pdf          |        1024 |       11477 |      11196 |      97.55% |   0.10 |   0.87 |
| ZstdAesFile          | download.html        |        1024 |          11 |          3 |      29.56% |   0.01 |   0.01 |
| ZstdAesFile          | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.02 |   0.01 |
| ZstdAesFile          | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdAesFile          | library.pdf          |        1024 |       11477 |      11195 |      97.54% |   0.09 |   0.86 |
| ZstdTinkFile         | download.html        |        1024 |          11 |          3 |      29.59% |   0.01 |   0.01 |
| ZstdTinkFile         | genindex-all.html    |        1024 |        1929 |        265 |      13.74% |   0.02 |   0.01 |
| ZstdTinkFile         | searchindex.js       |        1024 |        3657 |        879 |      24.03% |   0.03 |   0.02 |
| ZstdTinkFile         | library.pdf          |        1024 |       11477 |      11195 |      97.54% |   0.08 |   0.87 |
| TarBz2FernetFile     | html,js and pdf      |          16 |       17074 |      16272 |      95.30% |   1.69 |   2.38 |
| TarBz2FernetFile     | html,js and pdf      |         256 |       17074 |      16136 |      94.51% |   2.02 |   2.25 |
| TarBz2FernetFile     | html,js and pdf      |        1024 |       17074 |      16128 |      94.46% |   1.72 |   2.00 |
| TarZstdNaclFile      | html,js and pdf      |          16 |       17074 |      12445 |      72.89% |   0.17 |   1.12 |
| TarZstdNaclFile      | html,js and pdf      |         256 |       17074 |      12350 |      72.33% |   0.14 |   1.04 |
| TarZstdNaclFile      | html,js and pdf      |        1024 |       17074 |      12345 |      72.30% |   0.12 |   1.00 |
| TarZstdAesFile       | html,js and pdf      |          16 |       17074 |      12413 |      72.70% |   0.21 |   1.16 |
| TarZstdAesFile       | html,js and pdf      |         256 |       17074 |      12348 |      72.32% |   0.14 |   1.04 |
| TarZstdAesFile       | html,js and pdf      |        1024 |       17074 |      12345 |      72.30% |   0.13 |   1.01 |
| TarZstdTinkFile      | html,js and pdf      |          16 |       17074 |      12361 |      72.40% |   0.21 |   1.24 |
| TarZstdTinkFile      | html,js and pdf      |         256 |       17074 |      12361 |      72.40% |   0.17 |   1.15 |
| TarZstdTinkFile      | html,js and pdf      |        1024 |       17074 |      12361 |      72.40% |   0.15 |   1.11 |
| TarZstdFernetFile    | html,js and pdf      |          16 |       17074 |      16610 |      97.29% |   0.24 |   1.13 |
| TarZstdFernetFile    | html,js and pdf      |         256 |       17074 |      16468 |      96.45% |   0.17 |   1.11 |
| TarZstdFernetFile    | html,js and pdf      |        1024 |       17074 |      16460 |      96.41% |   0.17 |   1.12 |
| TarLzmaFernetFile    | html,js and pdf      |          16 |       17074 |      16068 |      94.11% |   5.91 |   1.81 |
| TarLzmaFernetFile    | html,js and pdf      |         256 |       17074 |      15927 |      93.28% |   6.10 |   1.97 |
| TarLzmaFernetFile    | html,js and pdf      |        1024 |       17074 |      15920 |      93.24% |   6.61 |   1.70 |
| TarFile              | html,js and pdf      |           0 |       17074 |      17090 |     100.10% |   0.02 |   0.02 |


# Benchmarks ZstdFernetFile

Tests with different compression level and workers

| Class                | Data                 | Lvl | Wrks |  Orig size  | Crypt size |  Comp ratio | WTime  | Rtime  |
|:---------------------|:---------------------|----:|-----:|------------:|-----------:|------------:|-------:|-------:|
| ZstdFernetFile       | genindex-all.html    |   9 |    2 |        1929 |        281 |      14.57% |   0.05 |   0.02 |
| ZstdFernetFile       | genindex-all.html    |   9 |    8 |        1929 |        281 |      14.57% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |   9 |   12 |        1929 |        281 |      14.57% |   0.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    2 |        1929 |        236 |      12.23% |   0.93 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |    8 |        1929 |        236 |      12.23% |   1.04 |   0.01 |
| ZstdFernetFile       | genindex-all.html    |  19 |   12 |        1929 |        236 |      12.23% |   0.86 |   0.01 |
| ZstdFernetFile       | searchindex.js       |   9 |    2 |        3657 |        982 |      26.85% |   0.11 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |    8 |        3657 |        982 |      26.85% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |   9 |   12 |        3657 |        982 |      26.85% |   0.09 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    2 |        3657 |        869 |      23.75% |   1.49 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |    8 |        3657 |        869 |      23.75% |   1.50 |   0.02 |
| ZstdFernetFile       | searchindex.js       |  19 |   12 |        3657 |        869 |      23.75% |   1.66 |   0.02 |
| ZstdFernetFile       | library.pdf          |   9 |    2 |       11477 |      14842 |     129.32% |   0.26 |   0.89 |
| ZstdFernetFile       | library.pdf          |   9 |    8 |       11477 |      14842 |     129.32% |   0.24 |   0.91 |
| ZstdFernetFile       | library.pdf          |   9 |   12 |       11477 |      14842 |     129.32% |   0.25 |   0.90 |
| ZstdFernetFile       | library.pdf          |  19 |    2 |       11477 |      14797 |     128.93% |   2.52 |   0.91 |
| ZstdFernetFile       | library.pdf          |  19 |    8 |       11477 |      14797 |     128.93% |   2.77 |   0.95 |
| ZstdFernetFile       | library.pdf          |  19 |   12 |       11477 |      14797 |     128.93% |   2.69 |   0.89 |
