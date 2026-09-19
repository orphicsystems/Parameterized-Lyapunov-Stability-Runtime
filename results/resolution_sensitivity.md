# Resolution factor sensitivity

Ground truth is exact rational LDL^T on the same float `A` and `P`,
so `false_certify` counts decreases the instrument certified that are
provably not negative definite, and `over_refuse` counts real
decreases it refused. `tightest_certified_ratio` is the smallest
`|max eig(M)|` that still certified, in multiples of the derived
bound at factor 1.

| population | factor | draws | truly ND | false certify | over-refuse | rate | tightest certified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| boundary | 1 | 2000 | 1000 | 0 | 520 | 0.520 | 1.01x |
| boundary | 2 | 2000 | 1000 | 0 | 612 | 0.612 | 2.04x |
| boundary | 4 | 2000 | 1000 | 0 | 711 | 0.711 | 4.04x |
| boundary | 8 | 2000 | 1000 | 0 | 813 | 0.813 | 8.09x |
| boundary | 16 | 2000 | 1000 | 0 | 897 | 0.897 | 16x |
| ordinary | 1 | 2000 | 2000 | 0 | 0 | 0.000 | 2.19e+10x |
| ordinary | 2 | 2000 | 2000 | 0 | 0 | 0.000 | 2.19e+10x |
| ordinary | 4 | 2000 | 2000 | 0 | 0 | 0.000 | 2.19e+10x |
| ordinary | 8 | 2000 | 2000 | 0 | 0 | 0.000 | 2.19e+10x |
| ordinary | 16 | 2000 | 2000 | 0 | 0 | 0.000 | 2.19e+10x |
