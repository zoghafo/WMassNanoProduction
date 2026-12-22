#!/usr/bin/env python3
"""Compare the histograms of make_histos.py with those of the plotting code before the restructuring (run_histos_check.py).

For each kind of histogram the plotting code fills, the make_histos.py histogram of the same sample and DY selection,
its fine bins summed into the bins of the plotting code (histos.py, Rebin()), under- and overflow included:
    MinBias observables      h_MinBias_<obs>, h_MCMinBias_<obs> (binning of observables.yaml)
    DY observables           the DY data, DY MC and each background in no slice and each slice, without and with the
                             mZ filters (--oneplot)
    DiMuon                   the DiMuon_* distributions with the mZ filters
    variance-method sums     S0 ... T4 in the 138 DY selections of the variance method (its binning)
    SigmaEffNew totals       per DY selection of SigmaEffNew() (406, 270 with two slices at once) the sum of the weights
                             of the DY events, from its histograms against b (make_histos.py: all bins of the observable)
Sums of weights and sums of squared weights. Equal: |a - b| <= 1e-12 * max(|a|, |b|, largest |a| of the histogram row);
for the odd moments of y of the variance method (S1, T1, T3), whose terms cancel, at least 1e-12 of the size of their terms:
the fine bins add the same events in another order, which can change the last digits. Bit-identical ones are counted.

Usage:
    python3 validation/compare_histos.py /work/zoghafoo/WMassRestructure/step6
"""
import argparse
import glob
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv, _argv = sys.argv[:1], sys.argv  # config.py and ROOT do not see the arguments
import ROOT  # noqa: E402

from config import BACKGROUNDS, BINNING, MAIN_SAMPLES, VARIANCE_EDGES  # noqa: E402
from histos import HistogramFile, Rebin  # noqa: E402
from selection import SelectionKey  # noqa: E402

sys.argv = _argv
RTOL = 1e-12
OLD_NAMES = {"SingleMuon": MAIN_SAMPLES["data_DY"], "MCDYJets": MAIN_SAMPLES["MC_DY"], "MinBias": MAIN_SAMPLES["data_MB"],
             "MCMinBias": MAIN_SAMPLES["MC_MB"]}
DATA = {MAIN_SAMPLES["data_DY"], MAIN_SAMPLES["data_MB"]}
# odd moments of y: sum w^k y^n <= sqrt(sum w^k y^(n-1) * sum w^k y^(n+1)) in absolute terms (Cauchy-Schwarz)
ODD_BOUNDS = {"S1": ("S0", "S2"), "T1": ("T0", "T2"), "T3": ("T2", "T4")}
MOMENTS = {"RapVar_w": "S0", "RapVar_wy": "S1", "RapVar_wy2": "S2", "RapVar_w2": "T0", "RapVar_w2y": "T1", "RapVar_w2y2": "T2",
           "RapVar_w2y3": "T3", "RapVar_w2y4": "T4"}
KIN_TAGS = {"Pt": "pt", "Mass": "mass", "Ht": "Ht", "Rapidity": "rapidity"}
SEN_PARAMS = {"mass": "mass", "absy": "rapidity", "pt": "pt", "ht": "Ht"}
OBS = r"(nPFCands|PFCands_[A-Za-z0-9]+)"


class Results:
    def __init__(self):
        self.rows = {}  # family: [(label, ok, exact, max relative difference)]

    def Compare(self, family, label, old, new, terms=None):
        # terms: optional bound on the sum of |terms| per bin, for sums whose terms cancel (odd moments of y)
        old, new = np.asarray(old, dtype=float), np.asarray(new, dtype=float)
        if old.shape != new.shape:
            self.rows.setdefault(family, []).append((f"{label}: shape {old.shape} vs {new.shape}", False, False, np.inf))
            return
        scale = np.max(np.abs(old), axis=-1, keepdims=True) if old.ndim else np.abs(old)
        if terms is not None:
            scale = np.maximum(scale, terms)
        diff = np.abs(old - new)
        ok = bool(np.all(diff <= RTOL * np.maximum(np.maximum(np.abs(old), np.abs(new)), scale)))
        with np.errstate(divide="ignore", invalid="ignore"):
            rel = np.where(diff > 0, diff / np.maximum(np.abs(old), np.abs(new)), 0.0)
        self.rows.setdefault(family, []).append((label, ok, bool(np.array_equal(old, new)), float(np.max(rel, initial=0.0))))

    def Missing(self, family, label):
        self.rows.setdefault(family, []).append((f"{label}: missing", False, False, np.inf))


def Arrays(h):
    # (sumw, sumw2) with under- and overflow: [bin] for a TH1, [y bin, x bin] for a TH2 (y without its flow)
    size = h.GetSize()
    content = h.GetArray()
    content.reshape((size,))
    sumw = np.array(content, copy=True)
    if h.GetSumw2N() > 0:
        w2 = h.GetSumw2().GetArray()
        w2.reshape((size,))
        sumw2 = np.array(w2, copy=True)
    else:
        sumw2 = sumw.copy()
    if h.GetDimension() == 2:
        shape = (h.GetNbinsY() + 2, h.GetNbinsX() + 2)
        return sumw.reshape(shape)[1:-1], sumw2.reshape(shape)[1:-1]
    return sumw, sumw2


def Captured(job_dir):
    path = os.path.join(job_dir, "captured.root")
    if not os.path.exists(path):
        return None
    f = ROOT.TFile.Open(path)
    hists = {}
    for key in f.GetListOfKeys():
        h = key.ReadObj()
        hists[key.GetName()] = Arrays(h)
    f.Close()
    return hists


def ParseSigmaEffNewSelections(declared):
    # the keys of the DY selections of SigmaEffNew(), in its order, from its C++ selection function
    match = re.search(r"ROOT::RVecD SigmaEffNewSelections_\w+\(.*?\)\n\{\n    ROOT::RVecD s;\n(.*?)\n    return s;",
                      declared, re.S)
    if not match:
        return None
    keys = []
    for line in match.group(1).splitlines():
        m = re.fullmatch(r"\s*if \((.*)\) s\.push_back\((\d+)\);", line)
        if int(m.group(2)) != len(keys):
            raise ValueError(f"unexpected order: {line}")
        tokens, mz, cuts, pt_cut, i = m.group(1).split(" && "), False, [], None, 0
        while i < len(tokens):
            token = tokens[i]
            if token == "mz":
                mz = True
            elif (low := re.fullmatch(r"(\w+) >= (\S+)", token)):
                high = re.fullmatch(rf"{low.group(1)} < (\S+)", tokens[i + 1])
                cuts.append((SEN_PARAMS[low.group(1)], (float(low.group(2)), float(high.group(1)))))
                i += 1
            elif (cut := re.fullmatch(r"pt < (\S+)", token)):
                pt_cut = float(cut.group(1))
            elif token != "true":
                raise ValueError(f"cannot read the condition {token!r} in {line}")
            i += 1
        keys.append(SelectionKey(mz, cuts, pt_cut))
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", help="folder of run_histos_check.py")
    parser.add_argument("--show", type=int, default=20, help="differences listed per kind (default 20)")
    args = parser.parse_args()
    jobs = os.path.join(args.out, "jobs")
    files = {os.path.basename(p)[:-3]: HistogramFile(p) for p in sorted(glob.glob(os.path.join(args.out, "histos", "*.h5")))}
    print(f"{len(files)} files of make_histos.py: {', '.join(files)}")
    results = Results()

    def File(old_name):
        return files.get(OLD_NAMES.get(old_name, old_name))

    # ---- MinBias and DY observables (--oneplot, raw axis) ----
    for job, mz in (("Capture_OnePlot_raw", False), ("Capture_OnePlot_raw_MZFilters", True)):
        hists = Captured(os.path.join(jobs, job))
        if hists is None:
            results.Missing("DY observables", job)
            continue
        for name, (sumw, sumw2) in hists.items():
            if (m := re.fullmatch(rf"h_(MinBias|MCMinBias)_{OBS}", name)):
                f, obs = File(m.group(1)), m.group(2)
                family = "MinBias observables"
                if f is None:
                    results.Missing(family, f"{job} {name}")
                    continue
                edges, new_w, new_w2 = f.ObservableArrays(obs)
                results.Compare(family, f"{job} {name} sumw", sumw, Rebin(new_w, edges, BINNING[obs]))
                results.Compare(family, f"{job} {name} sumw2", sumw2, Rebin(new_w2, edges, BINNING[obs]))
            elif (m := re.fullmatch(rf"h_(\w+?)_{OBS}_raw_([\w.\-]+?)_OnePlot", name)):
                sample, obs, tag = m.groups()
                f = File(sample)
                family = "DY observables"
                if tag == "Inclusive":
                    key = SelectionKey(mz, [], None)
                else:
                    t = re.fullmatch(r"(Pt|Mass|Ht|Rapidity)([\d.]+)-([\d.]+)", tag)
                    key = SelectionKey(mz, [(KIN_TAGS[t.group(1)], (float(t.group(2)), float(t.group(3))))], None)
                if f is None or key not in f.index:
                    results.Missing(family, f"{job} {name}")
                    continue
                edges, new_w, new_w2 = f.ObservableArrays(obs)
                row = f.index[key]
                results.Compare(family, f"{job} {name} sumw", sumw, Rebin(new_w[row], edges, BINNING[obs]))
                results.Compare(family, f"{job} {name} sumw2", sumw2, Rebin(new_w2[row], edges, BINNING[obs]))

    # ---- DiMuon_* with the mZ filters ----
    hists = Captured(os.path.join(jobs, "Capture_DiMuon"))
    if hists is None:
        results.Missing("DiMuon", "Capture_DiMuon")
    for name, (sumw, sumw2) in (hists or {}).items():
        if (m := re.fullmatch(r"h_(\w+?)_(DiMuon_[A-Za-z]+)(_|_raw)", name)):
            f, var = File(m.group(1)), m.group(2)
            if f is None or var not in f.dimuon_variables:
                results.Missing("DiMuon", name)
                continue
            _, new_w, new_w2 = f.DimuonArrays(var)
            results.Compare("DiMuon", f"{name} sumw", sumw, new_w)
            results.Compare("DiMuon", f"{name} sumw2", sumw2, new_w2)

    # ---- sums of the variance method: h_RapVar_<obs>_<sum>_<n>, n counting (observable, sum) per dataset in the order of
    # RapidityVarianceMethod(): DY data, DY MC, MinBias data, MinBias MC, then the backgrounds ----
    hists = Captured(os.path.join(jobs, "Capture_RapVar"))
    if hists is None:
        results.Missing("variance-method sums", "Capture_RapVar")
    else:
        parsed = [(name, re.fullmatch(rf"h_RapVar_{OBS}_(RapVar_\w+?)_(\d+)", name)) for name in hists]
        parsed = [(name, m.group(1), m.group(2), int(m.group(3))) for name, m in parsed if m]
        per_dataset = len({(obs, s) for _, obs, s, _ in parsed})
        datasets = [MAIN_SAMPLES[r] for r in ("data_DY", "MC_DY", "data_MB", "MC_MB")] + \
                   [s for b in BACKGROUNDS.values() for s in b["samples"]]
        for name, obs, moment, n in parsed:
            sample = datasets[n // per_dataset]
            f = files.get(sample)
            if f is None:
                results.Missing("variance-method sums", f"{name} ({sample})")
                continue
            edges, rows, sums = f.VarianceSums(obs)
            key = MOMENTS[moment]
            terms = None
            if key in ODD_BOUNDS:
                lo, hi = (Rebin(sums[k], edges, VARIANCE_EDGES[obs]) for k in ODD_BOUNDS[key])
                terms = np.sqrt(np.abs(lo * hi))
            results.Compare("variance-method sums", f"{name} ({sample})", hists[name][0],
                            Rebin(sums[key], edges, VARIANCE_EDGES[obs]), terms)

    # ---- SigmaEffNew: per DY selection the sum of the weights (and of their squares) ----
    hists = Captured(os.path.join(jobs, "Capture_SigmaEffNew"))
    declared_path = os.path.join(jobs, "Capture_SigmaEffNew", "declared.txt")
    keys = ParseSigmaEffNewSelections(open(declared_path).read()) if os.path.exists(declared_path) else None
    if hists is None or keys is None:
        results.Missing("SigmaEffNew totals", "Capture_SigmaEffNew")
    else:
        print(f"SigmaEffNew: {len(keys)} DY selections, {sum(len(k[1]) == 2 for k in keys)} with two slices")
        for name, (sumw, sumw2) in hists.items():
            m = re.fullmatch(rf"h_SigmaEffNew_(\w+?)_{OBS}", name)
            if not m or sumw.ndim != 2:
                continue
            f, obs = File(m.group(1)), m.group(2)
            missing = [k for k in keys if f is None or k not in f.index]
            if missing:
                results.Missing("SigmaEffNew totals", f"{name}: {len(missing)} selections, e.g. {missing[0]}")
                continue
            rows = [f.index[k] for k in keys]
            _, new_w, new_w2 = f.ObservableArrays(obs)
            results.Compare("SigmaEffNew totals", f"{name} sumw", sumw.sum(axis=1), new_w[rows].sum(axis=1))
            results.Compare("SigmaEffNew totals", f"{name} sumw2", sumw2.sum(axis=1), new_w2[rows].sum(axis=1))

    # ---- summary ----
    print(f"\n{'kind':24s} {'compared':>9s} {'equal':>7s} {'bit-identical':>14s} {'max rel. difference':>20s}")
    failed = 0
    for family, rows in results.rows.items():
        n_ok = sum(ok for _, ok, _, _ in rows)
        n_exact = sum(exact for _, _, exact, _ in rows)
        max_rel = max((rel for _, _, _, rel in rows), default=0.0)
        print(f"{family:24s} {len(rows):9d} {n_ok:7d} {n_exact:14d} {max_rel:20.3g}")
        failed += len(rows) - n_ok
    data_rows = [(label, exact) for rows in results.rows.values() for label, _, exact, _ in rows
                 if any(f"h_{old}_" in label for old, new in OLD_NAMES.items() if new in DATA)]
    print(f"Data histograms: {sum(e for _, e in data_rows)} of {len(data_rows)} bit-identical")
    for family, rows in results.rows.items():
        bad = [(label, rel) for label, ok, _, rel in rows if not ok]
        for label, rel in bad[:args.show]:
            print(f"  DIFFERENT {family}: {label} (max rel. difference {rel:.3g})")
        if len(bad) > args.show:
            print(f"  ... and {len(bad) - args.show} more in {family}")
    print("\nAll equal." if failed == 0 else f"\n{failed} differences.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
