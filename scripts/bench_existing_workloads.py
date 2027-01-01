#!/usr/bin/env python3
"""Benchmark the standard compiler driver on three existing example entrypoints.

Use the exact example definitions with narrower imports to avoid building the
entire umbrella library. The executable compiler pipeline is not modified.
The Lean interpreter executes compileEntrypoint; this is not a CLI wall-time
or LiteSVM compute-unit benchmark.
"""
import argparse
import hashlib
import json
import os
import statistics
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKLOADS = [("Noop", "noop"), ("HashCheck", "hashcheck"),
             ("JoinPerfRegression", "joinperf")]
BENCH = r'''
import LeanSVM.Compiler.Driver
import WorkloadInputs
open Lean Lean.Elab.Command LeanSVM.Compiler

#eval show CommandElabM Unit from do
  let env ← getEnv
  for (name,stem) in [(``Examples.Noop.entrypoint,"noop"),
      (``Examples.HashCheck.entrypoint,"hashcheck"),
      (``Examples.JoinPerfRegression.entrypoint,"joinperf")] do
    let mut expected : Option ByteArray := none
    for _ in List.range RUN_COUNT do
      let s ← IO.monoNanosNow
      let res ← match compileEntrypoint env name with
        | .ok r => pure r
        | .error e => throwError e
      let e ← IO.monoNanosNow
      if let some prior := expected then
        unless res.elfBytes == prior do throwError "nondeterministic ELF output"
      else
        expected := some res.elfBytes
        IO.FS.writeBinFile (OUTPUT_DIR ++ "/" ++ stem ++ ".so") res.elfBytes
      IO.println s!"{stem},{(e-s).toFloat/1000000.0},{res.elfSize},{res.insnCount},{res.rodataBytes}"
'''


def lake_run(*args):
    return subprocess.check_output(["lake", "env", *args], cwd=REPO, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    if not args.skip_build:
        subprocess.run(["lake", "build", "LeanSVM.Compiler.Driver", "LeanSVM.Input",
                        "LeanSVM.Math"], cwd=REPO, check=True)

    lean = lake_run("which", "lean")
    lean_path = lake_run("printenv", "LEAN_PATH")
    lean_src_path = lake_run("printenv", "LEAN_SRC_PATH")
    with tempfile.TemporaryDirectory(prefix="LeanSVMWorkloadBench_", dir=REPO) as tmp:
        work = Path(tmp)
        env = dict(os.environ, LEAN_PATH=os.pathsep.join([str(work), lean_path]),
                   LEAN_SRC_PATH=lean_src_path)
        inputs = ["import LeanSVM.Input\nimport LeanSVM.Math\n"]
        for example, _ in WORKLOADS:
            text = (REPO / "Examples" / f"{example}.lean").read_text(encoding="utf-8")
            if "import LeanSVM\n" not in text:
                raise RuntimeError(f"unexpected imports in {example}")
            inputs.append(text.replace("import LeanSVM\n", "", 1))
        (work / "WorkloadInputs.lean").write_text("\n".join(inputs), encoding="utf-8")
        bench = BENCH.replace("RUN_COUNT", str(args.runs)).replace("OUTPUT_DIR", json.dumps(str(work)))
        (work / "WorkloadCompileBench.lean").write_text(bench, encoding="utf-8")
        subprocess.run([lean, "-DwarningAsError=true", "-o", str(work / "WorkloadInputs.olean"),
                        str(work / "WorkloadInputs.lean")], cwd=REPO, env=env, check=True)
        result = subprocess.run([lean, "-DwarningAsError=true", str(work / "WorkloadCompileBench.lean")],
                                cwd=REPO, env=env, check=True, capture_output=True, text=True)
        print("workload,ms,elf_bytes,instructions,rodata_bytes")
        print(result.stdout.strip())
        for _, stem in WORKLOADS:
            rows = [line.split(",") for line in result.stdout.splitlines()
                    if line.startswith(stem + ",")]
            if len(rows) != args.runs:
                raise RuntimeError(f"expected {args.runs} samples for {stem}")
            digest = hashlib.sha256((work / f"{stem}.so").read_bytes()).hexdigest()
            print(f"{stem}: median={statistics.median(float(r[1]) for r in rows):.3f} ms; sha256={digest}")


if __name__ == "__main__":
    main()
