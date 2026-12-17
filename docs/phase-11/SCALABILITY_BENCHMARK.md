# VDRD scalability benchmark

The [benchmark runner](../../scripts/benchmark_vdrd.py) measures the pure comparison algorithm with prebuilt typed requirement sets. It includes policy validation, ID and fact indexing, stable sorting, classification and response-object construction. Git, extraction, HTTP, JSON response encoding and fixture construction are outside the timing.

From `backend/` in the approved Python 3.12 environment:

```text
python -B -c "import runpy; runpy.run_path('../scripts/benchmark_vdrd.py', run_name='__main__')"
```

Each scenario runs one warm-up followed by five timed repetitions using `perf_counter`. Min and max describe variability without estimating a tail percentile from five samples. One separate pass with `tracemalloc` records peak traced Python allocations made during comparison. Prepared inputs, prior allocations and non-Python process memory are outside this measurement. The runner limits repetitions to 3–9 and verifies the exact output distribution. All determinate scenarios have one-quarter additions, one-quarter removals and one-quarter modifications relative to the per-side size. Half that size is unchanged. In the separate uncertainty scenario, unknown target CLI applicability prevents 250 removals and leaves 250 aligned comparisons unresolved.

Observed on native Windows AMD64, CPython 3.12.10, Intel Core i5-12450H, 12 logical processors. This run followed completion of the regression suite.

| Scenario | Base | Target | Two-sided IDs | A / R / M / U / unresolved | Median ms | Min–max ms | Peak traced bytes |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| determinate | 100 | 100 | 75 | 25 / 25 / 25 / 50 / 0 | 5.717 | 4.857–7.888 | 339,288 |
| determinate | 1,000 | 1,000 | 750 | 250 / 250 / 250 / 500 / 0 | 78.901 | 55.373–95.639 | 3,501,440 |
| determinate | 10,000 | 10,000 | 7,500 | 2,500 / 2,500 / 2,500 / 5,000 / 0 | 665.111 | 533.242–916.770 | 35,029,248 |
| uncertainty | 1,000 | 1,000 | 750 | 250 / 0 / 0 / 500 / 500 | 58.191 | 54.935–90.922 | 3,363,344 |

Two-sided IDs include unresolved pairs. The end-to-end Git and HTTP measurements are reported separately. No baseline with an equivalent workload was measured, and these synthetic figures do not estimate real-world accuracy or relative performance. [Loopback demonstration](TEST_RESULTS.md#loopback-demonstration) · [Complexity assumptions](VDRD_FORMAL_SPECIFICATION.md#complexity)
