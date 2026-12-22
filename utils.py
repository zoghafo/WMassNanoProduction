"""Helper functions of NanoAOD_Plotting.py.

Dataframes, histograms and their normalisation, yields, quantile maps of the impact parameter (and their cache), the
rapidity variance, axis styling, slice colours. The configuration (files, backgrounds, cuts, observables, binning) is in
config.py, read from configurations/; the plotting functions, parse_args() and main() are in NanoAOD_Plotting.py.
"""
import array
import ctypes
import hashlib
import inspect
import json
import math
import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import ROOT
from matplotlib.colors import to_hex
from matplotlib.ticker import FuncFormatter

from config import (
    BACKGROUND_FILES, BACKGROUNDS, BINNING, CMS_GROUPS_MLL, CMS_YIELDS_MLL, FILES, IP_B_BINS, NORMALISATION_FILES,
    SIGMAEFFNEW_CACHE_DIR, XSEC_DY,
)


# ----------------------------------------------------------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------------------------------------------------------

def MakeDataframes(maxevents=None):

    df_SingleMuon = ROOT.RDataFrame("Events", FILES[0])
    df_MinBias = ROOT.RDataFrame("Events", FILES[1])
    df_MCDYJets = ROOT.RDataFrame("Events", FILES[2])
    df_MCMinBias = ROOT.RDataFrame("Events", FILES[3])
    # print("DataFrames created for SingleMuon, MinBias, MCDY, and MCMinBias datasets.")

    if maxevents is not None:
        print(f"\nProcessing only the first {maxevents} Events from each file.")
        print("\n-------------------------------------------\n")
        df_SingleMuon = df_SingleMuon.Range(maxevents)
        df_MinBias = df_MinBias.Range(maxevents)
        df_MCDYJets = df_MCDYJets.Range(maxevents)
        df_MCMinBias = df_MCMinBias.Range(maxevents)

    # One MC DY event has genWeight ~3e16 (all others < 1e5): veto generator weight outliers
    df_MCDYJets = df_MCDYJets.Filter("std::abs(genWeight) < 1e6", "genWeight outlier veto")

    return df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias

def DiMuonPtCut(df, pt_cut):
    df = df.Filter(f"DiMuon_Pt < {pt_cut}")
    return df

def MakeHist(df, var, label, y_title, bins, hist_name, axis="raw"):
    
    # Detect binning format
    if len(bins) == 3:
        # Uniform binning: [nbins, xlow, xup]
        if axis == "raw":
            h = df.Histo1D(
                (hist_name, label, int(bins[0]), bins[1], bins[2]),
                f"PFSelection_{var}" if not var.startswith("DiMuon_") else var,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
        elif axis == "quantile":
            q_column = f"{var}_InvQ"
            h = df.Histo1D(
                (hist_name, label, int(bins[0]), bins[1], bins[2]),
                q_column,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
        elif axis == "IP":
            b_column = f"{var}_b"
            h = df.Histo1D(
                (hist_name, label, int(bins[0]), bins[1], bins[2]),
                b_column,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
    else:
        if not isinstance(bins, array.array):
            bins = array.array("d", bins)
        
        if axis == "raw":
            h = df.Histo1D(
                (hist_name, label, len(bins) - 1, bins),
                f"PFSelection_{var}" if not var.startswith("DiMuon_") else var,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
        elif axis == "quantile":
            q_column = f"{var}_InvQ"
            h = df.Histo1D(
                (hist_name, label, len(bins) - 1, bins),
                q_column,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
        elif axis == "IP":
            b_column = f"{var}_b"
            h = df.Histo1D(
                (hist_name, label, len(bins) - 1, bins),
                b_column,
                *(["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else [])
            )
    
    return h


def NormaliseHist(hist, width=False):
    print(f"Normalising histogram '{hist.GetName()}' with width={width}")

    integral = hist.Integral()
    if integral > 0:
        if width:
            hist.Scale(1.0 / integral, "width")
        else:
            hist.Scale(1.0 / integral)
    else:
        print(f"Warning: histogram '{hist.GetName()}' has zero integral; skipping normalization")
    hist.SetStats(0)

def MCScale(df_MC, sample="MCDY", xsec=XSEC_DY):
    # xsec [pb] * lumi [/fb] * 1000 / weight_sum of the MC sample (key of NORMALISATION_FILES), or None (MC is then scaled to the data yield)
    files = {name: NORMALISATION_FILES[name] for name in ["SingleMuon", sample]}
    if "nominal_weight" not in df_MC.GetColumnNames():
        print(f"Absolute MC normalisation off: the {sample} file has no nominal_weight")
        return None
    try:
        lumi = pd.read_csv(files["SingleMuon"], delimiter="\t", index_col=0).loc["lumi"].iloc[0]
        weight_sum = pd.read_csv(files[sample], delimiter="\t", index_col=0).loc["weight_sum"].iloc[0]
    except (FileNotFoundError, KeyError):
        print(f"Absolute MC normalisation off: no lumi / weight_sum row in {files}")
        return None
    if pd.isna(lumi) or pd.isna(weight_sum):
        print(f"Absolute MC normalisation off: empty lumi / weight_sum in {files}")
        return None

    scale = xsec * float(lumi) * 1000 / float(weight_sum)
    print(f"Absolute MC normalisation of {sample}: {xsec:.6g} pb * {float(lumi):.4f} /fb * 1000 / {float(weight_sum):.6g} = {scale:.6g}")
    return scale


def BackgroundDataframes(mc_scale_DY, maxevents=None):
    # Selected events of the backgrounds (BACKGROUNDS) with the genWeight outlier veto of the DY MC (MakeDataframes), and the
    # xsec * lumi scale of each sample: {background: {sample: (dataframe, scale)}}. No other cuts: each plot applies those of
    # the DY MC the backgrounds are added to. Only with the absolute normalisation of the DY MC (mc_scale_DY): if the DY MC
    # is scaled to the data yield, the plots show the DY MC alone. A background is used only if all its samples are there
    backgrounds = {}
    if mc_scale_DY is None:
        print("Backgrounds off: no absolute normalisation of the DY MC")
        return backgrounds
    for bkg_name, bkg in BACKGROUNDS.items():
        samples = {}
        for sample, xsec in bkg["samples"].items():
            if not os.path.exists(BACKGROUND_FILES[sample]):
                print(f"{bkg_name} background off: {BACKGROUND_FILES[sample]} not found")
                break
            df_bkg = ROOT.RDataFrame("Events", BACKGROUND_FILES[sample])
            if maxevents is not None:
                df_bkg = df_bkg.Range(maxevents)
            df_bkg = df_bkg.Filter("std::abs(genWeight) < 1e6", "genWeight outlier veto")  # as the DY MC (MakeDataframes)
            mc_scale_bkg = MCScale(df_bkg, sample, xsec)
            if mc_scale_bkg is None:
                print(f"{bkg_name} background off: no absolute normalisation of {sample}")
                break
            samples[sample] = (df_bkg, mc_scale_bkg)
        else:
            backgrounds[bkg_name] = samples
    return backgrounds


def LumiLabel():
    # "<lumi> fb^{-1} (13 TeV)" from the SingleMuon normalisation file, "(13 TeV)" if the lumi is not available
    try:
        lumi = pd.read_csv(NORMALISATION_FILES["SingleMuon"], delimiter="\t", index_col=0).loc["lumi"].iloc[0]
    except (FileNotFoundError, KeyError):
        return "(13 TeV)"
    return "(13 TeV)" if pd.isna(lumi) else f"{float(lumi):.1f} fb^{{-1}} (13 TeV)"


def YieldAndError(hist):
    # number of events and its uncertainty in the plotted range; the histograms are per GeV, so integrate with the bin widths
    error = ctypes.c_double(0.0)
    value = hist.IntegralAndError(1, hist.GetNbinsX(), error, "width")
    return value, error.value


def PrintYields(var, h_data, mc_hists, selection):
    # Yields in the terminal as the WRemnants plotting logs: stacked processes (each MC process) and unstacked processes
    # (data and the total prediction), with the absolute normalisation (xsec * lumi) and normalised to data as the CMS plot,
    # then grouped as the CMS plot next to the CMS yields. mc_hists: {process: histogram per GeV}, stacked from the first one.
    # Uncertainties: sqrt(N) for data, MC statistical only for the prediction (CMS: from the fit, with systematics)
    line = "-" * 80
    data, data_unc = YieldAndError(h_data)
    yields = {name: YieldAndError(h) for name, h in mc_hists.items()}
    pred = sum(value for value, _ in yields.values())
    pred_unc = math.sqrt(sum(error ** 2 for _, error in yields.values()))
    if data <= 0 or pred <= 0:
        print(f"{var}: no yields to print (data {data}, prediction {pred})")
        return
    norm_to_data = data / pred

    def table(rows):
        df = pd.DataFrame(rows, columns=["Process", "Yield", "Uncertainty"])
        df["Ratio to Data (%)"] = df["Yield"] / data * 100
        return df.to_string(float_format=lambda x: f"{x:.2f}")

    print(f"\n{line}\nYields of the {var} plot: {selection}\n"
          f"Uncertainties: data sqrt(N), prediction MC statistical only\n{line}")
    for title, scale in [("prediction normalised to xsec * lumi", 1.0),
                         (f"prediction normalised to data (x {norm_to_data:.5f}), as the CMS plot", norm_to_data)]:
        print(f"{line}\nYield information for Stacked processes, {title}\n{line}")
        print(table([(name, value * scale, error * scale) for name, (value, error) in yields.items()]))
        print(f"\nYield information for Unstacked processes, {title}\n{line}")
        print(table([("Data", data, data_unc), ("Inclusive", pred * scale, pred_unc * scale)]))
        print(f"\n===> Sum unstacked to data is {pred * scale / data * 100:.2f}%")

    # grouped as the CMS plot, both normalised to data: compare the shares of the prediction, since the data samples differ
    rows = []
    for group, members in CMS_GROUPS_MLL.items():
        found = [name for name in members if name in yields]
        value = sum(yields[name][0] for name in found) * norm_to_data
        error = math.sqrt(sum(yields[name][1] ** 2 for name in found)) * norm_to_data
        cms_value, cms_error = CMS_YIELDS_MLL[group]
        missing = [name for name in members if name not in yields]
        rows.append((group + (f" (without {', '.join(missing)})" if missing else ""), value, error, value / data * 100,
                     cms_value, cms_error, cms_value / CMS_YIELDS_MLL["Data"][0] * 100))
    rows.append(("Data", data, data_unc, 100.0, *CMS_YIELDS_MLL["Data"], 100.0))
    df = pd.DataFrame(rows, columns=["Process", "Yield", "Uncertainty", "Share (%)", "CMS yield", "CMS uncertainty", "CMS share (%)"])
    print(f"\n{line}\nComparison with the CMS plot (SMP-23-002 Fig. B.1), grouped as CMS, prediction normalised to data\n{line}")
    print(df.to_string(float_format=lambda x: f"{x:.2f}"))
    print(f"\n===> Data / CMS data = {data / CMS_YIELDS_MLL['Data'][0] * 100:.2f}%\n{line}\n")


def parse_pt_cuts(pt_cuts):
    print("parse_pt_cuts called with:", pt_cuts)
    print("types:", [type(x) for x in pt_cuts])

    if pt_cuts is None or len(pt_cuts) == 0:
        return [None]

    parsed = []

    for cut in pt_cuts:
        print("processing:", cut, type(cut))

        if cut is None or str(cut).lower() == "none":  # None: the default of --pt-cuts
            parsed.append(None)
        else:
            parsed.append(float(cut))

    return parsed




def BuildQuantile(df, var, map_name):

    # Histogram used to build the CDF
    h_ptr = MakeHist(df, var, "", "", BINNING[var], f"h_{map_name}_{var}_quantile")
    h = h_ptr.GetValue()
    total = h.Integral()

    if total <= 0:
        print(f"Warning: {map_name} histogram for '{var}' is empty")
        return False


    # Store bin edges and CDF values
    bin_edges = [h.GetBinLowEdge(1)]
    cdf_values = [0.0]

    cumulative = 0.0

    for i in range(1, h.GetNbinsX()+1):

        cumulative += h.GetBinContent(i)

        edge = h.GetBinLowEdge(i+1)

        cdf = cumulative / total

        bin_edges.append(edge)
        cdf_values.append(cdf)


    edges_cpp = ", ".join(f"{x:.17g}" for x in bin_edges)
    cdf_cpp = ", ".join(f"{x:.17g}" for x in cdf_values)


    ROOT.gInterpreter.Declare(
        f"""
        namespace {var}InvQMap{map_name} {{
        static const std::vector<double> edges = {{{edges_cpp}}};
        static const std::vector<double> cdf = {{{cdf_cpp}}};


        double eval(double x) {{
            if(edges.empty())
                return 0.0;

            if(x <= edges.front())
                return 0.0;

            if(x >= edges.back())
                return 1.0;


            for(size_t i=1; i<edges.size(); i++) {{

                if(x < edges[i]) {{

                    double x1 = edges[i-1];
                    double x2 = edges[i];

                    double y1 = cdf[i-1];
                    double y2 = cdf[i];


                    return y1 +
                    (x-x1)*(y2-y1)/(x2-x1);
                }}
            }}

            return 1.0;
        }}

        }}
        """
    )


    print(f"Built quantile map {map_name} for {var}")

    return True


def ApplyQuantileAndIP(df, var, map_name):

    df = df.Define(f"{var}_InvQ", f"1.0 - {var}InvQMap{map_name}::eval(PFSelection_{var})")
    df = df.Define(f"{var}_b", f"TMath::Sqrt({var}_InvQ)")

    return df


def inverse_cdf_from_hist(h, target_cdf):
    # x where the CDF of h reaches target_cdf, linear within the bin. Not used at the moment
    total = h.Integral()
    if total <= 0:
        return None

    if target_cdf <= 0.0:
        return h.GetBinLowEdge(1)

    if target_cdf >= 1.0:
        return h.GetBinLowEdge(h.GetNbinsX() + 1)

    cumulative = 0.0
    prev_x = h.GetBinLowEdge(1)
    prev_cdf = 0.0

    for i in range(1, h.GetNbinsX() + 1):
        x = h.GetBinLowEdge(i + 1)
        cumulative += h.GetBinContent(i)
        cdf = cumulative / total

        if target_cdf <= cdf:
            if cdf == prev_cdf:
                return x
            frac = (target_cdf - prev_cdf) / (cdf - prev_cdf)
            return prev_x + frac * (x - prev_x)

        prev_x = x
        prev_cdf = cdf

    return h.GetBinLowEdge(h.GetNbinsX() + 1)


def VarianceCalculation(df, df_name, weight = False):

    col_names = list(df.GetColumnNames())

    if "PFSelection_PFCands_E" not in col_names:
        df = df.Define("PFSelection_PFCands_E", "PFSelection_PFCands_pt * cosh(PFSelection_PFCands_eta)")
        # print(f"PFSelection_PFCands_E column created in {df_name} Dataframe.")

    if "PFSelection_PFCands_P" not in col_names:
        df = df.Define("PFSelection_PFCands_P",
            """ROOT::VecOps::Construct<ROOT::Math::PtEtaPhiEVector>(
            PFSelection_PFCands_pt,
            PFSelection_PFCands_eta,
            PFSelection_PFCands_phi,
            PFSelection_PFCands_E)""")
        # print(f"PFSelection_PFCands_P column created in {df_name} Dataframe.")

    if "PFSelection_PFCands_SumP" not in col_names:
        df = df.Define("PFSelection_PFCands_SumP", "ROOT::VecOps::Sum(PFSelection_PFCands_P, ROOT::Math::PtEtaPhiEVector())")
        # print(f"PFSelection_PFCands_SumP column created in {df_name} Dataframe.")

    if "PFSelection_PFCands_EventRapidity" not in col_names:
        df = df.Define("PFSelection_PFCands_EventRapidity", "PFSelection_PFCands_SumP.Rapidity()")
        # print(f"PFSelection_PFCands_EventRapidity column created in {df_name} Dataframe.")


    if "PFSelection_PFCands_pToverE" not in col_names:
        df = df.Define("PFSelection_PFCands_pToverE", "PFSelection_PFCands_pt / PFSelection_PFCands_E")
        # print(f"PFSelection_PFCands_pToverE column created in {df_name} Dataframe.")

    print(f"Variance calculation columns created in {df_name} Dataframe.")

    return df

def InverseRapidityVariance(S, T, min_events=10):
    # 1/Var of the event rapidity per bin (of the observable or of the impact parameter) and its statistical uncertainty,
    # from the sums S_k = sum w*y^k and T_k = sum w^2*y^k (arrays over the bins): Var = S2/S0 - mu^2, mu = S1/S0.
    # Used by RapidityVarianceMethod() and EnhancementFactorComparison(). Uncertainty: each event an independent (Poisson)
    # contribution, one event of weight w changes Var by w * ((y - mu)^2 - Var) / S0 (linearised), so
    #   sigma^2(Var) = sum w^2 ((y - mu)^2 - Var)^2 / S0^2
    #                = [T4 - 4 mu T3 + 6 mu^2 T2 - 4 mu^3 T1 + mu^4 T0 - 2 Var (T2 - 2 mu T1 + mu^2 T0) + Var^2 T0] / S0^2
    #   sigma(1/Var) = sigma(Var) / Var^2
    # For the DY data the background events enter with weight -scale * w: their T_k are added with scale^2 (the callers).
    # Returns (1/Var, sigma(1/Var)), NaN where Var is not defined: no events, S0 <= 0 after the background
    # subtraction, Var <= 0, or fewer than min_events effective events n_eff = S0^2 / T0 (the number of events for
    # unit weights, e.g. the data). With one or two events (sparse bins of the slices) Var is rounding noise
    # (1/Var up to 1e17) or tiny, and its linearised uncertainty meaningless
    S0, S1, S2 = S
    T0, T1, T2, T3, T4 = T
    with np.errstate(divide="ignore", invalid="ignore"):
        mu = S1 / S0
        var = S2 / S0 - mu ** 2
        central4 = T4 - 4 * mu * T3 + 6 * mu ** 2 * T2 - 4 * mu ** 3 * T1 + mu ** 4 * T0  # sum w^2 (y - mu)^4
        central2 = T2 - 2 * mu * T1 + mu ** 2 * T0                                      # sum w^2 (y - mu)^2
        var_of_var = np.maximum(central4 - 2 * var * central2 + var ** 2 * T0, 0.0) / S0 ** 2
        good = (S0 > 0) & (var > 0) & (S0 ** 2 >= min_events * T0)
        return np.where(good, 1.0 / var, np.nan), np.where(good, np.sqrt(var_of_var) / var ** 2, np.nan)


def InverseVarianceRatio(num, den):
    # DY / MinBias of 1/Var(y_had) per bin: num, den = (1/Var, sigma) of the DY and of MinBias, each as drawn or not
    # normalised (the normalisation to <1/Var>_MB cancels). Uncertainty: the relative statistical uncertainties in
    # quadrature (the DY and MinBias are independent samples). Returns (ratio, uncertainty, ok), ok where both are defined.
    # Used by RapidityVarianceMethod() and EnhancementFactorComparison()
    (y_num, e_num), (y_den, e_den) = num, den
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = y_num / y_den
        error = np.abs(ratio) * np.sqrt((e_num / y_num) ** 2 + (e_den / y_den) ** 2)
    ok = np.isfinite(ratio) & np.isfinite(error) & (ratio > 0)
    return ratio, error, ok


def LogRatioRange(ax, values):
    # logarithmic y axis of a ratio pad around the values and 1 (DY / MinBias spans ~0.1 to ~10). Labels as plain numbers
    # (0.5, 1, 2 instead of 5x10^-1): the decades, and the minor ticks 2 and 5 when the pad spans less than 1.5 decades
    values = [v for v in values if np.isfinite(v) and v > 0] + [1.0]
    low, high = 0.7 * min(values), 1.4 * max(values)
    ax.set_yscale("log")
    ax.set_ylim(low, high)
    few_decades = np.log10(high / low) < 1.5

    def Minor(v, _):
        return f"{v:g}" if few_decades and round(v / 10 ** np.floor(np.log10(v)), 6) in (2.0, 5.0) else ""
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_minor_formatter(FuncFormatter(Minor))


def Cuts(bins):
    centers   = [0.5 * (a + b) for a, b in bins]
    edges     = sorted(set(edge for b in bins for edge in b))
    edges_arr = np.array(edges)
    return centers, edges, edges_arr


def SliceColours(n):
    # n colours (hex) for n slices on one plot (SigmaEffNew() second slices, Histograms() --oneplot). Up to 5: blue, aqua,
    # yellow, green, red, a set of the dataviz reference palette in which every pair stays apart on white, also for
    # colour-blind readers (all-pairs OKLab Delta E >= 17 normal vision, >= 8 CVD); up to 8 the whole palette in its fixed
    # order; up to 22 (e.g. the pT slices) one distinct colour each: 22 colours of the colorcet Glasbey palettes inside the
    # lightness / chroma range of the dataviz validator, chosen as far apart as possible and ordered so that neighbouring
    # slices differ most (adjacent pairs OKLab Delta E >= 19 normal vision, >= 12 CVD; any two >= 12 normal vision); more:
    # the viridis colour map. None of them is black or grey
    if n <= 5:
        return ["#257de0", "#00b894", "#f2a600", "#008a17", "#ec4647"][:n]
    if n <= 8:
        return ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"][:n]
    if n <= 22:
        return ["#876bd8", "#e28c62", "#216701", "#ba00fd", "#00af89", "#ff4bed", "#ca0044", "#ac93eb",
                "#6e00eb", "#2b8ad4", "#7242a3", "#903400", "#a8ba4b", "#0064a3", "#03c600", "#9e0174",
                "#1626ff", "#01baf6", "#fd1500", "#db05b1", "#8e7b01", "#c36690"][:n]
    return [to_hex(c) for c in plt.cm.viridis(np.linspace(0, 0.9, n))]


# ----------------------------------------------------------------------------------------------------------------------
# Quantile maps of the impact parameter of SigmaEffNew() (NanoAOD_Plotting.py) and their cache, also used by the plots
# against the impact parameter outside of SigmaEffNew(). The code of these helpers is part of the key of the cache
# ----------------------------------------------------------------------------------------------------------------------
# C++ namespaces of the quantile maps of SigmaEffNew(), {var}InvQMap<name> (ApplyQuantileAndIP), other than those of the
# other plots
SIGMAEFFNEW_MAPS = {"MinBias": "NewMB", "MCMinBias": "NewMCMB"}


def SigmaEffNewQuantileMap(h):
    # (edges, CDF) of the quantile map from the histogram of the observable in MinBias, as BuildQuantile(); None if empty
    total = h.Integral()
    if total <= 0:
        return None
    edges = [h.GetBinLowEdge(1)]
    cdf = [0.0]
    cumulative = 0.0
    for i in range(1, h.GetNbinsX() + 1):
        cumulative += h.GetBinContent(i)
        edges.append(h.GetBinLowEdge(i + 1))
        cdf.append(cumulative / total)
    return edges, cdf


def SigmaEffNewDeclareMap(var, map_name, edges, cdf):
    # the C++ quantile map {var}InvQMap{map_name}::eval, the same code as BuildQuantile(): linear interpolation of the CDF
    edges_cpp = ", ".join(f"{x:.17g}" for x in edges)
    cdf_cpp = ", ".join(f"{x:.17g}" for x in cdf)
    ROOT.gInterpreter.Declare(
        f"""
        namespace {var}InvQMap{map_name} {{
        static const std::vector<double> edges = {{{edges_cpp}}};
        static const std::vector<double> cdf = {{{cdf_cpp}}};


        double eval(double x) {{
            if(edges.empty())
                return 0.0;

            if(x <= edges.front())
                return 0.0;

            if(x >= edges.back())
                return 1.0;


            for(size_t i=1; i<edges.size(); i++) {{

                if(x < edges[i]) {{

                    double x1 = edges[i-1];
                    double x2 = edges[i];

                    double y1 = cdf[i-1];
                    double y2 = cdf[i];


                    return y1 +
                    (x-x1)*(y2-y1)/(x2-x1);
                }}
            }}

            return 1.0;
        }}

        }}
        """
    )


def SigmaEffNewBookMinBias(df, observables, map_name, b_bins):
    # impact parameter histograms of a MinBias sample for all observables, weighted with nominal_weight (1 without it), as
    # in SigmaEff()
    for var in observables:
        df = ApplyQuantileAndIP(df, var, map_name)
    weight = ["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else []
    return {var: df.Histo1D(ROOT.RDF.TH1DModel(f"h_SigmaEffNew_{map_name}_{var}_b", "", len(b_bins) - 1, b_bins), f"{var}_b", *weight)
            for var in observables}


def SigmaEffNewCacheKey(var, b_bins, maxevents):
    # everything the quantile maps and the MinBias histograms of var depend on: the MinBias files (path, size, time of the
    # last change), the binning of var, the b bins, --maxevents and the code that makes them. None: no cache
    try:
        files = {}
        for name, file in (("MinBias", FILES[1]), ("MCMinBias", FILES[3])):
            stat = os.stat(file)
            files[name] = [file, stat.st_size, int(stat.st_mtime)]
        code = "".join(inspect.getsource(f) for f in (MakeDataframes, MakeHist, ApplyQuantileAndIP, SigmaEffNewQuantileMap,
                                                       SigmaEffNewDeclareMap, SigmaEffNewBookMinBias))
    except (OSError, TypeError) as error:
        print(f"SigmaEffNew: no cache of the quantile maps ({error})")
        return None
    return {"var": var, "binning": [float(x) for x in BINNING[var]], "b_bins": [float(x) for x in b_bins],
            "maxevents": maxevents, "files": files, "code": hashlib.sha1(code.encode()).hexdigest()}


def SigmaEffNewCachePath(key):
    return os.path.join(SIGMAEFFNEW_CACHE_DIR, f"{key['var']}_{hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]}.json")


def IPQuantileMaps(observables, minbias_dfs, maxevents, who):
    # the quantile maps of the impact parameter of SigmaEffNew(): {var: {"MinBias": (edges, cdf), "MCMinBias": (edges, cdf)}},
    # minbias_dfs {"MinBias": dataframe, "MCMinBias": dataframe} as SigmaEffNew() gets them. From the cache of SigmaEffNew()
    # where it has them, the others from one pass over each MinBias sample (not saved: a cache file also holds the MinBias
    # b histograms of SigmaEffNew()). Observables with an empty MinBias histogram are left out
    b_bins = array.array("d", IP_B_BINS)
    maps = {}
    for var in observables:
        key = SigmaEffNewCacheKey(var, b_bins, maxevents)
        path = SigmaEffNewCachePath(key) if key is not None else None
        if not (path and os.path.exists(path)):
            continue
        try:
            with open(path) as f:
                cached = json.load(f)
            if cached.get("key") == key:
                maps[var] = {name: tuple(cached["maps"][name]) for name in minbias_dfs}
                print(f"{who}: quantile maps of {var} from {path}")
        except (OSError, ValueError, KeyError) as error:
            print(f"{who}: cannot read {path} ({error}), the maps are made again")
    missing = [var for var in observables if var not in maps]
    if missing:
        print(f"{who}: quantile maps of {missing} not in {SIGMAEFFNEW_CACHE_DIR}: one pass over each MinBias sample...")
        ptrs = {(name, var): MakeHist(df, var, "", "", BINNING[var], f"h_{who}_{name}_{var}_quantile")
                for name, df in minbias_dfs.items() for var in missing}
        ROOT.RDF.RunGraphs(list(ptrs.values()))
        for var in missing:
            var_maps = {name: SigmaEffNewQuantileMap(ptrs[(name, var)].GetValue()) for name in minbias_dfs}
            if all(m is not None for m in var_maps.values()):
                maps[var] = var_maps
            else:
                print(f"{who}: empty MinBias histogram of {var}, left out")
    return maps
