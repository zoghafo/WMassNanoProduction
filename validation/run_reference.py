#!/usr/bin/env python3
"""Run the plotting jobs of the submission scripts on a few events, to compare the code before and after each step of
the restructuring (compare_outputs.py).

The jobs are those of Histograms.sh (37), SigmaEffNew.sh (1), EnhancementFactorComparison.sh (2) and the variance method
commands of the README (3), plus the Data / MC plots of the DiMuon_* variables (2), with --maxevents instead of the full
samples. Each job runs in its own folder <out>/jobs/<job>/ with its own copy of the code, so that the jobs do not see
each other's outputs or quantile map cache (QuantileMapCache/ next to the code) and nothing is written to the repo.

Usage:
    python3 validation/run_reference.py --out /work/zoghafoo/WMassRestructure/reference --slurm   # on Slurm
    python3 validation/run_reference.py --out /work/zoghafoo/WMassRestructure/reference           # here, 10 at a time
    python3 validation/run_reference.py --out <dir> --only SigmaEffNew EFComparison_IP   # some jobs only
    python3 validation/run_reference.py --out <dir> --slurm --exclude t3wn85,t3wn86      # not on these nodes
"""
import argparse
import concurrent.futures
import fnmatch
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VARS = ["PFCands_Ht", "PFCands_InvariantMass", "nPFCands", "PFCands_Pt2sum", "PFCands_Psum", "PFCands_P2sum"]
# no DiMuon_P: a TLorentzVector in the selected-event files, which Histo1D cannot fill (the job crashes)
DIMUON_VARS = ["DiMuon_Mass", "DiMuon_Pt", "DiMuon_xmaxll", "DiMuon_xminll"]
KIN_FILTERS = ["pt", "mass", "Ht", "rapidity"]
PT_CUTS = ["None", "4"]
AXES = ["raw", "quantile", "IP"]
MZ_OPTIONS = [("", []), ("_MZFilters", ["--mz-filters"])]


def Jobs():
    # {job name: arguments of NanoAOD_Plotting.py}, longest jobs first
    jobs = {}
    # SigmaEffNew.sh
    jobs["SigmaEffNew"] = ["--mode", "sigmaeffnew",
                           "--sigmaeff-plots", "perobservable", "allobservables", "localperobservable", "localallobservables",
                           "--vars", *VARS, "--x-axes", "mass", "rapidity", "pt",
                           "--second-slices", "none", "mass", "rapidity", "pt",
                           "--kin-filter", *KIN_FILTERS, "--pt-cuts", *PT_CUTS]
    # EnhancementFactorComparison.sh
    for axis in ["raw", "IP"]:
        jobs[f"EFComparison_{axis}"] = ["--mode", "efcomparison", "--axis", axis, "--vars", *VARS,
                                        "--kin-filter", *KIN_FILTERS, "--pt-cuts", *PT_CUTS]
    # variance method, README section 5
    variance = ["--mode", "variancemethod", "--vars", *VARS, "--kin-filter", *KIN_FILTERS, "--pt-cuts", *PT_CUTS]
    jobs["RapVar"] = variance
    jobs["RapVarIP"] = variance + ["--axis", "IP"]
    jobs["RapVarIPAll"] = variance + ["--axis", "IP", "--variance-plots", "allobservables"]
    # Histograms.sh
    common = ["--output-suffix", "_WithBackground", "--yscale", "linear", "log"]
    jobs["Histograms_EFvsIP"] = ["--mode", "histograms", "--vars", *VARS, "--kin-filter", *KIN_FILTERS, "--ef-vs-ip", *common]
    for mz_tag, mz_args in MZ_OPTIONS:
        for axis in AXES:
            jobs[f"Histograms_OnePlot_{axis}{mz_tag}"] = ["--mode", "histograms", "--vars", *VARS, "--kin-filter", *KIN_FILTERS,
                                                          "--oneplot", *mz_args, "--ratio", "DYMinBias", "--axis", axis, *common]
        for kin in [None] + KIN_FILTERS:
            kin_args = ["--kin-filter", kin] if kin else []
            for axis in AXES:
                jobs[f"Histograms_{kin or 'NoSlice'}_{axis}{mz_tag}"] = ["--mode", "histograms", "--vars", *VARS, *kin_args,
                                                                         *mz_args, "--ratio", "both", "--axis", axis, *common]
        # Data / MC of the dimuon variables (PlotDataMCCMS), not in Histograms.sh
        jobs[f"Histograms_DiMuon{mz_tag}"] = ["--mode", "histograms", "--vars", *DIMUON_VARS, *mz_args, "--ratio", "DataMC",
                                              "--axis", "raw", "--output-suffix", "_WithBackground"]
    return jobs


def CopyCode(code_dir, job_dir):
    # the Python files of the top folder and the YAML configuration (configs/analysis/, from step 3 on)
    for name in os.listdir(code_dir):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(code_dir, name), job_dir)
    configs = os.path.join(code_dir, "configs", "analysis")
    if os.path.isdir(configs):
        shutil.copytree(configs, os.path.join(job_dir, "configs", "analysis"))


def GitCommit(code_dir):
    try:
        commit = subprocess.run(["git", "-C", code_dir, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", code_dir, "status", "--porcelain", "--untracked-files=no", "--", ":(glob)*.py", "configs/analysis"],
                               capture_output=True, text=True).stdout.strip()
        return commit + ("+uncommitted changes" if dirty else "")
    except OSError:
        return "unknown"


def PrepareJob(name, args, out, code_dir, maxevents):
    # a fresh job folder with a copy of the code and job.sh, which runs the job and writes log.txt and job.json
    job_dir = os.path.join(out, "jobs", name)
    shutil.rmtree(job_dir, ignore_errors=True)
    os.makedirs(os.path.join(job_dir, "scratch", "tmp"))
    CopyCode(code_dir, job_dir)
    command = " ".join(shlex.quote(a) for a in [sys.executable, "NanoAOD_Plotting.py", *args, "--maxevents", str(maxevents)])
    # SCRATCH_DIR: the event count files; SOURCE_DATE_EPOCH: no creation date in the matplotlib PDFs; PYTHONHASHSEED:
    # the same order of sets of strings in every run
    script = f"""#!/bin/bash
# job {name} of validation/run_reference.py
cd {shlex.quote(job_dir)} || exit 1
export SCRATCH_DIR={shlex.quote(os.path.join(job_dir, "scratch"))} SOURCE_DATE_EPOCH=0 PYTHONHASHSEED=0 MPLBACKEND=Agg
start=$(date +%s)
{command} > log.txt 2>&1
code=$?
printf '{{"name": "%s", "exit_code": %d, "seconds": %d, "host": "%s", "slurm_job_id": "%s"}}\\n' \\
    {shlex.quote(name)} "$code" "$(( $(date +%s) - start ))" "$(hostname)" "${{SLURM_JOB_ID:-}}" > job.json
exit $code
"""
    with open(os.path.join(job_dir, "job.sh"), "w") as f:
        f.write(script)
    return job_dir


def RunLocal(name, job_dir):
    start = time.time()
    exit_code = subprocess.run(["bash", "job.sh"], cwd=job_dir).returncode
    return name, exit_code, time.time() - start


def Submit(name, job_dir, label, partition, mem, time_limit, exclude=None):
    # one Slurm job (1 CPU: --maxevents runs single-threaded); the environment of this shell (LCG view) is passed on
    result = subprocess.run(["sbatch", "--parsable", f"--job-name=ref_{label}_{name}", f"--partition={partition}",
                             f"--mem={mem}", f"--time={time_limit}", "--cpus-per-task=1",
                             *([f"--exclude={exclude}"] if exclude else []),
                             f"--output={os.path.join(job_dir, 'slurm.txt')}", os.path.join(job_dir, "job.sh")],
                            capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"sbatch failed for {name}: {result.stderr.strip()}")
    return result.stdout.strip().split(";")[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="output folder of this run (outside the repo)")
    parser.add_argument("--code-dir", default=REPO, help="folder with NanoAOD_Plotting.py (default: this repo)")
    parser.add_argument("--maxevents", type=int, default=10000, help="events per sample (default: 10000)")
    parser.add_argument("--parallel", type=int, default=10, help="jobs at the same time (default: 10)")
    parser.add_argument("--only", nargs="+", default=None, help="job names or patterns (e.g. 'Histograms_*'); default: all")
    parser.add_argument("--list", action="store_true", help="only list the jobs")
    parser.add_argument("--slurm", action="store_true", help="submit each job to Slurm instead of running it here")
    parser.add_argument("--partition", default="short", help="Slurm partition (default: short, 1 h)")
    parser.add_argument("--mem", default="8G", help="memory per Slurm job (default: 8G)")
    parser.add_argument("--time", default="00:50:00", help="time limit per Slurm job (default: 00:50:00)")
    parser.add_argument("--exclude", default=None, help="Slurm nodes not to use, e.g. t3wn85,t3wn86 (nodes too slow to "
                                                         "read the input files)")
    args = parser.parse_args()

    jobs = Jobs()
    if args.only:
        jobs = {name: a for name, a in jobs.items() if any(fnmatch.fnmatch(name, p) for p in args.only)}
    if args.list:
        for name, a in jobs.items():
            print(f"{name}: {' '.join(a)}")
        return
    out = os.path.abspath(args.out)
    if out.startswith(REPO + os.sep):
        sys.exit(f"--out {out} is inside the repo: choose a folder outside it")
    os.makedirs(out, exist_ok=True)
    # run.json: one entry per call (a later call with --only resubmits some jobs into the same folder)
    run_file = os.path.join(out, "run.json")
    runs = []
    if os.path.exists(run_file):
        with open(run_file) as f:
            runs = json.load(f)
        runs = runs if isinstance(runs, list) else [runs]
    runs.append({"code_dir": os.path.abspath(args.code_dir), "commit": GitCommit(args.code_dir), "maxevents": args.maxevents,
                 "jobs": list(jobs), "date": time.strftime("%Y-%m-%d %H:%M:%S")})
    with open(run_file, "w") as f:
        json.dump(runs, f, indent=1)

    job_dirs = {name: PrepareJob(name, a, out, args.code_dir, args.maxevents) for name, a in jobs.items()}
    if args.slurm:
        label = os.path.basename(out)
        ids = {name: Submit(name, job_dir, label, args.partition, args.mem, args.time, args.exclude) for name, job_dir in job_dirs.items()}
        with open(os.path.join(out, "slurm_jobs.txt"), "a") as f:
            f.writelines(f"{job_id} {name}\n" for name, job_id in ids.items())
        print(f"{len(ids)} jobs submitted to the {args.partition} partition ({args.maxevents} events), outputs in {out}/jobs/,"
              f" job ids in {out}/slurm_jobs.txt")
        return

    print(f"{len(jobs)} jobs, {args.parallel} at a time, {args.maxevents} events, outputs in {out}/jobs/")
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = [pool.submit(RunLocal, name, job_dir) for name, job_dir in job_dirs.items()]
        for future in concurrent.futures.as_completed(futures):
            name, exit_code, seconds = future.result()
            print(f"{'ok    ' if exit_code == 0 else 'FAILED'} {name} ({seconds:.0f} s)", flush=True)
            if exit_code != 0:
                failed.append(name)
    print(f"\n{len(jobs) - len(failed)} of {len(jobs)} jobs ok" + (f", failed: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
