#!/usr/bin/env python3
"""Check of make_histos.py and make_enhancement.py against the plotting code before the restructuring: jobs on Slurm,
then compare_histos.py (make_histos.py) or compare_enhancement.py (make_enhancement.py).

Capture jobs: NanoAOD_Plotting.py with the arguments of reference jobs (run_reference.py), run by capture_histograms.py,
which keeps every histogram they fill:
    Capture_OnePlot_raw, Capture_OnePlot_raw_MZFilters   the observables of the DY (data, MC, backgrounds) in each
                                                         slice, without and with the mZ filters, and of MinBias
    Capture_DiMuon                                       the DiMuon_* distributions with the mZ filters
    Capture_RapVar                                       the sums of the variance method in its 138 DY selections
    Capture_SigmaEffNew                                  per DY selection of SigmaEffNew() (406) the DY events
                                                         against b~, MinBias against b~, its b~ maps and sigma_eff
    Capture_EFvsIP                                       --ef-vs-ip: the DY and MinBias against b~, without and
                                                         with the mZ filters
    Capture_OnePlot_quantile, ..._MZFilters              --oneplot on the quantile axis
make_histos jobs: make_histos.py for the four main samples (one job each) and the backgrounds (one job), on the same
events, into <out>/histos/.

Usage:
    python3 validation/run_histos_check.py --out /work/zoghafoo/WMassRestructure/step6 --slurm
    python3 validation/compare_histos.py /work/zoghafoo/WMassRestructure/step6
    # step 7 (make_enhancement.py):
    python3 validation/run_histos_check.py --out /work/zoghafoo/WMassRestructure/step7 --slurm \
        --only 'MakeHistos_*' Capture_SigmaEffNew Capture_EFvsIP 'Capture_OnePlot_quantile*'
    python3 validation/compare_enhancement.py /work/zoghafoo/WMassRestructure/step7
"""
import argparse
import fnmatch
import json
import os
import shlex
import shutil
import sys
import time

from run_reference import REPO, CopyCode, GitCommit, Jobs, Submit

CAPTURES = {"Capture_OnePlot_raw": "Histograms_OnePlot_raw", "Capture_OnePlot_raw_MZFilters": "Histograms_OnePlot_raw_MZFilters",
            "Capture_DiMuon": "Histograms_DiMuon", "Capture_RapVar": "RapVar", "Capture_SigmaEffNew": "SigmaEffNew",
            "Capture_EFvsIP": "Histograms_EFvsIP", "Capture_OnePlot_quantile": "Histograms_OnePlot_quantile",
            "Capture_OnePlot_quantile_MZFilters": "Histograms_OnePlot_quantile_MZFilters"}
MAKE_HISTOS = {"MakeHistos_data_DY": ["data_DY"], "MakeHistos_data_MB": ["data_MB"], "MakeHistos_MC_DY": ["MC_DY"],
               "MakeHistos_MC_MB": ["MC_MB"], "MakeHistos_backgrounds": ["backgrounds"]}


def PrepareJob(name, command, out, code_dir):
    # a fresh job folder with a copy of the code (and capture_histograms.py) and job.sh, as run_reference.py
    job_dir = os.path.join(out, "jobs", name)
    shutil.rmtree(job_dir, ignore_errors=True)
    os.makedirs(os.path.join(job_dir, "scratch", "tmp"))
    CopyCode(code_dir, job_dir)
    shutil.copy2(os.path.join(code_dir, "validation", "capture_histograms.py"), job_dir)
    command = " ".join(shlex.quote(a) for a in command)
    script = f"""#!/bin/bash
# job {name} of validation/run_histos_check.py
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="output folder of this check (outside the repo)")
    parser.add_argument("--code-dir", default=REPO, help="folder with the code (default: this repo)")
    parser.add_argument("--maxevents", type=int, default=10000, help="events per sample (default: 10000)")
    parser.add_argument("--only", nargs="+", default=None, help="job names or patterns; default: all")
    parser.add_argument("--list", action="store_true", help="only list the jobs")
    parser.add_argument("--slurm", action="store_true", help="submit the jobs to Slurm (without: only prepare them)")
    parser.add_argument("--partition", default="short")
    parser.add_argument("--mem", default="8G")
    parser.add_argument("--time", default="00:50:00")
    parser.add_argument("--exclude", default=None, help="Slurm nodes not to use")
    args = parser.parse_args()

    out = os.path.abspath(args.out)
    if out.startswith(REPO + os.sep):
        sys.exit(f"--out {out} is inside the repo: choose a folder outside it")
    reference = Jobs()
    commands = {name: [sys.executable, "capture_histograms.py", *reference[ref], "--maxevents", str(args.maxevents)]
                for name, ref in CAPTURES.items()}
    commands.update({name: [sys.executable, "make_histos.py", "--samples", *samples, "--maxevents", str(args.maxevents),
                            "--out", os.path.join(out, "histos")]
                     for name, samples in MAKE_HISTOS.items()})
    if args.only:
        commands = {name: c for name, c in commands.items() if any(fnmatch.fnmatch(name, p) for p in args.only)}
    if args.list:
        for name, c in commands.items():
            print(f"{name}: {' '.join(c[1:])}")
        return

    os.makedirs(out, exist_ok=True)
    run_file = os.path.join(out, "run.json")
    runs = json.load(open(run_file)) if os.path.exists(run_file) else []
    runs.append({"code_dir": os.path.abspath(args.code_dir), "commit": GitCommit(args.code_dir), "maxevents": args.maxevents,
                 "jobs": list(commands), "date": time.strftime("%Y-%m-%d %H:%M:%S")})
    with open(run_file, "w") as f:
        json.dump(runs, f, indent=1)
    job_dirs = {name: PrepareJob(name, c, out, args.code_dir) for name, c in commands.items()}
    if not args.slurm:
        print(f"{len(job_dirs)} jobs prepared in {out}/jobs/ (run each with bash job.sh, or submit with --slurm)")
        return
    label = os.path.basename(out)
    ids = {name: Submit(name, job_dir, label, args.partition, args.mem, args.time, args.exclude) for name, job_dir in job_dirs.items()}
    with open(os.path.join(out, "slurm_jobs.txt"), "a") as f:
        f.writelines(f"{job_id} {name}\n" for name, job_id in ids.items())
    print(f"{len(ids)} jobs submitted to the {args.partition} partition ({args.maxevents} events), outputs in {out}/jobs/, "
          f"histogram files in {out}/histos/, job ids in {out}/slurm_jobs.txt")


if __name__ == "__main__":
    main()
