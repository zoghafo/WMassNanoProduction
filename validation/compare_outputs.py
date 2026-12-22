#!/usr/bin/env python3
"""Compare two runs of run_reference.py job by job: exit code, the files written (PDFs without their creation date and
file ID, quantile map cache files without their key, other files byte by byte) and the terminal output (log.txt, with
the job folder, timings and memory addresses masked).

Usage:
    python3 validation/compare_outputs.py /work/zoghafoo/WMassRestructure/reference /work/zoghafoo/WMassRestructure/<run>
    python3 validation/compare_outputs.py <A> <B> --only 'Histograms_*' --show 20   # some jobs, up to 20 log lines each
    python3 validation/compare_outputs.py <A> <B> --drop-args axes zoomxmax          # flags removed on purpose
Exit code 0 if every job is identical, 1 otherwise.
"""
import argparse
import difflib
import fnmatch
import json
import os
import re
import sys

SKIP_DIRS = {"__pycache__", "configurations"}        # copies of the code and the configuration
SKIP_FILES = {"log.txt", "job.json", "job.sh", "slurm.txt"}

ARGS_ENTRY = re.compile(r"^[{ ]'(\w+)': ")  # first line of an entry of the printed arguments

PDF_VOLATILE = [re.compile(rb"/(CreationDate|ModDate)\s*\(D:[^)]*\)"),
                re.compile(rb"/ID\s*\[\s*<[0-9A-Fa-f]*>\s*<[0-9A-Fa-f]*>\s*\]")]


def OutputFiles(job_dir):
    files = set()
    for root, dirs, names in os.walk(job_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            rel = os.path.relpath(os.path.join(root, name), job_dir)
            if rel in SKIP_FILES or (os.sep not in rel and name.endswith(".py")):
                continue
            files.add(rel)
    return files


def Content(path):
    with open(path, "rb") as f:
        data = f.read()
    if path.endswith(".pdf"):
        for pattern in PDF_VOLATILE:
            data = pattern.sub(b"", data)
    elif path.endswith(".json") and f"{os.sep}QuantileMapCache{os.sep}" in path:
        cached = json.loads(data)
        cached.pop("key", None)  # the key holds the hash of the code and the file times: compare the maps and histograms
        data = json.dumps(cached, sort_keys=True).encode()
    return data


def DropArgs(lines, keys):
    # the arguments printed at the start (pprint of vars(args): one entry per key, continuation lines indented) without
    # the entries of keys, and without the brace or comma that depends on which entry comes first or last
    try:
        start = next(i for i, line in enumerate(lines) if line.startswith("{'"))
        end = next(i for i in range(start, len(lines)) if lines[i].endswith("}"))
    except StopIteration:
        return lines
    entries = []
    for line in lines[start:end + 1]:
        match = ARGS_ENTRY.match(line)
        if match:
            entries.append((match.group(1), [line[1:]]))
        elif entries:
            entries[-1][1].append(line)
    kept = []
    for key, body in entries:
        if key not in keys:
            kept += body[:-1] + [body[-1].rstrip(",}")]
    return lines[:start] + kept + lines[end + 1:]


def LogLines(job_dir, drop_args=()):
    with open(os.path.join(job_dir, "log.txt"), errors="replace") as f:
        text = f.read()
    text = text.replace(os.path.abspath(job_dir), "<JOB>")
    text = re.sub(r"\d+(\.\d+)? (seconds|s)\b", "<T> s", text)  # timings: "12.3 seconds", "after 17 s"
    text = re.sub(r"0x[0-9a-fA-F]+", "0x<ADDR>", text)
    lines = text.splitlines()
    return DropArgs(lines, set(drop_args)) if drop_args else lines


def ExitCode(job_dir):
    try:
        with open(os.path.join(job_dir, "job.json")) as f:
            return json.load(f)["exit_code"]
    except (OSError, ValueError, KeyError):
        return None


def CompareJob(dir_a, dir_b, show, drop_args=()):
    problems = []
    code_a, code_b = ExitCode(dir_a), ExitCode(dir_b)
    if code_a != code_b or code_a != 0:
        problems.append(f"exit code {code_a} / {code_b}")
    files_a, files_b = OutputFiles(dir_a), OutputFiles(dir_b)
    for label, only in (("only in A", files_a - files_b), ("only in B", files_b - files_a)):
        if only:
            problems.append(f"{len(only)} files {label}: " + ", ".join(sorted(only)[:3]) + (" ..." if len(only) > 3 else ""))
    differ = sorted(f for f in files_a & files_b if Content(os.path.join(dir_a, f)) != Content(os.path.join(dir_b, f)))
    if differ:
        problems.append(f"{len(differ)} of {len(files_a & files_b)} files differ: " + ", ".join(differ[:3]) + (" ..." if len(differ) > 3 else ""))
    log_diff = [line for line in difflib.unified_diff(LogLines(dir_a, drop_args), LogLines(dir_b, drop_args), "A/log.txt", "B/log.txt", n=0, lineterm="")
                if line[:1] in "+-" and not line.startswith(("+++", "---"))]
    if log_diff:
        problems.append(f"log: {len(log_diff)} lines differ" + "".join(f"\n        {line[:160]}" for line in log_diff[:show]))
    return problems, len(files_a & files_b)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_a", help="reference run (folder given as --out to run_reference.py)")
    parser.add_argument("run_b", help="run to compare")
    parser.add_argument("--only", nargs="+", default=None, help="job names or patterns; default: all jobs of either run")
    parser.add_argument("--show", type=int, default=6, help="differing log lines shown per job (default: 6)")
    parser.add_argument("--drop-args", nargs="+", default=[], metavar="KEY",
                        help="keys left out of the arguments printed at the start of each log, in both runs: flags "
                             "removed on purpose (e.g. mass_rapidity for --mass-rapidity)")
    args = parser.parse_args()
    if args.drop_args:
        print(f"Printed arguments left out of the logs: {', '.join(args.drop_args)}\n")

    jobs_a = set(os.listdir(os.path.join(args.run_a, "jobs")))
    jobs_b = set(os.listdir(os.path.join(args.run_b, "jobs")))
    names = sorted(jobs_a | jobs_b)
    if args.only:
        names = [n for n in names if any(fnmatch.fnmatch(n, p) for p in args.only)]

    n_bad = 0
    for name in names:
        if name not in jobs_a or name not in jobs_b:
            print(f"DIFF  {name}: only in {'A' if name in jobs_a else 'B'}")
            n_bad += 1
            continue
        problems, n_files = CompareJob(os.path.join(args.run_a, "jobs", name), os.path.join(args.run_b, "jobs", name), args.show,
                                       args.drop_args)
        if problems:
            n_bad += 1
            print(f"DIFF  {name}:" + "".join(f"\n    - {p}" for p in problems))
        else:
            print(f"same  {name} ({n_files} files, log)")
    print(f"\n{len(names) - n_bad} of {len(names)} jobs identical")
    sys.exit(1 if n_bad else 0)


if __name__ == "__main__":
    main()
