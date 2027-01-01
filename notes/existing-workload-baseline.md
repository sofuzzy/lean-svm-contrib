# Existing compiler workloads: exploratory baseline

Baseline: PR [#317](https://github.com/aeyakovenko/lean-svm/pull/317), commit
`cd16c27845e2b51f1f6102c501a734f3d185e761` (tree
`da7dc89e8cebe5cab3ffa6eb2e9bca40e9a157d7`), Lean 4.36.0 on Linux.
This is a benchmark of the standard compiler driver, not a comparison with
upstream main before #317.

## Reproduce

From the repository root with the pinned Lean toolchain available:

```sh
python3 scripts/bench_existing_workloads.py --runs 3
```

After building the dependencies, use `--skip-build` for subsequent runs.
The script builds only the driver, input and math modules. It copies the
unchanged example definitions into a temporary Lean module, replacing just
the umbrella `import LeanSVM` with the input and math imports. It calls the
standard `compileEntrypoint` driver inside Lean's interpreter (including
its ordinary validation), verifies that repeated emitted ELF bytes match,
and prints compile times, ELF sizes, static instruction counts, rodata sizes
and SHA-256 digests. Temporary files are removed on exit.

The initial exploratory run used the same definitions and procedure in
standalone Lean files; the packaged reproduction script was subsequently
validated with one run per workload and matched all three ELF hashes.

## Initial observations

Three runs per workload, milliseconds; median shown. The time covers the
compileEntrypoint call, not import elaboration or a native CLI invocation.

| Example | Run 1 | Run 2 | Run 3 | Median | ELF bytes | Static instructions | Rodata bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Noop | 778.292 | 599.597 | 522.398 | 599.597 | 352 | 2 | 0 |
| HashCheck | 2396.118 | 2680.454 | 2783.775 | 2680.454 | 1376 | 109 | 25 |
| JoinPerfRegression | 10881.622 | 10653.702 | 12022.443 | 10881.622 | 5208 | 609 | 0 |

All runs compiled successfully, producing identical ELF bytes within
each workload. SHA-256:

- Noop: `f513564e52df555cfdace9173451cb44471d54972c413fc4f4845d92ea2b9230`
- HashCheck: `2f9be455bd1d2dfc2c90c01fa99c3e6a4c4d25dae2f526187afe4d48171c31`
- JoinPerfRegression: `4b831d1b207aa0e8d43f92161dd7e5d37613218a96f75a357206ac9f9cce292e`

## Exploratory optimization candidates

Neither prototype is included in this branch.

- Avoid optimizer trace collection: five alternating interpreter samples.
  Median milliseconds (existing → prototype): HashCheck 37.342 → 39.326,
  JoinPerfRegression 389.106 → 393.634. The optimized IR representations
  matched on both inputs, but this was not an improvement.
- Use a worklist for one dead-code-analysis closure: median milliseconds
  HashCheck 3.072 → 1.807; JoinPerfRegression 7.451 → 5.669. The used-register
  sets matched on these inputs. No general equivalence proof or complete
  pipeline integration was attempted. The absolute savings are too small
  to establish a meaningful end-to-end improvement.

## Scope and limitations

These are preliminary interpreter timings on one Linux environment, not a
controlled native benchmark. They do not establish a whole-application
speedup, proof of semantic equivalence, comparisons to upstream main,
Solana execution cost, or on-chain compute units. No certified pipeline,
LiteSVM execution, or full repository build was performed. The 25 bytes of
HashCheck rodata do not exercise a large constant table. No new compiler
optimization or upstream pull request is proposed by this report.
