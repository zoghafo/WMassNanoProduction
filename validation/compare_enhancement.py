#!/usr/bin/env python3
"""Check of make_enhancement.py against the plotting code before the restructuring, which computes b~ for every event.

Input: a folder of run_histos_check.py with histos/ (the MakeHistos_* jobs) and the capture jobs Capture_SigmaEffNew,
Capture_EFvsIP, Capture_OnePlot_quantile and Capture_OnePlot_quantile_MZFilters. make_enhancement.py is run on histos/
twice: with the CDF in the binning of the plotting code (enhancement_binning.h5, compared with the plotting code) and in
the fine binning (enhancement_fine.h5, compared with the first). Compared:
  maps         the b~ maps (CDF of each observable in MinBias data and MC) with those SigmaEffNew() keeps in its
               QuantileMapCache/ (the maps of --ef-vs-ip and --oneplot are made the same way, in utils.py, and not kept)
  histograms   per sample and DY selection, the histograms against b~ (SigmaEffNew(), --ef-vs-ip) and against the
               quantile (--oneplot): DY data, DY MC, each background, MinBias. Discrete observables: equal, as in
               compare_histos.py (1e-12). The others: where a fine bin lies across a b~ or q edge, the plotting code
               puts each event by its own value, the histograms split the bin evenly; the difference is random, with
               the binomial spread sum_j w2_j f_jk (1 - f_jk) (f_jk: share of fine bin j in bin k). Its pulls
               (difference / spread) must have a mean within 0.05 of 0 and an RMS within 0.8 ... 1.25: no bias.
               Known difference: MinBias with the CDF in the binning of the plotting code. Its lowest fine bins are
               not filled evenly (thresholds of the PF candidates), while that CDF is a straight line over a wide bin,
               so near q = 1 the histograms differ systematically (Sum pT^2 in MC: -20% and +44% in the last two q bins). Its
               pulls and the change of sigma_eff it alone causes are listed; they do not count as failures
  sigma_eff    (a) the formula: enhancement.py on the captured histograms of SigmaEffNew() against the values it printed;
               (b) make_enhancement.py against (a), in all 406 DY selections of SigmaEffNew()
  Omega(b~)    make_enhancement.py against Omega from the captured histograms of --ef-vs-ip (enhancement.py), in the
               bins with at least 10 DY events
  fine CDF     sigma_eff and Omega(b~) of enhancement_fine.h5 against enhancement_binning.h5

Usage:
    python3 validation/compare_enhancement.py /work/zoghafoo/WMassRestructure/step7
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

import h5py
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare_histos as ch  # noqa: E402  (keeps the arguments from config.py and ROOT)

from background import AddSquared, Subtract  # noqa: E402
from config import BACKGROUNDS, FINE_DISCRETE, IP_B_BINS, QUANTILE_BINS  # noqa: E402
from enhancement import LOCAL_MIN_DY, Omega, SigmaEff  # noqa: E402
from histos import HistogramFile, KeyFromJSON  # noqa: E402
from ipmap import Move, TransferMatrix  # noqa: E402
from selection import SelectionKey  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RTOL = 1e-12
DATA_SAMPLES = {"SingleMuon", "MinBias"}  # names of the plotting code mapped with the data map
BKG_ORDER = [s for b in BACKGROUNDS.values() for s in b["samples"]]


def ParseSigmaEffLog(log):
    # {(SelectionKey, var): (data, MC)} of the sigma_eff / sigma_0 without slice that SigmaEffNew() printed
    values = {}
    for block in re.finditer(r"sigma_eff / sigma_0 without slice \(mZ filters (True|False), dimuon pT cut (None|[\d.]+)\):\n"
                             r"((?:  \S+: Data \S+, MC \S+\n)+)", log):
        key = SelectionKey(block.group(1) == "True", [], None if block.group(2) == "None" else float(block.group(2)))
        for line in block.group(3).splitlines():
            var, data, mc = re.fullmatch(r"  (\S+): Data (\S+), MC (\S+)", line).groups()
            values[(key, var)] = (float(data), float(mc))
    return values


class Enhancement:
    # a file of make_enhancement.py
    def __init__(self, path):
        self.f = h5py.File(path, "r")
        self.index = {KeyFromJSON(k.decode()): i for i, k in enumerate(self.f["selections/key"][:])}

    def Maps(self, var):
        return {which: (self.f[f"{var}/maps/{which}/edges"][:], self.f[f"{var}/maps/{which}/cdf"][:]) for which in ("data", "MC")}

    def __getitem__(self, path):
        return self.f[path][:]


def Rel(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.abs(a - b) / np.maximum(np.abs(a), np.abs(b))
    return np.where((a == b) | (np.isnan(a) & np.isnan(b)), 0.0, r)


class Histograms:
    # per (family, observable): discrete [(equal, bit-identical)], others: the pulls of all their bins
    def __init__(self):
        self.rows = {}
        self.failed = []

    def Add(self, family, var, label, old, new, spread=None):
        old, new = np.asarray(old, dtype=float), np.asarray(new, dtype=float)
        row = self.rows.setdefault((family, var), [])
        if var in FINE_DISCRETE:
            scale = np.max(np.abs(old), initial=0.0)
            ok = bool(np.all(np.abs(old - new) <= RTOL * np.maximum(np.maximum(np.abs(old), np.abs(new)), scale)))
            row.append((ok, bool(np.array_equal(old, new))))
            if not ok:
                self.failed.append(f"{family} {label}")
        elif spread is not None:
            ok = spread > 1e-9
            row.append(((old - new)[ok] / np.sqrt(spread[ok]), np.abs(old - new)[~ok].max(initial=0.0)))

    def Print(self):
        print(f"{'histograms':34s} {'observable':22s} {'compared':>8s}   discrete: equal (bit-identical) / others: pulls in "
              "split bins: mean, RMS, |pull| > 3 (Gaussian 0.27%)")
        for (family, var), row in sorted(self.rows.items()):
            if var in FINE_DISCRETE:
                print(f"  {family:32s} {var:22s} {len(row):8d}   {sum(ok for ok, _ in row)} ({sum(b for _, b in row)})")
            elif row:
                pulls = np.concatenate([p for p, _ in row])
                unsplit = max(d for _, d in row)  # bins without a split fine bin must agree
                mean, rms = (pulls.mean(), pulls.std()) if len(pulls) else (0.0, 1.0)
                print(f"  {family:32s} {var:22s} {len(row):8d}   {mean:+.3f}, {rms:.3f}, {np.mean(np.abs(pulls) > 3) * 100:.2f}% "
                      f"({len(pulls)} bins)")
                if len(pulls) >= 100 and (abs(mean) > 0.05 or not 0.8 <= rms <= 1.25) and "MinBias" not in family:
                    self.failed.append(f"{family} {var}: pulls mean {mean:+.3f}, RMS {rms:.3f}")
                if unsplit > 1e-9:
                    self.failed.append(f"{family} {var}: a bin without a split fine bin differs by {unsplit}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", help="folder of run_histos_check.py")
    parser.add_argument("--show", type=int, default=20, help="failures listed (default 20)")
    args = parser.parse_args()
    out, jobs = os.path.abspath(args.out), os.path.join(os.path.abspath(args.out), "jobs")
    histos = os.path.join(out, "histos")
    failures = []

    # ---- make_enhancement.py with both CDF binnings ----
    paths = {}
    for cdf_binning in ("binning", "fine"):
        paths[cdf_binning] = os.path.join(out, f"enhancement_{cdf_binning}.h5")
        run = subprocess.run([sys.executable, os.path.join(REPO, "make_enhancement.py"), "--input", histos, "--out", paths[cdf_binning],
                              "--cdf-binning", cdf_binning], cwd=REPO, capture_output=True, text=True)
        print(run.stdout.strip().splitlines()[-1] if run.stdout.strip() else "")
        if run.returncode:
            sys.exit(f"make_enhancement.py failed:\n{run.stderr[-3000:]}")
    new, fine = Enhancement(paths["binning"]), Enhancement(paths["fine"])
    files = {os.path.basename(p)[:-3]: HistogramFile(os.path.join(histos, p)) for p in sorted(os.listdir(histos)) if p.endswith(".h5")}
    observables = [var for var in new.f if var not in ("config", "selections", "backgrounds")]

    def File(old_name):
        return files[ch.OLD_NAMES.get(old_name, old_name)]

    matrices = {}

    def Moved(old_name, var, axis, row=None):
        # the histogram of a sample in the fine binning moved to b~ or q with the map of make_enhancement.py: sumw,
        # sumw2 and the binomial spread (variance) of splitting the fine bins
        which = "data" if old_name in DATA_SAMPLES else "MC"
        if (var, axis, which) not in matrices:
            edges = IP_B_BINS if axis == "btilde" else QUANTILE_BINS
            fine_edges = File(old_name).ObservableArrays(var)[0]
            matrices[(var, axis, which)] = TransferMatrix(fine_edges, *new.Maps(var)[which], edges, axis, var in FINE_DISCRETE)
        M = matrices[(var, axis, which)]
        _, sumw, sumw2 = File(old_name).ObservableArrays(var)
        if row is not None:
            sumw, sumw2 = sumw[row], sumw2[row]
        return Move(sumw, M), Move(sumw2, M), Move(sumw2, M * (1 - M))

    def Scale(old_name):
        return File(old_name).meta["scale"]

    # ---- maps ----
    print("\n== b~ maps: CDF of MinBias against the maps SigmaEffNew() kept in QuantileMapCache/")
    cached = {}
    for path in glob.glob(os.path.join(jobs, "Capture_SigmaEffNew", "QuantileMapCache", "*.json")):
        content = json.load(open(path))
        cached[content["key"]["var"]] = content["maps"]
    for var in observables:
        if var not in cached:
            failures.append(f"maps: no map of {var} in the cache of SigmaEffNew()")
            continue
        parts = []
        for name, which in (("MinBias", "data"), ("MCMinBias", "MC")):
            edges, cdf = (np.array(x, dtype=float) for x in cached[var][name])
            e, c = new.Maps(var)[which]
            diff = float(np.max(np.abs(cdf - c))) if len(cdf) == len(c) else np.inf
            if not np.array_equal(edges, e) or diff > RTOL:
                failures.append(f"maps: {var} {which}")
            parts.append(f"{which} {'bit-identical' if np.array_equal(cdf, c) else f'largest difference {diff:.1e}'}")
        print(f"  {var:22s} {', '.join(parts)}")

    # ---- histograms per sample and selection ----
    table = Histograms()
    hists = ch.Captured(os.path.join(jobs, "Capture_SigmaEffNew"))
    declared = open(os.path.join(jobs, "Capture_SigmaEffNew", "declared.txt")).read()
    sen_keys = ch.ParseSigmaEffNewSelections(declared)
    for name, (sumw, sumw2) in hists.items():
        if (m := re.fullmatch(rf"h_SigmaEffNew_(NewMB|NewMCMB)_{ch.OBS}_b", name)):
            sample, var = ("MinBias" if m.group(1) == "NewMB" else "MCMinBias"), m.group(2)
            moved = Moved(sample, var, "btilde")
            table.Add("b~ MinBias (SigmaEffNew)", var, name, sumw, moved[0], moved[2])
        elif (m := re.fullmatch(rf"h_SigmaEffNew_(\w+?)_{ch.OBS}", name)):
            sample, var = m.groups()
            f = File(sample)
            for i, key in enumerate(sen_keys):
                moved = Moved(sample, var, "btilde", f.index[key])
                table.Add("b~ DY (SigmaEffNew)", var, f"{name} {key}", sumw[i], moved[0], moved[2])
    for job, axis, family in (("Capture_EFvsIP", "btilde", "b~ DY (--ef-vs-ip)"),
                              ("Capture_OnePlot_quantile", "quantile", "q DY (--oneplot)"),
                              ("Capture_OnePlot_quantile_MZFilters", "quantile", "q DY (--oneplot)")):
        for name, (sumw, sumw2) in ch.Captured(os.path.join(jobs, job)).items():
            if (m := re.fullmatch(rf"h_(MinBias|MCMinBias)_{ch.OBS}(_IP_NoSlice_EFvsIP)?", name)):
                sample, var = m.group(1), m.group(2)
                moved = Moved(sample, var, axis)
                table.Add(f"{'b~' if axis == 'btilde' else 'q'} MinBias", var, f"{job} {name}", sumw, moved[0], moved[2])
                if var in FINE_DISCRETE:
                    table.Add(f"{'b~' if axis == 'btilde' else 'q'} MinBias", var, f"{job} {name} sumw2", sumw2, moved[1])
                continue
            if axis == "btilde":
                m = re.fullmatch(rf"h_(\w+?)_{ch.OBS}_IP_(NoFilter|MZFilters)_([\w.\-]+?)_EFvsIP", name)
                if not m:
                    continue
                sample, var, mz, tag = m.group(1), m.group(2), m.group(3) == "MZFilters", m.group(4)
                no_slice = tag == "NoSlice"
            else:
                m = re.fullmatch(rf"h_(\w+?)_{ch.OBS}_quantile_([\w.\-]+?)_OnePlot", name)
                if not m:
                    continue
                sample, var, tag = m.groups()
                mz, no_slice = job.endswith("MZFilters"), tag == "Inclusive"
            if no_slice:
                key = SelectionKey(mz, [], None)
            else:
                t = re.fullmatch(r"(Pt|Mass|Ht|Rapidity)([\d.]+)-([\d.]+)", tag)
                key = SelectionKey(mz, [(ch.KIN_TAGS[t.group(1)], (float(t.group(2)), float(t.group(3))))], None)
            row = File(sample).index[key]
            moved_w, moved_w2, spread = Moved(sample, var, axis, row)
            table.Add(family, var, f"{job} {name}", sumw, moved_w, spread)
            if var in FINE_DISCRETE:
                table.Add(family, var, f"{job} {name} sumw2", sumw2, moved_w2)
    print("\n== Histograms against b~ and q, per sample and DY selection, against the plotting code")
    table.Print()
    print("  (MinBias: known difference, see the description above; not counted as a failure)")
    failures += table.failed

    # ---- sigma_eff ----
    print("\n== sigma_eff / sigma_0")
    log = ParseSigmaEffLog(open(os.path.join(jobs, "Capture_SigmaEffNew", "log.txt")).read())
    captured_sigma, mb_only = {}, {}
    for var in observables:
        if f"h_SigmaEffNew_SingleMuon_{var}" not in hists:
            continue
        inner = {name: hists[name][0][:, 1:-1] for name in hists if re.fullmatch(rf"h_SigmaEffNew_\w+?_{var}", name)}
        data = inner[f"h_SigmaEffNew_SingleMuon_{var}"]
        bkg = [(Scale(s), inner[f"h_SigmaEffNew_{s}_{var}"]) for s in BKG_ORDER if f"h_SigmaEffNew_{s}_{var}" in inner]
        data = Subtract(data, bkg)
        mc = inner[f"h_SigmaEffNew_MCDYJets_{var}"]
        mb = {w: hists[f"h_SigmaEffNew_{n}_{var}_b"][0][1:-1] for n, w in (("NewMB", "data"), ("NewMCMB", "MC"))}
        captured_sigma[var] = {"data": SigmaEff(data, mb["data"], IP_B_BINS), "MC": SigmaEff(mc, mb["MC"], IP_B_BINS)}
        # the DY of the plotting code with the MinBias of make_enhancement.py: the change the MinBias difference alone causes
        mb_new = {w: Moved(n, var, "btilde")[0][1:-1] for n, w in (("MinBias", "data"), ("MCMinBias", "MC"))}
        mb_only[var] = {"data": SigmaEff(data, mb_new["data"], IP_B_BINS), "MC": SigmaEff(mc, mb_new["MC"], IP_B_BINS)}
    printed = [(key, var, values) for (key, var), values in log.items() if var in captured_sigma]
    worst = max((float(Rel(v, captured_sigma[var][w][sen_keys.index(key)]))
                 for key, var, values in printed for w, v in zip(("data", "MC"), values)), default=np.inf)
    print(f"  (a) formula: {len(printed) * 2} values printed by SigmaEffNew() without slice, from the captured histograms: "
          f"largest relative difference {worst:.1e}")
    if not printed or worst > RTOL:
        failures.append(f"sigma_eff formula: largest relative difference {worst:.1e}")
    print(f"  (b) make_enhancement.py against (a), {len(sen_keys)} DY selections: discrete observables equal; others relative "
          "difference median, max (selections with a value in both)")
    print("  (c) the MinBias difference alone: the DY of the plotting code with the MinBias of make_enhancement.py against "
          "(a), relative difference median, max, and without selection")
    no_slice = sen_keys.index(SelectionKey(False, [], None))
    for var, sigma in captured_sigma.items():
        parts = []
        for which in ("data", "MC"):
            a, b = sigma[which], mb_only[var][which]
            r = Rel(a, b)[np.isfinite(a) & np.isfinite(b)]
            parts.append(f"{which} {np.median(r) * 100:.2f}%, {np.max(r) * 100:.2f}%, {a[no_slice]:.4f} -> {b[no_slice]:.4f}")
        print(f"      {var:22s} {'; '.join(parts)}")
    print("  (b) per observable:")
    for var, sigma in captured_sigma.items():
        rows = [new.index[key] for key in sen_keys]
        parts = []
        for which in ("data", "MC"):
            a, b = sigma[which], new[f"{var}/btilde/sigma_eff/{which}"][rows]
            ok = np.isfinite(a) & np.isfinite(b)
            r = Rel(a, b)[ok]
            if var in FINE_DISCRETE:
                equal = int(np.sum(r <= RTOL)) + int(np.sum(np.isnan(a) & np.isnan(b)))
                parts.append(f"{which} {equal} of {len(a)} equal")
                if equal != len(a):
                    failures.append(f"sigma_eff {var} {which}: {len(a) - equal} differ")
            else:
                parts.append(f"{which} {np.median(r) * 100:.3f}%, {np.max(r) * 100:.3f}%")
        print(f"      {var:22s} {'; '.join(parts)}")

    # ---- Omega(b~) of --ef-vs-ip ----
    print(f"\n== Omega(b~) of --ef-vs-ip against make_enhancement.py, bins with at least {LOCAL_MIN_DY} DY events: discrete "
          "observables equal; others relative difference median, max")
    hists = ch.Captured(os.path.join(jobs, "Capture_EFvsIP"))
    groups = {}
    for name in hists:
        if (m := re.fullmatch(rf"h_(\w+?)_{ch.OBS}_IP_(NoFilter|MZFilters)_([\w.\-]+?)_EFvsIP", name)) and m.group(1) not in ("MinBias", "MCMinBias"):
            groups.setdefault((m.group(2), m.group(3), m.group(4)), {})[m.group(1)] = hists[name]
    diffs = {}
    for (var, mz, tag), samples in groups.items():
        key = SelectionKey(mz == "MZFilters", [] if tag == "NoSlice" else
                           [(ch.KIN_TAGS[t[0]], (float(t[1]), float(t[2]))) for t in [re.fullmatch(r"(Pt|Mass|Ht|Rapidity)([\d.]+)-([\d.]+)", tag).groups()]], None)
        row = new.index[key]
        data_w, data_w2 = samples["SingleMuon"]
        bkg = [(Scale(s), samples[s]) for s in BKG_ORDER if s in samples]
        data_w = Subtract(data_w, [(scale, h[0]) for scale, h in bkg])
        data_w2 = AddSquared(data_w2, [(scale, h[1]) for scale, h in bkg])
        mb = {w: hists[f"h_{n}_{var}_IP_NoSlice_EFvsIP"] for n, w in (("MinBias", "data"), ("MCMinBias", "MC"))}
        for which, (dy, dy2) in (("data", (data_w, data_w2)), ("MC", samples["MCDYJets"])):
            omega_old = Omega(dy[1:-1][None], dy2[1:-1][None], mb[which][0][1:-1], mb[which][1][1:-1])[0][0]
            omega_new = new[f"{var}/btilde/omega_{which}/value"][row]
            enough = dy[1:-1] >= LOCAL_MIN_DY
            diffs.setdefault((var, which), []).extend(Rel(omega_old, omega_new)[enough].tolist())
    for var in observables:
        parts = []
        for which in ("data", "MC"):
            r = np.array(diffs.get((var, which), []))
            if not len(r):
                continue
            if var in FINE_DISCRETE:
                parts.append(f"{which} {int(np.sum(r <= RTOL))} of {len(r)} bins equal")
                if np.any(r > RTOL):
                    failures.append(f"Omega {var} {which}")
            else:
                parts.append(f"{which} {np.median(r) * 100:.3f}%, {np.max(r) * 100:.3f}% ({len(r)} bins)")
        print(f"  {var:22s} {'; '.join(parts)}")

    # ---- fine CDF ----
    print("\n== The fine CDF against the binning of the plotting code (enhancement_fine.h5 against enhancement_binning.h5)")
    inclusive = new.index[SelectionKey(False, [], None)]
    for var in observables:
        parts = []
        for which in ("data", "MC"):
            a, b = new[f"{var}/btilde/sigma_eff/{which}"], fine[f"{var}/btilde/sigma_eff/{which}"]
            ok = np.isfinite(a) & np.isfinite(b)
            r = Rel(a, b)[ok]
            dy = new[f"{var}/btilde/{'data_DY_sub' if which == 'data' else 'MC_DY'}/sumw"][inclusive, 1:-1]
            enough = dy >= LOCAL_MIN_DY
            o = Rel(new[f"{var}/btilde/omega_{which}/value"][inclusive], fine[f"{var}/btilde/omega_{which}/value"][inclusive])[enough]
            parts.append(f"{which}: sigma_eff {a[inclusive]:.4f} -> {b[inclusive]:.4f} without selection, all selections median "
                         f"{np.median(r) * 100:.2f}% max {np.max(r) * 100:.2f}%; Omega(b~) without selection max {np.max(o, initial=0) * 100:.2f}%")
        print(f"  {var}\n    " + "\n    ".join(parts))

    print()
    if failures:
        print(f"{len(failures)} failures:")
        for f in failures[:args.show]:
            print(f"  {f}")
        sys.exit(1)
    print("All checks passed (discrete observables equal; the shifts of the others are listed above).")


if __name__ == "__main__":
    main()
