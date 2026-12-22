#!/usr/bin/env python3
# Enhancement factor of the DY w.r.t. MinBias from the two methods of NanoAOD_Plotting.py, on one plot, per observable:
#   - histogram ratio (ratio pad of Histograms()): E(x) = (1/N_DY dN_DY/dx) / (1/N_MB dN_MB/dx), DY data minus the MC
#     backgrounds, MC DY alone
#   - rapidity variance method ("_Normalised" plot of RapidityVarianceMethod()): Var^-1(y_had)(x) / <Var^-1>_MB
# Both have a MinBias-weighted mean of 1 over the observable bins, so they are on the same scale.
#
# Same selection and bins for both: DY (data, MC and backgrounds) with the mZ analysis filters (both muons in MUON_PT_CUT,
# dimuon mass in MASS_WINDOW) and p^mumu_T < --dimuon-pt-max (4 GeV, as RapidityVarianceMethod()); MinBias without cuts.
# Bins of the observables: those of RapidityVarianceMethod() (OBS_EDGES).
#
# One event loop for everything: per sample and observable four weighted histograms on the same bins, sum w (all events),
# and sum w, w*y, w*y^2 (events with a defined event rapidity y). The first gives the histogram ratio, the others the
# variance Var = <y^2> - <y>^2, so the backgrounds are subtracted from the DY data bin by bin, moment by moment. All
# histograms are booked first and filled by one ROOT.RDF.RunGraphs call: each file is read once, the files in parallel.
# The sums are saved to an .npz next to the plots: --replot <npz> redraws the plots from them without the event loop.
#
#   python3 EnhancementFactorComparison.py --nthreads 32                  # all observables of OBS_EDGES
#   python3 EnhancementFactorComparison.py --vars PFCands_Ht --maxevents 100000
#   python3 EnhancementFactorComparison.py --replot Plots_BasedOnWMassSelection/EnhancementFactorComparison/EnhancementFactorComparison_Sums_DiMuonPt4GeV.npz

import argparse
import array
import os
import time

import matplotlib.pyplot as plt
import numpy as np
import ROOT

from config import MASS_WINDOW, MUON_PT_CUT, XSEC_DY
from samples import BackgroundDataframes, MakeDataframes, MCScale

# bins of the observables (RapidityVarianceMethod()), shared by both methods
OBS_EDGES = {
    "PFCands_Ht": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120],
    "PFCands_Pt2sum": [0, 10, 20, 30, 40, 50, 60, 70, 100, 150, 200, 250, 300, 350, 400],
    "PFCands_Psum": [0, 10, 20, 30, 40, 50, 60, 70, 100, 150, 200, 250, 300, 350, 400],
    "PFCands_P2sum": [0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 250, 300, 400, 500, 600, 800, 1000],
    "nPFCands": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20, 25, 30, 40, 50],
    "PFCands_InvariantMass": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160],
}
OBS_LABEL = {
    "PFCands_Ht": (r"$H_{T}$", "GeV"),
    "PFCands_Pt2sum": (r"$\sum p^{2}_{T}$", r"GeV$^{2}$"),
    "PFCands_Psum": (r"$\sum p$", "GeV"),
    "PFCands_P2sum": (r"$\sum p^{2}$", r"GeV$^{2}$"),
    "nPFCands": (r"$N^\mathrm{charged}_\mathrm{PF}$", ""),
    "PFCands_InvariantMass": (r"$m_\mathrm{inv}$", "GeV"),
}

# "DY": DY data minus the backgrounds (DY data alone without the absolute normalisation of the MC)
SAMPLES = ("DY", "MCDY", "MinBias", "MCMinBias")
# EF_w: event weight (nominal_weight, 1 if the file has none); EF_wv, EF_wy, EF_wy2: w, w*y, w*y^2 for the events with a
# defined event rapidity y, 0 otherwise (no PF candidates)
MOMENTS = ("w", "wv", "wy", "wy2")

COLOUR_DY, COLOUR_MINBIAS = "#7B2D8B", "#C84B00"  # as RapidityVarianceMethod()
# variance curves: label, colour, line style, marker, as RapidityVarianceMethod()
VAR_STYLE = {
    "DY": ("DY", COLOUR_DY, "-", "o"),
    "MCDY": ("MC DY", COLOUR_DY, "--", "o"),
    "MinBias": ("MinBias", COLOUR_MINBIAS, "-", "s"),
    "MCMinBias": ("MC MinBias", COLOUR_MINBIAS, "--", "s"),
}

# rapidity of the sum of the massless PF candidates (E = pT cosh(eta), as VarianceCalculation()): only E and pz enter, so
# it equals PFSelection_PFCands_SumP.Rapidity() without building the four-vectors. NaN without candidates
ROOT.gInterpreter.Declare(r"""
#include <cmath>
#include <limits>
template <typename T, typename U>
double EFEventRapidity(const ROOT::VecOps::RVec<T> &pt, const ROOT::VecOps::RVec<U> &eta)
{
    double e = 0.0, pz = 0.0;
    for (std::size_t i = 0; i < pt.size(); ++i) {
        e += pt[i] * std::cosh(double(eta[i]));
        pz += pt[i] * std::sinh(double(eta[i]));
    }
    if (e - pz <= 0.0 || e + pz <= 0.0) return std::numeric_limits<double>::quiet_NaN();
    return 0.5 * std::log((e + pz) / (e - pz));
}
""")


def AddMoments(df):
    w = "nominal_weight" if "nominal_weight" in df.GetColumnNames() else "1.0"
    return (df.Define("EF_w", f"double({w})")
              .Define("EF_y", "EFEventRapidity(PFSelection_PFCands_pt, PFSelection_PFCands_eta)")
              .Define("EF_ok", "std::isfinite(EF_y)")
              .Define("EF_wv", "EF_ok ? EF_w : 0.0")
              .Define("EF_wy", "EF_ok ? EF_w * EF_y : 0.0")
              .Define("EF_wy2", "EF_ok ? EF_w * EF_y * EF_y : 0.0"))


def BookMoments(df, name, observables):
    # {(var, moment): histogram pointer} on the observable bins, each filled with the weight of its moment
    booked = {}
    for var in observables:
        edges = array.array("d", OBS_EDGES[var])
        for m in MOMENTS:
            booked[(var, m)] = df.Histo1D((f"h_EF_{name}_{var}_{m}", "", len(edges) - 1, edges), f"PFSelection_{var}", f"EF_{m}")
    return booked


def ToArrays(h, scale=1.0):
    # (sum, sum of squared weights) per bin, without under- / overflow, scaled by scale
    bins = range(1, h.GetNbinsX() + 1)
    return (np.array([h.GetBinContent(i) for i in bins]) * scale,
            np.array([h.GetBinError(i) ** 2 for i in bins]) * scale ** 2)


def FillMoments(dfs, observables, pt_max, maxevents):
    # the single event loop: {var: {sample: {moment: (sum, sumw2)}}}, and whether backgrounds were subtracted
    df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias = dfs

    muon_pt_filter = " && ".join(f"{muons}_pt0 > {MUON_PT_CUT[0]} && {muons}_pt0 < {MUON_PT_CUT[1]}" for muons in ["trigMuons", "nonTrigMuons"])
    dy_filter = f"{muon_pt_filter} && DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]} && DiMuon_Pt < {pt_max}"

    def DY(df):
        return AddMoments(df.Filter(dy_filter, "mZ filters and dimuon pT cut"))

    samples = {  # name: (dataframe, scale)
        "DataDY": (DY(df_SingleMuon), 1.0),
        "MCDY": (DY(df_MCDYJets), 1.0),
        "MinBias": (AddMoments(df_MinBias), 1.0),
        "MCMinBias": (AddMoments(df_MCMinBias), 1.0),
    }
    # backgrounds with the cuts of the DY MC, each sample to its xsec * lumi (Events as the data), subtracted from the DY
    # data. Only with the absolute normalisation of the DY MC (BackgroundDataframes)
    background_samples = []
    for bkg_samples in BackgroundDataframes(MCScale(df_MCDYJets, "MCDY", XSEC_DY), maxevents).values():
        for sample, (df_bkg, scale) in bkg_samples.items():
            samples[sample] = (DY(df_bkg), scale)
            background_samples.append(sample)

    booked = {name: BookMoments(df, name, observables) for name, (df, _) in samples.items()}
    print(f"\nRunning one event loop over {len(samples)} samples ({sum(len(b) for b in booked.values())} histograms)...")
    ROOT.RDF.RunGraphs([ptr for ptrs in booked.values() for ptr in ptrs.values()])

    moments = {}
    for var in observables:
        sums = {name: {m: ToArrays(booked[name][(var, m)].GetValue(), scale) for m in MOMENTS}
                for name, (_, scale) in samples.items()}
        dy = {}
        for m in MOMENTS:
            content, sumw2 = sums["DataDY"][m]
            for sample in background_samples:
                content = content - sums[sample][m][0]
                sumw2 = sumw2 + sums[sample][m][1]  # statistical errors in quadrature
            dy[m] = (content, sumw2)
        if background_samples and sums["DataDY"]["w"][0].sum() > 0:
            share = 1 - dy["w"][0].sum() / sums["DataDY"]["w"][0].sum()
            print(f"{var}: subtracted backgrounds are {share * 100:.2f}% of the DY data")
        moments[var] = {"DY": dy, "MCDY": sums["MCDY"], "MinBias": sums["MinBias"], "MCMinBias": sums["MCMinBias"]}
    return moments, bool(background_samples)


def SaveSums(path, moments, with_bkg, pt_max):
    flat = {"with_backgrounds": np.array(with_bkg), "dimuon_pt_max": np.array(pt_max)}
    for var, samples in moments.items():
        flat[f"{var}__edges"] = np.array(OBS_EDGES[var], dtype=float)
        for sample, ms in samples.items():
            for m, (content, sumw2) in ms.items():
                flat[f"{var}__{sample}__{m}__sum"] = content
                flat[f"{var}__{sample}__{m}__sumw2"] = sumw2
    np.savez(path, **flat)
    print(f"Saved sums: {path}")


def LoadSums(path):
    # {var: {sample: {moment: (sum, sumw2)}}}, {var: edges}, whether backgrounds were subtracted, dimuon pT cut
    f = np.load(path)
    moments, edges = {}, {}
    for key in f.files:
        parts = key.split("__")
        if len(parts) == 2:
            edges[parts[0]] = f[key]
        elif len(parts) == 4:
            var, sample, m, kind = parts
            entry = moments.setdefault(var, {}).setdefault(sample, {}).setdefault(m, [None, None])
            entry[0 if kind == "sum" else 1] = f[key]
    return moments, edges, bool(f["with_backgrounds"]), float(f["dimuon_pt_max"])


def HistogramRatio(num, den):
    # (num_i / sum num) / (den_i / sum den), both normalised over the observable bins (NormaliseHist() of Histograms(),
    # the bin widths cancel); errors: relative statistical errors in quadrature, as TH1::Divide in Histograms()
    (n, n2), (d, d2) = num, den
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = (n / n.sum()) / (d / d.sum())
        error = np.abs(ratio) * np.sqrt(n2 / n ** 2 + d2 / d ** 2)
    good = (n > 0) & (d > 0)
    return np.where(good, ratio, np.nan), np.where(good, error, np.nan)


def InverseVariance(ms):
    # 1 / Var(y) per bin from the moments, NaN where not defined
    s0, s1, s2 = ms["wv"][0], ms["wy"][0], ms["wy2"][0]
    with np.errstate(divide="ignore", invalid="ignore"):
        var = s2 / s0 - (s1 / s0) ** 2
        return np.where((s0 > 0) & (var > 0), 1.0 / var, np.nan)


def Plot(var, edges, moments, with_bkg, pt_max, var_samples, out_dir, out_suffix):
    edges = np.asarray(edges, dtype=float)
    centres = 0.5 * (edges[1:] + edges[:-1])
    obs_symbol, obs_unit = OBS_LABEL[var]
    obs_tag = var if var == "nPFCands" else var.replace("PFCands_", "")

    data_label = "Data DY $-$ MC Bkg." if with_bkg else "Data DY"
    # histogram ratio: (label, numerator, denominator, colour, line style), as the ratio pad of Histograms()
    hist_curves = [(f"{data_label} / MinBias", "DY", "MinBias", "black", "-"),
                   ("MC DY / MC MinBias", "MCDY", "MCMinBias", "#808080", "--")]

    # <1/Var>_MB: 1/Var averaged over the MinBias events (weighted sum of the bins), data and MC each with their own MinBias
    mean_inv_var = {}
    for mb in ("MinBias", "MCMinBias"):
        inv, n = InverseVariance(moments[mb]), moments[mb]["wv"][0]
        good = np.isfinite(inv)
        mean_inv_var[mb] = np.sum(n[good] * inv[good]) / np.sum(n[good])

    fig, ax = plt.subplots(figsize=(10, 5.5))
    for edge in edges:
        ax.axvline(edge, color="grey", linestyle="--", linewidth=0.5)
    ax.axhline(1.0, color="grey", linestyle="-", linewidth=0.8)

    table = {}
    hist_handles = []
    for label, num, den, colour, ls in hist_curves:
        ratio, error = HistogramRatio(moments[num]["w"], moments[den]["w"])
        table[f"E_hist {num}"] = ratio
        ax.stairs(ratio, edges, baseline=None, color=colour, linestyle=ls, linewidth=1.6)
        hist_handles.append(ax.errorbar(centres, ratio, yerr=error, fmt="o", color=colour, markersize=5, elinewidth=1.2,
                                        label=label))

    var_handles = []
    for sample in var_samples:
        label, colour, ls, marker = VAR_STYLE[sample]
        mb = "MCMinBias" if sample.startswith("MC") else "MinBias"
        normalised = InverseVariance(moments[sample]) / mean_inv_var[mb]
        table[f"R_var {sample}"] = normalised
        var_handles += ax.plot(centres, normalised, color=colour, linestyle=ls, marker=marker, linewidth=1.8,
                               markersize=6, markerfacecolor="white", label=label)

    ax.set_xticks(edges)
    ax.set_xticklabels([f"{e:g}" for e in edges], fontsize=9)
    pad = 0.02 * (edges[-1] - edges[0])
    ax.set_xlim(edges[0] - pad, edges[-1] + pad)
    ax.set_ylim(bottom=0)
    ax.set_xlabel(f"{obs_symbol} [{obs_unit}]" if obs_unit else obs_symbol, fontsize=13)
    ax.set_ylabel("Enhancement factor", fontsize=13)

    # right of the plot, from the top: the DY selection, then one legend per method; they never cover the points. Each
    # block starts below the one above it, measured after drawing, so they never overlap
    def Below(artist, gap=0.04):
        fig.canvas.draw()
        return artist.get_window_extent().transformed(ax.transAxes.inverted()).y0 - gap

    legend_cuts = ax.legend(handles=[], title="DY selection\n"
                            fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{T}} < {MUON_PT_CUT[1]}$ GeV" "\n"
                            fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV" "\n"
                            fr"$p^{{\mu\mu}}_{{T}} < {pt_max:g}$ GeV",
                            loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=False, title_fontsize=10, alignment="left")
    legend_cuts.get_title().set_color(COLOUR_DY)
    ax.add_artist(legend_cuts)
    legend_hist = ax.legend(handles=hist_handles, title="Histogram ratio DY / MinBias", loc="upper left",
                            bbox_to_anchor=(1.01, Below(legend_cuts)), frameon=False, fontsize=10, title_fontsize=10,
                            alignment="left")
    ax.add_artist(legend_hist)
    ax.legend(handles=var_handles,
              title="Rapidity variance method\n" + r"$\mathrm{Var}^{-1}(y_\mathrm{had})\ /\ \langle \mathrm{Var}^{-1} \rangle_\mathrm{MB}$",
              loc="upper left", bbox_to_anchor=(1.01, Below(legend_hist)), frameon=False, fontsize=10, title_fontsize=10,
              handlelength=2.5, alignment="left")

    os.makedirs(out_dir, exist_ok=True)
    output = f"{out_dir}/EnhancementFactorComparison_{obs_tag}_MZFilters_DiMuonPt{pt_max:g}GeV{out_suffix}.pdf"
    fig.savefig(output, bbox_inches="tight", bbox_extra_artists=[legend_cuts, legend_hist])  # add_artist legends are not in the tight box
    plt.close(fig)
    print(f"\nSaved plot: {output}")

    # values per bin in the terminal
    print(f"{'bin':>16}" + "".join(f"{name:>18}" for name in table))
    for i in range(len(centres)):
        print(f"{f'[{edges[i]:g}, {edges[i + 1]:g})':>16}" + "".join(f"{values[i]:>18.4f}" for values in table.values()))


def parse_args():
    parser = argparse.ArgumentParser(description="Enhancement factor from the histogram ratio and from the rapidity variance method on one plot")
    parser.add_argument("--vars", nargs="+", choices=list(OBS_EDGES), default=None,
                        help="observables (default: all of OBS_EDGES, or all in the --replot file)")
    parser.add_argument("--dimuon-pt-max", type=float, default=4.0, help="DY cut p^mumu_T < this (GeV), default 4")
    parser.add_argument("--var-samples", nargs="+", choices=SAMPLES, default=list(SAMPLES),
                        help="curves of the rapidity variance method on the plot (default: all four)")
    parser.add_argument("--maxevents", type=int, default=None, help="only the first N events of each file")
    parser.add_argument("--nthreads", type=int, default=1, help="threads for RDataFrame")
    parser.add_argument("--output-suffix", default="", help="suffix of the output file names")
    parser.add_argument("--outdir", default="Plots_BasedOnWMassSelection/EnhancementFactorComparison", help="output folder")
    parser.add_argument("--replot", default=None, metavar="NPZ",
                        help="redraw from the sums saved by a previous run, without the event loop")
    return parser.parse_args()


def main():
    start = time.time()
    args = parse_args()

    if args.replot:
        moments, edges, with_bkg, pt_max = LoadSums(args.replot)
        observables = [v for v in (args.vars or moments) if v in moments]
    else:
        if args.nthreads > 1:
            if args.maxevents is not None:
                print("WARNING: --maxevents uses RDataFrame.Range(), which is incompatible with EnableImplicitMT: single-threaded")
            else:
                ROOT.ROOT.EnableImplicitMT(args.nthreads)
        observables = args.vars or list(OBS_EDGES)
        pt_max = args.dimuon_pt_max
        moments, with_bkg = FillMoments(MakeDataframes(args.maxevents), observables, pt_max, args.maxevents)
        edges = {var: OBS_EDGES[var] for var in observables}
        os.makedirs(args.outdir, exist_ok=True)
        SaveSums(f"{args.outdir}/EnhancementFactorComparison_Sums_DiMuonPt{pt_max:g}GeV{args.output_suffix}.npz",
                 moments, with_bkg, pt_max)

    for var in observables:
        Plot(var, edges[var], moments[var], with_bkg, pt_max, args.var_samples, args.outdir, args.output_suffix)

    print(f"\nTotal execution time: {time.time() - start:.2f} seconds")


if __name__ == "__main__":
    main()
