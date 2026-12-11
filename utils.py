"""Configuration and helper functions of NanoAOD_Plotting.py.

Configuration: input files, backgrounds and MC normalisation, the mZ-analysis cuts, observables with their labels and
binning, and the kinematic slices. Helpers: dataframes and event counts, histograms and their normalisation, yields,
quantile maps of the impact parameter (and their cache), the rapidity variance, legend and axis styling, slice colours.
The plotting functions, parse_args() and main() are in NanoAOD_Plotting.py.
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


# ----------------------------------------------------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------------------------------------------------

path = "/pnfs/psi.ch/cms/trivcat/store/user/zoghafoo/crabsubmission_files/selEvents_new"

scratch_path = os.environ.get("SCRATCH_DIR", "/scratch/zoghafoo")
print(f"Using scratch path: {scratch_path}")

DATASETS = [
            "SingleMuon",
            "MinBias",
            "MCDY",
            "MCMinBias"
           ]

FILES = [
         # with the 2016H v4 production of 6 Nov (16.81 /fb), job 569861
         f"{path}/SingleMuon_SelectedEvents_NewSelection_MuPtAbove15_NoMllCut_WRemnantsCorrections2.root",
         f"{path}/MinBias_SelectedEvents_NewSelection_WRemnantsCorrections.root",
         f"{path}/MCDY_SelectedEvents_NewSelection_MuPtAbove15_NoMllCut_WRemnantsCorrections.root",
         f"{path}/MCMinBias_SelectedEvents_NewSelection_WRemnantsCorrections.root"
        ]

# FILES = [
#          f"{path}/SingleMuon_SelectedEvents_RunII2016FGH_OldSelection_NoPFPtCut_NoWeights.root",
#          f"{path}/MinBias_SelectedEvents_RunII2016FGH_OldSelection_NoPFPtCut_NoWeights.root",
#          f"{path}/MCDY_SelectedEvents_OldSelection_NoPFPtCut_NoWeights.root",
#          f"{path}/MCMinBias_SelectedEvents_OldSelection_NoPFPtCut_NoWeights.root"
#         ]

# Absolute DY MC normalisation as WRemnants (datagroups.py): MC * xsec * lumi * 1000 / weight_sum
XSEC_DY = 2001.9  # pb, DY -> mumu in WRemnants (utilities/common.py, xsec_DYJetsToLL)
# *_TotalEvents_*.txt of the selection run that produced FILES: "lumi" row (/fb) of SingleMuon, "weight_sum" row of MCDY
NORMALISATION_FILES = {
    "SingleMuon": "/pnfs/psi.ch/cms/trivcat/store/user/zoghafoo/crabsubmission_files/selEvents_new/SingleMuon_TotalEvents_NewSelection_MuPtAbove15_NoMllCut_WRemnantsCorrections2.txt",
    "MCDY": "/pnfs/psi.ch/cms/trivcat/store/user/zoghafoo/crabsubmission_files/selEvents_new/MCDY_TotalEvents_NewSelection_MuPtAbove15_NoMllCut_WRemnantsCorrections.txt",
}

# Z -> tautau: at least one tau -> mu or e, BR_TAUToMU = 0.1739 and BR_TAUToE = 0.1782 (utilities/common.py Z_TAU_TO_LEP_RATIO)
Z_TAU_TO_LEP_RATIO = 1.0 - (1.0 - 0.1739 - 0.1782) ** 2
# Backgrounds stacked below the DY MC, the first one at the bottom. "samples": selection dataset name and cross section [pb]
# of WRemnants (datasetDict_2016PostVFP.py, utilities/common.py); each sample is normalised to xsec * lumi * 1000 / its
# weight_sum as the DY MC, and the samples of one background are summed. Colours of utilities/styles/styles.py, except
# Z -> tautau and Di-Boson: no purple, which is the DY colour of the observable plots.
# In all plots of Histograms(), on every axis and slice: stacked with the DY MC in the DiMuon_* plots, subtracted from the
# DY data in the observables compared to MinBias
BACKGROUND_SUFFIX = "NewSelection_MuPtAbove15_NoMllCut_WRemnantsCorrections"  # output suffix of their selection run
BACKGROUNDS = {
    "TTbar": {
        "samples": {"MCTTbar": 88.29},  # TTLeptonic_2016PostVFP (group "Top")
        "label": "t#bar{t}",
        "colour": "#008000",  # "green"
    },
    "SingleTop": {
        "samples": {  # group "Top", like ttbar
            "MCSingleTschanLepDecays": 3.609,  # SingleTschanLepDecays_2016PostVFP
            "MCSingleTtWAntitop": 19.55,  # SingleTtWAntitop_2016PostVFP
            "MCSingleTtWTop": 19.55,  # SingleTtWTop_2016PostVFP
            "MCSingleTtchanAntitop": 80.0,  # SingleTtchanAntitop_2016PostVFP
            "MCSingleTtchanTop": 134.2,  # SingleTtchanTop_2016PostVFP
        },
        "label": "Single top",
        "colour": "#90EE90",  # "lightgreen", next to the ttbar green
    },
    "Ztautau": {
        "samples": {"MCZtautau": XSEC_DY * Z_TAU_TO_LEP_RATIO},  # 1161.6 pb, Ztautau_2016PostVFP
        "label": "Z #rightarrow #tau#tau",
        "colour": "#BD1F01",  # red (WRemnants: purple #964a8b, too close to the DY purple)
    },
    "Diboson": {
        "samples": {  # group "Diboson"
            "MCWWTo2L2Nu": 12.6,
            "MCWWTo1L1Nu2Q": 52.146,
            "MCWZTo3LNu": 4.91,
            "MCWZTo2Q2L": 5.4341,
            "MCWZTo1L1Nu2Q": 11.781,
            "MCZZTo2L2Nu": 0.60,
            "MCZZTo2Q2L": 5.1,
        },
        "label": "Di-Boson",
        "colour": "#92DADD",  # light cyan (was purple #7A21DD, too close to the DY purple)
    },
    "PhotonInduced": {
        "samples": {  # group "PhotonInduced"
            "MCGGToLL": 14.93,  # GGToLL_2016PostVFP
            "MCQGToDYQTo2L": 1.373,  # QGToDYQTo2L_2016PostVFP
        },
        "label": "Photon Induced",
        "colour": "#FFD700",  # "gold"
    },
}
# selected events and normalisation file of each background sample
BACKGROUND_FILES = {}
for _background in BACKGROUNDS.values():
    for _sample in _background["samples"]:
        BACKGROUND_FILES[_sample] = f"{path}/{_sample}_SelectedEvents_{BACKGROUND_SUFFIX}.root"
        NORMALISATION_FILES[_sample] = f"{path}/{_sample}_TotalEvents_{BACKGROUND_SUFFIX}.txt"

# muon pT window of the WRemnants Z analyses (utilities/common.py get_default_ptbins, muon_selections.select_good_muons):
# 26 < corrected pT < 60 GeV for both muons
MUON_PT_CUT = (26, 60)
# dimuon mass window of the WRemnants Z analyses (utilities/common.py get_default_mz_window, muon_selections.select_z_candidate):
# 60 < mll < 120 GeV, applied to the DiMuon_Mass plot
MASS_WINDOW = (60, 120)

# Yields printed in the terminal for these plots, as the WRemnants plotting logs ("Yield information for Stacked/Unstacked
# processes", makeDataMCStackPlot.py and postfitPlots.py, datagroups.make_yields_df)
YIELD_VARIABLES = ["DiMuon_Mass"]
# CMS m(mumu) plot of SMP-23-002 Fig. B.1: log of postfitPlots.py (13 Sep 2024, --prefit --normToData --processGrouping z_dilepton).
# Prediction normalised to data; uncertainties from the fit (statistical and systematic). The label "Z/gamma*->mumu/tautau"
# means Z -> tautau is in the Z group, so "Other" holds the remaining backgrounds
CMS_YIELDS_MLL = {
    "Z/gamma*->mumu/tautau": (7498434.83, 12952.16),
    "Other": (26159.17, 1443.71),
    "Data": (7524594.0, 2743.10),
}
CMS_GROUPS_MLL = {
    "Z/gamma*->mumu/tautau": ["Zmumu", "Ztautau"],
    "Other": ["TTbar", "SingleTop", "Diboson", "PhotonInduced"],
}


VARIABLES = {
    "PFCands_pt": "p_{T} [GeV]",
    "PFCands_eta": "\\eta",
    "PFCands_phi": "\\phi",
    "PFCands_pvAssocQuality": "PV association quality",
    "nPFCands": "N^{PF}_{charged}",
    "PFCands_Ht": "H_{T} [GeV]",
    "PFCands_Pt2sum": "\\sum_{PF cands} p^{2}_{T} [GeV^{2}]",
    "PFCands_Psum": "\\sum_{PF cands} p [GeV]",
    "PFCands_P2sum": "\\sum_{PF cands} p^{2} [GeV^{2}]",
    "PFCands_InvariantMass": "m_{inv} [GeV]",
    "DiMuon_Mass": "m_{\\mu\\mu} [GeV]",
    "DiMuon_Pt": "p_{T}^{\\mu\\mu} [GeV]",
    "DiMuon_P": "p^{\\mu\\mu} [GeV]",
    "DiMuon_xmaxll": "x_{max}^{ll}",
    "DiMuon_xminll": "x_{min}^{ll}",
}

VARIABLESFORAVERAGE = {
    "PFCands_pt": ("\\bar{p}^{PF Cand.}_{T}", "[GeV]"),
    "PFCands_eta": ("\\eta", ""),
    "PFCands_phi": ("\\phi", ""),
    "PFCands_pvAssocQuality": ("PV association quality", ""),
    "nPFCands": ("N^{PF}_{charged}", ""),
    "PFCands_Ht": ("H_{T}", "[GeV]"),
    "PFCands_Pt2sum": ("\\sum_{PF cands} p^{2}_{T}", "[GeV^{2}]"),
    "PFCands_Psum": ("\\sum_{PF cands} p", "[GeV]"),
    "PFCands_P2sum": ("\\sum_{PF cands} p^{2}", "[GeV^{2}]"),
    "PFCands_InvariantMass": ("m_{inv}", "[GeV]"),
    "DiMuon_Mass": ("m_{\\mu\\mu}", "[GeV]"),
    "DiMuon_Pt": ("p_{T}^{\\mu\\mu}", "[GeV]"),
    "DiMuon_P": ("p^{\\mu\\mu}", "[GeV]"),
    "DiMuon_xmaxll": ("x_{max}^{ll}", ""),
    "DiMuon_xminll": ("x_{min}^{ll}", ""),
}

VARIABLESFORPYTHON = {
    "PFCands_pt": r'$p_{T}\,\mathrm{[GeV]}$',
    "PFCands_eta": r'$\eta$',
    "PFCands_phi": r'$\phi$',
    "PFCands_pvAssocQuality": r'$^{\mathrm{PV}}\,\mathrm{association\,quality}$',
    "nPFCands": r'$N_{\mathrm{PF}}^{\mathrm{charged}}$',
    "PFCands_Ht": r'$\mathbf{H_{T}\,\mathbf{[GeV]}}$',
    "PFCands_Pt2sum": r'$\sum_{\mathrm{PF\,cands}} p_{T}^{2}\,\mathrm{[GeV^{2}]}$',
    "PFCands_Psum": r'$\sum_{\mathrm{PF\,cands}} p\,\mathrm{[GeV]}$',
    "PFCands_P2sum": r'$\sum_{\mathrm{PF\,cands}} p^{2}\,\mathrm{[GeV^{2}]}$',
    "PFCands_InvariantMass": r'$\mathbf{m_{\mathbf{inv}}\,\mathbf{[GeV]}}$',
    "DiMuon_Mass": r'$\mathbf{m_{\mathbf{\mu\mu}}\,\mathbf{[GeV]}}$',
    "DiMuon_Pt": r'$\mathbf{p_{T}^{\mu\mu}\,\mathbf{[GeV]}}$',
    "DiMuon_P": r'$\mathbf{p^{\mu\mu}\,\mathbf{[GeV]}}$',
    "DiMuon_xmaxll": r'$x_{\mathrm{max}}^{\ell\ell}$',
    "DiMuon_xminll": r'$x_{\mathrm{min}}^{\ell\ell}$',
}

BINNING = {
    "PFCands_pt": [20, 0, 100],
    "PFCands_eta": [20, -2.4, 2.4],
    "PFCands_phi": [20, -3.14, 3.14],
    # "PFCands_InvariantMass": [0, 2, 5, 10, 15, 20, 25, 35, 45, 60, 80, 120, 160],
    "PFCands_InvariantMass": [0, 10, 20, 30, 40, 50, 60, 70, 86, 96, 100, 110, 120, 130, 140, 150, 160],
    "PFCands_pvAssocQuality": [9, 0, 9],
    "nPFCands": [3.0, 5.0, 8.0, 11.0, 15.0, 20.0, 27.0, 34.0, 43.0, 54.0, 65.0, 90.0, 130.0, 160.0],
    # "PFCands_Ht": [0, 5, 10, 15, 20, 30, 50, 70, 90, 110, 130, 150, 170, 200, 230, 260, 300, 350, 370],
    "PFCands_Ht": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 50, 60, 70, 80, 90, 100, 110, 120],
    "PFCands_Pt2sum": [0, 10, 20, 30, 40, 50, 70, 90, 120, 140, 160, 200, 250, 300, 350, 400],
    "PFCands_Psum": [0, 10, 20, 30, 40, 50, 60, 70, 100, 150, 200, 250, 300, 350, 400],
    "PFCands_P2sum": [0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 250, 300, 400, 500, 600, 800, 1000],
    # "DiMuon_Mass": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60, 62, 64, 66, 68, 70, 72, 74, 76, 78, 80, 82, 84, 86, 88, 90, 92, 94, 96, 98, 100, 102, 104, 106, 108, 110, 112, 114, 116, 118, 120, 122, 124, 126, 128, 130, 132, 134, 136, 138, 140],
    "DiMuon_Mass": [60, 70, 75, 78, 80, 82, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 100, 102, 105, 110, 120],
    "DiMuon_Pt": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60],
    "DiMuon_P": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60],
    "DiMuon_xmaxll": [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
    "DiMuon_xminll": [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
}


# kinematic slices [low, high[ of the DY (data, MC and backgrounds), shared by Histograms() and
# EnhancementFactorComparison(): dimuon mass [GeV], dimuon pT [GeV], dimuon |rapidity| and Ht [GeV]
KIN_SLICES = {
    "mass": [
                # (0, 10),
                # (10, 20), 
                # (20, 30), 
                # (30, 40), 
                # (40, 50), 
                # (50, 60), 
                # (60, 70), 
                # (70, 86),
                # (86, 96),
                # (96, 100), 
                # (100, 110), 
                # (110, 120), 
                # (120, 130), 
                # (130, 140), 
                # (140, 150)
                # (0, 50),
                (60, 70),
                (70, 86),
                (86, 96),
                (96, 110),
                (110, 130),
                (130, 150)
    ],
    "pt": [
                (0, 2),
                (0, 4),
                (0, 1),
                (1, 2),
                (2, 3), 
                (3, 4),
                (4, 5), 
                (5, 6), 
                (6, 7), 
                (7, 8), 
                (8, 9), 
                (9, 10), 
                (10, 11), 
                (11, 12), 
                (12, 13), 
                (13, 14), 
                (14, 15), 
                (15, 16), 
                (16, 17), 
                (17, 18), 
                (18, 19),
                (19, 20)
    ],
    "rapidity": [
                    (0, 0.5),
                    (0.5, 1),
                    (1, 1.5),
                    (1.5, 2),
                    (2, 2.4)
    ],
    "Ht": [
                (0, 10),
                (10, 20),
                (20, 30),
                (30, 40),
                (40, 50),
                (50, 60),
                (60, 70),
                (70, 80),
                (80, 90),
                (90, 100),
                (100, 110),
                (110, 120)
    ],
}
# quantity each kind of slice cuts on (Filter expression), and its matplotlib symbol and unit
KIN_EXPR = {"mass": "DiMuon_Mass", "pt": "DiMuon_Pt", "rapidity": "std::abs(DiMuon_Rapidity)", "Ht": "PFSelection_PFCands_Ht"}
KIN_LABEL_MPL = {"mass": (r"m_{\mu\mu}", " GeV"), "pt": (r"p^{\mu\mu}_{T}", " GeV"), "rapidity": (r"|y_{\mu\mu}|", ""), "Ht": (r"H_{T}", " GeV")}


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

def TotalEvents():
    print("------------------------")
    print(f"Reading total events and PF candidates from text files...")

    event_dict = {"SingleMuon": [], "MinBias": [], "MCDY": [], "MCMinBias": {}}

    for dataset in DATASETS:
        if dataset in ["SingleMuon", "MinBias"]:
            txt_file = f"{path}/{dataset}_TotalEvents_RunII2016FGH.txt"
        else:
            txt_file = f"{path}/{dataset}_TotalEvents.txt"
        pd_totalEvents = pd.read_csv(txt_file, delimiter="\t")
        event_dict[dataset] = [int(pd_totalEvents.iloc[0, 1]), int(pd_totalEvents.iloc[1, 1])]


    tmp_path = f"{scratch_path}/tmp/TotalEvents_RunII2016FGH.txt"
    final_path = f"{scratch_path}/TotalEvents_RunII2016FGH.txt"

    with open(tmp_path, "w") as summary_file:
        summary_file.write("Event Type\tData_SingleMuon\tData_MinBias\tMC_DY\tMC_MinBias\n")
        summary_file.write(f"Total Events\t{event_dict['SingleMuon'][0]}\t{event_dict['MinBias'][0]}\t{event_dict['MCDY'][0]}\t{event_dict['MCMinBias'][0]}\n")
        summary_file.write(f"Total PF Cands\t{event_dict['SingleMuon'][1]}\t{event_dict['MinBias'][1]}\t{event_dict['MCDY'][1]}\t{event_dict['MCMinBias'][1]}\n")
    
    os.replace(tmp_path, final_path)

    pd_totalEvents_summary = pd.read_csv(final_path, delimiter="\t")
    print(f"\n{pd_totalEvents_summary}\n")

    print(f"Total events and PF candidates summary written to '{final_path}'!")

    print("\n------------------------")


    return {"SingleMuon": [event_dict['SingleMuon'][0], event_dict['SingleMuon'][1]],
            "MinBias": [event_dict['MinBias'][0], event_dict['MinBias'][1]],
            "MCDY": [event_dict['MCDY'][0], event_dict['MCDY'][1]],
            "MCMinBias": [event_dict['MCMinBias'][0], event_dict['MCMinBias'][1]]
            }


def SelectedEvents(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias):

    print("------------------------\n")

    print(f"Calculating selected events and PF candidates from NanoAODs...")

    event_dict = {"SingleMuon":
                  [int(df_SingleMuon.Count().GetValue()), int(df_SingleMuon.Sum("PFSelection_nPFCands").GetValue())],
                  "MinBias":
                  [int(df_MinBias.Count().GetValue()), int(df_MinBias.Sum("PFSelection_nPFCands").GetValue())],
                  "MCDY":
                  [int(df_MCDYJets.Count().GetValue()), int(df_MCDYJets.Sum("PFSelection_nPFCands").GetValue())],
                  "MCMinBias":
                  [int(df_MCMinBias.Count().GetValue()), int(df_MCMinBias.Sum("PFSelection_nPFCands").GetValue())]
                  }

    tmp_path = f"{scratch_path}/tmp/SelectedEvents_RunII2016FGH.txt"
    final_path = f"{scratch_path}/SelectedEvents_RunII2016FGH.txt"

    with open(tmp_path, "w") as summary_file:
        summary_file.write("Event Type\tData_SingleMuon\tData_MinBias\tMC_DY\tMC_MinBias\n")
        summary_file.write(f"Selected Events\t{event_dict['SingleMuon'][0]}\t{event_dict['MinBias'][0]}\t{event_dict['MCDY'][0]}\t{event_dict['MCMinBias'][0]}\n")
        summary_file.write(f"Selected PF Cands\t{event_dict['SingleMuon'][1]}\t{event_dict['MinBias'][1]}\t{event_dict['MCDY'][1]}\t{event_dict['MCMinBias'][1]}\n")
    
    os.replace(tmp_path, final_path)

    pd_selectedEvents_summary = pd.read_csv(final_path, delimiter="\t")
    print(f"\n{pd_selectedEvents_summary}\n")

    print(f"Selected events and PF candidates summary written to '{final_path}'!")

    print("\n------------------------")

    return {"SingleMuon": [event_dict['SingleMuon'][0], event_dict['SingleMuon'][1]],
            "MinBias": [event_dict['MinBias'][0], event_dict['MinBias'][1]],
            "MCDY": [event_dict['MCDY'][0], event_dict['MCDY'][1]],
            "MCMinBias": [event_dict['MCMinBias'][0], event_dict['MCMinBias'][1]]
            }


def TotalEvents_local():
    print("------------------------")
    print(f"Reading total events and PF candidates from text files...")


    event_dict = {"SingleMuon": [], "MinBias": [], "MCDY": [], "MCMinBias": {}}

    for dataset in DATASETS:
        txt_file = f"{path}/{dataset}_TotalEvents.txt"
        pd_totalEvents = pd.read_csv(txt_file, delimiter="\t")
        event_dict[dataset] = [int(pd_totalEvents.iloc[0, 1]), int(pd_totalEvents.iloc[1, 1])]


    tmp_path = f"{path}/tmp/TotalEvents.txt"
    final_path = f"{path}/TotalEvents.txt"

    with open(tmp_path, "w") as summary_file:
        summary_file.write("Event Type\tData_SingleMuon\tData_MinBias\tMC_DY\tMC_MinBias\n")
        summary_file.write(f"Total Events\t{event_dict['SingleMuon'][0]}\t{event_dict['MinBias'][0]}\t{event_dict['MCDY'][0]}\t{event_dict['MCMinBias'][0]}\n")
        summary_file.write(f"Total PF Cands\t{event_dict['SingleMuon'][1]}\t{event_dict['MinBias'][1]}\t{event_dict['MCDY'][1]}\t{event_dict['MCMinBias'][1]}\n")

    os.replace(tmp_path, final_path)

    pd_totalEvents_summary = pd.read_csv(final_path, delimiter="\t")
    print(f"\n{pd_totalEvents_summary}\n")

    print(f"Total events and PF candidates summary written to '{final_path}'!")

    print("\n------------------------")


    return {"SingleMuon": [event_dict['SingleMuon'][0], event_dict['SingleMuon'][1]],
            "MinBias": [event_dict['MinBias'][0], event_dict['MinBias'][1]],
            "MCDY": [event_dict['MCDY'][0], event_dict['MCDY'][1]],
            "MCMinBias": [event_dict['MCMinBias'][0], event_dict['MCMinBias'][1]]
            }


def SelectedEvents_local(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias):

    print("------------------------\n")

    print(f"Calculating selected events and PF candidates from NanoAODs...")

    event_dict = {"SingleMuon":
                  [int(df_SingleMuon.Count().GetValue()), int(df_SingleMuon.Sum("PFSelection_nPFCands").GetValue())],
                  "MinBias":
                  [int(df_MinBias.Count().GetValue()), int(df_MinBias.Sum("PFSelection_nPFCands").GetValue())],
                  "MCDY":
                  [int(df_MCDYJets.Count().GetValue()), int(df_MCDYJets.Sum("PFSelection_nPFCands").GetValue())],
                  "MCMinBias":
                  [int(df_MCMinBias.Count().GetValue()), int(df_MCMinBias.Sum("PFSelection_nPFCands").GetValue())]
                  }

    tmp_path = f"{path}/tmp/SelectedEvents.txt"
    final_path = f"{path}/SelectedEvents.txt"

    with open(tmp_path, "w") as summary_file:
        summary_file.write("Event Type\tData_SingleMuon\tData_MinBias\tMC_DY\tMC_MinBias\n")
        summary_file.write(f"Selected Events\t{event_dict['SingleMuon'][0]}\t{event_dict['MinBias'][0]}\t{event_dict['MCDY'][0]}\t{event_dict['MCMinBias'][0]}\n")
        summary_file.write(f"Selected PF Cands\t{event_dict['SingleMuon'][1]}\t{event_dict['MinBias'][1]}\t{event_dict['MCDY'][1]}\t{event_dict['MCMinBias'][1]}\n")

    os.replace(tmp_path, final_path)

    pd_selectedEvents_summary = pd.read_csv(final_path, delimiter="\t")
    print(f"\n{pd_selectedEvents_summary}\n")

    print(f"Selected events and PF candidates summary written to '{final_path}'!")

    print("\n------------------------")

    return {"SingleMuon": [event_dict['SingleMuon'][0], event_dict['SingleMuon'][1]],
            "MinBias": [event_dict['MinBias'][0], event_dict['MinBias'][1]],
            "MCDY": [event_dict['MCDY'][0], event_dict['MCDY'][1]],
            "MCMinBias": [event_dict['MCMinBias'][0], event_dict['MCMinBias'][1]]
            }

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


def quantile_edges_from_hist(hist, quantile_bins):
    if not quantile_bins or len(quantile_bins) < 2:
        return None

    edges = []
    for q in reversed(quantile_bins):
        edge = inverse_cdf_from_hist(hist, 1.0 - q)
        if edge is None:
            return None
        edges.append(edge)

    return edges

def CopyLegendStyle(source, target):
    # Text
    target.SetTextFont(source.GetTextFont())
    target.SetTextSize(source.GetTextSize())
    target.SetTextColor(source.GetTextColor())
    target.SetTextAlign(source.GetTextAlign())

    # Fill
    target.SetFillColor(source.GetFillColor())
    target.SetFillStyle(source.GetFillStyle())

    # Border
    target.SetBorderSize(source.GetBorderSize())
    target.SetLineColor(source.GetLineColor())
    target.SetLineStyle(source.GetLineStyle())
    target.SetLineWidth(source.GetLineWidth())

    # Margins / spacing
    target.SetMargin(source.GetMargin())

    # Entry separation
    target.SetEntrySeparation(source.GetEntrySeparation())

    # Number of columns
    target.SetNColumns(source.GetNColumns())

    # Header
    # target.SetHeader(source.GetHeader())


def CopyLegend(source, target):
    CopyLegendStyle(source, target)

    for entry in source.GetListOfPrimitives():
        target.AddEntry(
            entry.GetObject(),
            entry.GetLabel(),
            entry.GetOption()
        )

def BuildAverageEventActivityObservable(df, var):

    if "PFCands_Rapidity" not in df.GetColumnNames():
        df = df.Define("PFCands_Rapidity", "auto pz = PFCands_pt * sinh(PFCands_eta);"
                        "return 0.5f * log((PFCands_energy + pz) / (PFCands_energy - pz));")
    else:
        print("PFCands_Rapidity already exists in the DataFrame.")
        return df

    # pT/E ratio per PF candidate
    df = df.Define("PFCands_pToverE",
        "return PFCands_pt / PFCands_energy;")
    return df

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
    # n colours (hex) for n slices on one plot (SigmaEff() --second-slice, Histograms() --oneplot). Up to 5: blue, aqua,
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
# quantile maps and MinBias impact parameter histograms of SigmaEffNew(), kept between runs, one JSON file per observable
SIGMAEFFNEW_CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "QuantileMapCache")
# C++ namespaces of the quantile maps of SigmaEffNew(), {var}InvQMap<name> (ApplyQuantileAndIP), other than those of SigmaEff()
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


# b bins of the plots against the impact parameter outside of SigmaEffNew(): its b bins (b_bins there), so that the cache
# key and the bins are the same
IP_B_BINS = np.linspace(0, 1, 20)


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
