#!/usr/bin/env python3
"""Histograms of the selected events: one event loop per sample, one HDF5 file per sample (histos.py).

Per DY sample (DY data, DY MC and each background), in each DY selection of selections.yaml (histogram_selections;
selection.py, HistogramSelections()):
  - the event-activity observables in their fine binning (observables.yaml, fine_binning)
  - in the selections of the variance method, the sums of the variance method per fine bin (S0 ... T4, histos.py) of
    the event rapidity y_had (VarianceCalculation())
and with the mZ filters, without slice and cut, the DiMuon_* distributions (binning of observables.yaml). Per MinBias
sample (data and MC), never cut: the observables and the sums. All weighted with nominal_weight (1 without it), not
scaled: each file has the scale of its sample (xsec * lumi * 1000 / weight_sum) as an attribute.

Usage:
    python3 make_histos.py                                  # all samples, all events: observables_full/
    python3 make_histos.py --samples data_DY MC_DY          # roles, "backgrounds" or sample names
    python3 make_histos.py --maxevents 10000                # the first events of each sample: observables_10000events/
    python3 make_histos.py --out <folder>                   # instead of <histograms_dir>/observables_<tag> (paths.yaml)
make_histos.sh submits it to Slurm: one job per main sample and one for the backgrounds.
"""
import argparse
import array
import hashlib
import os
import re
import subprocess
import sys
import time

import numpy as np
import ROOT

from config import BINNING, CODE_DIR, CONFIG_DIR, FINE_EDGES, HISTOGRAMS_DIR, MAIN_SAMPLES, ROLES
from histos import SUMS, WriteSampleFile
from observables import Column, VarianceCalculation
from samples import LoadSamples
from selection import MZ_FILTER, HistogramSelections

ROOT.gROOT.SetBatch(True)

DY_ROLES = ("data_DY", "MC_DY", "background")
# sums of the variance method (histos.py) and their per-event values, as in RapidityVarianceMethod()
MOMENTS = {"S0": "MH_w_y0", "S1": "MH_wy", "S2": "MH_wy2", "T0": "MH_w2", "T1": "MH_w2y", "T2": "MH_w2y2", "T3": "MH_w2y3",
           "T4": "MH_w2y4"}
NUMBER_TYPES = {"double", "float", "Double_t", "Float_t", "int", "Int_t", "unsigned int", "UInt_t", "long", "Long_t",
                "unsigned long", "ULong_t", "Long64_t", "ULong64_t", "short", "Short_t", "UShort_t", "bool", "Bool_t"}


def GitCommit():
    try:
        commit = subprocess.run(["git", "-C", CODE_DIR, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", CODE_DIR, "status", "--porcelain", "--untracked-files=no", "--", "*.py", "configurations"],
                               capture_output=True, text=True).stdout.strip()
        return (commit or "unknown") + ("+uncommitted changes" if dirty else "")
    except OSError:
        return "unknown"


def DeclareSelections(selections, columns):
    # C++ function returning the indices of the selections the event passes (as RVecD, the y axis of the histograms), a
    # template in the columns it reads, so that each condition compares the columns as their Filter expression would.
    # Returns the call for Define()
    used = sorted(c for c in columns if re.search(rf"\b{re.escape(c)}\b", " ".join(s["expr"] for s in selections)))
    body = "\n".join(f"    if ({s['expr']}) s.push_back({i});" for i, s in enumerate(selections))
    name = f"MakeHistosSelections_{hashlib.sha1((body + ','.join(used)).encode()).hexdigest()[:12]}"
    if not hasattr(ROOT, name):
        template = ", ".join(f"typename T{i}" for i in range(len(used)))
        params = ", ".join(f"const T{i} &{c}" for i, c in enumerate(used))
        ROOT.gInterpreter.Declare(f"template <{template}>\nROOT::RVecD {name}({params})\n{{\n    ROOT::RVecD s;\n{body}\n    return s;\n}}")
    return f"{name}({', '.join(used)})"


def AddMoments(df):
    # per event: the weight and the sums of the variance method of the event rapidity y, as in RapidityVarianceMethod()
    # (events without y: 0)
    return (df.Define("MH_ok", "std::isfinite(PFSelection_PFCands_EventRapidity)")
              .Define("MH_w_y0", "MH_ok ? MH_w : 0.0")
              .Define("MH_wy", "MH_ok ? MH_w_y0 * PFSelection_PFCands_EventRapidity : 0.0")
              .Define("MH_wy2", "MH_ok ? MH_wy * PFSelection_PFCands_EventRapidity : 0.0")
              .Define("MH_y", "MH_ok ? double(PFSelection_PFCands_EventRapidity) : 0.0")
              .Define("MH_w2", "MH_w_y0 * MH_w_y0")
              .Define("MH_w2y", "MH_w2 * MH_y")
              .Define("MH_w2y2", "MH_w2y * MH_y")
              .Define("MH_w2y3", "MH_w2y2 * MH_y")
              .Define("MH_w2y4", "MH_w2y3 * MH_y"))


def Edges(edges):
    return array.array("d", [float(x) for x in edges])


def BookDY(sample, observables, selections, sel_call, n_var, dimuon_vars):
    # histograms of a DY sample: {"observables": {obs: TH2D fine bin x selection}, "variance": {(obs, sum): TH2D fine
    # bin x variance selection}, "dimuon": {var: TH1D}, "events": count}
    df = sample.df
    weight = "double(nominal_weight)" if "nominal_weight" in df.GetColumnNames() else "1.0"
    df = df.Define("MH_w", weight)
    booked = {"events": df.Count(), "observables": {}, "variance": {}, "dimuon": {}}

    # DiMuon_* with the mZ filters
    df_mz = df.Filter(MZ_FILTER, "mZ filters")
    for var in dimuon_vars:
        booked["dimuon"][var] = df_mz.Histo1D(ROOT.RDF.TH1DModel(f"h_MH_{sample.name}_{var}", "", len(BINNING[var]) - 1, Edges(BINNING[var])),
                                              var, "MH_w")

    # the observables in every selection: one fill per selection the event passes
    n_sel = len(selections)
    df = df.Define("MH_sel", sel_call).Filter("!MH_sel.empty()", "in a DY selection")
    df = df.Define("MH_w_rep", "ROOT::RVecD(MH_sel.size(), MH_w)")
    for obs in observables:
        edges = Edges(FINE_EDGES[obs])
        df = df.Define(f"MH_x_{obs}", f"ROOT::RVecD(MH_sel.size(), double({Column(obs)}))")
        booked["observables"][obs] = df.Histo2D(
            ROOT.RDF.TH2DModel(f"h_MH_{sample.name}_{obs}", "", len(edges) - 1, edges, n_sel, -0.5, n_sel - 0.5),
            f"MH_x_{obs}", "MH_sel", "MH_w_rep")

    # the sums of the variance method in its selections (the first n_var)
    df = AddMoments(VarianceCalculation(df, sample.name))
    df = df.Define("MH_vsel", f"MH_sel[MH_sel < {n_var}]")
    for name, column in MOMENTS.items():
        df = df.Define(f"MH_v_{name}", f"ROOT::RVecD(MH_vsel.size(), {column})")
    for obs in observables:
        edges = Edges(FINE_EDGES[obs])
        df = df.Define(f"MH_vx_{obs}", f"ROOT::RVecD(MH_vsel.size(), double({Column(obs)}))")
        for name in SUMS:
            booked["variance"][(obs, name)] = df.Histo2D(
                ROOT.RDF.TH2DModel(f"h_MH_{sample.name}_{obs}_{name}", "", len(edges) - 1, edges, n_var, -0.5, n_var - 0.5),
                f"MH_vx_{obs}", "MH_vsel", f"MH_v_{name}")
    return booked


def BookMinBias(sample, observables):
    # histograms of a MinBias sample, never cut: {"observables": {obs: TH1D}, "variance": {(obs, sum): TH1D}, "events"}
    df = sample.df
    weight = "double(nominal_weight)" if "nominal_weight" in df.GetColumnNames() else "1.0"
    df = df.Define("MH_w", weight)
    booked = {"events": df.Count(), "observables": {}, "variance": {}, "dimuon": {}}
    df = AddMoments(VarianceCalculation(df, sample.name))
    for obs in observables:
        edges = Edges(FINE_EDGES[obs])
        booked["observables"][obs] = df.Histo1D(ROOT.RDF.TH1DModel(f"h_MH_{sample.name}_{obs}", "", len(edges) - 1, edges), Column(obs), "MH_w")
        for name, column in MOMENTS.items():
            booked["variance"][(obs, name)] = df.Histo1D(
                ROOT.RDF.TH1DModel(f"h_MH_{sample.name}_{obs}_{name}", "", len(edges) - 1, edges), Column(obs), column)
    return booked


def Arrays(h):
    # (sumw, sumw2) with under- and overflow: [bin] of a TH1, [selection, bin] of a TH2 (y bins without their flow, which
    # stays empty). sumw2 = sumw if the histogram has no sums of squares (all weights 1)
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
        sumw, sumw2 = sumw.reshape(shape), sumw2.reshape(shape)
        if sumw[0].any() or sumw[-1].any():
            raise RuntimeError(f"{h.GetName()}: entries outside the selections")
        sumw, sumw2 = sumw[1:-1], sumw2[1:-1]
    return sumw, sumw2


def SelectSamples(sample_set, requested):
    # the samples of --samples, the main ones by role or name, the backgrounds by "backgrounds" or name, in this order:
    # the main samples (ROLES), then the backgrounds
    names = {MAIN_SAMPLES[role]: role for role in ROLES}
    roles = {r for r in requested if r in ROLES} | {names[r] for r in requested if r in names}
    want_backgrounds = "backgrounds" in requested
    background_names = {r for r in requested if r not in ROLES and r not in names and r != "backgrounds"}
    selected = [sample_set[role] for role in ROLES if role in roles]
    # the scale of the DY MC (printed), needed for itself and for the normalisation of the backgrounds
    mc_scale = sample_set.MCScale() if "MC_DY" in roles or want_backgrounds or background_names else None
    if "MC_DY" in roles:
        sample_set["MC_DY"].scale = mc_scale
    if want_backgrounds or background_names:
        backgrounds = sample_set.BackgroundSamples(mc_scale)
        unknown = background_names - {s.name for s in backgrounds}
        if unknown:
            sys.exit(f"make_histos.py: unknown samples {sorted(unknown)} (or a background without normalisation): choose "
                     f"from {list(ROLES)}, {list(names)}, 'backgrounds' and {[s.name for s in backgrounds]}")
        selected += [s for s in backgrounds if want_backgrounds or s.name in background_names]
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--samples", nargs="+", default=list(ROLES) + ["backgrounds"],
                        help="roles (data_DY data_MB MC_DY MC_MB), 'backgrounds' or sample names (default: all)")
    parser.add_argument("--maxevents", type=int, default=None, help="only the first events of each sample")
    parser.add_argument("--tag", default=None, help="name of the output folder observables_<tag> (default: 'full', or "
                                                     "'<maxevents>events')")
    parser.add_argument("--out", default=None, help="output folder (default: <histograms_dir>/observables_<tag>, paths.yaml)")
    args = parser.parse_args()

    start = time.time()
    tag = args.tag or ("full" if args.maxevents is None else f"{args.maxevents}events")
    out = os.path.abspath(args.out or os.path.join(HISTOGRAMS_DIR, f"observables_{tag}"))
    os.makedirs(out, exist_ok=True)
    print(f"make_histos.py: samples {args.samples}, {'all events' if args.maxevents is None else f'the first {args.maxevents} events'}"
          f" of each sample, histograms in {out}")

    sample_set = LoadSamples(args.maxevents)
    samples = SelectSamples(sample_set, args.samples)
    observables = list(FINE_EDGES)
    selections = HistogramSelections()
    n_var = sum(s["variance"] for s in selections)
    if [s["variance"] for s in selections] != [True] * n_var + [False] * (len(selections) - n_var):
        raise RuntimeError("the selections of the variance method must come first")
    print(f"{len(observables)} observables (fine binning: {', '.join(f'{o} {len(e) - 1} bins' for o, e in FINE_EDGES.items())}), "
          f"{len(selections)} DY selections ({n_var} also with the sums of the variance method)")

    booked = {}
    sel_call = None
    for sample in samples:
        if sample.role in DY_ROLES:
            columns = [str(c) for c in sample.df.GetColumnNames()]
            if sel_call is None:
                sel_call = DeclareSelections(selections, columns)
            dimuon_vars = [v for v in BINNING if v.startswith("DiMuon_") and v in columns
                           and str(sample.df.GetColumnType(v)) in NUMBER_TYPES]
            skipped = [v for v in BINNING if v.startswith("DiMuon_") and v not in dimuon_vars]
            if skipped:
                print(f"{sample.name}: no histograms of {skipped} (not a number per event)")
            booked[sample.name] = BookDY(sample, observables, selections, sel_call, n_var, dimuon_vars)
        else:
            booked[sample.name] = BookMinBias(sample, observables)
    handles = [h for b in booked.values() for h in [b["events"], *b["observables"].values(), *b["variance"].values(), *b["dimuon"].values()]]
    print(f"{len(samples)} samples, {len(handles)} results, one event loop per sample...", flush=True)
    ROOT.RDF.RunGraphs(handles)
    print(f"Event loops done after {time.time() - start:.0f} s", flush=True)

    configs = {name: open(os.path.join(CONFIG_DIR, name)).read() for name in sorted(os.listdir(CONFIG_DIR)) if name.endswith(".yaml")}
    commit = GitCommit()
    for sample in samples:
        b = booked[sample.name]
        is_dy = sample.role in DY_ROLES
        meta = {"sample": sample.name, "role": sample.role, "group": sample.group or "", "scale": sample.scale,
                "label": sample.label or "", "colour": sample.colour or "", "maxevents": -1 if args.maxevents is None else args.maxevents,
                "events": int(b["events"].GetValue()), "commit": commit, "created": time.strftime("%Y-%m-%d %H:%M:%S")}
        obs_arrays = {obs: (FINE_EDGES[obs], *Arrays(h.GetValue())) for obs, h in b["observables"].items()}
        variance = {}
        for obs in observables:
            rows = list(range(n_var)) if is_dy else []
            variance[obs] = (FINE_EDGES[obs], rows, {name: Arrays(b["variance"][(obs, name)].GetValue())[0] for name in SUMS})
        dimuon = {var: (BINNING[var], *Arrays(h.GetValue())) for var, h in b["dimuon"].items()}
        path = os.path.join(out, f"{sample.name}.h5")
        WriteSampleFile(path, meta, selections if is_dy else [], obs_arrays, variance, dimuon, configs)
        print(f"  {sample.name} ({sample.role}): {meta['events']} events -> {path} ({os.path.getsize(path) / 1e6:.1f} MB)")
    print(f"make_histos.py: done after {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
