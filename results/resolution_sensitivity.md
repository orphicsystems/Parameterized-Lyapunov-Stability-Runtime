# Resolution factor sensitivity

Dimensions: 2, 3, 4, 6, 8, 12, 16, 24. NumPy 2.5.3, Python 3.13.12, x86_64, linear algebra: {'blas': 'scipy-openblas 0.3.34.106.0', 'lapack': 'scipy-openblas 0.3.34.106.0'}.

`p(n) = n**2` is a conservative model of the LAPACK symmetric
eigensolver's backward error, not a theorem. The supported claim is
"no false certification in this population, at these dimensions, in
this environment" -- not that factor 1.0 is universally sufficient.

Ground truth is exact rational LDL^T on the same float `A` and `P`,
so `false_certify` counts decreases the instrument certified that are
provably not negative definite, and `over_refuse` counts real
decreases it refused. `tightest_certified_ratio` is the smallest
`|max eig(M)|` that still certified, in multiples of the derived
bound at factor 1.

| population | factor | draws | truly ND | false certify | over-refuse | rate | tightest certified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| boundary | 1 | 2000 | 974 | 0 | 555 | 0.570 | 1.02x |
| boundary | 2 | 2000 | 974 | 0 | 641 | 0.658 | 2.02x |
| boundary | 4 | 2000 | 974 | 0 | 724 | 0.743 | 4.01x |
| boundary | 8 | 2000 | 974 | 0 | 810 | 0.832 | 8.07x |
| boundary | 16 | 2000 | 974 | 0 | 910 | 0.934 | 16x |
| ordinary | 1 | 2000 | 2000 | 0 | 0 | 0.000 | 4.29e+08x |
| ordinary | 2 | 2000 | 2000 | 0 | 0 | 0.000 | 4.29e+08x |
| ordinary | 4 | 2000 | 2000 | 0 | 0 | 0.000 | 4.29e+08x |
| ordinary | 8 | 2000 | 2000 | 0 | 0 | 0.000 | 4.29e+08x |
| ordinary | 16 | 2000 | 2000 | 0 | 0 | 0.000 | 4.29e+08x |
