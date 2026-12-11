import argparse
import array
import ctypes
import ROOT
import glob
import pandas as pd
import os
import pprint
import time
import numpy as np
import math
import h5py
import matplotlib.pyplot as plt
import itertools
import hashlib
import inspect
import json
from matplotlib.ticker import LogLocator, FuncFormatter
import matplotlib.lines as mlines
from matplotlib.colors import to_hex

ROOT.gROOT.SetBatch(True)
ROOT.TGaxis.SetMaxDigits(3)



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


# ---------------------- PLOTS ----------------------

def PlotDataMCCMS(h_data, h_mc, var, extra_lines, output_name, cms_extra="Private Work", y_max=None, backgrounds=()):
    # Data points on top of the filled DY MC, stacked on the backgrounds [(hist, legend label, colour), first one at the bottom],
    # with a Data / Pred. ratio pad (Pred. = DY MC + backgrounds), in the CMS style.
    # Fonts 43 / 53 / 63 take their size in pixels, so the text has the same size in both pads.
    font, extra_font, cms_font = 43, 53, 63
    label_size, title_size, text_size = 26, 30, 26

    mc_colour = ROOT.TColor.GetColor("#5790fc")
    unc_colour = ROOT.TColor.GetColor("#c0c0c0")

    x_title = VARIABLES[var].replace("\\", "#").replace("[", "(").replace("]", ")")
    y_title = "Events / GeV" if "GeV" in VARIABLES[var] else "Events / unit"

    canvas = ROOT.TCanvas(f"c_{h_data.GetName()}", "", 800, 800)
    # 800 x 800 is the window size, the drawing area is 796 x 772 (window decorations, also in batch mode). Being wider
    # than tall, ROOT would write it as a landscape PDF page (/Rotate 90), shown sideways by some viewers
    canvas.SetCanvasSize(800, 800)

    split = 0.39
    pad1 = ROOT.TPad("pad1", "pad1", 0, split, 1, 1)
    pad2 = ROOT.TPad("pad2", "pad2", 0, 0, 1, split)
    for pad in (pad1, pad2):
        pad.SetLeftMargin(0.15)
        pad.SetRightMargin(0.04)
        pad.SetTickx(1)
        pad.SetTicky(1)
        pad.SetFrameLineWidth(2)
        canvas.cd()
        pad.Draw()
    pad1.SetTopMargin(0.09)
    pad1.SetBottomMargin(0.017)
    pad2.SetTopMargin(0.026)
    pad2.SetBottomMargin(0.3)

    def StyleAxes(hist, x_tick_length):
        for ax in (hist.GetXaxis(), hist.GetYaxis()):
            ax.SetLabelFont(font)
            ax.SetLabelSize(label_size)
            ax.SetTitleFont(font)
            ax.SetTitleSize(title_size)
        hist.GetXaxis().SetTickLength(x_tick_length)
        hist.GetYaxis().SetTickLength(0.02)
        hist.GetYaxis().SetTitleOffset(1.9)

    # --------------- MAIN PAD -----------------

    pad1.cd()

    # the stack is drawn as cumulative sums: background_sums[i] = backgrounds 0..i, h_pred = DY MC + all backgrounds.
    # h_pred is drawn first in the DY colour and carries the axes, the background sums are drawn over it from the top down
    background_sums = []
    for h_bkg, bkg_label, bkg_colour in backgrounds:
        h_sum = h_bkg.Clone(f"{h_bkg.GetName()}_stack")
        if background_sums:
            h_sum.Add(background_sums[-1][0])
        h_sum.SetStats(0)
        h_sum.SetFillColor(ROOT.TColor.GetColor(bkg_colour))
        h_sum.SetLineColor(ROOT.TColor.GetColor(bkg_colour))
        background_sums.append((h_sum, bkg_label))
    h_pred = h_mc.Clone(f"{h_mc.GetName()}_pred")
    if background_sums:
        h_pred.Add(background_sums[-1][0])
    h_mc = h_pred

    h_mc.SetTitle("")
    h_mc.SetStats(0)
    h_mc.SetFillColor(mc_colour)
    h_mc.SetLineColor(mc_colour)

    h_data.SetStats(0)
    h_data.SetMarkerStyle(20)
    h_data.SetMarkerSize(1.1)
    h_data.SetMarkerColor(ROOT.kBlack)
    h_data.SetLineColor(ROOT.kBlack)
    h_data.SetLineWidth(2)

    # fixed y_max if given, otherwise from the largest bin with room for the labels:
    # they fit next to the narrow Z peak, the other variables peak below them
    if y_max is None:
        headroom = 1.05 if var == "DiMuon_Mass" else 1.4
        y_max = headroom * max(max(h_data.GetBinContent(i) + h_data.GetBinError(i), h_mc.GetBinContent(i)) for i in range(1, h_mc.GetNbinsX() + 1))
    h_mc.SetMinimum(0)
    h_mc.SetMaximum(y_max)

    # tick lengths are a fraction of the pad height, scaled so they have the same length in both pads
    StyleAxes(h_mc, 0.03)
    h_mc.GetXaxis().SetLabelSize(0)
    h_mc.GetYaxis().SetTitle(y_title)

    h_mc.Draw("hist")
    for h_sum, _ in reversed(background_sums):
        h_sum.Draw("hist same")
    h_data.Draw("pe x0 same")
    pad1.RedrawAxis()

    # 0.1 of the pad height per entry, in the stack order
    legend = ROOT.TLegend(0.64, 0.88 - 0.1 * (2 + len(background_sums)), 0.94, 0.88)
    legend.SetBorderSize(0)
    legend.SetFillStyle(0)
    legend.SetTextFont(font)
    legend.SetTextSize(text_size)
    legend.AddEntry(h_data, "Data", "pe")
    legend.AddEntry(h_mc, "Z #rightarrow #mu#mu", "f")
    for h_sum, bkg_label in reversed(background_sums):
        legend.AddEntry(h_sum, bkg_label, "f")
    legend.Draw()

    latex = ROOT.TLatex()
    latex.SetNDC()
    latex.SetTextAlign(13)
    latex.SetTextFont(cms_font)
    latex.SetTextSize(40)
    latex.DrawLatex(0.19, 0.87, "CMS")
    latex.SetTextFont(extra_font)
    latex.SetTextSize(30)
    latex.DrawLatex(0.19, 0.78, cms_extra)
    # selection cuts, one per line below the CMS label
    latex.SetTextFont(font)
    latex.SetTextSize(24)
    for i, text in enumerate(extra_lines):
        latex.DrawLatex(0.19, 0.70 - 0.065 * i, text)
    latex.SetTextAlign(31)
    latex.SetTextFont(font)
    latex.SetTextSize(text_size)
    latex.DrawLatex(0.96, 0.93, LumiLabel())

    # --------------- RATIO PAD -----------------

    pad2.cd()

    # Data / Pred. with the data stat. unc. on the points, MC stat. unc. as the band around 1
    ratio = h_data.Clone(f"{h_data.GetName()}_ratio")
    band = h_mc.Clone(f"{h_mc.GetName()}_unc")
    for i in range(1, h_mc.GetNbinsX() + 1):
        mc = h_mc.GetBinContent(i)
        band.SetBinContent(i, 1.0)
        if mc > 0:
            ratio.SetBinContent(i, h_data.GetBinContent(i) / mc)
            ratio.SetBinError(i, h_data.GetBinError(i) / mc)
            band.SetBinError(i, h_mc.GetBinError(i) / mc)
        else:
            ratio.SetBinContent(i, 0)
            ratio.SetBinError(i, 0)
            band.SetBinError(i, 0)

    # 0.975 - 1.025: labels at 0.98, 1.00, 1.02 (two decimals), minor ticks every 0.005
    band.SetMinimum(0.975)
    band.SetMaximum(1.025)

    band.SetFillColor(unc_colour)
    band.SetFillStyle(1001)
    band.SetLineColor(unc_colour)
    band.SetMarkerSize(0)
    StyleAxes(band, 0.03 * (1 - split) / split)
    band.GetXaxis().SetTitle(x_title)
    band.GetXaxis().SetTitleOffset(1.1)
    band.GetYaxis().SetTitle("Data / Pred.")
    band.GetYaxis().CenterTitle()
    band.GetYaxis().SetNdivisions(403)
    band.GetYaxis().SetDecimals(True)

    band.Draw("e2")

    line = ROOT.TLine(band.GetXaxis().GetXmin(), 1, band.GetXaxis().GetXmax(), 1)
    line.SetLineColor(ROOT.kGray + 2)
    line.SetLineWidth(2)
    line.Draw()

    ratio.Draw("pe x0 same")
    pad2.RedrawAxis()

    legend_ratio = ROOT.TLegend(0.64, 0.82, 0.94, 0.95)
    legend_ratio.SetBorderSize(0)
    legend_ratio.SetFillStyle(0)
    legend_ratio.SetTextFont(font)
    legend_ratio.SetTextSize(text_size)
    legend_ratio.AddEntry(band, "MC stat. unc.", "f")
    legend_ratio.Draw()

    canvas.SaveAs(output_name)
    canvas.Close()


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


def Histograms(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, kin_filter, ratio, axis, out_suffix, q_bins, b_bins, overlay_filters=False, maxevents=None, mz_filters=False, yscales=("linear",), oneplot=False, ef_vs_ip=False):
    # ef_vs_ip: instead of the histograms, the enhancement factor DY / MinBias against the impact parameter, all observables
    # on one plot, one plot per DY selection (EnhancementFactorVsIP below)
    # yscales: y axis of the first pad of the observables compared to MinBias, "linear" and / or "log" (one file each,
    # "_logY" in the name of the log one). The DiMuon_* plots (Data vs. MC) are always linear
    # oneplot: instead of one plot per slice, one plot per quantity of kin_filter (each on its own, not combined) with the
    # Data and MC MinBias, the DY without slice and the DY in every slice of that quantity (OnePlot below). Only the
    # observables compared to MinBias: the DiMuon_* variables are skipped
    if oneplot and not kin_filter:
        print("--oneplot needs the quantities to slice (--kin-filter): making the plots without slices instead")
        oneplot = False

    mc_scale_DY = MCScale(df_MCDYJets_var, "MCDY", XSEC_DY)

    # filters of the WRemnants mZ analysis: both muons inside the muon pT window (corrected pT, saved by
    # NanoAOD_EventSelection2.py) and the dimuon mass window. Always applied to the DiMuon_* plots (Data vs. MC); applied to
    # the DY (Data and MC) of the observables compared to MinBias only with mz_filters. MinBias has no muons: never filtered
    muon_pt_filter = " && ".join(f"{muons}_pt0 > {MUON_PT_CUT[0]} && {muons}_pt0 < {MUON_PT_CUT[1]}" for muons in ["trigMuons", "nonTrigMuons"])
    muon_pt_label = f"{MUON_PT_CUT[0]} GeV < p^{{#mu}}_{{T}} < {MUON_PT_CUT[1]} GeV"
    mass_window_filter = f"DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]}"
    mass_window_label = f"{MASS_WINDOW[0]} GeV < m_{{#mu#mu}} < {MASS_WINDOW[1]} GeV"
    df_SingleMuon_mz = df_SingleMuon_var.Filter(muon_pt_filter, "WRemnants muon pT")
    df_MCDYJets_mz = df_MCDYJets_var.Filter(muon_pt_filter, "WRemnants muon pT")
    if mz_filters:
        df_SingleMuon_vs_minbias = df_SingleMuon_mz.Filter(mass_window_filter, "WRemnants mass window")
        df_MCDYJets_vs_minbias = df_MCDYJets_mz.Filter(mass_window_filter, "WRemnants mass window")
    else:
        df_SingleMuon_vs_minbias, df_MCDYJets_vs_minbias = df_SingleMuon_var, df_MCDYJets_var

    # backgrounds (BACKGROUNDS), in all plots, with the same cuts and weights as the DY MC: stacked with the DY MC in the
    # DiMuon_* plots, subtracted from the DY data in the observables compared to MinBias (and in their ratio DY/MinBias).
    # Only with the absolute normalisation: if the DY MC is scaled to the data yield, the plots show the DY alone
    # A background is shown only if all its samples are there
    # Per sample: "dimuon" with the filters of the DiMuon_* plots (muon pT and mass window), "vs_minbias" with the filters of
    # the DY of the observables compared to MinBias (muon pT and mass window only with mz_filters), "scale" = xsec * lumi
    df_backgrounds = {}  # name: {sample: {"dimuon": dataframe, "vs_minbias": dataframe, "scale": scale}}
    for bkg_name, samples in BackgroundDataframes(mc_scale_DY, maxevents).items():
        df_backgrounds[bkg_name] = {}
        for sample, (df_bkg, mc_scale_bkg) in samples.items():
            df_bkg_mz = df_bkg.Filter(muon_pt_filter, "WRemnants muon pT")
            df_backgrounds[bkg_name][sample] = {
                "dimuon": df_bkg_mz.Filter(mass_window_filter, "WRemnants mass window"),
                "vs_minbias": df_bkg_mz.Filter(mass_window_filter, "WRemnants mass window") if mz_filters else df_bkg,
                "nofilter": df_bkg,  # --ef-vs-ip: without and with the mZ filters in one run
                "scale": mc_scale_bkg,
            }

    background_mapped = {}  # (sample, selection, var): background dataframe with the quantile / IP columns of var

    def BookBackgroundHists(selection, var, label, bins, hist_axis, name_suffix, filter_expr):
        # [(background, sample, histogram pointer)], each sample with the slice filter_expr, booked but not run.
        # selection: "dimuon" or "vs_minbias" (see df_backgrounds). On the quantile / IP axes the observable is mapped with
        # the MC MinBias quantile map, as the DY MC: the columns defined once per sample and observable, before the slice
        booked = []
        for bkg_name, samples in df_backgrounds.items():
            for sample, dfs in samples.items():
                df = dfs[selection]
                if hist_axis in ("quantile", "IP"):
                    if (sample, selection, var) not in background_mapped:
                        background_mapped[(sample, selection, var)] = ApplyQuantileAndIP(df, var, "MCMinBias")
                    df = background_mapped[(sample, selection, var)]
                if filter_expr:
                    df = df.Filter(filter_expr)
                hist_name = f"h_{sample}_{var}_{hist_axis}{'_' + name_suffix if name_suffix else ''}"
                booked.append((bkg_name, sample, MakeHist(df, var, label, "", bins, hist_name, axis=hist_axis)))
        return booked

    def BackgroundHists(selection, var, label, bins, hist_axis, name_suffix, filter_expr):
        # {background: histogram}, each sample with the slice filter_expr, scaled to its xsec * lumi, and the samples of one
        # background summed (SumBackgroundHists). Not divided by the bin width.
        # All samples are booked first and run together (RunGraphs): one event loop per file and slice, run in parallel
        booked = BookBackgroundHists(selection, var, label, bins, hist_axis, name_suffix, filter_expr)
        if booked:
            ROOT.RDF.RunGraphs([h_ptr for _, _, h_ptr in booked])
        return SumBackgroundHists(booked, var, hist_axis, name_suffix)

    def SumBackgroundHists(booked, var, hist_axis, name_suffix):
        # {background: histogram} of the booked samples (after their event loop): each scaled to its xsec * lumi, and the
        # samples of one background summed
        hists = {}
        for bkg_name, sample, h_ptr in booked:
            h_sample = h_ptr.GetValue()
            h_sample.Scale(df_backgrounds[bkg_name][sample]["scale"])
            if bkg_name not in hists:
                hists[bkg_name] = h_sample.Clone(f"h_{bkg_name}_{var}_{hist_axis}{'_' + name_suffix if name_suffix else ''}")
            else:
                hists[bkg_name].Add(h_sample)
        return hists

    RATIOS = {
        "DYMinBias": "#frac{DY}{MinBias}",
        "DataMC": "#frac{Data}{MC}",
        "DYZ": "#frac{DY}{DY_{Z}}",
    }

    # y range of every Data / MC ratio pad (per slice and --oneplot), fixed: points outside are cut off
    DATAMC_RANGE = (0.5, 1.5)

    # ratio pads of the observables compared to MinBias (--ratio): one ("DYMinBias" or "DataMC"), or two with "both":
    # Data / MC, then DY / MinBias at the bottom. File names end in "_DYMinBias", "_DataMC" or "_DataMC_DYMinBias"
    RATIO_KINDS = {"DYMinBias": ["DYMinBias"], "DataMC": ["DataMC"], "both": ["DataMC", "DYMinBias"]}
    RATIO_TAGS = {"DYMinBias": "DYMinBias", "DataMC": "DataMC", "both": "DataMC_DYMinBias"}
    # --oneplot: "DYMinBias" gives the DY in each slice / the DY without slice
    ONEPLOT_RATIO_TAGS = {"DYMinBias": "SliceInclusive", "DataMC": "DataMC", "both": "DataMC_SliceInclusive"}

    def PadLayout(ratio_kinds, base_height):
        # Pads of a plot with one or two ratio pads, for a canvas whose window is base_height high with one ratio pad:
        # pad 1 from 0.35 to 1, the ratio pad from 0.02 to 0.38 (with the x axis). With two ratio pads the canvas is higher,
        # so that every pad keeps its height in pixels and all text its size: the lower ratio pad as the one ratio pad, the
        # upper one without x axis, its frame as high as the one of the lower pad (0.6 of it) and margins of 0.05 of the
        # lower pad, so 0.7 of its height (text sizes in it x 1/0.7). Pad 1 reaches into the pad below by 0.03 of the
        # canvas, as before. The drawing area is 28 px lower than the window (window decorations, also in batch mode).
        # Returns (window height, bottom of pad 1, [(ratio kind, bottom, top, top margin, bottom margin, text size scale,
        # with x axis)]), the ratio pads from the top
        if len(ratio_kinds) == 1:
            return base_height, 0.35, [(ratio_kinds[0], 0.02, 0.38, 0.05, 0.35, 1.0, True)]
        h_base = base_height - 28
        h_pad1, h_ratio, h_overlap = 0.65 * h_base, 0.36 * h_base, 0.03 * h_base
        h_middle = 0.7 * h_ratio
        h_draw = round((h_ratio + h_middle + h_pad1 - h_overlap) / 0.98)
        y_low_top = 0.02 + h_ratio / h_draw
        y_middle_top = y_low_top + h_middle / h_draw
        scale = h_ratio / h_middle
        return (h_draw + 28, y_middle_top - h_overlap / h_draw,
                [(ratio_kinds[0], y_low_top, y_middle_top, 0.05 * scale, 0.05 * scale, scale, False),
                 (ratio_kinds[1], 0.02, y_low_top, 0.05, 0.35, 1.0, True)])

    def RatioAxes(frame, x_title, y_title, size_scale, x_axis):
        # axes of a ratio pad: sizes for the ratio pad of the two-pad plots, times size_scale (the same size in pixels in a
        # lower pad). Without x axis (the upper of two ratio pads): no x labels and title
        frame.SetTitle("")
        frame.GetXaxis().SetTitle(x_title if x_axis else "")
        frame.GetXaxis().SetTitleSize(0.11 * size_scale)
        frame.GetXaxis().SetTitleOffset(1.2)
        frame.GetXaxis().SetLabelSize(0.1 * size_scale if x_axis else 0)
        frame.GetXaxis().SetTickLength(0.07 * size_scale)
        frame.GetYaxis().SetTitle(y_title)
        frame.GetYaxis().SetTitleSize(0.1 * size_scale)
        frame.GetYaxis().SetLabelSize(0.09 * size_scale)
        frame.GetYaxis().SetTitleOffset(0.52 / size_scale)  # the offset goes with the title size: the same distance in pixels
        frame.GetYaxis().SetNdivisions(510)

    def SubsetRatio(h_slice, h_incl, slice_integral, incl_integral, name):
        # r = (slice / its integral) / (inclusive / its integral) per bin, from the normalised histograms h_slice and h_incl
        # (the bin widths cancel), with the statistical uncertainty of a subset: the events of the slice are a part of the
        # inclusive ones, so the two are correlated and the uncorrelated errors of TH1::Divide would be too large. With f =
        # s / n the fraction of the inclusive events of the bin in the slice (s, n before the normalisation; s and the rest
        # n - s are independent): Var(f) = ((1 - 2f) sigma_s^2 + f^2 sigma_n^2) / n^2 (the binomial errors of TH1::Divide
        # option "B", also for weights and for the data minus the backgrounds), so (sigma_r / r)^2 = (1 - 2f)
        # (sigma_s / s)^2 + (sigma_n / n)^2: the relative errors are those of the normalised histograms. The uncertainty
        # of the two integrals is neglected, as in the normalisation. Bins without slice or inclusive events: 0
        ratio = h_slice.Clone(name)
        ratio.Divide(h_incl)
        k = incl_integral / slice_integral if slice_integral else 0.0  # r = k * f
        for i in range(1, ratio.GetNbinsX() + 1):
            b_s, b_n = h_slice.GetBinContent(i), h_incl.GetBinContent(i)
            if b_s == 0 or b_n == 0 or k == 0:
                ratio.SetBinContent(i, 0.0)
                ratio.SetBinError(i, 0.0)
                continue
            r = b_s / b_n
            f = r / k
            rel2 = (1 - 2 * f) * (h_slice.GetBinError(i) / b_s) ** 2 + (h_incl.GetBinError(i) / b_n) ** 2
            ratio.SetBinContent(i, r)
            ratio.SetBinError(i, abs(r) * abs(rel2) ** 0.5)
        return ratio

    def DrawRatioPad(pad, kind, h_data_dy, h_mc_dy, h_data_mb, h_mc_mb, data_DY_label, x_title, name, size_scale=1.0, x_axis=True):
        # Ratio pad of the plots per slice, all histograms normalised to unit area as in pad 1 (the shapes):
        #   - "DYMinBias": (DY data - backgrounds) / Data MinBias as points, DY MC / MC MinBias as a line with markers
        #   - "DataMC": (DY data - backgrounds) / DY MC and Data MinBias / MC MinBias, both as points, in the colours of pad 1
        # Data as points with the statistical uncertainty. Returns the objects to keep until the canvas is saved
        pad.cd()
        if kind == "DataMC":
            ratio_main = h_data_dy.Clone(f"ratio_{name}_DataMC_DY")
            ratio_main.Divide(h_mc_dy)
            ratio_other = h_data_mb.Clone(f"ratio_{name}_DataMC_MinBias")
            ratio_other.Divide(h_mc_mb)
            colours, labels = (ROOT.kViolet - 6, ROOT.kOrange + 5), ("DY", "MinBias")
            draw_options, legend_options = ("pe x0", "pe x0"), ("pe", "pe")
        else:
            ratio_main = h_data_dy.Clone(f"ratio_{name}_DYMinBias_Data")
            ratio_main.Divide(h_data_mb)
            ratio_other = h_mc_dy.Clone(f"ratio_{name}_DYMinBias_MC")
            ratio_other.Divide(h_mc_mb)
            colours, labels = (ROOT.kBlack, ROOT.kGray + 2), (data_DY_label, "MC")
            draw_options, legend_options = ("pe x0", "hist e"), ("pe", "lpe")
        ratio_hists = (ratio_main, ratio_other)
        # clones inherit the SetMaximum of pad 1 (h_MinBias), reset so GetMinimum/GetMaximum use the ratio values
        for h, colour in zip(ratio_hists, colours):
            h.SetMinimum()
            h.SetMaximum()
            h.SetFillStyle(0)
            h.SetLineStyle(1)
            h.SetLineColor(colour)
            h.SetMarkerColor(colour)
            h.SetMarkerStyle(20)
            h.SetMarkerSize(0.8)
        RatioAxes(ratio_main, x_title, RATIOS[kind], size_scale, x_axis)

        # ratio_main is drawn first and defines the axes, the data points drawn again on top
        ratio_main.Draw(draw_options[0])
        ratio_other.Draw(draw_options[1] + " same")
        ratio_main.Draw("pe x0 same")
        # GetMinimum(0) skips empty bins, which are 0 after Divide
        ratio_min = min(h.GetMinimum(0) for h in ratio_hists) * 0.95
        ratio_max = max(h.GetMaximum() for h in ratio_hists) * 1.05

        # legend: the two entries next to each other in one row at the top. One TLegend per entry, side by side (the
        # columns of one TLegend all have the same width), each as wide as its symbol (0.045 of the pad width), its label
        # (measured: GetXsize is in pad coordinates) and 0.011 of space, plus 0.02 between the entries; the white boxes
        # join into one. Left on the raw axis, right on the quantile and IP axes. Heights x size_scale
        text_size = 0.08 * size_scale
        legend_top = 1 - pad.GetTopMargin() - 0.01 * size_scale
        legend_bottom = legend_top - 0.12 * size_scale
        symbol_width = 0.0451
        entries = [(h, f"#color[{colour}]{{#bf{{{text}}}}}") for h, colour, text in zip(ratio_hists, colours, labels)]
        widths = []
        for _, text in entries:
            latex = ROOT.TLatex(0, 0, text)
            latex.SetTextSize(text_size)
            latex.SetTextFont(ROOT.gStyle.GetLegendFont())
            widths.append(symbol_width + latex.GetXsize() / (pad.GetX2() - pad.GetX1()) + 0.011)
        widths = [w + 0.02 for w in widths[:-1]] + widths[-1:]
        legend_left = 0.15 if axis == "raw" else 0.95 - sum(widths)
        legend_right = legend_left + sum(widths)
        legends = []
        legend_x = legend_left
        for (h, text), width, option in zip(entries, widths, legend_options):
            legend_entry = ROOT.TLegend(legend_x, legend_bottom, legend_x + width, legend_top)
            legend_entry.SetBorderSize(0)
            legend_entry.SetTextSize(text_size)
            legend_entry.SetMargin(symbol_width / width)
            legend_entry.AddEntry(h, text, option)
            legends.append(legend_entry)
            legend_x += width

        # the bins under the legend (with their errors) stay below it: at most 95% of the frame height up to its bottom,
        # as the background legend of pad 1
        frame_left = pad.GetLeftMargin()
        frame_width = 1 - pad.GetLeftMargin() - pad.GetRightMargin()
        x_min, x_max = ratio_main.GetXaxis().GetXmin(), ratio_main.GetXaxis().GetXmax()
        x_low, x_high = (x_min + (x_ndc - frame_left) / frame_width * (x_max - x_min) for x_ndc in (legend_left, legend_right))
        top_under_legend = max((h.GetBinContent(i) + h.GetBinError(i)
                                for h in ratio_hists
                                for i in range(1, h.GetNbinsX() + 1)
                                if h.GetXaxis().GetBinUpEdge(i) > x_low and h.GetXaxis().GetBinLowEdge(i) < x_high), default=ratio_min)
        legend_fraction = (legend_bottom - pad.GetBottomMargin()) / (1 - pad.GetTopMargin() - pad.GetBottomMargin())
        ratio_max = max(ratio_max, ratio_min + (top_under_legend - ratio_min) / (0.95 * legend_fraction))
        if kind == "DataMC":
            ratio_min, ratio_max = DATAMC_RANGE
            ratio_main.GetYaxis().SetNdivisions(505)  # labels every 0.2: every 0.1 is too dense in the pad
        ratio_main.SetMinimum(ratio_min)
        ratio_main.SetMaximum(ratio_max)
        for legend_entry in legends:
            legend_entry.Draw()
        return [ratio_main, ratio_other] + legends

    # if kin_filter == "mass":
    #     df_SingleMuon_var = DiMuonPtCut(df_SingleMuon_var, 4)
    #     df_MCDYJets_var = DiMuonPtCut(df_MCDYJets_var, 4)
    # elif kin_filter == "pt":
    #     df_SingleMuon_var = df_SingleMuon_var.Filter("DiMuon_Mass > 86 && DiMuon_Mass < 96")
    #     df_MCDYJets_var = df_MCDYJets_var.Filter("DiMuon_Mass > 86 && DiMuon_Mass < 96")

    colours = [
            ROOT.kBlue + 1,
            ROOT.kGreen + 2,
            ROOT.kMagenta + 1,
            ROOT.kOrange + 7,
            ROOT.kCyan + 1,
            ROOT.kViolet + 1,
            ROOT.kAzure + 1,
            ROOT.kPink + 7,
            ROOT.kTeal + 3,
            ROOT.kSpring + 5,
            ROOT.kYellow + 2,
            ROOT.kGray + 2,
            ROOT.kBlack,
            ROOT.kRed,
            ROOT.kOrange - 3,
            ROOT.kGreen - 3,
            ROOT.kMagenta - 3,
            ROOT.kCyan - 3,
            ROOT.kViolet - 3,
            ROOT.kAzure - 3,
            ROOT.kPink - 3,
        ]

    # kinematic slices of the DY: KIN_SLICES (above Histograms()), shared with EnhancementFactorComparison()
    mass = KIN_SLICES["mass"]
    pt_cuts = KIN_SLICES["pt"]
    abs_rapidity = KIN_SLICES["rapidity"]
    Ht_slices = KIN_SLICES["Ht"]

    mass_centers, mass_edges, mass_edges_arr = Cuts(mass)
    pt_centers, pt_edges, pt_edges_arr = Cuts(pt_cuts)
    rapidity_centers, rapidity_edges, rapidity_edges_arr = Cuts(abs_rapidity)
    Ht_centers, Ht_edges, Ht_edges_arr = Cuts(Ht_slices)


    BIN_DEFS = {
                    "mass": mass,
                    "pt": pt_cuts,
                    "rapidity": abs_rapidity,
                    "Ht": Ht_slices,
                }
    # expression of each slice in the Filter: the rapidity slices are in the absolute rapidity |y_mumu|
    FILTER_COL = {
                    "mass": "DiMuon_Mass",
                    "pt": "DiMuon_Pt",
                    "rapidity": "std::abs(DiMuon_Rapidity)",
                    "Ht": "PFSelection_PFCands_Ht",
                }

    AXIS_INFO = {
                    "mass": {
                        "label": r"m_{#mu#mu}",
                        "edges": mass_edges,
                        "edges_arr": mass_edges_arr,
                    },
                    "pt": {
                        "label": r"p^{#mu#mu}_{T}",
                        "edges": pt_edges,
                        "edges_arr": pt_edges_arr,
                    },
                    "rapidity": {
                        "label": r"|y_{#mu#mu}|",
                        "edges": rapidity_edges,
                        "edges_arr": rapidity_edges_arr,
                    },
                    "Ht": {
                        "label": r"H_{T}",
                        "edges": Ht_edges,
                        "edges_arr": Ht_edges_arr,
                    },
                }

    filter_specs = [{"name": kf, "col": FILTER_COL[kf], "bins": BIN_DEFS[kf], "label": AXIS_INFO[kf]["label"]} for kf in kin_filter]
    filter_bins = [spec["bins"] for spec in filter_specs]

    print(f"Filter specifications: {filter_specs}")
    print(f"Filter bins: {filter_bins}")


    # q_bins = array.array("d", q_bins)
    q_bins = array.array("d", np.concatenate([
                                np.arange(0.00, 0.10, 0.01),
                                np.arange(0.10, 0.20, 0.01),
                                np.arange(0.20, 1.05, 0.05)
                            ])
                        )

    b_bins = array.array("d", np.linspace(0, 1, 20))
    # b_bins = array.array("d", np.concatenate([
    #                           np.arange(0.00, 0.10, 0.01),
    #                           np.arange(0.10, 0.20, 0.01),
    #                           np.arange(0.20, 1.05, 0.05)
    #                         ])
    #                     )

    def OnePlot(var, label, bins, y_title_pad1, h_MinBias, h_MCMinBias):
        # --oneplot: one plot per quantity of kin_filter (each on its own, not combined) with
        #   - Data MinBias (grey solid line) and MC MinBias (grey dashed line)
        #   - the DY without slice of the quantity (black), and the DY in each slice of BIN_DEFS[quantity] (KIN_SLICES), one
        #     colour per slice (SliceColours; no black or grey, and not the violet / orange of the plots per slice, which
        #     some of the 22 colours are too close to)
        #   - Data as points with their statistical uncertainty, MC as dashed lines. The DY data with the backgrounds subtracted, as in the plots per slice (the backgrounds
        #     are not drawn: one stack per slice would hide the lines). Each histogram normalised to unit area
        #   - ratio pad, --ratio DYMinBias: DY in each slice / DY without slice, Data / Data (both minus the backgrounds) and
        #     MC / MC; --ratio DataMC: Data / MC of every series and of MinBias
        # The legend is right of the pads, over the whole height of the canvas. All slices of all quantities are booked
        # first and filled in one event loop per sample (RunGraphs)
        var_name = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")
        axis_tag = axis.capitalize() if axis in ["raw", "quantile"] else axis
        mz_tag = "MZFilters" if mz_filters else ""

        # slices of each quantity: the mass slices outside of the mass window skipped when it is applied; no Ht slices for
        # the Ht observable (each would be a piece of the Ht distribution)
        quantity_slices = {}
        for kin in kin_filter:
            if kin == "Ht" and var == "PFCands_Ht":
                print(f"\n--oneplot: no Ht slices for {var}, each would be a piece of the Ht distribution")
                continue
            slices = [b for b in BIN_DEFS[kin]
                      if not (mz_filters and kin == "mass" and (b[1] <= MASS_WINDOW[0] or b[0] >= MASS_WINDOW[1]))]
            if slices:
                quantity_slices[kin] = slices
        if not quantity_slices:
            return

        # DY on the axis of the plot: on the quantile / IP axes mapped with the MinBias quantile maps, Data with the Data
        # map and MC with the MC map, as in the plots per slice
        df_data, df_mc = df_SingleMuon_vs_minbias, df_MCDYJets_vs_minbias
        if axis in ("quantile", "IP"):
            df_data = ApplyQuantileAndIP(df_data, var, "MinBias")
            df_mc = ApplyQuantileAndIP(df_mc, var, "MCMinBias")

        # series: None = no slice, (quantity, (low, high)) = slice. Booked: (Data, MC, backgrounds, name tag)
        series_keys = [None] + [(kin, bounds) for kin, slices in quantity_slices.items() for bounds in slices]
        booked = {}
        for key in series_keys:
            if key is None:
                tag, expr = "Inclusive", ""
            else:
                kin, (low, high) = key
                tag, expr = f"{kin.capitalize()}{low}-{high}", f"{FILTER_COL[kin]} >= {low} && {FILTER_COL[kin]} < {high}"
            booked[key] = (
                MakeHist(df_data.Filter(expr) if expr else df_data, var, label, y_title_pad1, bins, f"h_SingleMuon_{var}_{axis}_{tag}_OnePlot", axis=axis),
                MakeHist(df_mc.Filter(expr) if expr else df_mc, var, label, y_title_pad1, bins, f"h_MCDYJets_{var}_{axis}_{tag}_OnePlot", axis=axis),
                BookBackgroundHists("vs_minbias", var, label, bins, axis, f"{tag}_OnePlot", expr),
                tag,
            )
        pointers = [ptr for h_data, h_mc, bkg, _ in booked.values() for ptr in [h_data, h_mc] + [h for _, _, h in bkg]]
        print(f"\n{var} --oneplot: {len(series_keys)} DY selections, one event loop per sample ({len(pointers)} histograms)...")
        ROOT.RDF.RunGraphs(pointers)

        # Data DY - backgrounds and MC DY of each series, normalised to unit area and divided by the bin width
        hists = {}
        integrals = {}  # (Data, MC) integral of each series before the normalisation
        for key, (data_ptr, mc_ptr, bkg_booked, tag) in booked.items():
            h_data, h_mc = data_ptr.GetValue(), mc_ptr.GetValue()
            data_integral = h_data.Integral()
            background_hists = SumBackgroundHists(bkg_booked, var, axis, f"{tag}_OnePlot")
            for h_bkg in background_hists.values():
                h_data.Add(h_bkg, -1.0)  # errors: data and background statistical errors in quadrature
            if background_hists and data_integral > 0:
                background_share = sum(h.Integral() for h in background_hists.values()) / data_integral
                n_negative = sum(h_data.GetBinContent(i) < 0 for i in range(1, h_data.GetNbinsX() + 1))
                print(f"{var} {tag}: subtracted backgrounds are {background_share * 100:.2f}% of the DY data"
                      + (f", {n_negative} bins < 0 after the subtraction" if n_negative else ""))
            integrals[key] = (h_data.Integral(), h_mc.Integral())  # before the normalisation: for the errors of slice / inclusive
            NormaliseHist(h_data, True)
            NormaliseHist(h_mc, True)
            for h in (h_data, h_mc):
                h.SetStats(0)
                h.SetLineWidth(2)
            h_mc.SetLineStyle(2)
            # Data as points with their statistical uncertainty ("pe x0"), MC as lines
            h_data.SetMarkerStyle(20)
            h_data.SetMarkerSize(0.7)
            hists[key] = (h_data, h_mc)
        data_DY_label = "Data DY #minus MC Bkg." if df_backgrounds else "Data DY"

        # MinBias in grey: Data as points (no fill), MC as a dashed line
        h_MinBias.SetLineColor(ROOT.TColor.GetColor("#808080"))
        h_MinBias.SetMarkerColor(ROOT.TColor.GetColor("#808080"))
        h_MinBias.SetMarkerSize(0.7)
        h_MinBias.SetFillStyle(0)
        h_MCMinBias.SetLineColor(ROOT.TColor.GetColor("#4d4d4d"))
        h_MCMinBias.SetLineStyle(2)

        for kin, slices in quantity_slices.items():
            kin_label = AXIS_INFO[kin]["label"]
            unit = " GeV" if kin in ("pt", "mass", "Ht") else ""
            # (key, colour, legend label of the slice); the slice labels as short as possible: the unit once. With the mass
            # window, the mass slices that reach out of it labelled with their part inside (e.g. 50-70 GeV -> 60-70 GeV)
            def ShownBounds(low, high):
                if kin == "mass" and mz_filters:
                    return max(low, MASS_WINDOW[0]), min(high, MASS_WINDOW[1])
                return low, high
            series = [(None, ROOT.kBlack, None)]
            for (low, high), colour in zip(slices, SliceColours(len(slices))):
                shown_low, shown_high = ShownBounds(low, high)
                series.append(((kin, (low, high)), ROOT.TColor.GetColor(colour),
                               f"{kin_label} < {shown_high}{unit}" if shown_low == 0 else f"{shown_low} #leq {kin_label} < {shown_high}{unit}"))
            for key, colour, _ in series:
                for h in hists[key]:
                    h.SetLineColor(colour)
                    h.SetMarkerColor(colour)

            # folder of the plots per slice of this quantity, "<Quantity>Slices" in the file name
            path = f"Plots_BasedOnWMassSelection/{var_name}/{axis_tag}/{'_'.join(t for t in [mz_tag, kin.capitalize()] if t)}"
            file_suffix = "_".join(t for t in [mz_tag, f"{kin.capitalize()}Slices"] if t)
            output_name = f"{path}/{var_name}_{axis_tag}_{file_suffix}_{ONEPLOT_RATIO_TAGS[ratio]}{out_suffix}.pdf"
            os.makedirs(path, exist_ok=True)

            # --------------- CANVAS: the pads as in the plots per slice, on the left 72% of a wider canvas ---------------
            # 1100 x 650 with one ratio pad, higher with two (PadLayout). canvas_scale: for the sizes of the legend (in
            # fractions of the canvas height), the same size in pixels on the higher canvas
            canvas_height, pad1_bottom, ratio_layout = PadLayout(RATIO_KINDS[ratio], 650)
            canvas_scale = (650 - 28) / (canvas_height - 28)
            canvas = ROOT.TCanvas(f"c_{var}_{axis}_{kin}_OnePlot", "", 1100, canvas_height)
            pads_right = 0.72
            pad1 = ROOT.TPad("pad1", "pad1", 0, pad1_bottom, pads_right, 1)
            pad1.Draw()
            pad1.SetBottomMargin(0.08)
            pad1.SetRightMargin(0.04)
            pad1.SetLeftMargin(0.13)
            pad1.SetTopMargin(0.05)
            ratio_pads = []
            for i_pad, (_, pad_bottom, pad_top, top_margin, bottom_margin, _, _) in enumerate(ratio_layout):
                canvas.cd()
                ratio_pad = ROOT.TPad(f"pad{i_pad + 2}", f"pad{i_pad + 2}", 0, pad_bottom, pads_right, pad_top)
                ratio_pad.Draw()
                ratio_pad.SetTopMargin(top_margin)
                ratio_pad.SetBottomMargin(bottom_margin)
                ratio_pad.SetLeftMargin(0.13)
                ratio_pad.SetRightMargin(0.04)
                ratio_pad.SetGridy()
                ratio_pads.append(ratio_pad)

            # --------------- PAD 1: MinBias, the slices, the DY without slice on top ---------------
            # MC as lines: the slices without error bars (with up to 22 slices they would hide the lines; the plots per
            # slice have them), MinBias and the DY without slice with error bars. Data as points with their statistical
            # uncertainty, on top of all MC lines. h_MinBias first: it carries the axes and the y range
            pad1.cd()
            h_MinBias.Draw("pe x0")
            h_MCMinBias.Draw("hist e same")
            for key, _, _ in series[1:] + series[:1]:
                hists[key][1].Draw("hist e same" if key is None else "hist same")
            h_MinBias.Draw("pe x0 same")
            for key, _, _ in series[1:] + series[:1]:
                hists[key][0].Draw("pe x0 same")
            pad1.RedrawAxis()

            # y range: the highest bin (with its error where drawn) at 95% of the frame height, linear from 0, log from
            # half the smallest positive bin (at most 5 decades below the highest one). Set in the save loop at the end
            pad1_hists = [h_MinBias, h_MCMinBias] + [h for key, _, _ in series for h in hists[key]]
            with_errors = {id(h) for h in [h_MinBias, h_MCMinBias, hists[None][1]] + [hists[key][0] for key, _, _ in series]}
            y_top = max(h.GetBinContent(i) + (h.GetBinError(i) if id(h) in with_errors else 0.0)
                        for h in pad1_hists for i in range(1, h.GetNbinsX() + 1))
            y_max = y_top / 0.95
            y_min_log = max(0.5 * min((h.GetBinContent(i) for h in pad1_hists for i in range(1, h.GetNbinsX() + 1)
                                       if h.GetBinContent(i) > 0), default=y_top), 1e-5 * y_top)
            y_max_log = y_min_log * (y_top / y_min_log) ** (1 / 0.95) if y_top > y_min_log else 10 * y_min_log

            # --------------- RATIO PADS: DY in each slice / DY without slice, or Data / MC, or both ---------------
            h_data_incl, h_mc_incl = hists[None]

            def DrawOnePlotRatio(pad, kind, size_scale, x_axis):
                # All histograms normalised to unit area as in pad 1, so the ratios compare shapes. Data (and Data / MC) as
                # points, MC / MC as lines without error bars, as in pad 1. frame: drawn first (carries the axes) and again
                # on top; below: [(histogram, draw option)] drawn in between, the MC lines before the data points. Returns
                # the objects to keep until the canvas is saved
                pad.cd()
                if kind == "DataMC":
                    # Data / MC of every series as points with the statistical uncertainty, (Data DY - backgrounds) / MC DY
                    # of the DY without slice (black, the frame) and of each slice (its colour), and Data MinBias / MC
                    # MinBias (grey)
                    frame = h_data_incl.Clone(f"ratio_{var}_{axis}_{kin}_DataMC_Inclusive")
                    frame.Divide(h_mc_incl)
                    ratio_minbias = h_MinBias.Clone(f"ratio_{var}_{axis}_{kin}_DataMC_MinBias")
                    ratio_minbias.Divide(h_MCMinBias)
                    ratio_minbias.SetMinimum()  # the clone has the y range of pad 1 of the previous quantity
                    ratio_minbias.SetMaximum()
                    below = [(ratio_minbias, "pe x0 same")]
                    for key, _, _ in series[1:]:
                        h_data, h_mc = hists[key]
                        ratio_slice = h_data.Clone(f"ratio_{var}_{axis}_{kin}_DataMC_{booked[key][3]}")
                        ratio_slice.Divide(h_mc)
                        below.append((ratio_slice, "pe x0 same"))
                    frame_option, ratio_title = "pe x0", RATIOS["DataMC"]
                else:
                    # the DY in each slice / the DY without slice (--ratio DYMinBias). Data: (Data DY - backgrounds) in the
                    # slice / (Data DY - backgrounds) without slice, as points with the statistical uncertainty of a subset
                    # (SubsetRatio: the slice is a part of the inclusive DY); MC: MC DY in the slice / MC DY without slice,
                    # as dashed lines without error bars, as in pad 1. The DY without slice is the black line at 1
                    below_mc, below_data = [], []
                    for key, _, _ in series[1:]:
                        h_data, h_mc = hists[key]
                        tag = booked[key][3]
                        ratio_data = SubsetRatio(h_data, h_data_incl, integrals[key][0], integrals[None][0],
                                                 f"ratio_{var}_{axis}_{kin}_SliceIncl_{tag}_Data")
                        ratio_mc = h_mc.Clone(f"ratio_{var}_{axis}_{kin}_SliceIncl_{tag}_MC")
                        ratio_mc.Divide(h_mc_incl)
                        below_mc.append((ratio_mc, "hist same"))
                        below_data.append((ratio_data, "pe x0 same"))
                    below = below_mc + below_data
                    frame = h_data_incl.Clone(f"ratio_{var}_{axis}_{kin}_SliceIncl_Inclusive")
                    frame.Reset()
                    for i in range(1, frame.GetNbinsX() + 1):
                        frame.SetBinContent(i, 1.0)
                    frame_option, ratio_title = "hist", "#frac{(DY - Bkg.)_{Kin. Slice}}{(DY - Bkg.)_{Incl.}}"
                # the clones keep the styles of pad 1: Data (and Data / MC) points, MC dashed
                RatioAxes(frame, label, ratio_title, size_scale, x_axis)
                frame.Draw(frame_option)
                for h, option in below:
                    h.Draw(option)
                frame.Draw(frame_option + " same")
                # GetMinimum(0) skips the empty bins, which are 0 after Divide; the range always includes 1. Both computed
                # before setting them (GetMinimum / GetMaximum return what was set)
                all_ratios = [frame] + [h for h, _ in below]
                ratio_min = min([1.0] + [h.GetMinimum(0) for h in all_ratios]) * 0.95
                ratio_max = max([1.0] + [h.GetMaximum() for h in all_ratios]) * 1.05
                if kind == "DataMC":
                    ratio_min, ratio_max = DATAMC_RANGE
                    frame.GetYaxis().SetNdivisions(505)  # labels every 0.2: every 0.1 is too dense in the pad
                frame.SetMinimum(ratio_min)
                frame.SetMaximum(ratio_max)
                pad.RedrawAxis()
                return all_ratios

            ratio_objects = []
            for ratio_pad, (kind, *_, size_scale, x_axis) in zip(ratio_pads, ratio_layout):
                ratio_objects += DrawOnePlotRatio(ratio_pad, kind, size_scale, x_axis)

            # --------------- LEGEND: right of the pads, top to bottom ---------------
            # DY selection (the quantities not sliced), MinBias, the DY without slice, then one colour per slice
            selection_lines = ["#bf{DY selection:}", muon_pt_label if mz_filters else "No cut on p^{#mu}_{T}"]
            if mz_filters:
                selection_lines.append(mass_window_label)
            elif kin != "mass":
                selection_lines.append("No cut on m_{#mu#mu}")
            if kin != "pt":
                selection_lines.append("No cut on p^{#mu#mu}_{T}")  # nothing about Ht when it is not cut
            entries = ([(None, line, "") for line in selection_lines]
                       + [(h_MinBias, "Data MinBias", "pe"), (h_MCMinBias, "MC MinBias", "l"),
                          (None, f"#bf{{Inclusive}}", ""),
                          (h_data_incl, data_DY_label, "pe"), (h_mc_incl, "MC DY", "l"),
                          (None, f"#bf{{DY - Bkg. in {kin_label} slices:}}", ""), (None, "Data points, MC dashed", "")]
                       + [(hists[key][0], slice_label, "pe") for key, _, slice_label in series[1:]])
            # line height 0.045 of the canvas, less for many entries; the text at most 0.028 and 75% of the line height,
            # so that the sub- and superscripts of neighbouring lines do not touch. Fractions of the 650 px canvas, times
            # canvas_scale on the higher canvas with two ratio pads (the same size in pixels)
            line_height = min(0.045 * canvas_scale, 0.92 / len(entries))
            legend_top = 1 - 0.04 * canvas_scale
            canvas.cd()
            legend = ROOT.TLegend(pads_right + 0.005, legend_top - line_height * len(entries), 0.995, legend_top)
            legend.SetBorderSize(0)
            legend.SetFillStyle(0)
            legend.SetTextFont(42)
            legend.SetTextSize(min(0.028 * canvas_scale, 0.75 * line_height))
            # symbol 16.6 PDF units long: the dashed MC lines show three dashes (pattern 3 on, 3 off; 0.17 gave 18.2, where
            # a fourth one starts at 18)
            legend.SetMargin(0.155)
            dummy = ROOT.TObject()
            for obj, text, option in entries:
                legend.AddEntry(obj if obj is not None else dummy, text, option)
            legend.Draw()

            # one file per y scale of the first pad, as the plots per slice
            for yscale in yscales:
                pad1.SetLogy(yscale == "log")
                if yscale == "log":
                    h_MinBias.SetMinimum(y_min_log)
                    h_MinBias.SetMaximum(y_max_log)
                else:
                    h_MinBias.SetMinimum()  # ROOT default
                    h_MinBias.SetMaximum(y_max)
                pad1.Modified()
                canvas.Update()
                canvas.SaveAs(output_name if yscale == "linear" else output_name.replace(".pdf", "_logY.pdf"))
            canvas.Close()

    def EnhancementFactorVsIP():
        # --ef-vs-ip: the enhancement factor DY / MinBias against the impact parameter b, all observables of `variables` on
        # one plot, to compare the observables. One plot per DY selection, all four kinds in one run (as the plots per slice
        # of Histograms.sh, without and with --mz-filters):
        #   - no filter, no slice
        #   - no filter, each slice of each quantity of kin_filter (KIN_SLICES), one quantity at a time
        #   - the filters of the mZ analysis (muon pT and mass window), no slice
        #   - the filters of the mZ analysis and each slice (the mass slices outside of the mass window skipped)
        # on the DY (Data and MC) and the backgrounds; MinBias never cut (--mz-filters not needed). b of each observable from its own MinBias
        # quantile map, as on the IP axis of the other plots: Data DY and Data MinBias with the Data MinBias map, MC DY, MC
        # MinBias and the backgrounds with the MC MinBias map.
        #   Data: (Data DY - backgrounds) / Data MinBias, points with the statistical uncertainty (Data DY, backgrounds and
        #         MinBias in quadrature), shifted a little in b per observable, so that they do not hide each other
        #   MC:   MC DY / MC MinBias, dashed line in the colour of the observable
        #   Below: Data / MC of each observable, points in its colour at the positions of its data points above, error bars
        #         from the data alone (the MC is drawn without uncertainty); y range DATAMC_RANGE as the other Data / MC pads
        # DY and MinBias normalised to unit area and divided by the bin width before the division, as in the ratio pad
        # DY / MinBias. No Ht curve in the plots of the Ht slices (each would be a piece of the Ht distribution).
        # Files: one per selection, folders and names as the plots per slice of Histograms():
        #   Plots_BasedOnWMassSelection/EnhancementFactorVsIP/<folder>/EnhancementFactorVsIP[_MZFilters][_<slice>]<suffix>.pdf
        #   folder "NoFilter" (no filter, no slice), "<Quantity>" (slices), "MZFilters" (mZ filters, no slice) or
        #   "MZFilters_<Quantity>" (mZ filters and slices); e.g. MZFilters_Pt/EnhancementFactorVsIP_MZFilters_Pt0-1<suffix>.pdf
        # All histograms (all observables, selections and samples) filled in one event loop per sample (RunGraphs)
        skipped = ("PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality")
        observables = [v for v in variables if not v.startswith("DiMuon_") and v not in skipped]
        if not observables:
            print("--ef-vs-ip: no observable compared to MinBias in --vars")
            return
        # legend labels: TLatex (the axis labels of VARIABLES have units and some \ commands)
        ef_labels = {
            "PFCands_Ht": "H_{T}",
            "PFCands_InvariantMass": "m_{inv}",
            "nPFCands": "N^{PF}_{charged}",
            "PFCands_Pt2sum": "#Sigma p_{T}^{2}",
            "PFCands_P2sum": "#Sigma p^{2}",
            "PFCands_Psum": "#Sigma p",
        }
        x_title = "Impact Parameter b"
        y_title = "Enhancement factor  DY / MinBias"

        # quantile maps: built once per observable and sample (one C++ namespace each), then the IP columns of all
        # observables defined on one chain per sample
        mapped = []
        for var in observables:
            if BuildQuantile(df_MinBias_var, var, "MinBias") and BuildQuantile(df_MCMinBias_var, var, "MCMinBias"):
                mapped.append(var)
            else:
                print(f"--ef-vs-ip: no MinBias quantile map for {var}, left out")
        observables = mapped
        if not observables:
            return
        # the IP columns defined on the samples without any cut, then the mZ filters on top for the "MZFilters" selections
        df_data, df_mc, df_mb, df_mcmb = df_SingleMuon_var, df_MCDYJets_var, df_MinBias_var, df_MCMinBias_var
        for var in observables:
            df_data = ApplyQuantileAndIP(df_data, var, "MinBias")
            df_mc = ApplyQuantileAndIP(df_mc, var, "MCMinBias")
            df_mb = ApplyQuantileAndIP(df_mb, var, "MinBias")
            df_mcmb = ApplyQuantileAndIP(df_mcmb, var, "MCMinBias")
        df_bkg_mapped = {}  # (background, sample): dataframe with the IP columns of all observables, no cut
        for bkg_name, samples in df_backgrounds.items():
            for sample, dfs in samples.items():
                df = dfs["nofilter"]
                for var in observables:
                    df = ApplyQuantileAndIP(df, var, "MCMinBias")
                df_bkg_mapped[(bkg_name, sample)] = df

        def MZFiltered(df):
            # the filters of the mZ analysis: both muons in the muon pT window, the dimuon mass window
            return df.Filter(muon_pt_filter, "WRemnants muon pT").Filter(mass_window_filter, "WRemnants mass window")

        # DY of each filter option: (Data, MC, {(background, sample): dataframe})
        filter_options = {
            "NoFilter": (df_data, df_mc, df_bkg_mapped),
            "MZFilters": (MZFiltered(df_data), MZFiltered(df_mc), {key: MZFiltered(df) for key, df in df_bkg_mapped.items()}),
        }

        # DY selections: (filter option, quantity, (low, high), tag, slice filter); quantity None = no slice. With the mZ
        # filters the mass slices outside of the mass window are skipped
        selections = []
        for mz_tag in filter_options:
            selections.append((mz_tag, None, None, "NoSlice", ""))
            for kin in kin_filter:
                for low, high in BIN_DEFS[kin]:
                    if mz_tag == "MZFilters" and kin == "mass" and (high <= MASS_WINDOW[0] or low >= MASS_WINDOW[1]):
                        continue
                    selections.append((mz_tag, kin, (low, high), f"{kin.capitalize()}{low}-{high}",
                                       f"{FILTER_COL[kin]} >= {low} && {FILTER_COL[kin]} < {high}"))

        def Book(df, sample, tag, var):
            return MakeHist(df, var, x_title, "", b_bins, f"h_{sample}_{var}_IP_{tag}_EFvsIP", axis="IP")

        # booking: MinBias once per observable; per selection the Data DY, MC DY and every background sample, each filtered
        # once and then booked for all observables
        minbias_booked = {var: (Book(df_mb, "MinBias", "NoSlice", var), Book(df_mcmb, "MCMinBias", "NoSlice", var))
                          for var in observables}
        booked = {}  # (filter option, tag): {var: (Data, MC, [(background, sample, pointer)])}
        for mz_tag, kin, _, tag, expr in selections:
            df_data_opt, df_mc_opt, df_bkg_opt = filter_options[mz_tag]
            df_data_sel = df_data_opt.Filter(expr) if expr else df_data_opt
            df_mc_sel = df_mc_opt.Filter(expr) if expr else df_mc_opt
            df_bkg_sel = {key: (df.Filter(expr) if expr else df) for key, df in df_bkg_opt.items()}
            name_tag = f"{mz_tag}_{tag}"
            booked[(mz_tag, tag)] = {
                var: (Book(df_data_sel, "SingleMuon", name_tag, var), Book(df_mc_sel, "MCDYJets", name_tag, var),
                      [(bkg_name, sample, Book(df, sample, name_tag, var)) for (bkg_name, sample), df in df_bkg_sel.items()])
                for var in observables if not (kin == "Ht" and var == "PFCands_Ht")
            }
        pointers = [ptr for pair in minbias_booked.values() for ptr in pair]
        pointers += [ptr for per_var in booked.values() for p_data, p_mc, bkg in per_var.values()
                     for ptr in [p_data, p_mc] + [p for _, _, p in bkg]]
        print(f"\n--ef-vs-ip: {len(observables)} observables, {len(selections)} DY selections (without and with the mZ "
              f"filters), one event loop per sample ({len(pointers)} histograms)...")
        ROOT.RDF.RunGraphs(pointers)

        def Normalise(h):
            # unit area, divided by the bin width (NormaliseHist(h, True), without its print for every histogram)
            integral = h.Integral()
            if integral > 0:
                h.Scale(1.0 / integral, "width")
            return integral > 0

        h_minbias = {}
        for var, (p_mb, p_mcmb) in minbias_booked.items():
            h_mb, h_mcmb = p_mb.GetValue(), p_mcmb.GetValue()
            if Normalise(h_mb) and Normalise(h_mcmb):
                h_minbias[var] = (h_mb, h_mcmb)

        # one colour per observable, the same in all plots; all data points as filled circles, shifted by up to +-0.2 of
        # the bin width so that they do not hide each other
        colours = {var: ROOT.TColor.GetColor(c) for var, c in zip(observables, SliceColours(len(observables)))}
        offsets = {var: (i - (len(observables) - 1) / 2) * (0.4 / max(len(observables) - 1, 1))
                   for i, var in enumerate(observables)}
        data_label = "Data: (DY #minus Bkg.) / MinBias" if df_backgrounds else "Data: DY / MinBias"

        keep = []  # ROOT objects drawn on the canvases, kept until they are saved
        pages = []  # (filter option, quantity, canvas, pad, frame, y ranges {yscale: (min, max)}, output name)
        for mz_tag, kin, bounds, tag, _ in selections:
            mz_on = mz_tag == "MZFilters"
            name_tag = f"{mz_tag}_{tag}"
            curves = []  # (var, data graph, MC ratio)
            ratio_graphs = {}  # var: Data / MC graph
            for var, (p_data, p_mc, bkg) in booked[(mz_tag, tag)].items():
                if var not in h_minbias:
                    continue
                h_data, h_mc = p_data.GetValue(), p_mc.GetValue()
                for bkg_name, sample, p_bkg in bkg:
                    # scaled to xsec * lumi; errors of data and background in quadrature (Sumw2)
                    h_data.Add(p_bkg.GetValue(), -df_backgrounds[bkg_name][sample]["scale"])
                if not (Normalise(h_data) and Normalise(h_mc)):
                    print(f"--ef-vs-ip: {var} {name_tag}: no DY left (empty, or <= 0 after the background subtraction), left out")
                    continue
                ratio_data = h_data.Clone(f"EF_{var}_{name_tag}_Data")
                ratio_data.Divide(h_minbias[var][0])  # relative errors in quadrature: independent samples
                ratio_mc = h_mc.Clone(f"EF_{var}_{name_tag}_MC")
                ratio_mc.Divide(h_minbias[var][1])
                ratio_mc.SetLineColor(colours[var])
                ratio_mc.SetLineStyle(2)
                ratio_mc.SetLineWidth(2)
                # data points: the empty bins (no DY or no MinBias) left out
                graph = ROOT.TGraphErrors()
                for i in range(1, ratio_data.GetNbinsX() + 1):
                    y, err = ratio_data.GetBinContent(i), ratio_data.GetBinError(i)
                    if y == 0 and err == 0:
                        continue
                    n = graph.GetN()
                    graph.SetPoint(n, ratio_data.GetBinCenter(i) + offsets[var] * ratio_data.GetBinWidth(i), y)
                    graph.SetPointError(n, 0.0, err)
                graph.SetMarkerStyle(20)
                graph.SetMarkerSize(1.0)
                graph.SetMarkerColor(colours[var])
                graph.SetLineColor(colours[var])
                graph.SetLineWidth(2)
                curves.append((var, graph, ratio_mc))
                # Data / MC: the bins with a data point and MC
                graph_r = ROOT.TGraphErrors()
                for i in range(1, ratio_data.GetNbinsX() + 1):
                    y, err, y_mc = ratio_data.GetBinContent(i), ratio_data.GetBinError(i), ratio_mc.GetBinContent(i)
                    if (y == 0 and err == 0) or y_mc <= 0:
                        continue
                    n = graph_r.GetN()
                    graph_r.SetPoint(n, ratio_data.GetBinCenter(i) + offsets[var] * ratio_data.GetBinWidth(i), y / y_mc)
                    graph_r.SetPointError(n, 0.0, err / y_mc)
                graph_r.SetMarkerStyle(20)
                graph_r.SetMarkerSize(0.9)
                graph_r.SetMarkerColor(colours[var])
                graph_r.SetLineColor(colours[var])
                graph_r.SetLineWidth(2)
                ratio_graphs[var] = graph_r
            if not curves:
                continue

            # y range. Linear: from 0 (or the lowest point), the highest MC bin and data point (with its error) at 95% of
            # the frame height; data points and MC bins with a relative error above 50% left out of it (sparse bins), as
            # long as there are others. Log: from half the smallest positive value, at most 4 decades below the highest one
            bins_mc = [(h.GetBinContent(i), h.GetBinError(i)) for _, _, h in curves for i in range(1, h.GetNbinsX() + 1)]
            values_mc = [y for y, _ in bins_mc]
            precise_mc = [y for y, e in bins_mc if y > 0 and e < 0.5 * y] or values_mc
            points = [(g.GetPointY(i), g.GetErrorY(i)) for _, g, _ in curves for i in range(g.GetN())]
            precise = [(y, e) for y, e in points if y > 0 and e < 0.5 * y] or points
            y_top = max([1.0] + precise_mc + [y + e for y, e in precise])
            y_bottom = min([0.0] + [y - e for y, e in precise])
            y_linear = (y_bottom * 1.05, y_bottom + (y_top - y_bottom) / 0.95)
            positive = [v for v in values_mc + [y for y, _ in points] if v > 0]
            y_min_log = max(0.5 * min(positive, default=0.1), 1e-4 * y_top)
            y_log = (y_min_log, y_min_log * (y_top / y_min_log) ** (1 / 0.95))

            # --------------- CANVAS: the plot and Data / MC below it on the left 72%, the legend right of it ---------------
            # 850 high: the plot keeps about the height it had without the ratio pad (650); the text sizes of the ratio pad
            # x ratio_scale (sizes are fractions of the pad height), those of the legend (canvas units) x text_scale
            canvas_height = 850
            text_scale = 650 / canvas_height
            ratio_top = 0.3
            ratio_scale = (1 - ratio_top) / ratio_top
            canvas = ROOT.TCanvas(f"c_EFvsIP_{name_tag}", "", 1100, canvas_height)
            pads_right = 0.72
            pad = ROOT.TPad(f"pad_EFvsIP_{name_tag}", "", 0, ratio_top, pads_right, 1)
            pad.SetLeftMargin(0.13)
            pad.SetRightMargin(0.04)
            pad.SetTopMargin(0.05)
            pad.SetBottomMargin(0.02)
            pad.SetGridy()
            pad.Draw()
            pad_r = ROOT.TPad(f"padR_EFvsIP_{name_tag}", "", 0, 0, pads_right, ratio_top)
            pad_r.SetLeftMargin(0.13)
            pad_r.SetRightMargin(0.04)
            pad_r.SetTopMargin(0.03)
            pad_r.SetBottomMargin(0.35)
            pad_r.SetGridy()
            pad_r.Draw()
            pad.cd()
            frame = ROOT.TH1F(f"frame_EFvsIP_{name_tag}", "", 1, b_bins[0], b_bins[-1])
            frame.SetStats(0)
            frame.GetYaxis().SetTitle(y_title)
            for axis_obj in (frame.GetXaxis(), frame.GetYaxis()):
                axis_obj.SetTitleSize(0.05)
                axis_obj.SetLabelSize(0.045)
            frame.GetXaxis().SetLabelSize(0)  # the x axis is the one of the ratio pad
            frame.GetYaxis().SetTitleOffset(1.2)
            frame.SetMinimum(y_linear[0])
            frame.SetMaximum(y_linear[1])
            frame.Draw("axis")
            unity = ROOT.TLine(b_bins[0], 1.0, b_bins[-1], 1.0)
            unity.SetLineColor(ROOT.kGray + 2)
            unity.SetLineStyle(3)
            unity.Draw()
            for _, _, h in curves:
                h.Draw("hist same")
            for _, g, _ in curves:
                g.Draw("p")
            # the axes on top: the frame itself (pad.RedrawAxis() draws a copy with the y range of the moment, which breaks
            # the log scale set later)
            frame.Draw("axis same")

            # --------------- RATIO PAD: Data / MC of each observable ---------------
            pad_r.cd()
            frame_r = ROOT.TH1F(f"frameR_EFvsIP_{name_tag}", "", 1, b_bins[0], b_bins[-1])
            frame_r.SetStats(0)
            frame_r.GetXaxis().SetTitle(x_title)
            frame_r.GetYaxis().SetTitle("Data / MC")
            for axis_obj in (frame_r.GetXaxis(), frame_r.GetYaxis()):
                axis_obj.SetTitleSize(0.05 * ratio_scale)
                axis_obj.SetLabelSize(0.045 * ratio_scale)
            frame_r.GetXaxis().SetTitleOffset(1.1)
            frame_r.GetXaxis().SetTickLength(0.03 * ratio_scale)
            frame_r.GetYaxis().SetTitleOffset(1.2 / ratio_scale)
            frame_r.GetYaxis().SetNdivisions(505)  # labels every 0.2
            frame_r.SetMinimum(DATAMC_RANGE[0])
            frame_r.SetMaximum(DATAMC_RANGE[1])
            frame_r.Draw("axis")
            unity_r = ROOT.TLine(b_bins[0], 1.0, b_bins[-1], 1.0)
            unity_r.SetLineColor(ROOT.kGray + 2)
            unity_r.SetLineStyle(3)
            unity_r.Draw()
            for var, _, _ in curves:
                ratio_graphs[var].Draw("p")
            frame_r.Draw("axis same")

            # --------------- LEGEND: the DY selection, then one entry per observable ---------------
            selection_lines = ["#bf{DY selection:}", muon_pt_label if mz_on else "No cut on p^{#mu}_{T}"]
            if mz_on:
                selection_lines.append(mass_window_label)
            elif kin != "mass":
                selection_lines.append("No cut on m_{#mu#mu}")
            if kin != "pt":
                selection_lines.append("No cut on p^{#mu#mu}_{T}")  # nothing about Ht when it is not cut
            if kin is not None:
                low, high = bounds
                if kin == "mass" and mz_on:  # the part of the slice inside the mass window
                    low, high = max(low, MASS_WINDOW[0]), min(high, MASS_WINDOW[1])
                unit = " GeV" if kin in ("pt", "mass", "Ht") else ""
                kin_label = AXIS_INFO[kin]["label"]
                selection_lines.append(f"{kin_label} < {high}{unit}" if low == 0 else f"{low} #leq {kin_label} < {high}{unit}")
            data_style = ROOT.TGraphErrors(1)
            data_style.SetMarkerStyle(20)
            data_style.SetMarkerColor(ROOT.kBlack)
            data_style.SetLineColor(ROOT.kBlack)
            data_style.SetLineWidth(2)
            mc_style = ROOT.TLine()
            mc_style.SetLineColor(ROOT.kBlack)
            mc_style.SetLineStyle(2)
            mc_style.SetLineWidth(2)
            dummy = ROOT.TObject()
            entries = ([(None, line, "") for line in selection_lines]
                       + [(None, "#bf{Enhancement factor:}", ""),
                          (data_style, data_label, "pe"), (mc_style, "MC: DY / MinBias", "l"),
                          (None, "#bf{Observables:}", "")]
                       + [(g, ef_labels.get(var, var), "pe") for var, g, _ in curves])
            if kin == "Ht" and "PFCands_Ht" in observables:
                entries.append((None, "(no H_{T} curve: sliced in H_{T})", ""))
            line_height = min(0.045 * text_scale, 0.92 / len(entries))
            legend_top = 1 - 0.04 * text_scale
            canvas.cd()
            legend = ROOT.TLegend(pads_right + 0.005, legend_top - line_height * len(entries), 0.995, legend_top)
            legend.SetBorderSize(0)
            legend.SetFillStyle(0)
            legend.SetTextFont(42)
            legend.SetTextSize(min(0.028 * text_scale, 0.75 * line_height))
            legend.SetMargin(0.155)
            for obj, text, option in entries:
                legend.AddEntry(obj if obj is not None else dummy, text, option)
            legend.Draw()

            # folder and file name as the plots per slice: "MZFilters" only with the mZ filters, the slice only with a slice
            mz_name = "MZFilters" if mz_on else ""
            folder = "_".join(t for t in [mz_name, kin.capitalize() if kin else ""] if t) or "NoFilter"
            file_suffix = "_".join(t for t in [mz_name, tag if kin else ""] if t)
            path = f"Plots_BasedOnWMassSelection/EnhancementFactorVsIP/{folder}"
            os.makedirs(path, exist_ok=True)
            output_name = f"{path}/EnhancementFactorVsIP{'_' + file_suffix if file_suffix else ''}{out_suffix}.pdf"
            keep += [pad, frame, unity, legend, data_style, mc_style, dummy, pad_r, frame_r, unity_r] + [o for c in curves for o in c[1:]]
            keep += list(ratio_graphs.values())
            pages.append((mz_tag, kin, canvas, pad, frame, {"linear": y_linear, "log": y_log}, output_name))

        def SetScale(page, yscale):
            _, _, canvas, pad, frame, y_ranges, _ = page
            pad.SetLogy(yscale == "log")
            frame.SetMinimum(y_ranges[yscale][0])
            frame.SetMaximum(y_ranges[yscale][1])
            pad.Modified()
            canvas.Update()

        # one file per selection and y scale ("_logY" for log)
        for yscale in yscales:
            for page in pages:
                SetScale(page, yscale)
                output_name = page[6]
                page[2].SaveAs(output_name if yscale == "linear" else output_name.replace(".pdf", "_logY.pdf"))
        for page in pages:
            page[2].Close()

    # ratio pads (--ratio): "DYMinBias", "DataMC" or "both" (RATIO_KINDS) for the observables compared to MinBias; the DiMuon
    # variables have no MinBias and always Data / Pred. (PlotDataMCCMS)
    if ratio not in RATIO_KINDS:
        print(f"--ratio {ratio} is not implemented in Histograms(), using DYMinBias (DataMC for the DiMuon variables)")
        ratio = "DYMinBias"

    if ef_vs_ip:
        if axis != "IP":
            print(f"--ef-vs-ip: the enhancement factor is plotted against the impact parameter, --axis {axis} ignored")
        if oneplot:
            print("--ef-vs-ip: --oneplot ignored")
        if mz_filters:
            print("--ef-vs-ip: makes the plots without and with the mZ filters in one run, --mz-filters not needed")
        EnhancementFactorVsIP()
        return

    for var in variables:
        if var in ["PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality"]:
            continue

        skip_minbias = var.startswith("DiMuon_")

        if oneplot and skip_minbias:
            print(f"Skipping {var}: --oneplot compares the DY to MinBias, the DiMuon variables have no MinBias")
            continue

        if skip_minbias and axis != "raw":
            print(f"Skipping {var}: the {axis} axis comes from the MinBias quantile maps, DiMuon variables only have the raw axis")
            continue

        if axis == "raw":
            label = VARIABLES[var]
            bins = array.array('d', BINNING[var])
            # bins = BINNING[var]
        elif axis == "quantile":
            label = f"Inv. Quantile ({VARIABLES[var]})"
            bins = q_bins
        elif axis == "IP":
            label = f"Impact Parameter ({VARIABLES[var]})"
            bins = b_bins
        
        # --ratio for the observables compared to MinBias; Data / Pred. for the DiMuon variables (the "DataMC" in the file name)
        var_ratio = "DataMC" if skip_minbias else ratio
        if skip_minbias and ratio != "DataMC":
            print(f"{var}: no MinBias for the DiMuon variables, the ratio is Data / Pred. (DataMC) instead of {ratio}")
        y_title_pad1 = "Density #frac{1}{N} #frac{dN}{dx} (normalised)"


# --------------- LEGEND -----------------

        dummy = ROOT.TObject()

        DYMarker = ROOT.TMarker()
        DYMarker.SetMarkerStyle(20)
        DYMarker.SetMarkerSize(1)
        DYMarker.SetMarkerColor(ROOT.kViolet - 6)

        ZeroBiasMarker = ROOT.TMarker()
        ZeroBiasMarker.SetMarkerStyle(20)
        ZeroBiasMarker.SetMarkerSize(1)
        ZeroBiasMarker.SetMarkerColor(ROOT.kOrange + 5)

        legend_DataStyle = ROOT.TLine(0.0, 0.0, 0.5, 0.0)
        legend_DataStyle.SetLineColor(ROOT.kBlack)
        legend_DataStyle.SetLineWidth(2)
        legend_DataStyle.SetLineStyle(1)

        legend_MCStyle = ROOT.TLine(0.0, 0.0, 0.5, 0.0)
        legend_MCStyle.SetLineColor(ROOT.kBlack)
        legend_MCStyle.SetLineWidth(2)
        legend_MCStyle.SetLineStyle(2)


# --------------- PLOT -----------------

        if not skip_minbias:
            if axis == "raw":
                h_MinBias_ptr = MakeHist(df_MinBias_var, var, label, y_title_pad1, bins, f"h_MinBias_{var}", axis="raw")
                h_MCMinBias_ptr = MakeHist(df_MCMinBias_var, var, label, y_title_pad1, bins, f"h_MCMinBias_{var}", axis="raw")

            elif axis == "quantile":
                BuildQuantile(df_MinBias_var, var, "MinBias")
                BuildQuantile(df_MCMinBias_var, var, "MCMinBias")

                df_MinBias_var_q = ApplyQuantileAndIP(df_MinBias_var, var, "MinBias")
                df_MCMinBias_var_q = ApplyQuantileAndIP(df_MCMinBias_var, var, "MCMinBias")

                h_MinBias_ptr = MakeHist(df_MinBias_var_q, var, label, y_title_pad1, bins, f"h_MinBias_{var}", axis="quantile")
                h_MCMinBias_ptr = MakeHist(df_MCMinBias_var_q, var, label, y_title_pad1, bins, f"h_MCMinBias_{var}", axis="quantile")

            elif axis == "IP":
                BuildQuantile(df_MinBias_var, var, "MinBias")
                BuildQuantile(df_MCMinBias_var, var, "MCMinBias")

                df_MinBias_var_q = ApplyQuantileAndIP(df_MinBias_var, var, "MinBias")
                df_MCMinBias_var_q = ApplyQuantileAndIP(df_MCMinBias_var, var, "MCMinBias")

                h_MinBias_ptr = MakeHist(df_MinBias_var_q, var, label, y_title_pad1, bins, f"h_MinBias_{var}", axis="IP")
                h_MCMinBias_ptr = MakeHist(df_MCMinBias_var_q, var, label, y_title_pad1, bins, f"h_MCMinBias_{var}", axis="IP")

            h_MinBias = h_MinBias_ptr.GetValue()
            h_MCMinBias = h_MCMinBias_ptr.GetValue()

            NormaliseHist(h_MinBias, True)
            NormaliseHist(h_MCMinBias, True)

            h_MinBias.SetLineColor(ROOT.kOrange + 5)
            h_MinBias.SetLineWidth(2)
            # Data as points with their statistical uncertainty ("pe x0"), MC as lines
            h_MinBias.SetMarkerStyle(20)
            h_MinBias.SetMarkerSize(0.8)
            h_MinBias.SetMarkerColor(ROOT.kOrange + 5)
            h_MinBias.SetTitle("")
            h_MinBias.GetXaxis().SetTitle("")
            h_MinBias.GetYaxis().SetTitle(y_title_pad1)
            h_MinBias.GetYaxis().SetLabelSize(0.048)
            h_MinBias.GetYaxis().SetTitleSize(0.06)
            h_MinBias.GetYaxis().SetTitleOffset(0.9)
            h_MinBias.GetYaxis().SetNdivisions(510)
            h_MinBias.GetXaxis().SetLabelSize(0)

            h_MCMinBias.SetLineColor(ROOT.kOrange + 5)
            h_MCMinBias.SetLineWidth(2)
            h_MCMinBias.SetLineStyle(2)

            # --oneplot: all slices of each quantity on one plot instead of one plot per slice
            if oneplot:
                OnePlot(var, label, bins, y_title_pad1, h_MinBias, h_MCMinBias)
                continue

        # the mass window of the mZ analysis is applied: the mass slices outside of it are empty
        mass_window_applied = skip_minbias or mz_filters

        for combo in itertools.product(*filter_bins):

            filter_conditions = []
            name_parts = []
            legend_parts = []
            slice_labels = {}  # slice name ("pt", "mass", "Ht", "rapidity"): legend line

            for spec, fbin in zip(filter_specs, combo):
                filter_conditions.append(f"{spec['col']} >= {fbin[0]} && {spec['col']} < {fbin[1]}")
                name_parts.append(f"{spec['name'].capitalize()}{fbin[0]}-{fbin[1]}")
                unit = " GeV" if spec["name"] in ("pt", "mass", "Ht") else ""
                # pT, mass, Ht, |y| are >= 0: a slice starting at 0 is only an upper cut ("p^{#mu#mu}_{T} < 4 GeV")
                if spec["name"] in ("pt", "mass", "Ht", "rapidity") and fbin[0] == 0:
                    legend_parts.append(f"{spec['label']} < {fbin[1]}{unit}")
                else:
                    legend_parts.append(f"{fbin[0]}{unit} #leq {spec['label']} < {fbin[1]}{unit}")
                slice_labels[spec["name"]] = legend_parts[-1]

            filter_expr = " && ".join(filter_conditions)
            name_suffix = "_".join(name_parts)

            if mass_window_applied and any(spec["name"] == "mass" and (fbin[1] <= MASS_WINDOW[0] or fbin[0] >= MASS_WINDOW[1])
                                           for spec, fbin in zip(filter_specs, combo)):
                print(f"\nSkipping {var} {name_suffix}: the mass slice is outside the mass window {MASS_WINDOW} GeV of the mZ analysis")
                continue

            print(f"\n\nApplying filter(s): {filter_expr if filter_expr else 'none'}\n")

            # "MZFilters" in the folder and file name of the observables compared to MinBias when the mZ analysis filters are
            # applied; the DiMuon_* plots always have them. "NoFilter": no filters and no slices
            mz_tag = "MZFilters" if mz_filters and not skip_minbias else ""
            kin_filter_tag = "_".join(tag for tag in [mz_tag, "".join(kf.capitalize() for kf in kin_filter)] if tag) or "NoFilter"
            file_suffix = "_".join(tag for tag in [mz_tag, name_suffix] if tag)
            # folder and file name of the observable without the "PFCands_" prefix (PFCands_Ht -> Ht), nPFCands -> N_ch
            var_name = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")
            path = f"Plots_BasedOnWMassSelection/{var_name}/{axis.capitalize() if axis in ['raw', 'quantile'] else axis}/{kin_filter_tag}"
            output_name = f"{path}/{var_name}_{axis.capitalize() if axis in ['raw', 'quantile'] else axis}{'_' + file_suffix if file_suffix else ''}_{RATIO_TAGS[var_ratio]}{out_suffix}.pdf"

            os.makedirs(path, exist_ok=True)

            if skip_minbias:
                # Data vs. DY MC in the CMS style, in Events / GeV: MC normalised to xsec * lumi as WRemnants,
                # otherwise to the data yield, then both divided by the bin width
                df_SingleMuon_var_filtered = df_SingleMuon_mz.Filter(filter_expr) if filter_expr else df_SingleMuon_mz
                df_MCDYJets_var_filtered = df_MCDYJets_mz.Filter(filter_expr) if filter_expr else df_MCDYJets_mz
                extra_lines = [muon_pt_label] + legend_parts
                
                df_SingleMuon_var_filtered = df_SingleMuon_var_filtered.Filter(mass_window_filter, "WRemnants mass window")
                df_MCDYJets_var_filtered = df_MCDYJets_var_filtered.Filter(mass_window_filter, "WRemnants mass window")
                extra_lines.append(mass_window_label)

                h_SingleMuon_filtered = MakeHist(df_SingleMuon_var_filtered, var, label, y_title_pad1, bins, f"h_SingleMuon_{var}_{name_suffix}", axis="raw").GetValue()
                h_MCDYJets_filtered = MakeHist(df_MCDYJets_var_filtered, var, label, y_title_pad1, bins, f"h_MCDYJets_{var}_{name_suffix}", axis="raw").GetValue()

                if mc_scale_DY is not None:
                    h_MCDYJets_filtered.Scale(mc_scale_DY)
                elif h_MCDYJets_filtered.Integral() > 0:
                    h_MCDYJets_filtered.Scale(h_SingleMuon_filtered.Integral() / h_MCDYJets_filtered.Integral())
                h_SingleMuon_filtered.Scale(1.0, "width")
                h_MCDYJets_filtered.Scale(1.0, "width")

                # stacked backgrounds, with the same filters as the DY MC, in Events / GeV as the DY MC
                background_hists = BackgroundHists("dimuon", var, label, bins, "raw", name_suffix, filter_expr)  # also for the yields
                for h_bkg in background_hists.values():
                    h_bkg.Scale(1.0, "width")
                backgrounds = [(h_bkg, BACKGROUNDS[bkg_name]["label"], BACKGROUNDS[bkg_name]["colour"])
                               for bkg_name, h_bkg in background_hists.items()]

                # yields in the terminal, before the normalisation to data below (it prints both)
                if var in YIELD_VARIABLES:
                    selection = (f"{MUON_PT_CUT[0]} < pT(mu) < {MUON_PT_CUT[1]} GeV, {MASS_WINDOW[0]} < m(mumu) < {MASS_WINDOW[1]} GeV"
                                 + (f", {filter_expr}" if filter_expr else ""))
                    PrintYields(var, h_SingleMuon_filtered, {**background_hists, "Zmumu": h_MCDYJets_filtered}, selection)

                # dimuon mass as SMP-23-002 Fig. B.1 ("Prefit (normalized)", WRemnants makeDataMCStackPlot.py --normToData):
                # the total prediction (DY MC + backgrounds) and its uncertainty scaled to the number of data events, so only
                # the shapes are compared. The histograms are per GeV here, Integral("width") gives back the event counts
                if var == "DiMuon_Mass":
                    pred_hists = [h_MCDYJets_filtered] + [h_bkg for h_bkg, _, _ in backgrounds]
                    pred_yield = sum(h.Integral("width") for h in pred_hists)
                    if pred_yield > 0:
                        norm_to_data = h_SingleMuon_filtered.Integral("width") / pred_yield
                        print(f"{var} {name_suffix}: prediction scaled to the data yield by {norm_to_data:.5f}")
                        for h in pred_hists:
                            h.Scale(norm_to_data)
                        extra_lines.append("Normalised to Data")

                # fixed upper pad range for the full Z peak, the kinematic slices keep the automatic range
                PlotDataMCCMS(h_SingleMuon_filtered, h_MCDYJets_filtered, var, extra_lines, output_name,
                              y_max=1.2e6 if var == "DiMuon_Mass" and not filter_expr else None, backgrounds=backgrounds)
                continue


            # --------------- CANVAS -----------------

            # 700 x 500 (the default canvas) with one ratio pad, higher with two (PadLayout)
            canvas_height, pad1_bottom, ratio_layout = PadLayout(RATIO_KINDS[var_ratio], 500)
            canvas = ROOT.TCanvas(f"c_{var}_{name_suffix}", "", 700, canvas_height)

            pad1 = ROOT.TPad("pad1", "pad1", 0, pad1_bottom, 1, 1)
            pad1.Draw()
            pad1.cd()
            pad1.SetBottomMargin(0.08)
            pad1.SetRightMargin(0.04)
            pad1.SetLeftMargin(0.13)
            pad1.SetTopMargin(0.05)
            # pad1.SetLogy()
            # pad1.SetGridy()

            ratio_pads = []
            for i_pad, (_, pad_bottom, pad_top, top_margin, bottom_margin, _, _) in enumerate(ratio_layout):
                canvas.cd()
                ratio_pad = ROOT.TPad(f"pad{i_pad + 2}", f"pad{i_pad + 2}", 0, pad_bottom, 1, pad_top)
                ratio_pad.Draw()
                ratio_pad.SetTopMargin(top_margin)
                ratio_pad.SetBottomMargin(bottom_margin)
                ratio_pad.SetLeftMargin(0.13)
                ratio_pad.SetRightMargin(0.04)
                ratio_pad.SetGridy()
                ratio_pads.append(ratio_pad)

            # if skip_minbias:
            #     pad1.SetLogy()


            # --------------- LEGEND -----------------
            # one entry per line, with its line style: Data DY - MC Bkg., MC DY, Data MinBias, MC MinBias (filled after the
            # histograms below). Top right on the raw and quantile axes, top left on the IP axis
            if axis in ["raw", "quantile"]:
                legend = ROOT.TLegend(0.70, 0.65, 0.96, 0.92)
            elif axis == "IP":
                legend = ROOT.TLegend(0.16, 0.65, 0.42, 0.92)
            # symbol as wide as in the old legend (0.28 of 0.16 = 0.172 of 0.26): the dashed MC lines show three dashes
            legend.SetMargin(0.172)

            legend.SetBorderSize(0)
            legend.SetFillStyle(0)
            legend.SetTextFont(42)
            legend.SetTextSize(0.045)

            # if kin_filter != "pt":
            #     legend.AddEntry(dummy, f"#color[{ROOT.kViolet - 6}]{{#bf{{DY}}(p^{{#mu#mu}}_{{T}} < 4 GeV)}}", "")
            # elif kin_filter != "mass":
            #     legend.AddEntry(dummy, f"#color[{ROOT.kViolet - 6}]{{#bf{{DY}}(86 GeV < m_{{#mu#mu}} < 96 GeV)}}", "")
            # else:



            # --------------- PLOT -----------------

            canvas.cd()
            pad1.cd()

            # h_MinBias first: it carries the axes and the y range; drawn again on top below
            h_MinBias.Draw("pe x0")
            h_MCMinBias.Draw("hist e same")



            print(f"Filtering DY (Data and MC) for {filter_expr}...")

            df_SingleMuon_var_filtered = df_SingleMuon_vs_minbias.Filter(filter_expr) if filter_expr else df_SingleMuon_vs_minbias
            df_MCDYJets_var_filtered = df_MCDYJets_vs_minbias.Filter(filter_expr) if filter_expr else df_MCDYJets_vs_minbias

            hist_name_DY = f"h_SingleMuon_{var}_{name_suffix}"
            hist_name_MCDY = f"h_MCDYJets_{var}_{name_suffix}"

            if axis == "raw":
                h_SingleMuon_ptr_filtered = MakeHist(df_SingleMuon_var_filtered, var, label, y_title_pad1, bins, hist_name_DY, axis="raw")
                h_MCDYJets_ptr_filtered = MakeHist(df_MCDYJets_var_filtered, var, label, y_title_pad1, bins, hist_name_MCDY, axis="raw")

            elif axis == "quantile" or axis == "IP":
                df_SingleMuon_var_filtered = ApplyQuantileAndIP(df_SingleMuon_var_filtered, var, "MinBias")
                df_MCDYJets_var_filtered = ApplyQuantileAndIP(df_MCDYJets_var_filtered, var, "MCMinBias")

                if axis == "quantile":
                    h_SingleMuon_ptr_filtered = MakeHist(df_SingleMuon_var_filtered, var, label, y_title_pad1, bins, hist_name_DY, axis="quantile")
                    h_MCDYJets_ptr_filtered = MakeHist(df_MCDYJets_var_filtered, var, label, y_title_pad1, bins, hist_name_MCDY, axis="quantile")

                elif axis == "IP":
                    h_SingleMuon_ptr_filtered = MakeHist(df_SingleMuon_var_filtered, var, label, y_title_pad1, bins, hist_name_DY, axis="IP")
                    h_MCDYJets_ptr_filtered = MakeHist(df_MCDYJets_var_filtered, var, label, y_title_pad1, bins, hist_name_MCDY, axis="IP")




            h_SingleMuon_filtered = h_SingleMuon_ptr_filtered.GetValue()
            h_MCDYJets_filtered = h_MCDYJets_ptr_filtered.GetValue()

            h_SingleMuon_filtered.SetStats(0)
            h_MCDYJets_filtered.SetStats(0)

            # Data DY - backgrounds: the backgrounds, each to its xsec * lumi (Events as the data), are subtracted from the DY
            # data, so the solid DY line and the Data ratio DY/MinBias are Z -> mumu only, as the DY MC (dashed line, the DY MC
            # alone). Then each is normalised to unit area. The subtracted backgrounds are drawn as filled areas, stacked from
            # the first one of BACKGROUNDS at the bottom, on the scale of the subtracted data line (divided by its integral):
            # the top of the stack is what was subtracted in each bin. Without backgrounds (no absolute normalisation) nothing
            # is subtracted, as before
            background_hists = BackgroundHists("vs_minbias", var, label, bins, axis, name_suffix, filter_expr)
            data_integral = h_SingleMuon_filtered.Integral()
            for h_bkg in background_hists.values():
                h_SingleMuon_filtered.Add(h_bkg, -1.0)  # errors: data and background statistical errors in quadrature
            data_sub_integral = h_SingleMuon_filtered.Integral()
            background_sums = []  # (backgrounds 0..i summed and normalised, legend label)
            for bkg_name, h_bkg in background_hists.items():
                h_sum = h_bkg.Clone(f"{h_bkg.GetName()}_stack")
                if data_sub_integral > 0:
                    h_sum.Scale(1.0 / data_sub_integral, "width")
                if background_sums:
                    h_sum.Add(background_sums[-1][0])
                h_sum.SetStats(0)
                h_sum.SetFillColor(ROOT.TColor.GetColor(BACKGROUNDS[bkg_name]["colour"]))
                h_sum.SetLineColor(ROOT.TColor.GetColor(BACKGROUNDS[bkg_name]["colour"]))
                background_sums.append((h_sum, BACKGROUNDS[bkg_name]["label"]))
            if background_hists and data_integral > 0:
                background_share = sum(h.Integral() for h in background_hists.values()) / data_integral
                n_negative = sum(h_SingleMuon_filtered.GetBinContent(i) < 0 for i in range(1, h_SingleMuon_filtered.GetNbinsX() + 1))
                print(f"{var} {name_suffix}: subtracted backgrounds are {background_share * 100:.2f}% of the DY data"
                      + (f", {n_negative} bins < 0 after the subtraction" if n_negative else ""))

            NormaliseHist(h_SingleMuon_filtered, True)
            NormaliseHist(h_MCDYJets_filtered, True)

            # subtracted backgrounds from the top of the stack down, then the MC MinBias line again on top of them
            for h_sum, _ in reversed(background_sums):
                h_sum.Draw("hist same")
            if background_sums:
                h_MCMinBias.Draw("hist e same")

            h_MCDYJets_filtered.SetLineColor(ROOT.kViolet - 6)
            h_MCDYJets_filtered.SetLineWidth(2)
            h_MCDYJets_filtered.SetLineStyle(2)
            h_MCDYJets_filtered.Draw("hist e same")

            # Data as points with their statistical uncertainty, on top of the MC lines and the backgrounds
            h_SingleMuon_filtered.SetLineColor(ROOT.kViolet - 6)
            h_SingleMuon_filtered.SetLineWidth(2)
            h_SingleMuon_filtered.SetMarkerStyle(20)
            h_SingleMuon_filtered.SetMarkerSize(0.8)
            h_SingleMuon_filtered.SetMarkerColor(ROOT.kViolet - 6)
            h_MinBias.Draw("pe x0 same")
            h_SingleMuon_filtered.Draw("pe x0 same")
            pad1.RedrawAxis()  # the tick marks on top of the filled backgrounds

            # DY selection next to the legend, one line per quantity: the mZ analysis filters (single muon pT, dimuon mass)
            # and the slices (dimuon pT, dimuon mass, Ht), "No cut on ..." without them. MinBias is never filtered or sliced
            cut_lines = [f"#color[{ROOT.kViolet - 6}]{{#bf{{DY:}}}}", muon_pt_label if mz_filters else "No cut on p^{#mu}_{T}"]
            mass_lines = ([mass_window_label] if mz_filters else []) + ([slice_labels["mass"]] if "mass" in slice_labels else [])
            cut_lines += mass_lines if mass_lines else ["No cut on m_{#mu#mu}"]
            cut_lines.append(slice_labels.get("pt", "No cut on p^{#mu#mu}_{T}"))
            if "Ht" in slice_labels:  # nothing about Ht when it is not cut
                cut_lines.append(slice_labels["Ht"])
            if "rapidity" in slice_labels:
                cut_lines.append(slice_labels["rapidity"])

            line_height = 0.06
            cut_box_bottom = 0.92 - line_height * len(cut_lines)
            if axis in ["raw", "quantile"]:
                # right-aligned, left of the legend
                cut_box = ROOT.TPaveText(0.30, cut_box_bottom, 0.68, 0.92, "NDC")
                cut_box.SetTextAlign(32)
            elif axis == "IP":
                # left-aligned, right of the legend
                cut_box = ROOT.TPaveText(0.44, cut_box_bottom, 0.82, 0.92, "NDC")
                cut_box.SetTextAlign(12)

            # y range such that the histograms stay below the cut box: the highest bin (with its error) at 95% of the frame
            # height under it. From the bin contents: GetMaximum() of h_MinBias gives back the SetMaximum of the previous slice.
            # With the top of the background stack: it can be above the subtracted data where the backgrounds dominate
            pad1_hists = [h_SingleMuon_filtered, h_MCDYJets_filtered, h_MinBias, h_MCMinBias] + ([background_sums[-1][0]] if background_sums else [])
            frame_fraction = (cut_box_bottom - pad1.GetBottomMargin()) / (1 - pad1.GetTopMargin() - pad1.GetBottomMargin())
            y_top = max(h.GetBinContent(i) + h.GetBinError(i)
                        for h in pad1_hists
                        for i in range(1, h.GetNbinsX() + 1))
            y_tops = [(y_top, frame_fraction)]  # (highest bin, fraction of the frame height it may reach)

            # legend of the subtracted backgrounds, as filled boxes in the order of the stack. Under the main legend on the raw
            # and quantile axes, with its x range and margin: the boxes and labels aligned with the lines and labels above.
            # Top right (right of the left-aligned cut box) on the IP axis, where the main legend is on the left
            if background_sums:
                bkg_legend_x = (0.70, 0.96) if axis in ["raw", "quantile"] else (0.79, 0.96)
                bkg_legend_top = 0.65 if axis in ["raw", "quantile"] else 0.92
                bkg_legend_bottom = bkg_legend_top - 0.055 * len(background_sums)
                legend_bkg = ROOT.TLegend(bkg_legend_x[0], bkg_legend_bottom, bkg_legend_x[1], bkg_legend_top)
                legend_bkg.SetBorderSize(0)
                legend_bkg.SetFillStyle(0)
                legend_bkg.SetTextFont(42)
                legend_bkg.SetTextSize(0.045)
                legend_bkg.SetMargin(0.172 if axis in ["raw", "quantile"] else 0.22)
                for h_sum, bkg_label in reversed(background_sums):
                    legend_bkg.AddEntry(h_sum, bkg_label, "f")

                # it reaches lower than the cut box: the bins under it stay below it as well, the same way
                frame_left = pad1.GetLeftMargin()
                frame_width = 1 - pad1.GetLeftMargin() - pad1.GetRightMargin()
                x_min, x_max = h_MinBias.GetXaxis().GetXmin(), h_MinBias.GetXaxis().GetXmax()
                x_low, x_high = (x_min + (x_ndc - frame_left) / frame_width * (x_max - x_min) for x_ndc in bkg_legend_x)
                y_top_legend = max((h.GetBinContent(i) + h.GetBinError(i)
                                    for h in pad1_hists
                                    for i in range(1, h.GetNbinsX() + 1)
                                    if h.GetXaxis().GetBinUpEdge(i) > x_low and h.GetXaxis().GetBinLowEdge(i) < x_high), default=0.0)
                legend_fraction = (bkg_legend_bottom - pad1.GetBottomMargin()) / (1 - pad1.GetTopMargin() - pad1.GetBottomMargin())
                y_tops.append((y_top_legend, legend_fraction))

            # linear y axis (yscales "linear"): from 0, each highest bin at 95% of its fraction of the frame height.
            # Logarithmic y axis (yscales "log"): from y_min_log = half the smallest positive bin of the lines and of the
            # layers of the background stack, at most 5 decades below the highest bin; each highest bin at 95% of its
            # fraction of the frame height in log(y). Set in the save loop at the end
            y_max = max(top / (0.95 * fraction) for top, fraction in y_tops)
            y_min_log = max(0.5 * min((h.GetBinContent(i) for h in pad1_hists + [h_sum for h_sum, _ in background_sums]
                                       for i in range(1, h.GetNbinsX() + 1) if h.GetBinContent(i) > 0), default=y_top),
                            1e-5 * y_top)
            y_max_log = max((y_min_log * (top / y_min_log) ** (1 / (0.95 * fraction)) for top, fraction in y_tops if top > y_min_log),
                            default=10 * y_min_log)

            # points = Data, dashed lines = MC; violet = DY, orange = MinBias
            data_DY_label = "Data DY #minus MC Bkg." if background_sums else "Data DY"
            legend.AddEntry(h_SingleMuon_filtered, f"#color[{ROOT.kViolet - 6}]{{{data_DY_label}}}", "pe")
            legend.AddEntry(h_MCDYJets_filtered, f"#color[{ROOT.kViolet - 6}]{{MC DY}}", "l")
            legend.AddEntry(h_MinBias, f"#color[{ROOT.kOrange + 5}]{{Data MinBias}}", "pe")
            legend.AddEntry(h_MCMinBias, f"#color[{ROOT.kOrange + 5}]{{MC MinBias}}", "l")

            legend.Draw()
            if background_sums:
                legend_bkg.Draw()
            cut_box.SetBorderSize(0)
            cut_box.SetFillStyle(0)
            cut_box.SetTextFont(42)
            cut_box.SetTextSize(0.045)
            for line in cut_lines:
                cut_box.AddText(line)
            cut_box.Draw()





            # ratio pads, from the top: DY / MinBias or Data / MC (--ratio), or both (Data / MC, then DY / MinBias)
            ratio_objects = []
            for ratio_pad, (kind, *_, size_scale, x_axis) in zip(ratio_pads, ratio_layout):
                ratio_objects += DrawRatioPad(ratio_pad, kind, h_SingleMuon_filtered, h_MCDYJets_filtered, h_MinBias, h_MCMinBias,
                                              data_DY_label, label, f"{var}_{name_suffix}", size_scale, x_axis)

            # one file per y scale of the first pad: linear (output_name) and / or logarithmic (output_name + "_logY").
            # Drawn once: only the y axis of the first pad changes. The ratio pad stays linear
            for yscale in yscales:
                pad1.SetLogy(yscale == "log")
                if yscale == "log":
                    h_MinBias.SetMinimum(y_min_log)
                    h_MinBias.SetMaximum(y_max_log)
                else:
                    h_MinBias.SetMinimum()  # ROOT default
                    h_MinBias.SetMaximum(y_max)
                pad1.Modified()
                canvas.Update()
                canvas.SaveAs(output_name if yscale == "linear" else output_name.replace(".pdf", "_logY.pdf"))
            canvas.Close()


def AverageObservablesVsZpT(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, out_suffix):
    pt_edges = array.array('d', [
                                    0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5,
                                    4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 25, 30, 35
                                ])
    n_bins = len(pt_edges) - 1

    for var in variables:
        var_name = f"PFSelection_{var}"

        if var not in ["PFCands_Ht", "PFCands_Pt2sum", "PFCands_Psum", "PFCands_P2sum", "PFCands_InvariantMass", "nPFCands"]:
            # Build average event activity observable per event
            # continue
            df_SingleMuon_var = BuildAverageEventActivityObservable(df_SingleMuon_var, var)
            df_MinBias_var = BuildAverageEventActivityObservable(df_MinBias_var, var)
            df_MCDYJets_var = BuildAverageEventActivityObservable(df_MCDYJets_var, var)
            df_MCMinBias_var = BuildAverageEventActivityObservable(df_MCMinBias_var, var)
            var_name = f"PFSelection_{var}_Mean"

        canvas = ROOT.TCanvas(f"c_{var_name}")
        canvas.SetBottomMargin(0.15)
        canvas.SetLeftMargin(0.13)
        canvas.SetRightMargin(0.05)




        DY_profile = df_SingleMuon_var.Fill(ROOT.TProfile(f"p_{var_name}_DY", "pT [GeV]; <H_{T}> [GeV]", n_bins, pt_edges), ["DiMuon_Pt", var_name]).GetValue()
        MCDY_profile = df_MCDYJets_var.Fill(ROOT.TProfile(f"p_{var_name}_MCDY", "pT [GeV]; <H_{T}> [GeV]", n_bins, pt_edges), ["DiMuon_Pt", var_name]).GetValue()

        DY_profile.SetLineColor(ROOT.kViolet - 6)
        DY_profile.SetLineWidth(2)
        DY_profile.SetStats(0)

        MCDY_profile.SetLineColor(ROOT.kViolet - 6)
        MCDY_profile.SetLineWidth(2)
        MCDY_profile.SetLineStyle(2)


        DY_profile.SetTitle("")
        DY_profile.GetXaxis().SetTitle("p^{#mu#mu}_{T} [GeV]")
        DY_profile.GetXaxis().SetTitleSize(0.04)
        DY_profile.GetXaxis().SetTitleOffset(1.3)
        DY_profile.GetYaxis().SetTitle(f"<{VARIABLESFORAVERAGE[var][0]}> {VARIABLESFORAVERAGE[var][1]}")
        DY_profile.GetYaxis().SetTitleSize(0.04)
        DY_profile.GetYaxis().SetTitleOffset(1.2)

        DY_profile.SetMaximum(max(DY_profile.GetMaximum(), MCDY_profile.GetMaximum()) * 1.2)
        DY_profile.Draw("hist e")
        MCDY_profile.Draw("hist e same")

        legend = ROOT.TLegend(0.81, 0.78, 1.1, 0.89)
        legend.SetBorderSize(0)
        legend.SetFillStyle(0)
        legend.SetTextSize(0.04)
        legend.SetMargin(0.14)

        legend.AddEntry(DY_profile, "#bf{DY}", "l")
        legend.AddEntry(MCDY_profile, "#bf{MC DY}", "l")

        legend.Draw()

        # ── Zoom inset (bottom-right corner, 0–5 GeV) ────────────────────
        # box = ROOT.TBox(0, DY_profile.GetMinimum(),
        #                 5, DY_profile.GetMaximum() * 0.55)
        # box.SetFillColorAlpha(ROOT.kGray, 0.15)
        # box.SetLineColor(ROOT.kGray + 1)
        # box.SetLineWidth(1)
        # box.Draw()

        inset = ROOT.TPad("inset", "", 0.1, 0.51, 0.62, 0.9)
        inset.SetFillStyle(0)
        inset.SetFrameFillStyle(0)
        inset.SetFrameBorderMode(0)
        inset.SetLeftMargin(0.18)
        inset.SetRightMargin(0.04)
        inset.SetBottomMargin(0.22)
        inset.SetTopMargin(0.04)
        inset.Draw()
        inset.cd()

        # Clone profiles and restrict x range
        DY_zoom  = DY_profile.Clone(f"zoom_DY_{var_name}")
        MCDY_zoom = MCDY_profile.Clone(f"zoom_MCDY_{var_name}")

        DY_zoom.GetXaxis().SetRangeUser(0, 5)
        DY_zoom.SetTitle("")
        DY_zoom.GetXaxis().SetTitle("")
        DY_zoom.GetXaxis().SetTitleSize(0.08)
        DY_zoom.GetXaxis().SetTitleOffset(1.1)
        DY_zoom.GetXaxis().SetLabelSize(0.07)
        DY_zoom.GetYaxis().SetTitle("")
        DY_zoom.GetYaxis().CenterTitle(True)
        DY_zoom.GetYaxis().SetTitleSize(0.08)
        DY_zoom.GetYaxis().SetTitleOffset(0.7)
        DY_zoom.GetYaxis().SetLabelSize(0.07)
        DY_zoom.SetStats(0)

        def GetYMinMaxRangeZoom(hist1, hist2, ptmin, ptmax):
            for hist in (hist1, hist2):
                for bin in range(1, hist.GetNbinsX() + 1):
                    pt = hist.GetBinCenter(bin)
                    if pt < ptmin or pt > ptmax:
                        continue
                    bin1 = hist1.FindBin(pt)
                    bin2 = hist2.FindBin(pt)

                    if bin == 1:
                        ymin_zoom = min(hist1.GetBinContent(bin1), hist2.GetBinContent(bin2))
                        ymax_zoom = max(hist1.GetBinContent(bin1), hist2.GetBinContent(bin2))

                    if hist1.GetBinContent(bin1) < ymin_zoom:
                        ymin_zoom = hist1.GetBinContent(bin1)
                    if hist1.GetBinContent(bin1) > ymax_zoom:
                        ymax_zoom = hist1.GetBinContent(bin1)
                    if hist2.GetBinContent(bin2) < ymin_zoom:
                        ymin_zoom = hist2.GetBinContent(bin2)
                    if hist2.GetBinContent(bin2) > ymax_zoom:
                        ymax_zoom = hist2.GetBinContent(bin2)
            return ymin_zoom * 0.98, ymax_zoom * 1.02
        
        ymin_zoom, ymax_zoom = GetYMinMaxRangeZoom(DY_zoom, MCDY_zoom, 0, 5)

        DY_zoom.SetMinimum(ymin_zoom)
        DY_zoom.SetMaximum(ymax_zoom)

        DY_zoom.Draw("hist e")
        MCDY_zoom.Draw("hist e same")

        canvas.cd()



            
    

        path = f"new_plots/AverageVsZpT"
        output_name = f"{path}/{var}{out_suffix}.pdf"

        os.makedirs(path, exist_ok=True)
        canvas.SaveAs(output_name)
        canvas.Close()


def WeightDistributions(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, out_suffix):

    # genWeight of the MiNNLO DY sample is about +-2350, of MinBias MC exactly 1; data has no genWeight
    WEIGHTS = {
        "genWeight": [121, -3025, 3025],
        "nominal_weight": [201, -2.01, 2.01],
    }
    SAMPLES = [
        (df_SingleMuon_var, "SingleMuon", "Data DY", ROOT.kViolet - 6, 1),
        (df_MCDYJets_var, "MCDY", "MC DY", ROOT.kViolet - 6, 2),
        (df_MinBias_var, "MinBias", "Data MinBias", ROOT.kOrange + 5, 1),
        (df_MCMinBias_var, "MCMinBias", "MC MinBias", ROOT.kOrange + 5, 2),
    ]

    # book everything before the first GetValue, so every sample is read only once
    h_ptrs = {}
    for weight, bins in WEIGHTS.items():
        for df, name, _, _, _ in SAMPLES:
            if weight in df.GetColumnNames():
                h_ptrs[(weight, name)] = df.Histo1D((f"h_{name}_{weight}", "", int(bins[0]), bins[1], bins[2]), weight)

    for (weight, name), h_ptr in h_ptrs.items():
        h = h_ptr.GetValue()

        # move under/overflow into the edge bins so the weight tails stay visible
        n_bins = h.GetNbinsX()
        h.SetBinContent(1, h.GetBinContent(1) + h.GetBinContent(0))
        h.SetBinContent(n_bins, h.GetBinContent(n_bins) + h.GetBinContent(n_bins + 1))
        h.SetBinContent(0, 0)
        h.SetBinContent(n_bins + 1, 0)

    # one plot with the number of events, one normalised to unit area
    for normalise in (False, True):
        norm_tag = "_Normalised" if normalise else ""

        canvas = ROOT.TCanvas(f"c_weights{norm_tag}", "", 1600, 700)
        canvas.Divide(2, 1)
        # PyROOT deletes objects without a Python reference, keep the drawn ones until SaveAs
        keep = []

        for i, weight in enumerate(WEIGHTS, start=1):
            pad = canvas.cd(i)
            pad.SetLogy()
            pad.SetLeftMargin(0.13)
            pad.SetRightMargin(0.06)
            pad.SetBottomMargin(0.12)
            pad.SetTopMargin(0.2)

            # legend above the frame, so the y range can end just above the highest peak
            legend = ROOT.TLegend(0.13, 0.82, 0.94, 0.97)
            legend.SetNColumns(2)
            legend.SetBorderSize(0)
            legend.SetFillStyle(0)
            legend.SetTextSize(0.04)
            keep.append(legend)

            hists = []
            for _, name, label, colour, style in SAMPLES:
                if (weight, name) not in h_ptrs:
                    continue
                h = h_ptrs[(weight, name)].GetValue().Clone(f"h_{name}_{weight}{norm_tag}")
                if normalise:
                    NormaliseHist(h)
                h.SetStats(0)

                h.SetLineColor(colour)
                h.SetLineStyle(style)
                h.SetLineWidth(2)
                hists.append(h)
                keep.append(h)

                legend.AddEntry(h, f"#bf{{{label}}}", "l")

            if weight == "genWeight":
                legend.AddEntry(ROOT.nullptr, "Data: no genWeight", "")

            frame = hists[0]
            frame.SetTitle("")
            frame.GetXaxis().SetTitle(f"{weight} (edge bins include under/overflow)")
            frame.GetXaxis().SetTitleSize(0.045)
            frame.GetYaxis().SetTitle("Number of Events (normalised)" if normalise else "Number of Events")
            frame.GetYaxis().SetTitleSize(0.045)
            frame.GetYaxis().SetTitleOffset(1.3)
            frame.SetMinimum(min(h.GetMinimum(0) for h in hists) * 0.5)
            frame.SetMaximum(max(h.GetMaximum() for h in hists) * 2)

            frame.Draw("hist")
            for h in hists[1:]:
                h.Draw("hist same")
            legend.Draw()

        path = "new_plots/Weights"
        output_name = f"{path}/WeightDistributions{norm_tag}{out_suffix}.pdf"

        os.makedirs(path, exist_ok=True)
        canvas.SaveAs(output_name)
        canvas.Close()


def RapidityVarianceMethod(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, out_suffix, weight, maxevents=None, mz_filters=False, pt_cuts=(None,), kin_filter=(), axis="raw", plots=("perobservable", "allobservables")):
    # Inverse of the variance of the event rapidity y_had per bin of an event-activity observable: DY (data minus the MC
    # backgrounds, and MC) and MinBias (data and MC), without and with the normalisation to <1/Var>_MB. Below each plot
    # the ratio Data / MC of DY and of MinBias.
    #
    # x axis (axis, --axis): "raw", the bins of the observable, or "IP", the bins of the impact parameter b of the
    # observable, the same b as in SigmaEffNew() (and its plots against b): b = sqrt(1 - CDF_MB(observable)), the quantile
    # maps of the MinBias data for the DY and MinBias data, of the MC MinBias for the MC (DY, MinBias, backgrounds), the
    # same b bins. The maps come from the cache of SigmaEffNew() (QuantileMapCache/) where it has them, else from one pass
    # over each MinBias sample before the event loop. Plots against b in RapidityVarianceMethod/IP/
    #
    # Plots (plots, --variance-plots): "perobservable", one observable per plot (DY and MinBias, data and MC); with the
    # axis "IP" also "allobservables", all observables on one plot (the same x axis b): one plot per DY selection (DY data
    # and MC, and the MinBias data and MC of the same observables, the same for every selection), each with Data / MC per
    # observable below, in RapidityVarianceMethod/IP/AllObservables/
    #
    # DY selections, one set of plots each: the kinematic variations of Histograms.sh (as EnhancementFactorComparison())
    #   - no slice, and each slice of KIN_SLICES of each quantity in kin_filter (--kin-filter, one quantity at a time)
    #   - each without and with the filters of the WRemnants mZ analysis: both muons in the muon pT window (corrected pT)
    #     and the dimuon mass window; the mass slices outside the window are skipped with them. Always both: mz_filters
    #     (--mz-filters) is not needed any more
    #   - each dimuon pT cut of pt_cuts (--pt-cuts, None or "None": no cut; never with the dimuon pT slices, which it would
    #     empty)
    # Applied to the DY data, the DY MC and the backgrounds, which are subtracted from the DY data only: the DY MC is
    # Z -> mumu alone (the backgrounds are separate samples). MinBias has no muons: never cut, the same for every selection.
    #
    # One event loop for everything: each DY event gets the list of the selections it passes (RapVar_sel). Per DY sample,
    # observable and sum one TH2D, observable bin x selection, filled once per selection the event passes; MinBias one TH1D
    # per observable and sum. All booked first and filled by one RunGraphs call: each file is read once.
    start_time = time.time()
    if axis not in ("raw", "IP"):
        print(f"RapidityVarianceMethod: --axis {axis} is not supported, only 'raw' and 'IP': no plots")
        return
    minbias_inputs = {"MinBias": df_MinBias_var, "MCMinBias": df_MCMinBias_var}  # for the quantile maps (axis "IP")

    # ---- DY selections ----
    pt_cuts = list(dict.fromkeys(parse_pt_cuts(list(pt_cuts))))
    kin_filter = list(dict.fromkeys(kin_filter or []))
    if mz_filters:
        print("RapidityVarianceMethod: --mz-filters is not needed, the plots are made without and with the mZ filters")
    muon_pt_filter = " && ".join(f"{muons}_pt0 > {MUON_PT_CUT[0]} && {muons}_pt0 < {MUON_PT_CUT[1]}" for muons in ["trigMuons", "nonTrigMuons"])
    mass_window_filter = f"DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]}"
    # lines of the mZ analysis filters in the cut label of the plots
    mz_label_lines = [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{T}} < {MUON_PT_CUT[1]}$ GeV",
                      fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]

    def SliceLabel(kin, bounds):
        symbol, unit = KIN_LABEL_MPL[kin]
        low, high = bounds
        cut = fr"{symbol} < {high:g}" if low == 0 else fr"{low:g} \leq {symbol} < {high:g}"
        return f"${cut}${unit}"

    selections = []  # {"expr", "lines" (cut label), "tag" (file name), "folder", "kin"}
    for mz in (False, True):
        for kin in [None] + kin_filter:
            for bounds in ([None] if kin is None else KIN_SLICES[kin]):
                if kin == "mass" and mz and (bounds[1] <= MASS_WINDOW[0] or bounds[0] >= MASS_WINDOW[1]):
                    continue  # empty with the mass window, as in Histograms()
                for pt_cut in ([None] if kin == "pt" else pt_cuts):
                    parts, lines, tags = [], [], []
                    if mz:
                        parts += [muon_pt_filter, mass_window_filter]
                        lines += mz_label_lines
                        tags.append("MZFilters")
                    if kin is not None:
                        parts.append(f"{KIN_EXPR[kin]} >= {bounds[0]} && {KIN_EXPR[kin]} < {bounds[1]}")
                        lines.append(SliceLabel(kin, bounds))
                        tags.append(f"{kin.capitalize()}{bounds[0]:g}-{bounds[1]:g}")
                    if pt_cut is not None:
                        parts.append(f"DiMuon_Pt < {pt_cut}")
                        lines.append(fr"$p^{{\mu\mu}}_{{T}} < {pt_cut:g}$ GeV")
                        tags.append(f"DiMuonPt{pt_cut:g}GeV")
                    selections.append({
                        "expr": " && ".join(f"({p})" for p in parts) or "true",
                        "lines": lines or ["No cut on the DY"],
                        # file name: the whole DY selection ("MZFilters", "<Quantity><low>-<high>", "DiMuonPt<cut>GeV",
                        # "NoFilter" without all); folder as in Histograms(): "MZFilters", the kind of slice, "NoFilter"
                        # without both
                        "tag": "_".join(tags) or "NoFilter",
                        "folder": "_".join((["MZFilters"] if mz else []) + ([kin.capitalize()] if kin else [])) or "NoFilter",
                        "kin": kin,
                    })
    n_sel = len(selections)
    print(f"\nRapidityVarianceMethod: {n_sel} DY selections (without / with the mZ filters, no slice / the slices of "
          f"{kin_filter or 'no quantity'}, dimuon pT cuts {pt_cuts})")

    # backgrounds (BACKGROUNDS) with the same columns and selections as the DY MC, subtracted from the DY data below, each
    # sample scaled to its xsec * lumi (Events as the data). Only with the absolute normalisation (BackgroundDataframes).
    # {background: {sample: (dataframe, scale)}}
    mc_scale_DY = MCScale(df_MCDYJets_var, "MCDY", XSEC_DY)
    df_backgrounds = {bkg_name: {sample: (VarianceCalculation(df_bkg, sample, weight), scale) for sample, (df_bkg, scale) in samples.items()}
                      for bkg_name, samples in BackgroundDataframes(mc_scale_DY, maxevents).items()}

    df_SingleMuon_var = VarianceCalculation(df_SingleMuon_var, "SingleMuon", weight)
    df_MinBias_var = VarianceCalculation(df_MinBias_var, "MinBias", weight)
    df_MCDYJets_var = VarianceCalculation(df_MCDYJets_var, "MCDYJets", weight)
    df_MCMinBias_var = VarianceCalculation(df_MCMinBias_var, "MCMinBias", weight)

    # event weight nominal_weight (MC: generator weight sign and corrections, data: 1; 1 if a file has none), and per
    # observable bin the weighted sums of the event rapidity y: S_k = sum of w*y^k (k = 0, 1, 2) for the variance,
    # Var = S2/S0 - (S1/S0)^2, and T_k = sum of w^2*y^k (k = 0 ... 4) for its statistical uncertainty (InverseVariance).
    # From sums, so that the backgrounds can be subtracted from the DY data sum by sum. Events without PF candidates have
    # no event rapidity (NaN): left out of all sums, else a NaN would spoil the sums of their whole observable bin (as
    # EnhancementFactorComparison())
    MOMENTS = ("RapVar_w", "RapVar_wy", "RapVar_wy2")                                      # S0, S1, S2
    MOMENTS_W2 = ("RapVar_w2", "RapVar_w2y", "RapVar_w2y2", "RapVar_w2y3", "RapVar_w2y4")  # T0 ... T4

    def AddMoments(df):
        w = "nominal_weight" if "nominal_weight" in df.GetColumnNames() else "1.0"
        return (df.Define("RapVar_ok", "std::isfinite(PFSelection_PFCands_EventRapidity)")
                  .Define("RapVar_w", f"RapVar_ok ? double({w}) : 0.0")
                  .Define("RapVar_wy", "RapVar_ok ? RapVar_w * PFSelection_PFCands_EventRapidity : 0.0")
                  .Define("RapVar_wy2", "RapVar_ok ? RapVar_wy * PFSelection_PFCands_EventRapidity : 0.0")
                  .Define("RapVar_y", "RapVar_ok ? double(PFSelection_PFCands_EventRapidity) : 0.0")
                  .Define("RapVar_w2", "RapVar_w * RapVar_w")
                  .Define("RapVar_w2y", "RapVar_w2 * RapVar_y")
                  .Define("RapVar_w2y2", "RapVar_w2y * RapVar_y")
                  .Define("RapVar_w2y3", "RapVar_w2y2 * RapVar_y")
                  .Define("RapVar_w2y4", "RapVar_w2y3 * RapVar_y"))

    df_SingleMuon_var = AddMoments(df_SingleMuon_var)
    df_MinBias_var = AddMoments(df_MinBias_var)
    df_MCDYJets_var = AddMoments(df_MCDYJets_var)
    df_MCMinBias_var = AddMoments(df_MCMinBias_var)
    df_backgrounds = {bkg_name: {sample: (AddMoments(df_bkg), scale) for sample, (df_bkg, scale) in samples.items()}
                      for bkg_name, samples in df_backgrounds.items()}

    def InverseVariance(S, T):
        # 1/Var of the event rapidity per observable bin and its statistical uncertainty: InverseRapidityVariance()
        return InverseRapidityVariance(S, T)

    # Event-activity observables to slice in: bin edges, axis symbol and unit
    OBS_EDGES = {
        "PFCands_Ht": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120],
        "PFCands_Pt2sum": [0, 10, 20, 30, 40, 50, 60, 70, 100, 150, 200, 250, 300, 350, 400],
        "PFCands_Psum": [0, 10, 20, 30, 40, 50, 60, 70, 100, 150, 200, 250, 300, 350, 400],
        "PFCands_P2sum": [0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 250, 300, 400, 500, 600, 800, 1000],
        "nPFCands":[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20, 25, 30, 40, 50],
        "PFCands_InvariantMass":[0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160],
    }
    OBS_LABEL = {
        "PFCands_Ht": (r"$H_{T}$", "GeV"),
        "PFCands_Pt2sum":(r"$\sum p^{2}_{T}$", r"GeV$^{2}$"),
        "PFCands_Psum": (r"$\sum p$", "GeV"),
        "PFCands_P2sum": (r"$\sum p^{2}$", r"GeV$^{2}$"),
        "nPFCands": (r"$N^\mathrm{charged}_\mathrm{PF}$", ""),
        "PFCands_InvariantMass": (r"$m_\mathrm{inv}$", "GeV"),
    }

    observables = [v for v in variables if v in OBS_EDGES]
    if not observables:
        print(f"RapidityVarianceMethod: none of {list(variables)} are supported, choose from {list(OBS_EDGES)}")
        return

    # ---- x axis: the column filled and its bin edges per observable ----
    x_column = {var: f"PFSelection_{var}" for var in observables}
    x_edges = {var: OBS_EDGES[var] for var in observables}
    if axis == "IP":
        maps = IPQuantileMaps(observables, minbias_inputs, maxevents, "RapidityVarianceMethod")
        observables = [var for var in observables if var in maps]
        if not observables:
            return
        ip_maps = {"MinBias": "RapVarMB", "MCMinBias": "RapVarMCMB"}  # C++ namespaces {var}InvQMap<name> (ApplyQuantileAndIP)
        for var in observables:
            for name, (edges, cdf) in maps[var].items():
                if not hasattr(ROOT, f"{var}InvQMap{ip_maps[name]}"):
                    SigmaEffNewDeclareMap(var, ip_maps[name], edges, cdf)

        def WithIP(df, name):
            for var in observables:
                df = ApplyQuantileAndIP(df, var, ip_maps[name])
            return df

        # data with the map of the MinBias data, MC (also the backgrounds subtracted from the DY data) with the one of
        # the MC MinBias, as SigmaEffNew()
        df_SingleMuon_var, df_MinBias_var = WithIP(df_SingleMuon_var, "MinBias"), WithIP(df_MinBias_var, "MinBias")
        df_MCDYJets_var, df_MCMinBias_var = WithIP(df_MCDYJets_var, "MCMinBias"), WithIP(df_MCMinBias_var, "MCMinBias")
        df_backgrounds = {bkg_name: {sample: (WithIP(df_bkg, "MCMinBias"), scale) for sample, (df_bkg, scale) in samples.items()}
                          for bkg_name, samples in df_backgrounds.items()}
        x_column = {var: f"{var}_b" for var in observables}
        x_edges = {var: [float(x) for x in IP_B_BINS] for var in observables}

    colour_DY = "#7B2D8B"
    colour_MinBias = "#C84B00"

    DY_names = {"DY", "MC DY"}
    DATA_names = {"DY", "MinBias"}  # drawn as points with error bars, the MC as lines (no uncertainty)

    # (name, dataframe, colour, line style, marker, legend label); the DY data with the backgrounds subtracted
    datasets = [
        ("DY", df_SingleMuon_var, colour_DY, "-",  "o", "Data DY $-$ MC Bkg." if df_backgrounds else "Data DY"),
        ("MC DY", df_MCDYJets_var, colour_DY, "--", "o", "MC DY"),
        ("MinBias", df_MinBias_var, colour_MinBias, "-",  "s", "Data MinBias"),
        ("MC MinBias", df_MCMinBias_var,  colour_MinBias, "--", "s", "MC MinBias"),
    ]

    # ---- booking: every observable, sum and DY selection ----
    # the selections the event passes, and per sum and observable its value repeated once per selection
    sel_code = "ROOT::RVecD s; " + " ".join(f"if ({sel['expr']}) s.push_back({i});" for i, sel in enumerate(selections)) + " return s;"

    def AddSelections(df):
        df = df.Define("RapVar_sel", sel_code).Filter("!RapVar_sel.empty()", "in a DY selection")
        for m in MOMENTS + MOMENTS_W2:
            df = df.Define(f"{m}_rep", f"ROOT::RVecD(RapVar_sel.size(), {m})")
        for var in observables:
            df = df.Define(f"RapVar_x_{var}", f"ROOT::RVecD(RapVar_sel.size(), double({x_column[var]}))")
        return df

    hist_counter = itertools.count()
    edges_arr = {var: array.array("d", x_edges[var]) for var in observables}

    # {(observable, sum): histogram pointer}: the sum in each observable bin [low, high[ (under- and overflow not used),
    # DY-like samples one bin per selection on the y axis
    def BookDY(df):
        df = AddSelections(df)
        return {(var, m): df.Histo2D(ROOT.RDF.TH2DModel(f"h_RapVar_{var}_{m}_{next(hist_counter)}", "", len(edges_arr[var]) - 1, edges_arr[var],
                                                        n_sel, -0.5, n_sel - 0.5), f"RapVar_x_{var}", "RapVar_sel", f"{m}_rep")
                for var in observables for m in MOMENTS + MOMENTS_W2}

    def BookMinBias(df):
        return {(var, m): df.Histo1D(ROOT.RDF.TH1DModel(f"h_RapVar_{var}_{m}_{next(hist_counter)}", "", len(edges_arr[var]) - 1, edges_arr[var]),
                                     x_column[var], m)
                for var in observables for m in MOMENTS + MOMENTS_W2}

    booked = {name: BookDY(df) if name in DY_names else BookMinBias(df) for name, df, *_ in datasets}
    booked_bkg = [(scale, BookDY(df_bkg)) for samples in df_backgrounds.values() for df_bkg, scale in samples.values()]

    # Single RunGraphs call — one event loop per df
    all_ptrs = [p for ptrs in booked.values() for p in ptrs.values()] + [p for _, ptrs in booked_bkg for p in ptrs.values()]
    print(f"RapidityVarianceMethod: {len(all_ptrs)} histograms ({len(observables)} observables x {n_sel} DY selections) in one event loop per sample...")
    ROOT.RDF.RunGraphs(all_ptrs)
    print(f"RapidityVarianceMethod: event loop done after {time.time() - start_time:.0f} s")

    def Contents(h):
        # bin contents without under- / overflow: [observable bin] for a TH1, [observable bin, selection] for a TH2
        size = h.GetSize()
        content = h.GetArray()
        content.reshape((size,))
        content = np.array(content, copy=True)
        if h.GetDimension() == 2:
            return content.reshape((h.GetNbinsY() + 2, h.GetNbinsX() + 2))[1:-1, 1:-1].T
        return content[1:-1]

    # {name: {(observable, sum): array}}; for the DY data the backgrounds (xsec * lumi) subtracted sum by sum, their T_k
    # added with the scale squared (statistical uncertainties of data and backgrounds in quadrature)
    contents = {name: {key: Contents(ptr.GetValue()) for key, ptr in ptrs.items()} for name, ptrs in booked.items()}
    data_yield = {var: contents["DY"][(var, "RapVar_w")].sum(axis=0) for var in observables}  # per selection, before the subtraction
    for scale, ptrs in booked_bkg:
        for (var, m), ptr in ptrs.items():
            factor = -scale if m in MOMENTS else scale ** 2
            contents["DY"][(var, m)] = contents["DY"][(var, m)] + factor * Contents(ptr.GetValue())

    def Sums(var, name, i_sel=None):
        # ([S0, S1, S2], [T0 ... T4]) per observable bin; the DY samples in the selection i_sel
        def Pick(a):
            return a[:, i_sel] if name in DY_names else a
        return [Pick(contents[name][(var, m)]) for m in MOMENTS], [Pick(contents[name][(var, m)]) for m in MOMENTS_W2]

    def MinBiasMean(var, mb_name, inv, err):
        # <1/Var>_MB = sum_i (N_i/N_MB) * 1/Var_i over every observable bin, i.e. 1/Var averaged over MinBias events.
        # Same MinBias-weighted mean as Omega^h(obs), which is 1 by construction. Data and MC use their own MinBias.
        # N_i: the sum of the event weights in the bin. Returns the mean and its statistical uncertainty (from those of
        # the 1/Var_i), which is common to all points of the normalised plots: printed, not in their error bars
        n = Sums(var, mb_name)[0][0]
        good = np.isfinite(inv)
        return np.sum(n[good] * inv[good]) / np.sum(n[good]), np.sqrt(np.sum((n[good] * err[good]) ** 2)) / np.sum(n[good])

    # boxes of the legend and of the DY selection in axes fractions [(x0, x1, y0)], measured once per number of selection
    # lines and normalisation (the same layout): the y range is raised where they would cover points
    layout_boxes = {}
    n_plots = 0

    # Plot (one figure per observable x DY selection, without and with the normalisation)
    for var in (observables if "perobservable" in plots else []):
        edges = x_edges[var]
        edges_text = [round(e, 3) for e in edges]  # for the printout
        centres = np.array([(low + high) / 2.0 for low, high in zip(edges[:-1], edges[1:])])
        obs_symbol, obs_unit = OBS_LABEL[var]
        if var == "nPFCands":
            obs_unit = ""
        if var != "nPFCands":
            obs_tag = var.replace("PFCands_", "")
        else:
            obs_tag = var

        # MinBias: never cut, the same in every plot of the observable
        inv_vars_mb = {name: InverseVariance(*Sums(var, name)) for name in ("MinBias", "MC MinBias")}
        print(f"\n{obs_tag} MinBias (every DY selection): 1/Var(y_had) +- stat. per bin {edges_text}")
        for name, (inv, err) in inv_vars_mb.items():
            print(f"  {name}: {[f'{v:.4g} +- {e:.2g}' if np.isfinite(v) else 'none' for v, e in zip(inv, err)]}")

        # <1/Var>_MB (MinBiasMean), the normalisation
        mean_inv_var = {}
        for mb_name in ("MinBias", "MC MinBias"):
            mean_inv_var[mb_name], mean_err = MinBiasMean(var, mb_name, *inv_vars_mb[mb_name])
            print(f"<1/Var>_{mb_name} over {obs_tag} bins = {mean_inv_var[mb_name]:.4f} +- {mean_err:.4f} "
                  f"({mean_err / mean_inv_var[mb_name] * 100:.2f}%, common to all points of the normalised plot)")

        for i_sel, sel in enumerate(selections):
            sel_lines, sel_tag = sel["lines"], sel["tag"]
            if var == "PFCands_Ht" and sel["kin"] == "Ht":
                continue  # an Ht slice of the Ht distribution is a single bin

            sums = {name: Sums(var, name, i_sel) for name in DY_names}
            if data_yield[var][i_sel] <= 0 and sums["MC DY"][0][0].sum() <= 0:
                print(f"\nSkipping {obs_tag} {sel_tag}: no DY events")
                continue

            # share of the subtracted backgrounds in the DY data (sum of weights over all observable bins)
            if booked_bkg and data_yield[var][i_sel] > 0:
                print(f"\n{obs_tag} {sel_tag}: subtracted backgrounds are {(1 - sums['DY'][0][0].sum() / data_yield[var][i_sel]) * 100:.2f}% of the DY data")

            # (1/Var, sigma(1/Var)) per observable bin and dataset
            inv_vars = {**{name: InverseVariance(*sums[name]) for name in DY_names}, **inv_vars_mb}
            print(f"{obs_tag} {sel_tag}: 1/Var(y_had) +- stat. per bin {edges_text}")
            for name in ("DY", "MC DY"):
                inv, err = inv_vars[name]
                print(f"  {name}: {[f'{v:.4g} +- {e:.2g}' if np.isfinite(v) else 'none' for v, e in zip(inv, err)]}")

            # DY / MinBias of 1/Var per bin, Data and MC: the same without and with the normalisation (it cancels)
            dy_mb = InverseVarianceRatio(inv_vars["DY"], inv_vars["MinBias"])
            dy_mb_mc = InverseVarianceRatio(inv_vars["MC DY"], inv_vars["MC MinBias"])

            for normalise in (False, True):
                # the plot, below it the ratio pads Data / MC and DY / MinBias
                fig, (ax, ax_r, ax_d) = plt.subplots(3, 1, figsize=(9, 8.2), sharex=True, gridspec_kw={"height_ratios": [3, 1, 1.1]})

                for edge in edges:
                    for a in (ax, ax_r, ax_d):
                        a.axvline(edge, color='grey', linestyle='--', linewidth=0.5)

                if axis == "IP":
                    ax_r.set_xticks(np.round(np.linspace(0, 1, 11), 1))  # the b bins are not round numbers
                else:
                    ax_r.set_xticks(edges)
                    ax_r.set_xticklabels(edges)
                ax.tick_params(axis='x', labelbottom=False)
                ax_r.tick_params(axis='x', labelbottom=False)

                # data: points with their statistical uncertainty; MC: line through the bin centres, without uncertainty
                # (its statistical uncertainty is in the printout above). Bins without a variance left out
                handles, labels, tops = [], [], []
                drawn = {}  # name: (values, uncertainties) as drawn, for the ratio pad
                for name, df, color, ls, marker, legend_label in datasets:
                    mb_name = "MC MinBias" if name.startswith("MC") else "MinBias"
                    norm = mean_inv_var[mb_name] if normalise else 1.0
                    inv, err = inv_vars[name]
                    y, e = inv / norm, err / norm
                    drawn[name] = (y, e)
                    ok = np.isfinite(y)
                    if name in DATA_names:
                        handle = ax.errorbar(centres[ok], y[ok], yerr=e[ok], fmt=marker, color=color, markersize=6, elinewidth=1.4,
                                             capsize=2.5, zorder=3)
                    else:
                        handle, = ax.plot(centres, y, color=color, linestyle=ls, linewidth=1.8, zorder=2)
                    handles.append(handle)
                    labels.append(legend_label)
                    # top per bin for the y range: data with their error bars, MC its values; without the bins with a
                    # relative statistical uncertainty above 50% (sparse bins at high activity) as long as there are others
                    precise = ok & (e < 0.5 * y)
                    drawn_top = y + e if name in DATA_names else y
                    tops.append(np.where(precise, drawn_top, np.nan) if precise.any() else np.where(ok, y, np.nan))

                if normalise:
                    ax.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)

                # ratio pad: Data / MC of DY and of MinBias as drawn above (normalised: each over its own <1/Var>_MB, the
                # ratio of the plot), in the colours and markers of the data; error bars from the statistical uncertainty
                # of the data alone, as the MC is drawn without one. Bins where data or MC has no value left out
                ax_r.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)
                ratio_span = []
                for data_name, mc_name, color, marker in (("DY", "MC DY", colour_DY, "o"), ("MinBias", "MC MinBias", colour_MinBias, "s")):
                    (y_data, e_data), (y_mc, _) = drawn[data_name], drawn[mc_name]
                    with np.errstate(divide="ignore", invalid="ignore"):
                        ratio, ratio_err = y_data / y_mc, e_data / y_mc
                        ok = np.isfinite(ratio) & np.isfinite(ratio_err) & (y_mc > 0)
                    ax_r.errorbar(centres[ok], ratio[ok], yerr=ratio_err[ok], fmt=marker, color=color, markersize=5, elinewidth=1.2,
                                  capsize=2, zorder=3)
                    # y range from the points with their error bars, without those with a relative uncertainty above 50%
                    # as long as there are others
                    precise = ok & (ratio_err < 0.5 * ratio)
                    use = precise if precise.any() else ok
                    ratio_span += list(ratio[use] - ratio_err[use]) + list(ratio[use] + ratio_err[use])
                low, high = min(ratio_span + [1.0]), max(ratio_span + [1.0])
                pad_r = 0.08 * (high - low) or 0.1
                ax_r.set_ylim(max(0.0, low - pad_r), min(high + pad_r, 3.0))  # around 1, at most 0 to 3
                ax_r.set_ylabel("Data / MC", fontsize=12)
                ax_r.tick_params(axis='y', labelsize=10)

                # second ratio pad: DY / MinBias of 1/Var(y_had) per bin, (Data DY - backgrounds) / Data MinBias as black
                # diamonds (statistical uncertainties of both in quadrature), MC DY / MC MinBias as a grey dash-dotted line.
                # Logarithmic y axis, its legend right of it
                ratio, ratio_err, ok = dy_mb
                ratio_mc, _, ok_mc = dy_mb_mc
                ax_d.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)
                h_data = ax_d.errorbar(centres[ok], ratio[ok], yerr=ratio_err[ok], fmt='D', color='black', markersize=4.5, elinewidth=1.2,
                                       capsize=2, zorder=3)
                h_mc, = ax_d.plot(centres, np.where(ok_mc, ratio_mc, np.nan), color='0.45', linestyle='-.', linewidth=1.6, zorder=2)
                LogRatioRange(ax_d, list(ratio[ok & (ratio_err < 0.5 * ratio)]) + list(ratio_mc[ok_mc]))
                ax_d.set_ylabel("DY / MinBias", fontsize=12)
                ax_d.tick_params(axis='y', labelsize=10)
                legend_d = ax_d.legend([h_data, h_mc], ["Data", "MC"], title="Inv. Rap. Variance\nDY / MinBias:", loc="upper left",
                                       bbox_to_anchor=(1.01, 1.0), frameon=False, fontsize=9, title_fontsize=9, handlelength=2.5,
                                       alignment="left")
                legend_d.set_in_layout(False)

                if axis == "IP":
                    ax_d.set_xlabel(f"Impact parameter $b$ from {obs_symbol}", fontsize=13)
                else:
                    ax_d.set_xlabel(f"{obs_symbol} [{obs_unit}]" if var != "nPFCands" else f"{obs_symbol}", fontsize=13)
                if normalise:
                    ax.set_ylabel(r"$\mathrm{Var}^{-1}(y_\mathrm{had})\ /\ \langle \mathrm{Var}^{-1} \rangle_\mathrm{MB}$", fontsize=13)
                else:
                    ax.set_ylabel(f"Inverse of Rapidity Variance per {'$b$' if axis == 'IP' else obs_symbol} Bin", fontsize=13)
                pad = 0.02 * (edges[-1] - edges[0])
                ax.set_xlim(edges[0]-pad, edges[-1]+pad)
                ax.tick_params(axis='y', labelsize=10)

                legend = ax.legend(handles=handles, labels=labels, frameon=False, fontsize=11, ncol=2, loc="upper left", handlelength=2.5,
                                   handletextpad=0.4)
                # the DY selection, one cut per line: the mZ analysis filters, the slice, then the dimuon pT cut
                sel_text = ax.text(0.015, 0.80, "\n".join(sel_lines), transform=ax.transAxes, fontsize=11, color=colour_DY, va='top')

                fig.tight_layout()
                fig.subplots_adjust(hspace=0.06)  # the ratio pad right below the plot

                # y range: 0 to 1.35 x the highest point, room for the legend and the DY selection at the top; higher where
                # they would still cover a point (more selection lines with the slices)
                tops = np.array(tops)
                bin_top = np.max(np.where(np.isfinite(tops), tops, -np.inf), axis=0)
                y_top = max(list(bin_top[np.isfinite(bin_top)]) + ([1.0] if normalise else []), default=1.0)
                y_max = 1.35 * y_top
                layout = (len(sel_lines), normalise)
                if layout not in layout_boxes:
                    fig.canvas.draw()
                    to_axes = ax.transAxes.inverted()
                    layout_boxes[layout] = [tuple(artist.get_window_extent().transformed(to_axes).extents[[0, 2, 1]]) for artist in (legend, sel_text)]
                x_low, x_high = ax.get_xlim()
                x_frac = (centres - x_low) / (x_high - x_low)
                for x0, x1, y0 in layout_boxes[layout]:
                    under = np.isfinite(bin_top) & (x_frac > x0 - 0.03) & (x_frac < x1 + 0.03)
                    if under.any() and y0 > 0.2:
                        y_max = max(y_max, bin_top[under].max() / (y0 - 0.03))
                ax.set_ylim(0, y_max)

                # Plots_BasedOnWMassSelection/RapidityVarianceMethod/<observable>/<folder>/, folder as in Histograms():
                # "NoFilter", "MZFilters", "<Quantity>" (slices), "MZFilters_<Quantity>"; against b the same in
                # RapidityVarianceMethod/IP/, the file names with "VsIP"
                ip_dir, ip_tag = ("IP/", "VsIP") if axis == "IP" else ("", "")
                output_dir = f"Plots_BasedOnWMassSelection/RapidityVarianceMethod/{ip_dir}{obs_tag}/{sel['folder']}"
                os.makedirs(output_dir, exist_ok=True)

                norm_tag = "_Normalised" if normalise else ""
                output = f"{output_dir}/EventRapidityVariance{ip_tag}_{obs_tag}_{sel_tag}{norm_tag}{out_suffix}.pdf"
                plt.savefig(output, bbox_inches='tight', bbox_extra_artists=[legend_d])
                plt.close(fig)
                n_plots += 1

                print(f"Saved plot: {output}")

    # ---- all observables on one plot, against b (the same x axis for all of them) ----
    # one plot per DY selection (DY data minus the backgrounds and MC DY, with the MinBias data and MC: never cut, the
    # same in every selection), each without and with the normalisation (each observable to its own <1/Var>_MB). One colour per observable (as the sigma_eff plots of all observables): DY data filled circles with
    # their statistical uncertainty, MC DY a dashed line; MinBias data open squares, MC MinBias a dotted line; the
    # observables side by side within each b bin; below Data / MC per observable, of DY and of MinBias (error bars from
    # the data alone), and below it DY / MinBias of 1/Var per observable (filled diamonds Data, dash-dotted lines MC,
    # logarithmic y axis). No Ht curve in the plots of the Ht slices
    if "allobservables" in plots and axis != "IP":
        print("RapidityVarianceMethod: the plots of all observables only with --axis IP (one x axis for all observables)")
    if "allobservables" in plots and axis == "IP":
        obs_colours = dict(zip(observables, SliceColours(len(observables))))
        b_edges = np.array(x_edges[observables[0]])
        b_centres = 0.5 * (b_edges[1:] + b_edges[:-1])
        b_widths = np.diff(b_edges)
        label_of = {name: legend_label for name, *_, legend_label in datasets}
        mb_inv = {var: {name: InverseVariance(*Sums(var, name)) for name in ("MinBias", "MC MinBias")} for var in observables}
        mb_mean = {var: {name: MinBiasMean(var, name, *mb_inv[var][name])[0] for name in mb_inv[var]} for var in observables}

        def DrawAllObservables(curves, title_lines, normalise, output):
            # curves {var: {"DY": (1/Var, sigma), "MC DY": (1/Var, sigma)}}; False if nothing to draw. With the MinBias data
            # and MC of the same observables (mb_inv) on the same plot, in the colour of the observable: DY data filled
            # circles, MC DY dashed line, MinBias data open squares, MC MinBias dotted line; in the ratio pad Data / MC of DY
            # (filled circles) and of MinBias (open squares)
            if not any(np.isfinite(values[name][0]).any() for values in curves.values() for name in DY_names):
                print(f"RapidityVarianceMethod: no 1/Var for {output}, no plot")
                return False
            fig, (ax, ax_r, ax_d) = plt.subplots(3, 1, figsize=(10, 8.6), sharex=True, gridspec_kw={"height_ratios": [3, 1, 1.1]})
            for edge in b_edges:
                for a in (ax, ax_r, ax_d):
                    a.axvline(edge, color='grey', linestyle='--', linewidth=0.5)
            # series: (curves, data name, MC name, marker, filled, MC line style); per observable side by side within 70%
            # of the b bin width, its MinBias points right of its DY points
            series = [(curves, "DY", "MC DY", "o", True, "--"),
                      ({var: mb_inv[var] for var in curves}, "MinBias", "MC MinBias", "s", False, ":")]
            n_pos = len(curves) * len(series)
            step = 0.7 / (n_pos - 1) if n_pos > 1 else 0.0
            tops, ratio_span, handles = [], [], []
            d_span = []  # the DY / MinBias pad
            step_d = 0.7 / (len(curves) - 1) if len(curves) > 1 else 0.0
            for k, var in enumerate(curves):
                colour = obs_colours[var]
                norm_data = mb_mean[var]["MinBias"] if normalise else 1.0
                norm_mc = mb_mean[var]["MC MinBias"] if normalise else 1.0
                for j, (values, d_name, m_name, mk, filled, mc_ls) in enumerate(series):
                    x = b_centres + (k * len(series) + j - (n_pos - 1) / 2) * step * b_widths
                    (inv_data, err_data), (inv_mc, _) = values[var][d_name], values[var][m_name]
                    y_data, e_data, y_mc = inv_data / norm_data, err_data / norm_data, inv_mc / norm_mc
                    face = colour if filled else "white"
                    ok = np.isfinite(y_data)
                    ax.errorbar(x[ok], y_data[ok], yerr=e_data[ok], fmt=mk, color=colour, markerfacecolor=face, markersize=5,
                                elinewidth=1.2, capsize=2, zorder=3)
                    ax.plot(x, y_mc, color=colour, linestyle=mc_ls, linewidth=1.6, zorder=2)
                    # y range: data with their error bars (without those above 50% relative uncertainty as long as there
                    # are others), MC its values
                    precise = ok & (e_data < 0.5 * y_data)
                    tops += list((y_data + e_data)[precise] if precise.any() else y_data[ok]) + list(y_mc[np.isfinite(y_mc)])
                    with np.errstate(divide="ignore", invalid="ignore"):
                        ratio, ratio_err = y_data / y_mc, e_data / y_mc
                        ok_r = np.isfinite(ratio) & np.isfinite(ratio_err) & (y_mc > 0)
                    ax_r.errorbar(x[ok_r], ratio[ok_r], yerr=ratio_err[ok_r], fmt=mk, color=colour, markerfacecolor=face, markersize=4,
                                  elinewidth=1.1, capsize=1.5, zorder=3)
                    precise_r = ok_r & (ratio_err < 0.5 * ratio)
                    use = precise_r if precise_r.any() else ok_r
                    ratio_span += list(ratio[use] - ratio_err[use]) + list(ratio[use] + ratio_err[use])
                # DY / MinBias of 1/Var (the normalisation cancels): Data filled diamonds, MC dash-dotted line, per
                # observable side by side within 70% of the b bin width
                x_d = b_centres + (k - (len(curves) - 1) / 2) * step_d * b_widths
                ratio_d, err_d, ok_d = InverseVarianceRatio(curves[var]["DY"], mb_inv[var]["MinBias"])
                ratio_d_mc, _, ok_d_mc = InverseVarianceRatio(curves[var]["MC DY"], mb_inv[var]["MC MinBias"])
                ax_d.errorbar(x_d[ok_d], ratio_d[ok_d], yerr=err_d[ok_d], fmt='D', color=colour, markersize=3.5, elinewidth=1.1,
                              capsize=1.5, zorder=3)
                ax_d.plot(x_d, np.where(ok_d_mc, ratio_d_mc, np.nan), color=colour, linestyle='-.', linewidth=1.4, zorder=2)
                d_span += list(ratio_d[ok_d & (err_d < 0.5 * ratio_d)]) + list(ratio_d_mc[ok_d_mc])
                handles.append(mlines.Line2D([], [], color=colour, marker="o", markersize=5, linewidth=1.6, label=OBS_LABEL[var][0]))
            if normalise:
                ax.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)
                ax.set_ylabel(r"$\mathrm{Var}^{-1}(y_\mathrm{had})\ /\ \langle \mathrm{Var}^{-1} \rangle_\mathrm{MB}$", fontsize=13)
            else:
                ax.set_ylabel("Inverse of Rapidity Variance per $b$ Bin", fontsize=13)
            ax.set_ylim(0, 1.15 * max(tops + ([1.0] if normalise else []), default=1.0))
            ax.tick_params(axis='x', labelbottom=False)
            ax.tick_params(axis='y', labelsize=10)
            ax_r.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)
            low, high = min(ratio_span + [1.0]), max(ratio_span + [1.0])
            pad_r = 0.08 * (high - low) or 0.1
            ax_r.set_ylim(max(0.0, low - pad_r), min(high + pad_r, 3.0))  # around 1, at most 0 to 3
            ax_r.set_ylabel("Data / MC", fontsize=12)
            ax_r.tick_params(axis='x', labelbottom=False)
            ax_r.tick_params(axis='y', labelsize=10)
            ax_d.axhline(1.0, color='grey', linestyle='-', linewidth=0.8)
            LogRatioRange(ax_d, d_span)
            ax_d.set_ylabel("DY / MinBias", fontsize=12)
            ax_d.set_xlabel("Impact parameter $b$", fontsize=13)
            ax_d.set_xticks(np.round(np.linspace(0, 1, 11), 1))
            ax_d.set_xlim(-0.02, 1.02)
            ax_d.tick_params(axis='y', labelsize=10)
            # legend of the DY / MinBias pad right of it, in gray (the colours are those of the observables)
            legend_d = ax_d.legend(handles=[mlines.Line2D([], [], color='0.4', marker='D', markersize=4.5, linestyle='none', label="Data"),
                                            mlines.Line2D([], [], color='0.4', linestyle='-.', linewidth=1.4, label="MC")],
                                   title="Inv. Rap. Variance\nDY / MinBias:", loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0,
                                   frameon=True, fontsize=9, title_fontsize=9, handlelength=2.4, alignment="left")
            legend_d.set_in_layout(False)
            # legend right of the plot: the selection (title), the observables (their colour), the data and MC styles
            handles += [mlines.Line2D([], [], color='0.4', marker='o', markersize=5, linestyle='none', label=label_of["DY"]),
                        mlines.Line2D([], [], color='0.4', linestyle='--', linewidth=1.6, label=label_of["MC DY"]),
                        mlines.Line2D([], [], color='0.4', marker='s', markerfacecolor='white', markersize=5, linestyle='none',
                                      label=label_of["MinBias"]),
                        mlines.Line2D([], [], color='0.4', linestyle=':', linewidth=1.6, label=label_of["MC MinBias"])]
            legend = ax.legend(handles=handles, title="\n".join(title_lines), loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0,
                               frameon=True, alignment="left", fontsize=11, title_fontsize=11, handlelength=2.2)
            legend.set_in_layout(False)
            fig.tight_layout()
            fig.subplots_adjust(hspace=0.06)  # the ratio pad right below the plot
            os.makedirs(os.path.dirname(output), exist_ok=True)
            fig.savefig(output, bbox_inches='tight', bbox_extra_artists=[legend, legend_d])
            plt.close(fig)
            print(f"Saved plot: {output}")
            return True

        all_dir = "Plots_BasedOnWMassSelection/RapidityVarianceMethod/IP/AllObservables"
        for i_sel, sel in enumerate(selections):
            curves = {var: {name: InverseVariance(*Sums(var, name, i_sel)) for name in DY_names} for var in observables
                      if not (var == "PFCands_Ht" and sel["kin"] == "Ht")}
            for normalise in (False, True):
                norm_tag = "_Normalised" if normalise else ""
                output = f"{all_dir}/{sel['folder']}/EventRapidityVarianceVsIP_AllObservables_{sel['tag']}{norm_tag}{out_suffix}.pdf"
                n_plots += DrawAllObservables(curves, ["DY selection:"] + sel["lines"], normalise, output)

    print(f"\nRapidityVarianceMethod: {n_plots} plots in {time.time() - start_time:.0f} s")





def EnhancementFactorComparison(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, kin_filter, pt_cuts, out_suffix, maxevents=None, axis="raw", plots=("perobservable", "allobservables")):
    # Enhancement factor of the DY w.r.t. MinBias from the two methods, Data and MC, on one plot per observable and DY
    # selection:
    #   - cross section ratio (ratio pad of Histograms()): E(x) = (1/N_DY dN_DY/dx) / (1/N_MB dN_MB/dx)
    #   - rapidity variance method (RapidityVarianceMethod()): Var^-1(y_had)(x) / <Var^-1>_MB, of the DY and of MinBias
    # Both have a MinBias-weighted mean of 1 over the bins, so they are on the same scale. As in RapidityVarianceMethod():
    #   - DY data minus the MC backgrounds (each sample to its xsec * lumi), subtracted sum by sum; MC DY alone (Z -> mumu)
    #   - every event with its nominal_weight (data: 1); MinBias never cut
    #   - events without PF candidates (no event rapidity) left out of the variance sums (in the cross section ratio)
    #   - statistical uncertainties: of 1/Var from the sums of w^2 y^k (InverseRapidityVariance(), bins with fewer than 10
    #     effective events left out), of <1/Var>_MB (printed: common to all points), of the cross section ratio from the
    #     sums of w^2 (relative uncertainties in quadrature, as TH1::Divide); the backgrounds in quadrature with the data
    #   - Data as points with their statistical uncertainty, MC as lines (its uncertainty in the printout)
    # Below each plot Data / MC of the cross section ratio and of 1/Var of the DY and of MinBias (error bars from the data
    # alone, as the MC is drawn without uncertainty), and below it a second ratio pad: the cross section ratio over 1/Var /
    # <1/Var>_MB of the DY and over that of MinBias, Data (points, the uncertainties of both in quadrature) and MC (lines)
    # each on their own, linear y axis up to 3 (MethodRatio()); the values also in the printout. At the bottom a third ratio
    # pad: DY / MinBias of 1/Var per bin (1/Var / <1/Var>_MB of the DY over that of MinBias, the normalisation cancels),
    # Data (diamonds, the uncertainties of both in quadrature) and MC (dash-dotted line), logarithmic y axis.
    #
    # x axis (axis, --axis): "raw", the bins of the observable, or "IP", the bins of the impact parameter b of the
    # observable, as RapidityVarianceMethod() and SigmaEffNew(): b = sqrt(1 - CDF_MB(observable)), the quantile map of the
    # MinBias data for the DY and MinBias data, of the MC MinBias for the MC (DY, MinBias, backgrounds); the maps from
    # QuantileMapCache/ where it has them (IPQuantileMaps()), the b bins IP_B_BINS. Plots (plots, --variance-plots):
    #   "perobservable":  one plot per observable and DY selection
    #   "allobservables": only with the axis "IP" (one x axis for all observables): all observables against b on one plot
    #                     per DY selection, the three curves of each observable (cross section ratio, 1/Var of the DY and
    #                     of MinBias) on the same plot, one colour per observable, Data / MC below
    # Files: Plots_BasedOnWMassSelection/EnhancementFactorComparison/[IP/]<observable>/<folder>/ and, against b,
    # EnhancementFactorComparison/IP/AllObservables/<folder>/, folder as in Histograms() ("NoFilter", "MZFilters", the
    # kind of slice, "MZFilters_<Quantity>").
    #
    # DY selections, the kinematic variations of Histograms.sh: no slice, and each slice of KIN_SLICES of each quantity in
    # kin_filter (one quantity at a time), each without and with the mZ analysis filters (both muons in the muon pT window,
    # dimuon mass window; the mass slices outside the window are skipped with them), and each dimuon pT cut of pt_cuts
    # (None: no cut; never with the dimuon pT slices, which it would empty).
    #
    # One event loop for everything: each DY event gets the list of the selections it passes (EFC_sel). Per sample,
    # observable and sum (MOMENTS, MOMENTS_W2) one TH2D, observable bin x selection, filled once per selection the event
    # passes; MinBias one TH1D. All booked first and filled by one RunGraphs call: each file is read once, the files in
    # parallel.
    start_time = time.time()
    if axis not in ("raw", "IP"):
        print(f"EnhancementFactorComparison: --axis {axis} is not supported, only 'raw' and 'IP': no plots")
        return

    # observable bins, as RapidityVarianceMethod()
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
    observables = [v for v in dict.fromkeys(variables) if v in OBS_EDGES]
    if not observables:
        print(f"EnhancementFactorComparison: none of {list(variables)} are supported, choose from {list(OBS_EDGES)}")
        return

    colour_DY, colour_MinBias, colour_XS, colour_XS_MC = "#7B2D8B", "#C84B00", "black", "#808080"  # as RapidityVarianceMethod()
    colour_DYMB = "#1B7F79"  # DY / MinBias of 1/Var (third ratio pad of the plots per observable)
    # sums per bin: "w" the sum of the weights of all events (cross section ratio, its uncertainty from the sum of the
    # squared weights of the histogram); of the events with a defined event rapidity y: S0, S1, S2 = sum w*y^k ("wv", "wy",
    # "wy2") for Var, T0 ... T4 = sum w^2*y^k for its uncertainty
    MOMENTS = ("w", "wv", "wy", "wy2")
    MOMENTS_W2 = ("w2v", "w2y", "w2y2", "w2y3", "w2y4")
    ALL_MOMENTS = MOMENTS + MOMENTS_W2

    # rapidity of the sum of the massless PF candidates (E = pT cosh(eta), as VarianceCalculation()): only E and pz enter,
    # so it equals PFSelection_PFCands_SumP.Rapidity() without building the four-vectors. NaN without candidates
    if not hasattr(ROOT, "EFCEventRapidity"):
        ROOT.gInterpreter.Declare(r"""
        template <typename T, typename U>
        double EFCEventRapidity(const ROOT::VecOps::RVec<T> &pt, const ROOT::VecOps::RVec<U> &eta)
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

    # ---- DY selections ----
    pt_cuts = list(dict.fromkeys(parse_pt_cuts(list(pt_cuts))))
    muon_pt_filter = " && ".join(f"{muons}_pt0 > {MUON_PT_CUT[0]} && {muons}_pt0 < {MUON_PT_CUT[1]}" for muons in ["trigMuons", "nonTrigMuons"])
    mz_expr = f"({muon_pt_filter} && DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]})"
    mz_lines = [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{T}} < {MUON_PT_CUT[1]}$ GeV", fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]

    def SliceLabel(kin, bounds):
        symbol, unit = KIN_LABEL_MPL[kin]
        low, high = bounds
        cut = fr"{symbol} < {high:g}" if low == 0 else fr"{low:g} \leq {symbol} < {high:g}"
        return f"${cut}${unit}"

    selections = []  # {"expr", "folder", "tag", "lines", "kin"}
    for mz in (False, True):
        for kin in [None] + list(dict.fromkeys(kin_filter or [])):
            for bounds in ([None] if kin is None else KIN_SLICES[kin]):
                if kin == "mass" and mz and (bounds[1] <= MASS_WINDOW[0] or bounds[0] >= MASS_WINDOW[1]):
                    continue  # empty with the mass window, as in Histograms()
                for pt_cut in ([None] if kin == "pt" else pt_cuts):
                    parts, lines, tags = [], [], []
                    if mz:
                        parts.append(mz_expr)
                        lines += mz_lines
                        tags.append("MZFilters")
                    if kin is not None:
                        parts.append(f"({KIN_EXPR[kin]} >= {bounds[0]} && {KIN_EXPR[kin]} < {bounds[1]})")
                        lines.append(SliceLabel(kin, bounds))
                        tags.append(f"{kin.capitalize()}{bounds[0]:g}-{bounds[1]:g}")
                    if pt_cut is not None:
                        parts.append(f"DiMuon_Pt < {pt_cut}")
                        lines.append(fr"$p^{{\mu\mu}}_{{T}} < {pt_cut:g}$ GeV")
                        tags.append(f"DiMuonPt{pt_cut:g}GeV")
                    selections.append({
                        "expr": " && ".join(parts) or "true",
                        # folder as in Histograms(): "MZFilters", the kind of slice, "NoFilter" without both
                        "folder": "_".join((["MZFilters"] if mz else []) + ([kin.capitalize()] if kin else [])) or "NoFilter",
                        "tag": "_".join(tags) or "NoFilter",
                        "lines": lines or ["No cut"],
                        "kin": kin,
                    })
    n_sel = len(selections)
    print(f"\nEnhancementFactorComparison: {len(observables)} observables x {n_sel} DY selections in one event loop, x axis {axis}")
    sel_code = "ROOT::RVecD s; " + " ".join(f"if ({sel['expr']}) s.push_back({i});" for i, sel in enumerate(selections)) + " return s;"

    # ---- samples; with the axis "IP" the impact parameter b of each observable ----
    samples = {"DataDY": (df_SingleMuon_var, 1.0), "MCDY": (df_MCDYJets_var, 1.0)}  # DY-like: name: (dataframe, scale)
    background_samples = []
    for bkg_samples in BackgroundDataframes(MCScale(df_MCDYJets_var, "MCDY", XSEC_DY), maxevents).values():
        for sample, (df_bkg, scale) in bkg_samples.items():
            samples[sample] = (df_bkg, scale)
            background_samples.append(sample)
    minbias_samples = {"MinBias": df_MinBias_var, "MCMinBias": df_MCMinBias_var}

    x_column = {var: f"PFSelection_{var}" for var in observables}
    x_edges = {var: [float(x) for x in OBS_EDGES[var]] for var in observables}
    if axis == "IP":
        maps = IPQuantileMaps(observables, minbias_samples, maxevents, "EnhancementFactorComparison")
        observables = [var for var in observables if var in maps]
        if not observables:
            return
        ip_maps = {"MinBias": "EFCMB", "MCMinBias": "EFCMCMB"}  # C++ namespaces {var}InvQMap<name> (ApplyQuantileAndIP)
        for var in observables:
            for name, (edges, cdf) in maps[var].items():
                if not hasattr(ROOT, f"{var}InvQMap{ip_maps[name]}"):
                    SigmaEffNewDeclareMap(var, ip_maps[name], edges, cdf)

        def WithIP(df, name):
            for var in observables:
                df = ApplyQuantileAndIP(df, var, ip_maps[name])
            return df

        # data with the map of the MinBias data, MC (also the backgrounds subtracted from the DY data) with the one of
        # the MC MinBias, as SigmaEffNew()
        samples = {name: (WithIP(df, "MinBias" if name == "DataDY" else "MCMinBias"), scale) for name, (df, scale) in samples.items()}
        minbias_samples = {name: WithIP(df, name) for name, df in minbias_samples.items()}
        x_column = {var: f"{var}_b" for var in observables}
        x_edges = {var: [float(x) for x in IP_B_BINS] for var in observables}

    def AddColumns(df, dy):
        w = "nominal_weight" if "nominal_weight" in df.GetColumnNames() else "1.0"
        df = (df.Define("EFC_w", f"double({w})")
                .Define("EFC_y", "EFCEventRapidity(PFSelection_PFCands_pt, PFSelection_PFCands_eta)")
                .Define("EFC_ok", "std::isfinite(EFC_y)")
                .Define("EFC_yv", "EFC_ok ? EFC_y : 0.0")
                .Define("EFC_wv", "EFC_ok ? EFC_w : 0.0")
                .Define("EFC_wy", "EFC_wv * EFC_yv")
                .Define("EFC_wy2", "EFC_wy * EFC_yv")
                .Define("EFC_w2v", "EFC_wv * EFC_wv")
                .Define("EFC_w2y", "EFC_w2v * EFC_yv")
                .Define("EFC_w2y2", "EFC_w2y * EFC_yv")
                .Define("EFC_w2y3", "EFC_w2y2 * EFC_yv")
                .Define("EFC_w2y4", "EFC_w2y3 * EFC_yv"))
        if dy:
            # the selections the event passes, and per sum and observable its value repeated once per selection
            df = df.Define("EFC_sel", sel_code).Filter("!EFC_sel.empty()", "in a DY selection")
            for m in ALL_MOMENTS:
                df = df.Define(f"EFC_{m}_rep", f"ROOT::RVecD(EFC_sel.size(), EFC_{m})")
            for var in observables:
                df = df.Define(f"EFC_x_{var}", f"ROOT::RVecD(EFC_sel.size(), double({x_column[var]}))")
        return df

    edges_arr = {var: array.array("d", x_edges[var]) for var in observables}

    def BookDY(df, name):
        return {(var, m): df.Histo2D(ROOT.RDF.TH2DModel(f"h_EFC_{name}_{var}_{m}", "", len(edges_arr[var]) - 1, edges_arr[var], n_sel, -0.5, n_sel - 0.5),
                                     f"EFC_x_{var}", "EFC_sel", f"EFC_{m}_rep")
                for var in observables for m in ALL_MOMENTS}

    def BookMinBias(df, name):
        return {(var, m): df.Histo1D(ROOT.RDF.TH1DModel(f"h_EFC_{name}_{var}_{m}", "", len(edges_arr[var]) - 1, edges_arr[var]),
                                     x_column[var], f"EFC_{m}")
                for var in observables for m in ALL_MOMENTS}

    # ---- the event loop ----
    booked = {name: BookDY(AddColumns(df, True), name) for name, (df, _) in samples.items()}
    for name, df in minbias_samples.items():
        booked[name] = BookMinBias(AddColumns(df, False), name)
    print(f"Running one event loop over {len(booked)} samples ({sum(len(b) for b in booked.values())} histograms)...")
    ROOT.RDF.RunGraphs([ptr for ptrs in booked.values() for ptr in ptrs.values()])
    print(f"EnhancementFactorComparison: event loop done after {time.time() - start_time:.0f} s")

    def Arrays(h):
        # (sum, sum of squared weights) without under- / overflow: [bin] for a TH1, [bin, selection] for a TH2
        size = h.GetSize()
        content = h.GetArray()
        content.reshape((size,))
        content = np.array(content, copy=True)
        if h.GetSumw2N() > 0:
            sumw2 = h.GetSumw2().GetArray()
            sumw2.reshape((size,))
            sumw2 = np.array(sumw2, copy=True)
        else:
            # filled only with weight 1 (data): ROOT keeps no sum of squared weights, it equals the content (as TH1::GetBinError)
            sumw2 = content.copy()
        if h.GetDimension() == 2:
            shape = (h.GetNbinsY() + 2, h.GetNbinsX() + 2)
            return content.reshape(shape)[1:-1, 1:-1].T, sumw2.reshape(shape)[1:-1, 1:-1].T
        return content[1:-1], sumw2[1:-1]

    def Sums(name, var):
        # {sum: array}, and "w_sumw2" the sum of the squared weights of "w"
        arrays = {m: Arrays(booked[name][(var, m)].GetValue()) for m in ALL_MOMENTS}
        sums = {m: content for m, (content, _) in arrays.items()}
        sums["w_sumw2"] = arrays["w"][1]
        return sums

    def CrossSectionRatio(num, den):
        # (num_i / sum num) / (den_i / sum den) over the bins (NormaliseHist() of Histograms(), the bin widths cancel);
        # uncertainty: relative statistical uncertainties in quadrature, as TH1::Divide
        n, n2, d, d2 = num["w"], num["w_sumw2"], den["w"], den["w_sumw2"]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = (n / n.sum()) / (d / d.sum())
            error = np.abs(ratio) * np.sqrt(n2 / n ** 2 + d2 / d ** 2)
        good = (n > 0) & (d > 0)
        return np.where(good, ratio, np.nan), np.where(good, error, np.nan)

    def InverseVariance(sums):
        # (1/Var, sigma(1/Var)) per bin: InverseRapidityVariance()
        return InverseRapidityVariance([sums[m] for m in ("wv", "wy", "wy2")], [sums[m] for m in MOMENTS_W2])

    def Format(values, errors):
        return [f"{v:.4g} +- {e:.2g}" if np.isfinite(v) else "none" for v, e in zip(values, errors)]

    data_label = "Data DY $-$ MC Bkg." if background_samples else "Data DY"
    # the curves of a plot: (method, sample): (values, uncertainties) as drawn. Methods: "xs" the cross section ratio,
    # "vdy" 1/Var / <1/Var>_MB of the DY, "vmb" of MinBias; samples "data", "mc"
    METHODS = {  # method: (colour of the data, colour of the MC, marker, data label, MC label)
        "xs": (colour_XS, colour_XS_MC, "o", f"{data_label} / Data MinBias", "MC DY / MC MinBias"),
        "vdy": (colour_DY, colour_DY, "o", data_label, "MC DY"),
        "vmb": (colour_MinBias, colour_MinBias, "s", "Data MinBias", "MC MinBias"),
    }

    def MethodRatio(sel_curves, sample, denominator):
        # second ratio pad: (cross section ratio) / (1/Var / <1/Var>_MB of the DY, denominator "vdy", or of MinBias, "vmb")
        # per bin, Data and MC each on their own (sample "data" or "mc"). Uncertainty: the relative statistical
        # uncertainties of both in quadrature, treated as independent (for "vdy" they come from the same DY events, so it
        # is not exact)
        (y_xs, e_xs), (y_var, e_var) = sel_curves[("xs", sample)], sel_curves[(denominator, sample)]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = y_xs / y_var
            error = np.abs(ratio) * np.sqrt((e_xs / y_xs) ** 2 + (e_var / y_var) ** 2)
        ok = np.isfinite(ratio) & np.isfinite(error) & (ratio > 0)
        return ratio, error, ok

    # ---- curves of every observable and selection ----
    curves = {}  # var: {selection index: {(method, sample): (values, uncertainties)}}
    for var in observables:
        obs_tag = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")  # as Histograms()
        edges_text = [round(e, 3) for e in x_edges[var]]
        # DY data minus the backgrounds, sum by sum: the backgrounds enter with weight -scale * w, so S_k and the sum of
        # weights with -scale, T_k and the sum of squared weights with scale^2 (statistical uncertainties in quadrature)
        data = Sums("DataDY", var)
        data_yield = data["w"].sum(axis=0)  # per selection, before the subtraction
        for sample in background_samples:
            scale = samples[sample][1]
            bkg = Sums(sample, var)
            for m in MOMENTS:
                data[m] = data[m] - scale * bkg[m]
            for m in MOMENTS_W2 + ("w_sumw2",):
                data[m] = data[m] + scale ** 2 * bkg[m]
        mc = Sums("MCDY", var)
        minbias = {name: Sums(name, var) for name in minbias_samples}

        # <1/Var>_MB = sum_i (N_i/N_MB) * 1/Var_i: 1/Var averaged over the MinBias events (N_i the sum of the weights of
        # the events with a defined event rapidity in bin i), data and MC each with their own MinBias, as
        # RapidityVarianceMethod(). Its uncertainty (from those of the 1/Var_i) is common to all points: printed
        inv_mb, mean_inv_var = {}, {}
        print(f"\n{obs_tag} MinBias (every DY selection), x axis {axis}: 1/Var(y_had) +- stat. per bin {edges_text}")
        for name in minbias_samples:
            inv, err = inv_mb[name] = InverseVariance(minbias[name])
            n = minbias[name]["wv"]
            good = np.isfinite(inv)
            mean_inv_var[name] = np.sum(n[good] * inv[good]) / np.sum(n[good])
            mean_err = np.sqrt(np.sum((n[good] * err[good]) ** 2)) / np.sum(n[good])
            print(f"  {name}: {Format(inv, err)}")
            print(f"  <1/Var>_{name} = {mean_inv_var[name]:.4f} +- {mean_err:.4f} ({mean_err / mean_inv_var[name] * 100:.2f}%, "
                  f"common to all points)")
        vmb = {"data": tuple(a / mean_inv_var["MinBias"] for a in inv_mb["MinBias"]),
               "mc": tuple(a / mean_inv_var["MCMinBias"] for a in inv_mb["MCMinBias"])}

        curves[var] = {}
        for i_sel, sel in enumerate(selections):
            if var == "PFCands_Ht" and sel["kin"] == "Ht":
                continue  # an Ht slice of the Ht distribution is a single bin
            dy = {m: a[:, i_sel] for m, a in data.items()}
            mc_dy = {m: a[:, i_sel] for m, a in mc.items()}
            if dy["w"].sum() <= 0 or mc_dy["w"].sum() <= 0:
                print(f"Skipping {obs_tag} {sel['tag']}: no DY events")
                continue
            if background_samples and data_yield[i_sel] > 0:
                print(f"\n{obs_tag} {sel['tag']}: subtracted backgrounds are {(1 - dy['w'].sum() / data_yield[i_sel]) * 100:.2f}% of the DY data")
            inv_dy, inv_mc = InverseVariance(dy), InverseVariance(mc_dy)
            sel_curves = {
                ("xs", "data"): CrossSectionRatio(dy, minbias["MinBias"]),
                ("xs", "mc"): CrossSectionRatio(mc_dy, minbias["MCMinBias"]),
                ("vdy", "data"): tuple(a / mean_inv_var["MinBias"] for a in inv_dy),
                ("vdy", "mc"): tuple(a / mean_inv_var["MCMinBias"] for a in inv_mc),
                ("vmb", "data"): vmb["data"],
                ("vmb", "mc"): vmb["mc"],
            }
            curves[var][i_sel] = sel_curves
            print(f"{obs_tag} {sel['tag']}: enhancement factor +- stat. per bin {edges_text}")
            for (method, sample), (values, errors) in sel_curves.items():
                if method != "vmb":  # MinBias: the same in every selection, printed above
                    print(f"  {'cross section ratio' if method == 'xs' else '1/Var / <1/Var>_MB'} {sample}: {Format(values, errors)}")
            for denominator, name in (("vdy", "DY"), ("vmb", "MinBias")):
                for sample in ("data", "mc"):
                    ratio, error, ok = MethodRatio(sel_curves, sample, denominator)
                    print(f"  cross section ratio / (1/Var / <1/Var>_MB of {name}) {sample}: "
                          f"{Format(np.where(ok, ratio, np.nan), error)}")

    def RatioToMC(sel_curves, method):
        # Data / MC as drawn, error bars from the data alone (the MC is drawn without uncertainty)
        (y_data, e_data), (y_mc, _) = sel_curves[(method, "data")], sel_curves[(method, "mc")]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio, error = y_data / y_mc, e_data / y_mc
        ok = np.isfinite(ratio) & np.isfinite(error) & (y_mc > 0)
        return ratio, error, ok

    def MethodRatioRange(ax_m, values):
        # linear y axis of the second ratio pad around the values and 1, at most 0 to 3 as the Data / MC pad (points above,
        # at the smallest and largest b, are cut off)
        values = [v for v in values if np.isfinite(v)]
        RatioRange(ax_m, values)

    def Top(values, errors):
        # the points for the y range: with their error bars, without those with a relative uncertainty above 50% (sparse
        # bins at high activity) as long as there are others
        ok = np.isfinite(values) & np.isfinite(errors)
        precise = ok & (errors < 0.5 * np.abs(values))
        use = precise if precise.any() else ok
        return list(values[use] - errors[use]), list(values[use] + errors[use])

    def RatioRange(ax_r, span):
        low, high = min(span + [1.0]), max(span + [1.0])
        pad = 0.08 * (high - low) or 0.1
        ax_r.set_ylim(max(0.0, low - pad), min(high + pad, 3.0))  # around 1, at most 0 to 3

    def XAxis(ax_r, edges, label):
        if axis == "IP":
            ax_r.set_xticks(np.round(np.linspace(0, 1, 11), 1))  # the b bins are not round numbers
            ax_r.set_xlim(-0.02, 1.02)
        else:
            ax_r.set_xticks(edges)
            ax_r.set_xticklabels([f"{e:g}" for e in edges], fontsize=9)
            pad = 0.02 * (edges[-1] - edges[0])
            ax_r.set_xlim(edges[0] - pad, edges[-1] + pad)
        ax_r.set_xlabel(label, fontsize=13)

    legend_y = {}  # number of selection lines: (top of the cross-section-ratio legend, top of the variance legend)
    n_plots = 0

    # ---- one plot per observable and DY selection ----
    for var in (observables if "perobservable" in plots else []):
        edges = np.array(x_edges[var])
        centres, widths = 0.5 * (edges[1:] + edges[:-1]), np.diff(edges)
        obs_symbol, obs_unit = OBS_LABEL[var]
        obs_tag = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")
        for i_sel, sel_curves in curves[var].items():
            sel = selections[i_sel]
            # the plot, below it Data / MC, then the cross section ratio over the 1/Var ratios
            fig, (ax, ax_r, ax_m, ax_d) = plt.subplots(4, 1, figsize=(10, 10.4), sharex=True,
                                                       gridspec_kw={"height_ratios": [3, 1, 1.1, 1.1]})
            for a in (ax, ax_r, ax_m, ax_d):
                for edge in edges:
                    a.axvline(edge, color="grey", linestyle="--", linewidth=0.5)
                a.axhline(1.0, color="grey", linestyle="-", linewidth=0.8)

            # the three methods side by side within each bin; data points with their statistical uncertainty; MC: the
            # cross section ratio a histogram (steps), 1/Var a line through its points
            handles = {"xs": [], "var": []}
            span, ratio_span = [], []
            for k, (method, (colour, mc_colour, marker, d_label, m_label)) in enumerate(METHODS.items()):
                x = centres + (k - 1) * 0.15 * widths
                (y_data, e_data), (y_mc, _) = sel_curves[(method, "data")], sel_curves[(method, "mc")]
                ok = np.isfinite(y_data) & np.isfinite(e_data)
                h_data = ax.errorbar(x[ok], y_data[ok], yerr=e_data[ok], fmt=marker, color=colour, markersize=5, elinewidth=1.2,
                                     capsize=2, zorder=3, label=d_label)
                if method == "xs":
                    h_mc = ax.stairs(y_mc, edges, baseline=None, color=mc_colour, linestyle="--", linewidth=1.6, zorder=2, label=m_label)
                else:
                    h_mc, = ax.plot(x, y_mc, color=mc_colour, linestyle="--", linewidth=1.6, zorder=2, label=m_label)
                handles["xs" if method == "xs" else "var"] += [h_data, h_mc]
                low, high = Top(y_data, e_data)
                span += high + [v for v in y_mc if np.isfinite(v)]

                ratio, error, ok_r = RatioToMC(sel_curves, method)
                ax_r.errorbar(x[ok_r], ratio[ok_r], yerr=error[ok_r], fmt=marker, color=colour, markersize=4, elinewidth=1.1,
                              capsize=1.5, zorder=3)
                low, high = Top(ratio, error)
                ratio_span += low + high

            # second ratio pad: the cross section ratio over 1/Var / <1/Var>_MB of the DY (purple) and of MinBias (orange),
            # at the positions of their 1/Var points above; Data points with their statistical uncertainty, MC dashed lines
            method_handles, method_span = [], []
            for k, (method, (colour, _, marker, _, _)) in enumerate(METHODS.items()):
                if method == "xs":
                    continue
                x = centres + (k - 1) * 0.15 * widths
                ratio, error, ok = MethodRatio(sel_curves, "data", method)
                ratio_mc, _, ok_mc = MethodRatio(sel_curves, "mc", method)
                name = "DY" if method == "vdy" else "MinBias"
                method_handles.append(ax_m.errorbar(x[ok], ratio[ok], yerr=error[ok], fmt=marker, color=colour, markersize=4,
                                                    elinewidth=1.1, capsize=1.5, zorder=3, label=f"{name}: Data"))
                method_handles += ax_m.plot(x, np.where(ok_mc, ratio_mc, np.nan), color=colour, linestyle="--", linewidth=1.4,
                                            zorder=2, label=f"{name}: MC")
                method_span += list(ratio[ok & (error < 0.5 * ratio)]) + list(ratio_mc[ok_mc])

            ax.set_ylim(0, 1.15 * max(span + [1.0]))
            ax.set_ylabel("Enhancement factor", fontsize=13)
            ax.tick_params(axis="x", labelbottom=False)
            RatioRange(ax_r, ratio_span)
            ax_r.set_ylabel("Data / MC", fontsize=12)
            ax_r.tick_params(axis="x", labelbottom=False)
            MethodRatioRange(ax_m, method_span)
            ax_m.set_ylabel("Cross-Section Ratio /\nInv. Rap. Variance", fontsize=10)
            ax_m.tick_params(axis="x", labelbottom=False)
            # third ratio pad: DY / MinBias of 1/Var per bin, Data diamonds with their uncertainty, MC dash-dotted line
            ratio_d, err_d, ok_d = InverseVarianceRatio(sel_curves[("vdy", "data")], sel_curves[("vmb", "data")])
            ratio_d_mc, _, ok_d_mc = InverseVarianceRatio(sel_curves[("vdy", "mc")], sel_curves[("vmb", "mc")])
            h_d = ax_d.errorbar(centres[ok_d], ratio_d[ok_d], yerr=err_d[ok_d], fmt="D", color=colour_DYMB, markersize=4,
                                elinewidth=1.1, capsize=1.5, zorder=3)
            h_d_mc, = ax_d.plot(centres, np.where(ok_d_mc, ratio_d_mc, np.nan), color=colour_DYMB, linestyle="-.", linewidth=1.4, zorder=2)
            LogRatioRange(ax_d, list(ratio_d[ok_d & (err_d < 0.5 * ratio_d)]) + list(ratio_d_mc[ok_d_mc]))
            ax_d.set_ylabel("Inv. Rap. Variance\nDY / MinBias", fontsize=10)
            XAxis(ax_d, edges, f"Impact parameter $b$ from {obs_symbol}" if axis == "IP" else
                  (f"{obs_symbol} [{obs_unit}]" if obs_unit else obs_symbol))
            fig.tight_layout()
            fig.subplots_adjust(hspace=0.06)  # the ratio pads right below the plot
            legend_m = ax_m.legend(handles=method_handles, title="Cross-Section Ratio /\nInv. Rap. Variance of:", loc="upper left",
                                   bbox_to_anchor=(1.01, 1.0), frameon=False, fontsize=9, title_fontsize=9, handlelength=2.5,
                                   alignment="left")
            # legend of the Data / MC pad right of it: the marker and colour of each method, as the points of the pad
            ratio_handles = [mlines.Line2D([], [], color=colour, marker=marker, markersize=5, linestyle="none",
                                           label={"xs": "Cross-Section Ratio", "vdy": "Inv. Rap. Variance DY",
                                                  "vmb": "Inv. Rap. Variance MinBias"}[method])
                             for method, (colour, _, marker, _, _) in METHODS.items()]
            legend_r = ax_r.legend(handles=ratio_handles, title="Data / MC of:", loc="upper left", bbox_to_anchor=(1.01, 1.0),
                                   frameon=False, fontsize=9, title_fontsize=9, handlelength=1.5, alignment="left")
            legend_d = ax_d.legend([h_d, h_d_mc], ["Data", "MC"], title="Inv. Rap. Variance\nDY / MinBias:", loc="upper left",
                                   bbox_to_anchor=(1.01, 1.0), frameon=False, fontsize=9, title_fontsize=9, handlelength=2.5,
                                   alignment="left")

            # right of the plot, from the top: the DY selection, then one legend per method; they never cover the points.
            # Each block starts below the one above it, measured once per number of selection lines (same figure size)
            legend_cuts = ax.legend(handles=[], title="DY selection\n" + "\n".join(sel["lines"]), loc="upper left",
                                    bbox_to_anchor=(1.01, 1.0), frameon=False, title_fontsize=10, alignment="left")
            legend_cuts.get_title().set_color(colour_DY)
            ax.add_artist(legend_cuts)
            n_lines = len(sel["lines"])

            def Below(artist, gap=0.04):
                fig.canvas.draw()
                return artist.get_window_extent().transformed(ax.transAxes.inverted()).y0 - gap

            if n_lines not in legend_y:
                legend_y[n_lines] = [Below(legend_cuts), None]
            legend_xs = ax.legend(handles=handles["xs"], title="Cross-Section Ratio DY / MinBias", loc="upper left",
                                  bbox_to_anchor=(1.01, legend_y[n_lines][0]), frameon=False, fontsize=10, title_fontsize=10,
                                  alignment="left")
            ax.add_artist(legend_xs)
            if legend_y[n_lines][1] is None:
                legend_y[n_lines][1] = Below(legend_xs)
            legend_var = ax.legend(handles=handles["var"],
                                   title="Rapidity Inv. Variance Method\n" + r"$\mathrm{Var}^{-1}(y_\mathrm{had})\ /\ \langle \mathrm{Var}^{-1} \rangle_\mathrm{MB}$",
                                   loc="upper left", bbox_to_anchor=(1.01, legend_y[n_lines][1]), frameon=False, fontsize=10,
                                   title_fontsize=10, handlelength=2.5, alignment="left")

            # Plots_BasedOnWMassSelection/EnhancementFactorComparison/[IP/]<observable>/<folder>/, "VsIP" in the names against b
            ip_dir, ip_tag = ("IP/", "VsIP") if axis == "IP" else ("", "")
            output_dir = f"Plots_BasedOnWMassSelection/EnhancementFactorComparison/{ip_dir}{obs_tag}/{sel['folder']}"
            os.makedirs(output_dir, exist_ok=True)
            output = f"{output_dir}/EnhancementFactorComparison{ip_tag}_{obs_tag}_{sel['tag']}{out_suffix}.pdf"
            fig.savefig(output, bbox_inches="tight", bbox_extra_artists=[legend_cuts, legend_xs, legend_var, legend_r, legend_m, legend_d])  # add_artist legends are not in the tight box
            plt.close(fig)
            n_plots += 1
            print(f"Saved plot: {output}")

    # ---- all observables on one plot against b, one plot per DY selection ----
    # the three curves of each observable on the same plot: the cross section ratio, 1/Var / <1/Var>_MB of the DY and of
    # MinBias. One colour per observable (as the sigma_eff plots of all observables), one marker and MC line style per
    # method: data points with their statistical uncertainty (cross section ratio filled circles, 1/Var of the DY filled
    # triangles, of MinBias open squares), MC lines (solid, dashed, dotted). Within each b bin side by side, per observable
    # its three methods next to each other. Logarithmic y axis (the cross section ratio reaches ~25 at small b, the 1/Var
    # ratios stay below ~5). Below Data / MC of every curve, in the same markers (error bars from the data alone). No Ht
    # curves in the plots of the Ht slices
    if "allobservables" in plots and axis != "IP":
        print("EnhancementFactorComparison: the plots of all observables only with --axis IP (one x axis for all observables)")
    if "allobservables" in plots and axis == "IP":
        obs_colours = dict(zip(observables, SliceColours(len(observables))))
        b_edges = np.array(x_edges[observables[0]])
        b_centres, b_widths = 0.5 * (b_edges[1:] + b_edges[:-1]), np.diff(b_edges)
        # method: (marker, filled, MC line style, legend name)
        METHOD_STYLES = {"xs": ("o", True, "-", "Cross-Section Ratio"),
                         "vdy": ("^", True, "--", "Inv. Rap. Variance DY"),
                         "vmb": ("s", False, ":", "Inv. Rap. Variance MinBias")}
        all_dir = "Plots_BasedOnWMassSelection/EnhancementFactorComparison/IP/AllObservables"
        for i_sel, sel in enumerate(selections):
            plot_obs = [var for var in observables if i_sel in curves[var]]
            if not plot_obs:
                continue
            # the plot, below it Data / MC, then the cross section ratio over the 1/Var ratios
            fig, (ax, ax_r, ax_m, ax_d) = plt.subplots(4, 1, figsize=(12, 11.0), sharex=True,
                                                       gridspec_kw={"height_ratios": [3, 1, 1.1, 1.1]})
            for a in (ax, ax_r, ax_m, ax_d):
                for edge in b_edges:
                    a.axvline(edge, color="grey", linestyle="--", linewidth=0.5)
                a.axhline(1.0, color="grey", linestyle="-", linewidth=0.8)
            n_pos = len(plot_obs) * len(METHOD_STYLES)
            step = 0.8 / (n_pos - 1) if n_pos > 1 else 0.0  # all points within 80% of the bin width
            span, ratio_span = [], []
            for k, var in enumerate(plot_obs):
                colour = obs_colours[var]
                sel_curves = curves[var][i_sel]
                for j, (method, (marker, filled, mc_ls, _)) in enumerate(METHOD_STYLES.items()):
                    x = b_centres + (k * len(METHOD_STYLES) + j - (n_pos - 1) / 2) * step * b_widths
                    face = colour if filled else "white"
                    (y_data, e_data), (y_mc, _) = sel_curves[(method, "data")], sel_curves[(method, "mc")]
                    ok = np.isfinite(y_data) & np.isfinite(e_data)
                    ax.errorbar(x[ok], y_data[ok], yerr=e_data[ok], fmt=marker, color=colour, markerfacecolor=face, markersize=4,
                                elinewidth=1.0, capsize=1.5, zorder=3)
                    ax.plot(x, y_mc, color=colour, linestyle=mc_ls, linewidth=1.3, zorder=2)
                    span += [v for v in np.concatenate([y_data[ok], y_mc]) if np.isfinite(v) and v > 0]
                    ratio, error, ok_r = RatioToMC(sel_curves, method)
                    ax_r.errorbar(x[ok_r], ratio[ok_r], yerr=error[ok_r], fmt=marker, color=colour, markerfacecolor=face, markersize=3.5,
                                  elinewidth=1.0, capsize=1.5, zorder=3)
                    low, high = Top(ratio, error)
                    ratio_span += low + high
            # second ratio pad: the cross section ratio over 1/Var / <1/Var>_MB of the DY (triangles, MC dashed) and of MinBias
            # (open squares, MC dotted), the markers of those 1/Var curves above; per observable its two next to each other
            n_pos_m = len(plot_obs) * 2
            step_m = 0.8 / (n_pos_m - 1) if n_pos_m > 1 else 0.0
            method_span = []
            for k, var in enumerate(plot_obs):
                colour = obs_colours[var]
                for j, method in enumerate(("vdy", "vmb")):
                    marker, filled, mc_ls, _ = METHOD_STYLES[method]
                    x = b_centres + (k * 2 + j - (n_pos_m - 1) / 2) * step_m * b_widths
                    ratio, error, ok = MethodRatio(curves[var][i_sel], "data", method)
                    ratio_mc, _, ok_mc = MethodRatio(curves[var][i_sel], "mc", method)
                    ax_m.errorbar(x[ok], ratio[ok], yerr=error[ok], fmt=marker, color=colour, markerfacecolor=colour if filled else "white",
                                  markersize=3.5, elinewidth=1.0, capsize=1.5, zorder=3)
                    ax_m.plot(x, np.where(ok_mc, ratio_mc, np.nan), color=colour, linestyle=mc_ls, linewidth=1.3, zorder=2)
                    method_span += list(ratio[ok & (error < 0.5 * ratio)]) + list(ratio_mc[ok_mc])
            # third ratio pad: DY / MinBias of 1/Var per bin, per observable (its colour) filled diamonds (Data) and a
            # dash-dotted line (MC), side by side within 80% of the b bin width
            step_d = 0.8 / (len(plot_obs) - 1) if len(plot_obs) > 1 else 0.0
            d_span = []
            for k, var in enumerate(plot_obs):
                colour = obs_colours[var]
                sel_curves = curves[var][i_sel]
                x = b_centres + (k - (len(plot_obs) - 1) / 2) * step_d * b_widths
                ratio_d, err_d, ok_d = InverseVarianceRatio(sel_curves[("vdy", "data")], sel_curves[("vmb", "data")])
                ratio_d_mc, _, ok_d_mc = InverseVarianceRatio(sel_curves[("vdy", "mc")], sel_curves[("vmb", "mc")])
                ax_d.errorbar(x[ok_d], ratio_d[ok_d], yerr=err_d[ok_d], fmt="D", color=colour, markersize=3.5, elinewidth=1.0,
                              capsize=1.5, zorder=3)
                ax_d.plot(x, np.where(ok_d_mc, ratio_d_mc, np.nan), color=colour, linestyle="-.", linewidth=1.3, zorder=2)
                d_span += list(ratio_d[ok_d & (err_d < 0.5 * ratio_d)]) + list(ratio_d_mc[ok_d_mc])
            ax.set_yscale("log")
            ax.set_ylim(0.7 * min(span + [1.0]), 1.4 * max(span + [1.0]))
            ax.set_ylabel("Enhancement factor", fontsize=13)
            ax.tick_params(axis="x", labelbottom=False)
            RatioRange(ax_r, ratio_span)
            ax_r.set_ylabel("Data / MC", fontsize=12)
            ax_r.tick_params(axis="x", labelbottom=False)
            MethodRatioRange(ax_m, method_span)
            ax_m.set_ylabel("Cross-Section Ratio /\nInv. Rap. Variance", fontsize=10)
            ax_m.tick_params(axis="x", labelbottom=False)
            LogRatioRange(ax_d, d_span)
            ax_d.set_ylabel("Inv. Rap. Variance\nDY / MinBias", fontsize=10)
            XAxis(ax_d, b_edges, "Impact parameter $b$")
            # legend of the second ratio pad right of it, in gray: the markers and MC line styles of the two denominators
            handles_m = []
            for method, name in (("vdy", "DY"), ("vmb", "MinBias")):
                marker, filled, mc_ls, _ = METHOD_STYLES[method]
                handles_m += [mlines.Line2D([], [], color="0.4", marker=marker, markerfacecolor="0.4" if filled else "white", markersize=5,
                                            linestyle="none", label=f"{name}: Data"),
                              mlines.Line2D([], [], color="0.4", linestyle=mc_ls, linewidth=1.4, label=f"{name}: MC")]
            legend_m = ax_m.legend(handles=handles_m, title="Cross-Section Ratio /\nInv. Rap. Variance of:", loc="upper left",
                                   bbox_to_anchor=(1.01, 1.0), borderaxespad=0, frameon=True, fontsize=9, title_fontsize=9,
                                   handlelength=2.4, alignment="left")
            legend_m.set_in_layout(False)
            # legend of the Data / MC pad right of it, in gray as the one of the second ratio pad: the data marker of each
            # method (the colours are those of the observables above)
            handles_r = [mlines.Line2D([], [], color="0.4", marker=marker, markerfacecolor="0.4" if filled else "white", markersize=5,
                                       linestyle="none", label=name)
                         for marker, filled, _, name in METHOD_STYLES.values()]
            legend_r = ax_r.legend(handles=handles_r, title="Data / MC of:", loc="upper left", bbox_to_anchor=(1.01, 1.0),
                                   borderaxespad=0, frameon=True, fontsize=9, title_fontsize=9, handlelength=1.5, alignment="left")
            legend_r.set_in_layout(False)
            # legend of the DY / MinBias pad right of it, in gray (the colours are those of the observables)
            legend_d = ax_d.legend(handles=[mlines.Line2D([], [], color="0.4", marker="D", markersize=4.5, linestyle="none", label="Data"),
                                            mlines.Line2D([], [], color="0.4", linestyle="-.", linewidth=1.4, label="MC")],
                                   title="Inv. Rap. Variance\nDY / MinBias:", loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0,
                                   frameon=True, fontsize=9, title_fontsize=9, handlelength=2.4, alignment="left")
            legend_d.set_in_layout(False)
            # legend right of the plot: the DY selection (title), the observables (their colour), then per method the
            # data marker and the MC line style (in gray)
            handles = [mlines.Line2D([], [], color=obs_colours[var], linewidth=2.5, label=OBS_LABEL[var][0]) for var in plot_obs]
            for marker, filled, mc_ls, name in METHOD_STYLES.values():
                handles += [mlines.Line2D([], [], color="0.4", marker=marker, markerfacecolor="0.4" if filled else "white", markersize=5,
                                          linestyle="none", label=f"{name}: Data"),
                            mlines.Line2D([], [], color="0.4", linestyle=mc_ls, linewidth=1.4, label=f"{name}: MC")]
            if sel["kin"] == "Ht" and "PFCands_Ht" in observables:
                handles.append(mlines.Line2D([], [], linestyle="none", label=r"(no $H_{T}$: sliced in $H_{T}$)"))
            title_lines = (["DY selection:"] + sel["lines"] + (["(Data DY: MC Bkg. subtracted)"] if background_samples else [])
                           + [r"Inv. Rap. Variance: $\mathrm{Var}^{-1}(y_\mathrm{had})\ /\ \langle \mathrm{Var}^{-1} \rangle_\mathrm{MB}$"])
            legend = ax.legend(handles=handles, title="\n".join(title_lines), loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0,
                               frameon=True, alignment="left", fontsize=10, title_fontsize=10, handlelength=2.4)
            legend.set_in_layout(False)
            fig.tight_layout()
            fig.subplots_adjust(hspace=0.06)  # the ratio pads right below the plot
            output = f"{all_dir}/{sel['folder']}/EnhancementFactorComparisonVsIP_AllObservables_{sel['tag']}{out_suffix}.pdf"
            os.makedirs(os.path.dirname(output), exist_ok=True)
            fig.savefig(output, bbox_inches="tight", bbox_extra_artists=[legend, legend_r, legend_m, legend_d])
            plt.close(fig)
            n_plots += 1
            print(f"Saved plot: {output}")

    print(f"\nEnhancementFactorComparison: {n_plots} plots in {time.time() - start_time:.0f} s")


def RapidityVarianceKinematics3D(df_SingleMuon_var, df_MCDYJets_var, out_suffix, weight):
    """
    3-variable heatmap: H_T (x) × kinematic variable (y) × 1/Var(y_had) (colour).

    kinematic_axes : list of "mass" and/or "pt" — one figure is produced per entry.
                     Defaults to ["mass", "pt"].

    Only DY datasets are used because MinBias has no di-muon kinematics.
    """
    # df_SingleMuon_var = DiMuonPtCut(df_SingleMuon_var, 4)
    # df_MCDYJets_var = DiMuonPtCut(df_MCDYJets_var, 4)

    df_SingleMuon_var = VarianceCalculation(df_SingleMuon_var, "SingleMuon", weight)
    df_MCDYJets_var   = VarianceCalculation(df_MCDYJets_var,   "MCDYJets",   weight)

    datasets = [("DY", df_SingleMuon_var), ("MC DY", df_MCDYJets_var)]


    Ht_edges   = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120]
    Ht_slices  = [(Ht_edges[i], Ht_edges[i+1]) for i in range(len(Ht_edges)-1)]
    Ht_centers = [(lo + hi) / 2.0 for lo, hi in Ht_slices]
    Ht_edges_arr = np.array(Ht_edges, dtype=float)

    kinematic_axes = ["mass", "pt"]

    KIN_BINS = {
        "mass": [
            (50, 70),
            (70, 86),
            (86, 96),
            (96, 110),
            (110, 130),
            (130, 150),
        ],
        "pt": [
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
        ],
    }

    KIN_COL = {
        "mass": "DiMuon_Mass",
        "pt": "DiMuon_Pt",
    }
    
    KIN_LABEL = {
        "mass": r"$m_{\mu\mu}\,[\mathrm{GeV}]$",
        "pt": r"$p^{\mu\mu}_{T}\,[\mathrm{GeV}]$",
    }

    for ax in kinematic_axes:
        if ax not in KIN_BINS:
            raise ValueError(f"Unknown kinematic_axis '{ax}'. Choose 'mass' or 'pt'.")



    """
        stats_ptrs is a dictionary mapping (kin_axis, dataset_name) tuples to their corresponding ptr_grid (2D list of ResultPtr objects).

        After the full loop over all kinematic axes and datasets, stats_ptrs contains 4 entries (2 axes × 2 datasets):

        stats_ptrs
        ├── ("mass", "DY")
        │     ├── row 0  [mass: 50– 70]  →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │     ├── row 1  [mass: 70– 86]  →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │     ├── ...
        │     └── row 5  [mass:130–150]  →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │
        ├── ("mass", "MC DY")
        │     └── (same structure as above, but for MC events)
        │
        ├── ("pt", "DY")
        │     ├── row 0  [pt: 0–1]       →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │     ├── row 1  [pt: 1–2]       →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │     ├── ...
        │     └── row 9  [pt: 9–10]      →  [Stats(Ht:0-10), Stats(Ht:10-20), ..., Stats(Ht:110-120)]
        │
        └── ("pt", "MC DY")
            └── (same structure as above, but for MC events)

        Total ResultPtr objects: (6+6+10+10) × 12 = 384 lazy pointers.

        Access: stats_ptrs[(kin_axis, name)][i][j] → Stats pointer for events satisfying both the i-th kinematic bin and the j-th Ht bin, for the given dataset.
    """
    stats_ptrs = {}

    #Loop over the kinematic filter: DiMuon_Pt and DiMuon_Mass, i.e. "pt" and "mass"
    for kin_axis in kinematic_axes:

        # Define the kinematic slices and the corresponding column name, i.e. DiMuon_Pt and DiMuon_Mass
        kin_slices = KIN_BINS[kin_axis]
        kin_col = KIN_COL[kin_axis]

        # Loop over the datasets, i.e. DY and MCDY
        for name, df in datasets:

            # Define a fresh grid for this particular (kin_axis, dataset) combination to store the ResultPtr objects for each kinematic slice and Ht slice
            # This will become a list of rows, where each row is a list of pointers corresponding to the Ht slices for a given kinematic slice
            # It will look like this: 
            """
                ptr_grid is a 2D list (list of rows) built for a specific (kin_axis, dataset) pair.
                Each row corresponds to one kinematic bin (e.g. a DiMuon_Mass or DiMuon_Pt slice),
                and each element within that row is a ResultPtr for the variance of
                PFSelection_PFCands_EventRapidity in a specific Ht bin.

                After all kinematic bins are looped, ptr_grid has shape [n_kin_bins × n_Ht_bins].

                Example for kin_axis="mass", dataset="DY"  →  6 rows × 12 columns:

                                    Ht: 0–10    10–20    20–30    30–40  ...  110–120
                                    ┌──────────────────────────────────────────────────
                mass:  50– 70  (i=0) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                mass:  70– 86  (i=1) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                mass:  86– 96  (i=2) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                mass:  96–110  (i=3) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                mass: 110–130  (i=4) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                mass: 130–150  (i=5) │  Stats()   Stats()  Stats()  Stats() ...  Stats()
                                         (j=0)      (j=1)    (j=2)    (j=3)        (j=11)

                Access: ptr_grid[i][j]  →  Stats pointer for events with
                        KIN_BINS[kin_axis][i][0] ≤ kin_col < KIN_BINS[kin_axis][i][1]
                        AND
                        Ht_slices[j][0] ≤ PFSelection_PFCands_Ht < Ht_slices[j][1]

                No computation is triggered here — ptr_grid holds lazy ResultPtr objects.
                """

            ptr_grid = []

            # Loop over the kinematic slices, i.e. the bins in DiMuon_Pt or DiMuon_Mass
            for kin_low, kin_high in kin_slices:
                df_kin = df.Filter(f"{kin_col} >= {kin_low} && {kin_col} < {kin_high}")

                # For each kinematic slice (i.e. each DiMuon_Pt or DiMuon_Mass bin), we will create a row in the grid that contains the ResultPtr objects for each Ht slice
                # It will look like this: [[ptr_kin1_ht1, ptr_kin1_ht2, ...], [ptr_kin2_ht1, ptr_kin2_ht2, ...], ...]
                """
                    Per kinematic bin, i.e. a specific bin of DiMuon_Pt or DiMuon_Mass, we create a row in the grid.
                    Each element in the row is a ResultPtr object representing the variance of PFSelection_PFCands_EventRapidity in a specific Ht bin.

                    row = [
                        Stats(Ht: 0–10),   Stats(Ht: 10–20),  Stats(Ht: 20–30),
                        Stats(Ht: 30–40),  Stats(Ht: 40–50),  Stats(Ht: 50–60),
                        Stats(Ht: 60–70),  Stats(Ht: 70–80),  Stats(Ht: 80–90),
                        Stats(Ht: 90–100), Stats(Ht: 100–110), Stats(Ht: 110–120)
                    ]
                """
                row = []

                # Loop over the Ht slices, i.e. the bins in PFSelection_PFCands_Ht, and create a ResultPtr for the variance of PFSelection_PFCands_EventRapidity in that Ht slice
                for ht_low, ht_high in Ht_slices:
                    df_cell = df_kin.Filter(f"PFSelection_PFCands_Ht >= {ht_low} && " f"PFSelection_PFCands_Ht < {ht_high}")
                    row.append(df_cell.Stats("PFSelection_PFCands_EventRapidity"))

                # After processing all Ht slices for this kinematic slice, we append the row to the ptr_grid
                ptr_grid.append(row)

            stats_ptrs[(kin_axis, name)] = ptr_grid

    # Single RunGraphs call — one event loop per df
    all_ptrs = [ptr for grid in stats_ptrs.values() for row in grid for ptr in row]
    
    # Compute all pointers in parallel (one event loop per df)
    ROOT.RDF.RunGraphs(all_ptrs)



    for kin_axis in kinematic_axes:
        kin_slices  = KIN_BINS[kin_axis]
        kin_label   = KIN_LABEL[kin_axis]
        kin_centers = [(lo + hi) / 2.0 for lo, hi in kin_slices]
        kin_edges_arr = np.array(sorted(set(e for b in kin_slices for e in b)), dtype=float)

        def extract_grid(name):
            grid = np.zeros((len(kin_slices), len(Ht_slices)))
            for i, (kin_low, kin_high) in enumerate(kin_slices):
                for j, (ht_low, ht_high) in enumerate(Ht_slices):
                    var = stats_ptrs[(kin_axis, name)][i][j].GetValue().GetVar()
                    if var == 0:
                        print(f"Warning: Var=0 for {name}, {kin_axis} in [{kin_low},{kin_high}), Ht in [{ht_low},{ht_high})")
                    grid[i, j] = 1 / var if var != 0 else "None"
            return grid

        Data_grid = extract_grid("DY")
        MC_grid = extract_grid("MC DY")

        # Plot 
        vmin = min(Data_grid.min(), MC_grid.min())
        vmax = max(Data_grid.max(), MC_grid.max())
        # vmax = 100

        fig, (ax_Data, ax_MC) = plt.subplots(1, 2, figsize=(16, 6))

        def draw_panel(ax, Z, title):
            mesh = ax.pcolormesh(Ht_edges_arr, kin_edges_arr, Z, cmap='viridis', vmin=vmin, vmax=vmax)
            cbar = fig.colorbar(mesh, ax=ax)
            cbar.set_label(r"$1/\mathrm{Var}(y_\mathrm{had})$", fontsize=11)
            ax.set_title(title, fontsize=14, fontweight='bold')
            ax.set_xlabel(r"$H_T\,[\mathrm{GeV}]$", fontsize=12)
            ax.set_ylabel(kin_label, fontsize=12)
            ax.set_xticks(Ht_edges)
            ax.set_xticklabels([str(e) for e in Ht_edges], ha='center', fontsize=8)
            ax.set_yticks(kin_edges_arr)

            threshold = (vmin + vmax) / 2.0
            for i, y_c in enumerate(kin_centers):
                for j, x_c in enumerate(Ht_centers):
                    val = Z[i, j]
                    txt_color = "white" if val < threshold else "black"
                    ax.text(x_c, y_c, f"{val:.2f}", ha="center", va="center", color=txt_color, fontsize=8)

        draw_panel(ax_Data, Data_grid, "Data DY")
        draw_panel(ax_MC, MC_grid, "MC DY")

        fig.suptitle("")
        fig.tight_layout()

        # Extract grids and plot one figure per kinematic axis
        output_dir = "new_plots/RapidityVarianceMethod"
        os.makedirs(output_dir, exist_ok=True)

        output = (f"{output_dir}/RapidityVarianceKinematics3D_Ht_{kin_axis.capitalize()}{out_suffix}.pdf")
        plt.savefig(output, bbox_inches='tight')
        plt.close(fig)

        print(f"\nSaved: {output}")


def MomentumFractions(df_SingleMuon_var, df_MCDYJets_var, pt_cuts, out_suffix):

    samples = [
        ("DataDY", df_SingleMuon_var),
        ("MCDY", df_MCDYJets_var),
    ]
    

    for label, df in samples:

        print(f"\n\n----------Processing Sample: {label}----------\n")

        df = df.Redefine("DiMuon_xminll", "min(DiMuon_xmaxll, DiMuon_xminll)")
        df = df.Redefine("DiMuon_xmaxll", "max(DiMuon_xmaxll, DiMuon_xminll)")

        x_min_plot = 6e-4
        y_min_plot = 1e-3

        x_max_plot = 1e-1
        y_max_plot = 6e-1
        # min_plot = 1e-4


        # print(f"Entries = {df.Count().GetValue()}\n")

        for pt_cut in (pt_cuts or [None]):

            if pt_cut is not None:
                print(f"\nApplying diMuon pT cut: {pt_cut} GeV for mass-rapidity plot...")
                df_cut = df.Filter(f"DiMuon_Pt < {pt_cut}")
                # print(f"Entries after {pt_cut} GeV pT cut = {df_cut.Count().GetValue()}\n\n")

            else:
                df_cut = df
                print("No diMuon pT cut applied for mass-rapidity plot...")
                # print(f"Entries after no pT cut = {df_cut.Count().GetValue()}\n\n")
    
            h_ptr = df_cut.Histo2D(
                (
                    "h_2D",
                    "",
                    100, x_min_plot, x_max_plot,
                    100, y_min_plot, y_max_plot,
                ),
                "DiMuon_xminll",   # x axis
                "DiMuon_xmaxll",   # y axis
            )

            hist = h_ptr.GetValue()
            hist.SetDirectory(0)
            hist.GetXaxis().SetTitle("x_{min}^{#mu#mu}")
            hist.GetYaxis().SetTitle("x_{max}^{#mu#mu}")

            # print("N_200 =", df.Filter("DiMuon_Mass > 200").Count().GetValue())
            # print("N_50 =", df.Filter("DiMuon_Mass < 50").Count().GetValue())

            if hist.GetEntries() == 0 or hist.Integral() == 0:
                print("ERROR: histogram is empty. Nothing will be visible.")
                return

            NormaliseHist(hist)

            # print("N_200 after NORM =", df.Filter("DiMuon_Mass > 200").Count().GetValue())
            # print("N_50 after NORM =", df.Filter("DiMuon_Mass < 50").Count().GetValue())

            canvas = ROOT.TCanvas(f"canvas_{out_suffix}", "Momentum fractions", 900, 700)
            canvas.SetRightMargin(0.18)
            canvas.cd()
            canvas.SetLogx()
            canvas.SetLogy()
            canvas.SetLogz()

            hist.SetTitle(f"{label}")
            hist.SetStats(0)
            hist.SetMinimum(0)
            hist.GetXaxis().SetTitleOffset(1.2)
            hist.GetYaxis().SetTitleOffset(1.2)
            hist.GetZaxis().SetTitle("Normalised Entries")
            hist.GetZaxis().SetTitleOffset(1.5)
            # hist.GetZaxis().SetRangeUser(hist.GetMinimum(), hist.GetMaximum())
            hist.GetZaxis().SetRangeUser(1e-8, 1)

            
            ROOT.gStyle.SetPalette(ROOT.kRainBow)
            ROOT.gStyle.SetNumberContours(255)
            # ROOT.gStyle.SetOptStat(100000)

            hist.Draw("COLZ")
            ROOT.gStyle.SetPalette(61)


            # -------- Lines for mass values --------

            sqrt_s = 13000 # GeV

            masses = [(ROOT.kBlack, 20), (ROOT.kGreen, 60), (ROOT.kRed, 90.0), (ROOT.kBlue, 120), (ROOT.kMagenta, 150)]
            rapidities = [(ROOT.kGray + 2, 0), (ROOT.kOrange + 7, 1.0), (ROOT.kCyan + 2, 2), (ROOT.kViolet + 1, 2.4)] 

            legend_mll = ROOT.TLegend(0.52, 0.13, 0.68, 0.4)
            legend_mll.SetMargin(0.2)
            legend_yll = ROOT.TLegend(0.69, 0.13, 0.815, 0.34)
            legend_yll.SetMargin(0.3)

            for legend in (legend_mll, legend_yll):
                # legend.SetBorderSize(0)
                # legend.SetFillStyle(0)
                legend.SetTextSize(0.026)
                

            for m in masses:
                line = ROOT.TF1(
                    f"mass_line_{int(m[1])}",
                    f"({m[1] * m[1]})/({sqrt_s * sqrt_s}*x)",
                    1e-4,
                    x_max_plot,
                )

                line.SetLineColor(m[0])
                line.SetLineWidth(3)
                line.SetLineStyle(3)
                line.Draw("SAME")

                x_label = x_max_plot * 0.6
                y_label = (m[1] * m[1]) / (sqrt_s * sqrt_s * x_label)

                legend_mll.AddEntry(line, f"m_{{#mu#mu}} = {m[1]:.0f} GeV", "l")

            for y in rapidities:
                slope = ROOT.TMath.Exp(2.0 * y[1])
                slope_neg = ROOT.TMath.Exp(2.0 * -y[1])

                line = ROOT.TF1(
                    f"rapidity_line_{str(y[1]).replace('.', 'p')}",
                    f"{slope}*x",
                    1e-4,
                    x_max_plot,
                )

                line_neg = ROOT.TF1(
                    f"rapidity_line_neg_{str(y[1]).replace('.', 'p')}",
                    f"{slope_neg}*x",
                    1e-4,
                    x_max_plot,
                )

                line.SetLineColor(y[0])
                line_neg.SetLineColor(y[0])
                line.SetLineWidth(3)
                line_neg.SetLineWidth(3)
                line.SetLineStyle(8)
                line_neg.SetLineStyle(8)
                line.Draw("SAME")
                line_neg.Draw("SAME")

                legend_yll.AddEntry(line, f"|y_{{#mu#mu}}| = {y[1]:.1f}", "l")

            legend_mll.Draw()
            legend_yll.Draw()

            if pt_cut is not None:
                dummy = ROOT.TObject()
                legend_ptcut = ROOT.TLegend(0.11, 0.86, 0.26, 0.89)
                legend_ptcut.SetTextSize(0.026)
                legend_ptcut.SetMargin(0.1)
                legend_ptcut.SetBorderSize(0)
                legend_ptcut.SetFillStyle(0)
                legend_ptcut.AddEntry(dummy, f"#bf{{p^{{#mu#mu}}_{{T}} < {pt_cut} GeV}}", "")
                legend_ptcut.Draw()

            if pt_cut is None:
                canvas.SaveAs(f"new_plots/xmaxllxminll_MllYll/xmaxll_xminll_{label}{out_suffix}.pdf")
            else:
                canvas.SaveAs(f"new_plots/xmaxllxminll_MllYll/xmaxll_xminll_DiMuonPtCut{pt_cut}GeV_{label}{out_suffix}.pdf")
                
            canvas.Close()

    print("Momentum fraction plots saved")

def MassRapidity(df_SingleMuon_var, df_MCDYJets_var, pt_cuts, out_suffix):

    samples = [
        ("DataDY", df_SingleMuon_var),
        ("MCDY", df_MCDYJets_var),
    ]
    

    for label, df in samples:

        print(f"\n\n----------Processing Sample: {label}----------\n")

        xmax_plot = 0.02
        ymax_plot = 0.1

        xmin_plot = 1e-3
        
        # print(f"Entries = {df.Count().GetValue()}\n")

        for pt_cut in (pt_cuts or [None]):

            if pt_cut is not None:
                print(f"\nApplying diMuon pT cut: {pt_cut} GeV for mass-rapidity plot...")
                df_cut = df.Filter(f"DiMuon_Pt < {pt_cut}")
                # print(f"Entries after {pt_cut} GeV pT cut = {df_cut.Count().GetValue()}\n\n")

            else:
                df_cut = df
                print("No diMuon pT cut applied for mass-rapidity plot...")
                # print(f"Entries after no pT cut = {df_cut.Count().GetValue()}\n\n")

            h_ptr = df_cut.Histo2D(
                            (
                                "h_2D",
                                "",
                                200, 0, 400,
                                100, -3, 3,
                            ),
                            "DiMuon_Mass",   # x axis
                            "DiMuon_Rapidity",   # y axis
                        )

            hist = h_ptr.GetValue()
            hist.SetDirectory(0)
            hist.GetXaxis().SetTitle("m_{#mu#mu} [GeV]")
            hist.GetYaxis().SetTitle("y_{#mu#mu}")
            hist.GetXaxis().SetTitleOffset(1.1)

            # print("N_200 =", df.Filter("DiMuon_Mass > 200").Count().GetValue())
            # print("N_50 =", df.Filter("DiMuon_Mass < 50").Count().GetValue())

            if hist.GetEntries() == 0 or hist.Integral() == 0:
                print("ERROR: histogram is empty. Nothing will be visible.")
                return

            NormaliseHist(hist)

            # print("N_200 after NORM =", df.Filter("DiMuon_Mass > 200").Count().GetValue())
            # print("N_50 after NORM =", df.Filter("DiMuon_Mass < 50").Count().GetValue())

            canvas = ROOT.TCanvas(f"canvas_{out_suffix}", "Mll_Yll", 900, 700)
            canvas.SetRightMargin(0.18)
            canvas.cd()
            # canvas.SetLogx()
            # canvas.SetLogy()
            canvas.SetLogz()

            hist.SetTitle(f"{label}")
            hist.SetStats(0)
            # hist.SetMinimum(0)
            hist.GetYaxis().SetTitleOffset(1.2)
            hist.GetZaxis().SetTitle("Normalised Entries")
            hist.GetZaxis().SetTitleOffset(1.5)
            hist.GetZaxis().SetRangeUser(1e-8, 1)

        
            ROOT.gStyle.SetPalette(ROOT.kRainBow)
            ROOT.gStyle.SetNumberContours(255)
            # ROOT.gStyle.SetOptStat(100000)

            hist.Draw("COLZ")
            ROOT.gStyle.SetPalette(61)


            # -------- Lines for mass values --------

            masses = [(ROOT.kBlack, 20), (ROOT.kGreen, 60), (ROOT.kRed, 90.0), (ROOT.kBlue, 120), (ROOT.kMagenta, 150)]
            rapidities = [(ROOT.kGray + 2, 0), (ROOT.kOrange + 7, 1.0), (ROOT.kCyan + 2, 2), (ROOT.kViolet + 1, 2.4)] 

            legend_mll = ROOT.TLegend(0.52, 0.13, 0.68, 0.4)
            legend_mll.SetMargin(0.2)
            legend_yll = ROOT.TLegend(0.69, 0.13, 0.815, 0.34)
            legend_yll.SetMargin(0.3)

            for legend in (legend_mll, legend_yll):
                # legend.SetBorderSize(0)
                # legend.SetFillStyle(0)
                legend.SetTextSize(0.026)
                


            x_min = hist.GetXaxis().GetXmin()
            x_max = hist.GetXaxis().GetXmax()
            y_min = hist.GetYaxis().GetXmin()
            y_max = hist.GetYaxis().GetXmax()

            mll_lines = []
            yll_lines = []

            for m in masses:
                line = ROOT.TLine(m[1], y_min, m[1], y_max)

                line.SetLineColor(m[0])
                line.SetLineWidth(3)
                line.SetLineStyle(3)
                mll_lines.append(line)
                line.Draw("SAME")

                legend_mll.AddEntry(line, f"m_{{#mu#mu}} = {m[1]:.0f} GeV", "l")

            for y in rapidities:
                line_plus = ROOT.TLine(x_min, y[1], x_max, y[1])
                legend_minus = ROOT.TLine(x_min, -y[1], x_max, -y[1])
                
                for line in [line_plus, legend_minus]:
                    line.SetLineColor(y[0])
                    line.SetLineWidth(3)
                    line.SetLineStyle(8)
                    yll_lines.append(line)
                    line.Draw("SAME")

                legend_yll.AddEntry(line_plus, f"|y_{{#mu#mu}}| = {y[1]:.1f}", "l")

            legend_mll.Draw()
            legend_yll.Draw()

            if pt_cut is not None:
                dummy = ROOT.TObject()
                legend_ptcut = ROOT.TLegend(0.67, 0.86, 0.8, 0.89)
                legend_ptcut.SetTextSize(0.026)
                legend_ptcut.SetMargin(0.1)
                legend_ptcut.SetBorderSize(0)
                legend_ptcut.SetFillStyle(0)
                legend_ptcut.AddEntry(dummy, f"#bf{{p^{{#mu#mu}}_{{T}} < {pt_cut} GeV}}", "")
                legend_ptcut.Draw()

            if pt_cut is None:
                canvas.SaveAs(f"new_plots/xmaxllxminll_MllYll/Mll_Yll_{label}{out_suffix}.pdf")
            else:
                canvas.SaveAs(f"new_plots/xmaxllxminll_MllYll/Mll_Yll_DiMuonPtCut{pt_cut}GeV_{label}{out_suffix}.pdf")
                
            canvas.Close()

    print("Mass-Rapidity plots saved")

    


def SigmaEff(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, pt_cuts, out_suffix, binweight, mass_rapidity, maxevents=None, second_slice=None, all_observables=False, kin_filter=None):
    # sigma_eff in the slices of mass_rapidity ("mass", "rapidity" = |y_mumu|, "pt") on the x axis, one plot per dimuon pT
    # cut. second_slice ("mass", "rapidity", "pt", other than mass_rapidity): each x slice is cut again in these slices,
    # one series of points per second slice on the same plot, e.g. sigma_eff vs |y_mumu| for each dimuon mass slice, plus
    # the inclusive series without the second cut (e.g. the whole mass window)
    # all_observables (--all-observables): instead, all observables on one plot, for every DY selection of Histograms.sh
    # (no filter / the mZ filters, without slice / the slices of each quantity of kin_filter on the x axis, each dimuon pT
    # cut), all in one run: SigmaEffAllObservables()
    if all_observables:
        if second_slice is not None:
            print("--all-observables: --second-slice ignored (one series per observable)")
        print("--all-observables: the x axes are the quantities of --kin-filter, --mass-rapidity ignored")
        SigmaEffAllObservables(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, kin_filter,
                               pt_cuts, out_suffix, binweight, maxevents=maxevents)
        return

    MUON_PT_FILTER = " && ".join(f"{m}_pt0 > {MUON_PT_CUT[0]} && {m}_pt0 < {MUON_PT_CUT[1]}" for m in ["trigMuons", "nonTrigMuons"])
    MASS_WINDOW_FILTER = f"DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]}"
    
    # filters of the WRemnants mZ analysis on the DY (data and MC, and the backgrounds below), in all plots: both muons in
    # the muon pT window and the dimuon mass window
    df_SingleMuon_var = df_SingleMuon_var.Filter(MASS_WINDOW_FILTER, "WRemnants mass window")
    df_MCDYJets_var = df_MCDYJets_var.Filter(MASS_WINDOW_FILTER, "WRemnants mass window")
    df_SingleMuon_var = df_SingleMuon_var.Filter(MUON_PT_FILTER, "WRemnants muon pT")
    df_MCDYJets_var = df_MCDYJets_var.Filter(MUON_PT_FILTER, "WRemnants muon pT")


    # backgrounds (BACKGROUNDS) subtracted from the DY data, as in Histograms(), with the same filters, cuts, quantile map
    # (MC MinBias) and weights as the DY MC: the data enhancement factor is (Data DY - backgrounds) / MinBias, Z -> mumu
    # only, as the MC enhancement factor DY MC / MinBias MC. Each sample is scaled to its xsec * lumi (Events as the data),
    # before the normalisation. Only with the absolute normalisation (BackgroundDataframes).
    # {background: {sample: (dataframe, scale)}}
    mc_scale_DY = MCScale(df_MCDYJets_var, "MCDY", XSEC_DY)
    df_backgrounds = {bkg_name: {sample: (df_bkg.Filter(MUON_PT_FILTER, "WRemnants muon pT").Filter(MASS_WINDOW_FILTER, "WRemnants mass window"), scale)
                                 for sample, (df_bkg, scale) in samples.items()}
                      for bkg_name, samples in BackgroundDataframes(mc_scale_DY, maxevents).items()}
    data_label = "(Data DY $-$ MC Bkg.)/MinBias" if df_backgrounds else "Data DY/MinBias"
    mc_label = "MC DY/MinBias"


    if mass_rapidity not in ["mass", "rapidity", "pt"]:
        raise ValueError("the flag \"--mass-rapidity\" must be either 'mass', 'rapidity' or 'pt'")
    if second_slice is not None and second_slice == mass_rapidity:
        raise ValueError(f"the flag \"--second-slice\" must differ from \"--mass-rapidity\" ({mass_rapidity})")

    bins = [0, 0.005, 0.01, 0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.045, 0.05, 0.055, 0.06, 0.065, 0.07, 0.075, 0.08, 0.085, 0.09, 0.095, 0.1, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 0.17, 0.18, 0.19, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 1]

    quantile_bins = array.array("d", bins)

    b_bins = array.array("d", np.linspace(0, 1, 20))
    # b_bins = array.array("d", np.concatenate([
    #                           np.arange(0.00, 0.10, 0.01),
    #                           np.arange(0.10, 0.20, 0.01),
    #                           np.arange(0.20, 1.05, 0.05)
    #                         ])
    #                     )
    # b_bins = array.array("d", b_bins)

    pt_cuts = parse_pt_cuts(pt_cuts)
    # no dimuon pT cut when the dimuon pT is sliced (on the x axis or as second slices): it would empty the slices above it
    if "pt" in (mass_rapidity, second_slice) and any(pt_cut is not None for pt_cut in pt_cuts):
        print(f"dimuon pT slices (--mass-rapidity {mass_rapidity}, --second-slice {second_slice}): the dimuon pT cuts {pt_cuts} are not applied")
        pt_cuts = [None]

    colours = [
            ROOT.kBlue + 1,
            ROOT.kGreen + 2,
            ROOT.kMagenta + 1,
            ROOT.kOrange + 7,
            ROOT.kCyan + 1,
            ROOT.kViolet + 1,
            ROOT.kAzure + 1,
            ROOT.kPink + 7,
            ROOT.kTeal + 3,
            ROOT.kSpring + 5,
            ROOT.kYellow + 2,
            ROOT.kGray + 2,
            ROOT.kBlack,
            ROOT.kRed,
            ROOT.kOrange - 3,
            ROOT.kGreen - 3,
            ROOT.kMagenta - 3,
            ROOT.kCyan - 3,
            ROOT.kViolet - 3,
            ROOT.kAzure - 3,
            ROOT.kPink - 3,
        ]

    sigma0 = 70  # mb
    
    for var in variables:
        if var in ["PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality"]:
            continue

        label = VARIABLES[var]
        binning = BINNING[var]
        y_title = "#sigma_{eff}"

        q_column = f"{var}_InvQ"
        plot_xlabel = f"impact parameter b"
        b_column = f"{var}_b"

        canvas = ROOT.TCanvas(f"c_quantile_ptscan_{var}", "", 1500, 1400)
        canvas.cd()
        canvas.SetBottomMargin(0.05)
        canvas.SetRightMargin(0.26)
        canvas.SetTopMargin(0.05)

        BuildQuantile(df_MinBias_var, var, "MB")
        BuildQuantile(df_MCMinBias_var, var, "MCMB")

        df_MinBias_q = ApplyQuantileAndIP(df_MinBias_var, var, "MB")
        df_MCMinBias_q = ApplyQuantileAndIP(df_MCMinBias_var, var, "MCMB")


        # weighted with nominal_weight (1 for data) as MakeHist, like the quantile maps of BuildQuantile
        h_MinBias_ptr = df_MinBias_q.Histo1D((f"h_MinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column,
                                             *(["nominal_weight"] if "nominal_weight" in df_MinBias_q.GetColumnNames() else []))
        h_MCMinBias_ptr = df_MCMinBias_q.Histo1D((f"h_MCMinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column,
                                                 *(["nominal_weight"] if "nominal_weight" in df_MCMinBias_q.GetColumnNames() else []))

        h_MinBias = h_MinBias_ptr.GetValue()
        h_MCMinBias = h_MCMinBias_ptr.GetValue()

        NormaliseHist(h_MinBias, binweight)
        NormaliseHist(h_MCMinBias, binweight)

        x_values = []

        sigma_eff_data_values = []
        sigma_eff_mc_values = []
        sigma_eff_data_errors = []
        sigma_eff_mc_errors = []

        pt_slices = [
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
        ]
        # inclusive dimuon pT ranges [low, high[: the slices of pt_slices that contain other slices (0-2, 0-4 GeV). With pT
        # on the x axis horizontal lines (without second slices), not x-axis points; as second slices series like the others
        pt_inclusive = [bounds for bounds in pt_slices
                        if any(other != bounds and bounds[0] <= other[0] and other[1] <= bounds[1] for other in pt_slices)]

        inv_mass = [# (0, 10),
                    # (10, 20), 
                    # (20, 30), 
                    # (30, 40), 
                    # (40, 50), 
                    # (50, 60), 
                    # (60, 70), 
                    # (70, 86), 
                    # (96, 100), 
                    # (100, 110), 
                    # (110, 120), 
                    # (120, 130), 
                    # (130, 140), 
                    # (140, 150)
                    # (0, 60),
                    (60, 70),
                    (70, 86),
                    (86, 96),
                    (96, 110),
                    (110, 120),
                    ]
        rapidity = [(-2.4, -2), (-2, -1), (-1, -0.5), (-0.5, 0), (0, 0.5), (0.5, 1), (1, 2), (2, 2.4)]
        abs_rapidity = [(0, 0.5), (0.5, 1), (1, 1.5), (1.5, 2), (2, 2.4)]

        # slices of the DY (data, MC and backgrounds): those of mass_rapidity on the x axis and, with second_slice, a second
        # cut in each of them, one series of points per second slice, all on the same plot. "expr": quantity cut in the
        # Filter, each slice [low, high[
        SLICES = {
            "mass": {"bins": inv_mass, "expr": "DiMuon_Mass", "tag": "Mass", "label": r"m_{\mu\mu}", "unit": " GeV"},
            "rapidity": {"bins": abs_rapidity, "expr": "abs(DiMuon_Rapidity)", "tag": "Rapidity", "label": r"|y_{\mu\mu}|", "unit": ""},
            "pt": {"bins": pt_slices, "expr": "DiMuon_Pt", "tag": "Pt", "label": r"p^{\mu\mu}_{\mathrm{T}}", "unit": " GeV"},
        }

        def SliceFilter(kind, bounds):
            return f"{SLICES[kind]['expr']} >= {bounds[0]} && {SLICES[kind]['expr']} < {bounds[1]}"

        def SliceLabel(kind, bounds):
            # legend label of a slice; all quantities are >= 0: a slice starting at 0 is only an upper cut ("|y| < 0.5")
            low, high = bounds
            cut = fr"{SLICES[kind]['label']} < {high}" if low == 0 else fr"{low} \leq {SLICES[kind]['label']} < {high}"
            return f"${cut}${SLICES[kind]['unit']}"

        # x axis: the slices of mass_rapidity, for the pT slices without second slices followed by the inclusive pT ranges
        # (pt_inclusive, horizontal lines). The inclusive pT ranges in pt_slices (0-2, 0-4 GeV, overlapping the 1 GeV
        # slices) are not x-axis points, only second slices. Series: with second slices first the inclusive one (None: no
        # second cut, e.g. the whole mass window), then one per second slice; without second slices a single one (None)
        x_bins = [bounds for bounds in SLICES[mass_rapidity]["bins"] if not (mass_rapidity == "pt" and bounds in pt_inclusive)]
        x_slices = x_bins + (pt_inclusive if mass_rapidity == "pt" and second_slice is None else [])
        series_slices = [None] + SLICES[second_slice]["bins"] if second_slice else [None]


        for pt_cut in pt_cuts:

            canvas.cd()

            print(f"\n\nProcessing DiMuon pT cut: {pt_cut} GeV...\n")


            if pt_cut is None or len(pt_cuts) == 0:
                print(f"\n\nNo DiMuon pT cut specified for quantile plot.\n")

                df_SingleMuon_q = df_SingleMuon_var
                df_MCDYJets_q = df_MCDYJets_var

            else:
                pt_cut = int(pt_cut)
                print(f"\n\nApplying DiMuon pT cuts for quantile plot: {pt_cut} GeV...\n")

                df_SingleMuon_q = DiMuonPtCut(df_SingleMuon_var, pt_cut)
                df_MCDYJets_q = DiMuonPtCut(df_MCDYJets_var, pt_cut)


            df_SingleMuon_q = ApplyQuantileAndIP(df_SingleMuon_q, var, "MB")
            df_MCDYJets_q = ApplyQuantileAndIP(df_MCDYJets_q, var, "MCMB")
            # the backgrounds with the same dimuon pT cut and MC MinBias quantile map as the DY MC
            df_backgrounds_q = {bkg_name: {sample: (ApplyQuantileAndIP(df_bkg if pt_cut is None else DiMuonPtCut(df_bkg, pt_cut), var, "MCMB"), scale)
                                           for sample, (df_bkg, scale) in samples.items()}
                                for bkg_name, samples in df_backgrounds.items()}

            # weighted with nominal_weight (1 for data) as MakeHist
            weight_SingleMuon = ["nominal_weight"] if "nominal_weight" in df_SingleMuon_q.GetColumnNames() else []
            weight_MCDYJets = ["nominal_weight"] if "nominal_weight" in df_MCDYJets_q.GetColumnNames() else []

            # every slice (x slice, and second slice) of the DY data, DY MC and backgrounds booked first and run together
            # (RunGraphs): one event loop per dataframe for all slices, in parallel
            booked = {}  # (series index, x index): (slice filter, data pointer, MC pointer, [(scale, background pointer)])
            for s_idx, s_bounds in enumerate(series_slices):
                for x_idx, x_bounds in enumerate(x_slices):
                    slice_filter = SliceFilter(mass_rapidity, x_bounds)
                    if s_bounds is not None:
                        slice_filter += " && " + SliceFilter(second_slice, s_bounds)
                    print(f"Booking the slice {slice_filter}")
                    h_model = lambda name: (f"h_{name}_{var}_{s_idx}_{x_idx}_{pt_cut}", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins)
                    booked[(s_idx, x_idx)] = (
                        slice_filter,
                        df_SingleMuon_q.Filter(slice_filter).Histo1D(h_model("SingleMuon"), b_column, *weight_SingleMuon),
                        df_MCDYJets_q.Filter(slice_filter).Histo1D(h_model("MCDYJets"), b_column, *weight_MCDYJets),
                        [(scale, df_bkg.Filter(slice_filter).Histo1D(h_model(sample), b_column, "nominal_weight"))
                         for samples in df_backgrounds_q.values() for sample, (df_bkg, scale) in samples.items()],
                    )
            print(f"\nRunning the {len(booked)} slices...\n")
            ROOT.RDF.RunGraphs([h_ptr for _, h_data_ptr, h_mc_ptr, bkg_ptrs in booked.values()
                                for h_ptr in [h_data_ptr, h_mc_ptr] + [h_bkg_ptr for _, h_bkg_ptr in bkg_ptrs]])

            sigma_eff = {}  # (series index, x index): (sigma_eff of the data, sigma_eff of the MC)
            for (s_idx, x_idx), (slice_filter, h_SingleMuon_ptr, h_MCDYJets_ptr, bkg_ptrs) in booked.items():

                h_SingleMuon = h_SingleMuon_ptr.GetValue()
                h_MCDYJets = h_MCDYJets_ptr.GetValue()

                # Data DY - backgrounds: each background to its xsec * lumi (Events as the data), subtracted from the DY data
                # before the normalisation (errors: data and background statistical errors in quadrature). MC: the DY MC alone
                if bkg_ptrs:
                    data_yield = h_SingleMuon.Integral()
                    background_yield = 0.0
                    for scale, h_ptr in bkg_ptrs:
                        h_bkg = h_ptr.GetValue()
                        h_bkg.Scale(scale)
                        background_yield += h_bkg.Integral()
                        h_SingleMuon.Add(h_bkg, -1.0)
                    if data_yield > 0:
                        n_negative = sum(h_SingleMuon.GetBinContent(i) < 0 for i in range(1, h_SingleMuon.GetNbinsX() + 1))
                        print(f"{var} {slice_filter}, pT(mumu) cut {pt_cut}: subtracted backgrounds are {background_yield / data_yield * 100:.2f}% of the DY data"
                              + (f", {n_negative} bins < 0 after the subtraction" if n_negative else ""))

                NormaliseHist(h_SingleMuon, binweight)
                NormaliseHist(h_MCDYJets, binweight)



                ratio_Data = h_SingleMuon.Clone(f"ratio_sigmaeff_data_{var}_{s_idx}_{x_idx}_pt{pt_cut}")
                ratio_Data.Divide(h_MinBias)

                ratio_MC = h_MCDYJets.Clone(f"ratio_sigmaeff_mc_{var}_{s_idx}_{x_idx}_pt{pt_cut}")
                ratio_MC.Divide(h_MCMinBias)


                width_list = []
                normalization_Data = 0.0
                normalization_MC = 0.0
                integral_Data = 0.0
                integral_MC = 0.0
                bin_values = []
                E_Data_list = []
                E_MC_list = []
                EError_Data_list = []
                EError_MC_list = []


                for i in range(1, ratio_Data.GetNbinsX() + 1):

                    b_low = ratio_Data.GetBinLowEdge(i)
                    b_high = ratio_Data.GetBinLowEdge(i) + ratio_Data.GetBinWidth(i)

                    # Calculate the width each bin
                    width = np.pi * (b_high**2 - b_low**2)
                    width_list.append(width)

                    # Enhancement factor (i.e. DY/MinBias) in each bin of the ratio histogram
                    E_Data = ratio_Data.GetBinContent(i)
                    E_MC = ratio_MC.GetBinContent(i)
                    EError_Data = ratio_Data.GetBinError(i)
                    EError_MC = ratio_MC.GetBinError(i)
                    E_Data_list.append(E_Data)
                    E_MC_list.append(E_MC)
                    EError_Data_list.append(EError_Data)
                    EError_MC_list.append(EError_MC)

                    # Calculate the normalization and integral for Data and MC
                    normalization_Data += width * E_Data
                    normalization_MC += width * E_MC

                    integral_Data += width * E_Data**2
                    integral_MC += width * E_MC**2

                    bin_values.append((width, E_Data, EError_Data, E_MC, EError_MC))

                sigma_eff_Data = (normalization_Data / integral_Data if integral_Data != 0 else 0)
                sigma_eff_MC = (normalization_MC / integral_MC if integral_MC != 0 else 0)


                # def sigma_eff_error(width_list, E_list, Eerror_list):
                #     """
                #     Gaussian error propagation for

                #         sigma_eff = sum(width_i * E_i) / sum(width_i * E_i^2)

                #     assuming only E_i has an uncertainty and the E_i uncertainties are statistically independent.
                #     """

                #     normalization = sum(width * E for width, E in zip(width_list, E_list))

                #     integral = sum(width * E**2 for width, E in zip(width_list, E_list))

                #     if integral == 0:
                #         return 0

                #     sigma_eff = normalization / integral

                #     error_squared = 0.0

                #     for width, E, Eerror in zip(width_list, E_list, Eerror_list):

                #         derivative = (width * (1 - 2 * E * sigma_eff)/integral)

                #         error_squared += (derivative * Eerror)**2

                #     return np.sqrt(error_squared)


                sigma_eff[(s_idx, x_idx)] = (sigma_eff_Data, sigma_eff_MC)

                # sigma_eff_error_Data = sigma_eff_error(width_list, E_Data_list, EError_Data_list)
                # sigma_eff_error_MC = sigma_eff_error(width_list, E_MC_list, EError_MC_list)




            print(f"\nNormalization for Data: {normalization_Data}\n\n")
            print(f"Normalization for MC: {normalization_MC}\n\n")

            for s_idx, s_bounds in enumerate(series_slices):
                series_tag = f" ({SliceFilter(second_slice, s_bounds)})" if s_bounds is not None else (" (inclusive)" if second_slice else "")
                print(f"\n\nSigma_eff values for Data{series_tag}: {[sigma_eff[(s_idx, x_idx)][0] for x_idx in range(len(x_slices))]}")
                print(f"\n\nSigma_eff values for MC{series_tag}: {[sigma_eff[(s_idx, x_idx)][1] for x_idx in range(len(x_slices))]}\n\n")

            x_centers = [0.5 * (low + high) for low, high in x_bins]
            x_edges = sorted({edge for bounds in x_bins for edge in bounds})

            plt.figure(figsize=(10, 6))
            plt.grid(zorder=0)

            if second_slice is None:
                sigma_eff_data_values = [sigma_eff[(0, x_idx)][0] for x_idx in range(len(x_slices))]
                sigma_eff_mc_values = [sigma_eff[(0, x_idx)][1] for x_idx in range(len(x_slices))]
                n_slices = len(x_bins)
                plt.plot(x_centers, sigma_eff_data_values[:n_slices], 'o', label=data_label, color='blue', zorder=3)
                plt.plot(x_centers, sigma_eff_mc_values[:n_slices], 'o', label=mc_label, color='red', zorder=3)
                # pT slices: the values after them are the inclusive pT ranges (pt_inclusive), horizontal lines
                for (low, high), sigma_eff_data_incl, sigma_eff_mc_incl, linestyle in zip(pt_inclusive, sigma_eff_data_values[n_slices:], sigma_eff_mc_values[n_slices:], ['--', ':', '-.']):
                    plt.axhline(sigma_eff_data_incl, color='blue', linestyle=linestyle, linewidth=1.5, label=fr'Data, $p^{{\mu\mu}}_{{\mathrm{{T}}}} < {high}$ GeV', zorder=2)
                    plt.axhline(sigma_eff_mc_incl, color='red', linestyle=linestyle, linewidth=1.5, label=fr'MC, $p^{{\mu\mu}}_{{\mathrm{{T}}}} < {high}$ GeV', zorder=2)
            else:
                # colour: the inclusive series (no second cut, e.g. the whole mass window) in black, one colour per second
                # slice (SliceColours, above Histograms()).
                # Shape: Data filled circles, MC open squares, points only (no lines). Each series shifted a little in x (a
                # fraction of the bin width, at most 70% of it), so that the points do not overlap; smaller markers for many
                n_second = len(series_slices) - 1  # without the inclusive series
                series_colours = ["black"] + SliceColours(n_second)
                shift_step = min(0.045, 0.7 / (len(series_slices) - 1))
                marker_size = 7 if len(series_slices) <= 10 else 5
                for s_idx, (s_bounds, colour) in enumerate(zip(series_slices, series_colours)):
                    shift = (s_idx - (len(series_slices) - 1) / 2) * shift_step
                    x_series = [centre + shift * (high - low) for centre, (low, high) in zip(x_centers, x_bins)]
                    series_label = SliceLabel(second_slice, s_bounds) if s_bounds is not None else f"Inclusive ${SLICES[second_slice]['label']}$"
                    plt.plot(x_series, [sigma_eff[(s_idx, x_idx)][0] for x_idx in range(len(x_bins))], 'o', color=colour,
                             markersize=marker_size, label=series_label, zorder=3)
                    plt.plot(x_series, [sigma_eff[(s_idx, x_idx)][1] for x_idx in range(len(x_bins))], 's', color=colour,
                             markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, zorder=3)
                # legend entries of the two marker shapes, in gray
                plt.plot([], [], 'o', color='0.5', markersize=marker_size, label=data_label)
                plt.plot([], [], 's', color='0.5', markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, label=mc_label)

            plt.xlabel(f"${SLICES[mass_rapidity]['label']}$" + (" [GeV]" if SLICES[mass_rapidity]["unit"] else ""), fontsize=22)
            plt.xticks(x_edges)



            plt.ylabel(fr'$\frac{{\sigma_{{\mathrm{{eff}}}}}}{{\sigma_{{0}}}}$', fontsize=26)
            plt.yscale('log')
            positive_sigma_eff_values = [value for values in sigma_eff.values() for value in values if value > 0]
            plt.ylim(min(positive_sigma_eff_values) * 0.95, max(positive_sigma_eff_values) * 1.2)
            plt.grid(which='both', axis='y', zorder=0, alpha=0.5)
            plt.tick_params(axis='both', which='both', left=True, labelsize=14, length=6, width=0.8, direction='in')
            # cuts on the DY events (data and MC), one per line: the mZ analysis filters (single muon pT, dimuon mass), always
            # applied at the top of SigmaEff, and the dimuon pT cut, "No cut on ..." without it. MinBias is never filtered
            if pt_cut is not None:
                ptll_line = fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut}$ GeV"
            else:
                ptll_line = r"No cut on $p^{\mu\mu}_{\mathrm{T}}$"
            cut_lines = [
                VARIABLESFORPYTHON[var],
                fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV",
            ]
            # dimuon pT on the x axis or in the second slices: no "No cut on p^{mumu}_T" line, the slices show it
            if pt_cut is not None or "pt" not in (mass_rapidity, second_slice):
                cut_lines.append(ptll_line)

            # outside the axes on the right, so that it never covers the points. Left out of tight_layout so that it does not
            # shrink the axes; savefig(bbox_inches="tight", bbox_extra_artists=[legend]) widens the saved page to include it
            # with many series (e.g. the pT slices as second slices) two columns and a smaller font, so it stays about as tall as the plot
            many_series = len(series_slices) > 10
            legend = plt.legend(title="\n".join(cut_lines), fontsize=11 if many_series else 14, ncol=2 if many_series else 1, loc='upper left', bbox_to_anchor=(1.01, 1), borderaxespad=0, frameon=True, alignment = "left", handletextpad=0.1, handlelength=1.3, title_fontsize=12)
            legend.set_in_layout(False)
            plt.tight_layout()

            # folders as in Histograms(): Plots_BasedOnWMassSelection/sigma_eff/<observable>/<cuts>/, <cuts> = the mZ analysis
            # filters (always applied here) and the slices on the x axis. The second slices and the dimuon pT cut only in the
            # file name, so the plots with second slices are next to those without, e.g. in sigma_eff/Ht/MZFilters_RapidityBins/:
            # Ht_SigmaEff_MZFilters_RapidityBins_4GeVZPtCut.pdf and Ht_SigmaEff_MZFilters_RapidityBins_MassSlices_4GeVZPtCut.pdf
            var_name = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")  # as in Histograms()
            zpt_tag = f"{pt_cut}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
            folder_tag = f"MZFilters_{SLICES[mass_rapidity]['tag']}Bins"
            file_tag = folder_tag + (f"_{SLICES[second_slice]['tag']}Slices" if second_slice else "")
            path = f"Plots_BasedOnWMassSelection/sigma_eff/{var_name}/{folder_tag}"
            os.makedirs(path, exist_ok=True)
            output_dir = f"{path}/{var_name}_SigmaEff_{file_tag}_{zpt_tag}{out_suffix}.pdf"

            plt.savefig(output_dir, bbox_inches="tight", bbox_extra_artists=[legend])
            print(f"Saved plot: {output_dir}")

            plt.show()
            plt.close()




        # output_dir = f"new_plots/sigma_eff"
        # os.makedirs(output_dir, exist_ok=True)

        # output_name = f"{output_dir}/{var}_SigmaEff{out_suffix}.pdf"
        # canvas.SaveAs(output_name)

        canvas.Close()


def SigmaEffAllObservables(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, kin_filter, pt_cuts, out_suffix, binweight, maxevents=None):
    # SigmaEff(all_observables=True), --all-observables: sigma_eff / sigma_0 of all observables of `variables` on one plot,
    # to compare the observables, one colour per observable (the same in all plots, and as in the --ef-vs-ip plots of
    # Histograms()): Data (Data DY - backgrounds) as filled circles, MC as open squares. The DY selections of the plots
    # per slice of Histograms.sh, all in one run:
    #   - no filter, no slice                     -> one plot, the observables on the x axis
    #   - no filter, the slices of each quantity of kin_filter (KIN_SLICES), one quantity at a time
    #                                             -> one plot per quantity, its slices on the x axis
    #   - the filters of the mZ analysis (both muons in the muon pT window, the dimuon mass window), no slice
    #   - the mZ filters and the slices (the mass slices clipped to the mass window, those outside of it skipped)
    # each once per dimuon pT cut of pt_cuts (None: no cut), except the dimuon pT slices (the cut would empty the slices
    # above it). The inclusive dimuon pT ranges of KIN_SLICES["pt"] (0-2, 0-4 GeV, overlapping the 1 GeV slices) are not
    # x-axis points: they are the plots without slice with --pt-cuts 2 4. No Ht points in the plots of the Ht slices.
    # sigma_eff as in SigmaEff(): sigma_eff / sigma_0 = sum_i w_i E_i / sum_i w_i E_i^2, w_i = pi (b_high^2 - b_low^2), E_i
    # the enhancement factor DY / MinBias in the impact parameter bin i, with the same b bins, quantile maps (Data DY and
    # Data MinBias with the Data MinBias map, MC DY, MC MinBias and the backgrounds with the MC MinBias map), weights
    # (nominal_weight) and background subtraction (each sample to xsec * lumi, before the normalisation). MinBias never
    # cut. Central values only, as SigmaEff() (no uncertainty).
    # Files, folders as SigmaEff() (e.g. MZFilters_RapidityBins), in sigma_eff/AllObservables:
    #   Plots_BasedOnWMassSelection/sigma_eff/AllObservables/<folder>/SigmaEff_AllObservables[_MZFilters][_<Quantity>Bins]_<pT cut><suffix>.pdf
    #   folder "NoFilter" (no filter, no slice), "<Quantity>Bins" (slices), "MZFilters" (mZ filters, no slice) or
    #   "MZFilters_<Quantity>Bins"; <pT cut> "NoZPtCut" or e.g. "4GeVZPtCut"
    # All histograms (all observables, selections and samples) filled in one event loop per sample (RunGraphs)
    skipped = ("PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality")
    observables = [v for v in dict.fromkeys(variables) if not v.startswith("DiMuon_") and v not in skipped]
    kin_filter = list(dict.fromkeys(kin_filter or []))
    if not observables:
        print("--all-observables: no observable compared to MinBias in --vars")
        return
    if not kin_filter:
        print("--all-observables: no --kin-filter, only the plots without slice")
    # legend and x-axis labels
    obs_labels = {
        "PFCands_Ht": r"$H_{T}$",
        "PFCands_InvariantMass": r"$m_{\mathrm{inv}}$",
        "nPFCands": r"$N^{\mathrm{charged}}_{\mathrm{PF}}$",
        "PFCands_Pt2sum": r"$\sum p_{T}^{2}$",
        "PFCands_P2sum": r"$\sum p^{2}$",
        "PFCands_Psum": r"$\sum p$",
    }

    b_bins = array.array("d", np.linspace(0, 1, 20))  # as SigmaEff()
    # area of each b bin in the impact parameter plane, the weight of the bin in sigma_eff
    b_areas = [np.pi * (b_bins[i + 1] ** 2 - b_bins[i] ** 2) for i in range(len(b_bins) - 1)]

    # quantile maps: built once per observable and sample (one C++ namespace each, the names of SigmaEff()), then the
    # IP columns of all observables defined on one chain per sample, without any cut
    mapped = []
    for var in observables:
        if BuildQuantile(df_MinBias_var, var, "MB") and BuildQuantile(df_MCMinBias_var, var, "MCMB"):
            mapped.append(var)
        else:
            print(f"--all-observables: no MinBias quantile map for {var}, left out")
    observables = mapped
    if not observables:
        return
    df_data, df_mc, df_mb, df_mcmb = df_SingleMuon_var, df_MCDYJets_var, df_MinBias_var, df_MCMinBias_var
    for var in observables:
        df_data = ApplyQuantileAndIP(df_data, var, "MB")
        df_mc = ApplyQuantileAndIP(df_mc, var, "MCMB")
        df_mb = ApplyQuantileAndIP(df_mb, var, "MB")
        df_mcmb = ApplyQuantileAndIP(df_mcmb, var, "MCMB")
    # backgrounds (BACKGROUNDS), subtracted from the DY data: {(background, sample): (dataframe with the IP columns, scale)}
    mc_scale_DY = MCScale(df_MCDYJets_var, "MCDY", XSEC_DY)
    df_bkg = {}
    for bkg_name, samples in BackgroundDataframes(mc_scale_DY, maxevents).items():
        for sample, (df, scale) in samples.items():
            for var in observables:
                df = ApplyQuantileAndIP(df, var, "MCMB")
            df_bkg[(bkg_name, sample)] = (df, scale)
    data_label = "(Data DY $-$ MC Bkg.)/MinBias" if df_bkg else "Data DY/MinBias"
    mc_label = "MC DY/MinBias"

    # ---- DY selections ----
    pt_cuts = list(dict.fromkeys(parse_pt_cuts(pt_cuts)))
    muon_pt_filter = " && ".join(f"{m}_pt0 > {MUON_PT_CUT[0]} && {m}_pt0 < {MUON_PT_CUT[1]}" for m in ["trigMuons", "nonTrigMuons"])
    mz_expr = f"({muon_pt_filter} && DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]})"
    pt_inclusive = [bounds for bounds in KIN_SLICES["pt"]
                    if any(other != bounds and bounds[0] <= other[0] and other[1] <= bounds[1] for other in KIN_SLICES["pt"])]
    selections = []  # {"mz", "kin", "bounds", "pt_cut", "expr"}; kin None: no slice
    for mz in (False, True):
        for kin in [None] + kin_filter:
            for bounds in ([None] if kin is None else [b for b in KIN_SLICES[kin] if not (kin == "pt" and b in pt_inclusive)]):
                if kin == "mass" and mz:
                    if bounds[1] <= MASS_WINDOW[0] or bounds[0] >= MASS_WINDOW[1]:
                        continue  # empty with the mass window
                    bounds = (max(bounds[0], MASS_WINDOW[0]), min(bounds[1], MASS_WINDOW[1]))  # the part inside of it
                for pt_cut in ([None] if kin == "pt" else pt_cuts):
                    parts = []
                    if mz:
                        parts.append(mz_expr)
                    if kin is not None:
                        parts.append(f"({KIN_EXPR[kin]} >= {bounds[0]} && {KIN_EXPR[kin]} < {bounds[1]})")
                    if pt_cut is not None:
                        parts.append(f"DiMuon_Pt < {pt_cut}")
                    selections.append({"mz": mz, "kin": kin, "bounds": bounds, "pt_cut": pt_cut, "expr": " && ".join(parts)})

    # ---- booking: MinBias once per observable; per selection the Data DY, MC DY and every background sample, each
    # filtered once and then booked for all observables ----
    def Weight(df):
        return ["nominal_weight"] if "nominal_weight" in df.GetColumnNames() else []
    weights = {"data": Weight(df_data), "mc": Weight(df_mc), "mb": Weight(df_mb), "mcmb": Weight(df_mcmb)}

    def Book(df, weight, sample, key, var):
        return df.Histo1D((f"h_SigmaEffAll_{sample}_{var}_{key}", "", len(b_bins) - 1, b_bins), f"{var}_b", *weight)

    minbias_booked = {var: (Book(df_mb, weights["mb"], "MinBias", "all", var), Book(df_mcmb, weights["mcmb"], "MCMinBias", "all", var))
                      for var in observables}
    booked = []  # per selection: {var: (Data, MC, [(scale, background)])}
    for i_sel, sel in enumerate(selections):
        expr = sel["expr"]
        df_data_sel = df_data.Filter(expr) if expr else df_data
        df_mc_sel = df_mc.Filter(expr) if expr else df_mc
        df_bkg_sel = [(sample, df.Filter(expr) if expr else df, scale) for (_, sample), (df, scale) in df_bkg.items()]
        booked.append({
            var: (Book(df_data_sel, weights["data"], "SingleMuon", i_sel, var), Book(df_mc_sel, weights["mc"], "MCDYJets", i_sel, var),
                  [(scale, Book(df, ["nominal_weight"], sample, i_sel, var)) for sample, df, scale in df_bkg_sel])
            for var in observables if not (sel["kin"] == "Ht" and var == "PFCands_Ht")
        })
    pointers = [ptr for pair in minbias_booked.values() for ptr in pair]
    pointers += [ptr for per_var in booked for p_data, p_mc, bkg in per_var.values() for ptr in [p_data, p_mc] + [p for _, p in bkg]]
    print(f"\n--all-observables: {len(observables)} observables, {len(selections)} DY selections (without and with the mZ "
          f"filters, dimuon pT cuts {pt_cuts}), one event loop per sample ({len(pointers)} histograms)...")
    ROOT.RDF.RunGraphs(pointers)

    # ---- sigma_eff ----
    def Normalise(h):
        # unit area (and divided by the bin width with binweight), as NormaliseHist() without its print for every histogram
        integral = h.Integral()
        if integral > 0:
            h.Scale(1.0 / integral, "width" if binweight else "")
        return integral > 0

    def SigmaEffValue(h_dy, h_mb):
        # sum_i w_i E_i / sum_i w_i E_i^2, E_i = DY / MinBias in the b bin i (0 where MinBias is empty, as TH1::Divide)
        normalization = integral = 0.0
        for i, area in enumerate(b_areas, start=1):
            mb = h_mb.GetBinContent(i)
            E = h_dy.GetBinContent(i) / mb if mb != 0 else 0.0
            normalization += area * E
            integral += area * E ** 2
        return normalization / integral if integral != 0 else None

    h_minbias = {}
    for var, (p_mb, p_mcmb) in minbias_booked.items():
        h_mb, h_mcmb = p_mb.GetValue(), p_mcmb.GetValue()
        if Normalise(h_mb) and Normalise(h_mcmb):
            h_minbias[var] = (h_mb, h_mcmb)

    sigma_eff = []  # per selection: {var: (Data, MC)}, None where there is no DY (left out of the plot)
    for sel, per_var in zip(selections, booked):
        values = {}
        background_share = None
        for var, (p_data, p_mc, bkg) in per_var.items():
            if var not in h_minbias:
                continue
            h_data, h_mc = p_data.GetValue(), p_mc.GetValue()
            data_yield = h_data.Integral()
            background_yield = 0.0
            for scale, p_bkg in bkg:
                h_bkg = p_bkg.GetValue()
                background_yield += scale * h_bkg.Integral()
                h_data.Add(h_bkg, -scale)  # to xsec * lumi; data and background errors in quadrature
            if background_share is None and data_yield > 0:
                background_share = background_yield / data_yield
            values[var] = (SigmaEffValue(h_data, h_minbias[var][0]) if Normalise(h_data) else None,
                           SigmaEffValue(h_mc, h_minbias[var][1]) if Normalise(h_mc) else None)
        sigma_eff.append(values)
        if background_share is not None and df_bkg:
            print(f"{sel['expr'] or 'no cut'}: subtracted backgrounds are {background_share * 100:.2f}% of the DY data")

    # ---- plots: one per filter option, quantity (or no slice) and dimuon pT cut ----
    colours = dict(zip(observables, SliceColours(len(observables))))
    plots = {}  # (mz, kin, pt_cut): [(bounds, {var: (Data, MC)})]
    for sel, values in zip(selections, sigma_eff):
        plots.setdefault((sel["mz"], sel["kin"], sel["pt_cut"]), []).append((sel["bounds"], values))

    for (mz, kin, pt_cut), points in plots.items():
        plot_obs = [var for var in observables if any(var in values for _, values in points)]
        all_values = [v for _, values in points for pair in values.values() for v in pair if v is not None and v > 0]
        if not all_values:
            print(f"--all-observables: no sigma_eff in the plot mZ filters {mz}, slices {kin}, dimuon pT cut {pt_cut}, left out")
            continue

        plt.figure(figsize=(10, 6))
        plt.grid(zorder=0)
        marker_size = 7
        if kin is None:
            # no slice: the observables on the x axis, Data left and MC right of each tick
            values = points[0][1]
            for i, var in enumerate(plot_obs):
                data, mc = values.get(var, (None, None))
                if data is not None and data > 0:
                    plt.plot(i - 0.12, data, 'o', color=colours[var], markersize=marker_size, zorder=3)
                if mc is not None and mc > 0:
                    plt.plot(i + 0.12, mc, 's', color=colours[var], markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, zorder=3)
            plt.xticks(range(len(plot_obs)), [obs_labels.get(var, var) for var in plot_obs], fontsize=18)
            plt.xlim(-0.6, len(plot_obs) - 0.4)
            plt.xlabel("Observable", fontsize=22)
            print(f"\nsigma_eff / sigma_0 without slice (mZ filters {mz}, dimuon pT cut {pt_cut}):")
            for var in plot_obs:
                print(f"  {var}: Data {values.get(var, (None, None))[0]}, MC {values.get(var, (None, None))[1]}")
        else:
            # slices on the x axis, one series per observable, shifted a little in x (at most 60% of the bin width) so that
            # the points do not hide each other
            x_bins = [bounds for bounds, _ in points]
            shift_step = min(0.1, 0.6 / max(len(plot_obs) - 1, 1))
            for i, var in enumerate(plot_obs):
                shift = (i - (len(plot_obs) - 1) / 2) * shift_step
                for index, style in [(0, dict(marker='o')), (1, dict(marker='s', markerfacecolor='none', markeredgewidth=1.5))]:
                    xy = [(0.5 * (low + high) + shift * (high - low), values[var][index]) for (low, high), values in points
                          if var in values and values[var][index] is not None and values[var][index] > 0]
                    if xy:
                        plt.plot(*zip(*xy), linestyle='none', color=colours[var], markersize=marker_size, zorder=3, **style)
                print(f"\nsigma_eff / sigma_0 of {var} in the {kin} slices {x_bins} (mZ filters {mz}, dimuon pT cut {pt_cut}):\n"
                      f"  Data {[values.get(var, (None, None))[0] for _, values in points]}\n"
                      f"  MC   {[values.get(var, (None, None))[1] for _, values in points]}")
            symbol, unit = KIN_LABEL_MPL[kin]
            plt.xlabel(f"${symbol}$" + (f" [{unit.strip()}]" if unit else ""), fontsize=22)
            plt.xticks(sorted({edge for bounds in x_bins for edge in bounds}))
            plt.xlim(x_bins[0][0], x_bins[-1][1])

        plt.ylabel(r'$\frac{\sigma_{\mathrm{eff}}}{\sigma_{0}}$', fontsize=26)
        plt.yscale('log')
        plt.ylim(min(all_values) * 0.9, max(all_values) * 1.15)
        plt.grid(which='both', axis='y', zorder=0, alpha=0.5)
        plt.tick_params(axis='both', which='both', left=True, labelsize=14, length=6, width=0.8, direction='in')

        # legend outside of the axes on the right: the DY selection (title), the observables (their colour), the marker
        # shapes of Data and MC in gray
        cut_lines = ["DY selection:"]
        if mz:
            cut_lines += [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                          fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]
        else:
            cut_lines.append(r"No cut on $p^{\mu}_{\mathrm{T}}$")
            if kin != "mass":
                cut_lines.append(r"No cut on $m_{\mu\mu}$")
        if pt_cut is not None:
            cut_lines.append(fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut:g}$ GeV")
        elif kin != "pt":
            cut_lines.append(r"No cut on $p^{\mu\mu}_{\mathrm{T}}$")
        handles = [mlines.Line2D([], [], linestyle='none', marker='o', color=colours[var], markersize=marker_size, label=obs_labels.get(var, var))
                   for var in plot_obs]
        handles += [mlines.Line2D([], [], linestyle='none', marker='o', color='0.5', markersize=marker_size, label=data_label),
                    mlines.Line2D([], [], linestyle='none', marker='s', color='0.5', markersize=marker_size, markerfacecolor='none',
                                  markeredgewidth=1.5, label=mc_label)]
        if kin == "Ht" and "PFCands_Ht" in observables:
            handles.append(mlines.Line2D([], [], linestyle='none', label=r"(no $H_{T}$: sliced in $H_{T}$)"))
        legend = plt.legend(handles=handles, title="\n".join(cut_lines), fontsize=14, loc='upper left', bbox_to_anchor=(1.01, 1),
                            borderaxespad=0, frameon=True, alignment="left", handletextpad=0.1, handlelength=1.3, title_fontsize=12)
        legend.set_in_layout(False)
        plt.tight_layout()

        # folders as SigmaEff(): "MZFilters" with the mZ filters, "<Quantity>Bins" with slices, "NoFilter" without both
        tags = (["MZFilters"] if mz else []) + ([f"{kin.capitalize()}Bins"] if kin else [])
        folder = "_".join(tags) or "NoFilter"
        zpt_tag = f"{pt_cut:g}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
        path = f"Plots_BasedOnWMassSelection/sigma_eff/AllObservables/{folder}"
        os.makedirs(path, exist_ok=True)
        output_name = f"{path}/{'_'.join(['SigmaEff_AllObservables'] + tags + [zpt_tag])}{out_suffix}.pdf"
        plt.savefig(output_name, bbox_inches="tight", bbox_extra_artists=[legend])
        print(f"Saved plot: {output_name}")
        plt.close()




# ----------------------------------------------------------------------------------------------------------------------
# SigmaEffNew(): the plots of SigmaEff() and SigmaEffAllObservables() (all of SigmaEff.sh) in one job, reading the input
# files far less often. Helpers first: their code is part of the key of the cache below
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


def SigmaEffNew(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, pt_cuts, out_suffix, binweight,
                x_axes=("mass", "rapidity", "pt"), second_slices=(None, "mass", "rapidity", "pt"), kin_filter=(),
                kinds=("perobservable", "allobservables", "localperobservable", "localallobservables"), maxevents=None, use_cache=True):
    # --mode sigmaeffnew: the plots of SigmaEff.sh in one job, with the same contents and file names:
    #   "perobservable":  those of SigmaEff(), one plot per observable, for every x axis of x_axes (--mass-rapidity) and
    #                     second slices of second_slices (--second-slice, None: none; skipped if equal to the x axis), one
    #                     plot per dimuon pT cut (none with the dimuon pT slices); always the mZ filters
    #   "allobservables": those of SigmaEffAllObservables() (--all-observables), all observables on one plot, without and
    #                     with the mZ filters, without slice and with the slices of each quantity of kin_filter
    # and against the impact parameter b, the local sigma_eff(b) / sigma_0 = 1 / E(b): E(b) the enhancement factor DY /
    # MinBias in the b bin, the one summed into sigma_eff (sigma_eff / sigma_0 = sum w E / sum w E^2, the DY-weighted harmonic
    # mean of the local values). The effective cross section of the DY events at that b: the probability of a second hard
    # scattering B in them is sigma_B / sigma_eff(b). Data (filled circles, solid lines) and MC (open squares, dashed lines)
    # on one plot, Data / MC below. Bins with fewer than 10 DY events left out:
    #   "localperobservable":  one plot per observable, quantity of x_axes (dimuon mass, |rapidity|, pT; the slices of
    #                     "perobservable") and dimuon pT cut (none with the pT slices); one curve per slice and the inclusive
    #                     one (black); always the mZ filters
    #   "localallobservables": all observables on one plot (one curve each), one plot per DY selection of "allobservables":
    #                     without / with the mZ filters, no slice and each slice of the quantities of kin_filter, each dimuon
    #                     pT cut (none with the pT slices)
    # The same sigma_eff (b bins, quantile maps, nominal_weight, background subtraction, normalisation), but the input files
    # are read far less often (SigmaEff.sh: 10 jobs, each reading the MinBias samples 2-4 times per observable and the DY
    # samples once per observable and dimuon pT cut):
    #   1. the quantile maps of all observables from one pass over each MinBias sample, kept with the MinBias b histograms
    #      in QuantileMapCache/ (one JSON file per observable, remade when the MinBias files, the binning, --maxevents or
    #      the code that makes them change; use_cache=False, --no-quantile-cache, remakes them): later runs do not read the
    #      MinBias samples at all
    #   2. every DY selection of all plots (each once, also when several plots use it) for all observables in one pass over
    #      each DY sample (Data, MC, backgrounds): each event gets the list of the selections it passes (a C++ function), one
    #      TH2D (b bin x selection) per sample and observable
    #   First run: 2 passes over the MinBias samples (the maps, then their b histograms with the DY pass), 1 over the DY
    #   samples; with the cache 1 over the DY samples only.
    # Differences to SigmaEff(): no point where no DY is left (sum <= 0 after the background subtraction, where SigmaEff()
    # plots an unnormalised value), and the dimuon pT cuts are not rounded to integers.
    t_start = time.time()
    skipped = ("PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality")
    observables = [v for v in dict.fromkeys(variables) if not v.startswith("DiMuon_") and v not in skipped]
    x_axes = list(dict.fromkeys(x_axes or []))
    second_slices = list(dict.fromkeys(second_slices or [None]))
    kin_filter = list(dict.fromkeys(kin_filter or []))
    kinds = set(kinds or [])
    for value in x_axes + [s for s in second_slices if s is not None]:
        if value not in ("mass", "rapidity", "pt"):
            raise ValueError(f"SigmaEffNew: the x axes and second slices are 'mass', 'rapidity' or 'pt', not {value!r}")
    if not observables:
        print("SigmaEffNew: no observable compared to MinBias in --vars")
        return
    if kinds & {"allobservables", "localallobservables"} and not kin_filter:
        print("SigmaEffNew: no --kin-filter, the plots of all observables only without slice")

    # ---- slices of the plots per observable, as SigmaEff(): [low, high[; "expr" only for the printout ----
    SLICES = {
        "mass": {"bins": [(60, 70), (70, 86), (86, 96), (96, 110), (110, 120)], "expr": "DiMuon_Mass", "tag": "Mass",
                 "label": r"m_{\mu\mu}", "unit": " GeV"},
        "rapidity": {"bins": [(0, 0.5), (0.5, 1), (1, 1.5), (1.5, 2), (2, 2.4)], "expr": "abs(DiMuon_Rapidity)", "tag": "Rapidity",
                     "label": r"|y_{\mu\mu}|", "unit": ""},
        "pt": {"bins": [(0, 2), (0, 4)] + [(i, i + 1) for i in range(20)], "expr": "DiMuon_Pt", "tag": "Pt",
               "label": r"p^{\mu\mu}_{\mathrm{T}}", "unit": " GeV"},
    }

    def Inclusive(bins):
        # the slices that contain other slices (dimuon pT 0-2, 0-4 GeV)
        return [b for b in bins if any(o != b and b[0] <= o[0] and o[1] <= b[1] for o in bins)]

    def SliceFilter(kind, bounds):
        return f"{SLICES[kind]['expr']} >= {bounds[0]} && {SLICES[kind]['expr']} < {bounds[1]}"

    def SliceLabel(kind, bounds):
        low, high = bounds
        cut = fr"{SLICES[kind]['label']} < {high}" if low == 0 else fr"{low} \leq {SLICES[kind]['label']} < {high}"
        return f"${cut}${SLICES[kind]['unit']}"

    # ---- DY selections: (mZ filters, ((quantity, low, high), ...) sorted, dimuon pT cut), each once ----
    pt_cut_list = list(dict.fromkeys(parse_pt_cuts(pt_cuts)))
    selections = []  # keys
    sel_index = {}   # key: index in selections

    def Selection(mz, cuts, pt_cut):
        key = (mz, tuple(sorted(cuts)), pt_cut)
        if key not in sel_index:
            sel_index[key] = len(selections)
            selections.append(key)
        return sel_index[key]

    per_obs_plots = []  # plots per observable: x axis, second slices, pT cut, slices, {(series index, x index): selection}
    if "perobservable" in kinds:
        pt_inclusive = Inclusive(SLICES["pt"]["bins"])
        for x_axis in x_axes:
            for second in second_slices:
                if second == x_axis:
                    continue
                # x axis: the slices of x_axis (for pT without the inclusive ranges, which follow as horizontal lines when
                # there are no second slices); series: the inclusive one, then one per second slice
                x_bins = [b for b in SLICES[x_axis]["bins"] if not (x_axis == "pt" and b in pt_inclusive)]
                x_slices = x_bins + (pt_inclusive if x_axis == "pt" and second is None else [])
                series_slices = [None] + SLICES[second]["bins"] if second else [None]
                for pt_cut in ([None] if "pt" in (x_axis, second) else pt_cut_list):
                    sel = {}
                    for s_idx, s_bounds in enumerate(series_slices):
                        for x_idx, x_bounds in enumerate(x_slices):
                            cuts = [(x_axis, *x_bounds)] + ([(second, *s_bounds)] if s_bounds is not None else [])
                            sel[(s_idx, x_idx)] = Selection(True, cuts, pt_cut)
                    per_obs_plots.append({"x_axis": x_axis, "second": second, "pt_cut": pt_cut, "x_bins": x_bins,
                                          "x_slices": x_slices, "series_slices": series_slices, "sel": sel})

    def AllObservablesSelections():
        # the DY selections of the plots of all observables, as SigmaEffAllObservables(): (mz, quantity, bounds, pT cut)
        pt_inclusive_kin = Inclusive(KIN_SLICES["pt"])
        for mz in (False, True):
            for kin in [None] + kin_filter:
                for bounds in ([None] if kin is None else [b for b in KIN_SLICES[kin] if not (kin == "pt" and b in pt_inclusive_kin)]):
                    if kin == "mass" and mz:
                        if bounds[1] <= MASS_WINDOW[0] or bounds[0] >= MASS_WINDOW[1]:
                            continue  # empty with the mass window
                        bounds = (max(bounds[0], MASS_WINDOW[0]), min(bounds[1], MASS_WINDOW[1]))  # the part inside of it
                    for pt_cut in ([None] if kin == "pt" else pt_cut_list):
                        yield mz, kin, bounds, pt_cut

    all_obs_plots = {}  # plots of all observables, as SigmaEffAllObservables(): (mz, quantity, pT cut): [(bounds, selection)]
    if "allobservables" in kinds:
        for mz, kin, bounds, pt_cut in AllObservablesSelections():
            index = Selection(mz, [(kin, *bounds)] if kin is not None else [], pt_cut)
            all_obs_plots.setdefault((mz, kin, pt_cut), []).append((bounds, index))

    # local sigma_eff against b. Per observable: quantity, pT cut, curves [(slice bounds, None: inclusive; selection)]
    local_per_obs_plots = []
    if "localperobservable" in kinds:
        pt_inclusive = Inclusive(SLICES["pt"]["bins"])
        for quantity in x_axes:
            bins = [b for b in SLICES[quantity]["bins"] if not (quantity == "pt" and b in pt_inclusive)]
            for pt_cut in ([None] if quantity == "pt" else pt_cut_list):
                curves = [(None, Selection(True, [], pt_cut))] + [(b, Selection(True, [(quantity, *b)], pt_cut)) for b in bins]
                local_per_obs_plots.append({"quantity": quantity, "pt_cut": pt_cut, "curves": curves})
    # all observables: (mz, quantity, bounds, pT cut, selection), one plot each
    local_all_obs_plots = []
    if "localallobservables" in kinds:
        for mz, kin, bounds, pt_cut in AllObservablesSelections():
            local_all_obs_plots.append((mz, kin, bounds, pt_cut, Selection(mz, [(kin, *bounds)] if kin is not None else [], pt_cut)))

    n_sel = len(selections)
    if n_sel == 0:
        print("SigmaEffNew: nothing to plot (check --x-axes, --second-slices, --sigmaeff-plots)")
        return

    def Describe(key):
        mz, cuts, pt_cut = key
        parts = (["mZ filters"] if mz else []) + [f"{low} <= {q} < {high}" for q, low, high in cuts]
        parts += [f"pT(mumu) < {pt_cut:g}"] if pt_cut is not None else []
        return ", ".join(parts) or "no cut"

    # C++ function: indices of the selections the event passes. mz: both muons in the muon pT window and the dimuon mass
    # window (the filters of the mZ analysis, as in SigmaEff()); slices [low, high[; the dimuon pT cut pT < cut
    PARAM = {"mass": "mass", "rapidity": "absy", "pt": "pt", "Ht": "ht"}

    def Condition(key):
        mz, cuts, pt_cut = key
        parts = (["mz"] if mz else []) + [f"{PARAM[q]} >= {low} && {PARAM[q]} < {high}" for q, low, high in cuts]
        parts += [f"pt < {pt_cut}"] if pt_cut is not None else []
        return " && ".join(parts) or "true"

    body = "\n".join(f"    if ({Condition(key)}) s.push_back({i});" for i, key in enumerate(selections))
    sel_function = f"SigmaEffNewSelections_{hashlib.sha1(body.encode()).hexdigest()[:12]}"
    if not hasattr(ROOT, sel_function):
        ROOT.gInterpreter.Declare(f"ROOT::RVecD {sel_function}(bool mz, double mass, double absy, double pt, double ht)\n"
                                  f"{{\n    ROOT::RVecD s;\n{body}\n    return s;\n}}")
    muon_pt_filter = " && ".join(f"{m}_pt0 > {MUON_PT_CUT[0]} && {m}_pt0 < {MUON_PT_CUT[1]}" for m in ["trigMuons", "nonTrigMuons"])
    mz_expr = f"{muon_pt_filter} && DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]}"

    # ---- quantile maps and MinBias b histograms: from the cache, the others from one pass over each MinBias sample ----
    b_bins = array.array("d", np.linspace(0, 1, 20))  # as SigmaEff()
    n_b = len(b_bins) - 1
    minbias_dfs = {"MinBias": df_MinBias_var, "MCMinBias": df_MCMinBias_var}
    cache_keys = {var: SigmaEffNewCacheKey(var, b_bins, maxevents) for var in observables}
    maps, minbias_hists = {}, {}  # var: {sample: (edges, cdf)}, var: {sample: b histogram contents}
    for var, key in cache_keys.items():
        path = SigmaEffNewCachePath(key) if key is not None else None
        if not (use_cache and path and os.path.exists(path)):
            continue
        try:
            with open(path) as f:
                cached = json.load(f)
        except (OSError, ValueError) as error:
            print(f"SigmaEffNew: cannot read {path} ({error}), remade")
            continue
        if cached.get("key") == key and all(len(cached["b_hist"][name]) == n_b for name in minbias_dfs):
            maps[var] = {name: tuple(cached["maps"][name]) for name in minbias_dfs}
            minbias_hists[var] = {name: np.array(cached["b_hist"][name], dtype=float) for name in minbias_dfs}
            print(f"SigmaEffNew: quantile maps and MinBias histograms of {var} from {path}")
    missing = [var for var in observables if var not in maps]
    if missing:
        print(f"SigmaEffNew: quantile maps of {missing}: one pass over each MinBias sample...")
        quantile_ptrs = {(name, var): MakeHist(df, var, "", "", BINNING[var], f"h_SigmaEffNew_{name}_{var}_quantile")
                         for name, df in minbias_dfs.items() for var in missing}
        ROOT.RDF.RunGraphs(list(quantile_ptrs.values()))
        for var in missing:
            var_maps = {name: SigmaEffNewQuantileMap(quantile_ptrs[(name, var)].GetValue()) for name in minbias_dfs}
            if all(m is not None for m in var_maps.values()):
                maps[var] = var_maps
            else:
                print(f"SigmaEffNew: empty MinBias histogram of {var}, left out")
    observables = [var for var in observables if var in maps]
    if not observables:
        return
    for var in observables:
        for name, (edges, cdf) in maps[var].items():
            SigmaEffNewDeclareMap(var, SIGMAEFFNEW_MAPS[name], edges, cdf)
    t_maps = time.time()

    # ---- booking: the MinBias b histograms not in the cache, and per DY sample one TH2D (b bin x selection) per observable ----
    to_fill = [var for var in observables if var not in minbias_hists]
    minbias_ptrs = {name: SigmaEffNewBookMinBias(df, to_fill, SIGMAEFFNEW_MAPS[name], b_bins) for name, df in minbias_dfs.items()} if to_fill else {}

    def BookDY(df, map_name, name):
        for var in observables:
            df = ApplyQuantileAndIP(df, var, map_name)
        weight = "double(nominal_weight)" if "nominal_weight" in df.GetColumnNames() else "1.0"
        df = (df.Define("SEN_mz", mz_expr)
                .Define("SEN_sel", f"{sel_function}(SEN_mz, DiMuon_Mass, std::abs(DiMuon_Rapidity), DiMuon_Pt, PFSelection_PFCands_Ht)")
                .Filter("!SEN_sel.empty()", "in a DY selection")
                .Define("SEN_w", f"ROOT::RVecD(SEN_sel.size(), {weight})"))
        booked = {}
        for var in observables:
            df = df.Define(f"SEN_b_{var}", f"ROOT::RVecD(SEN_sel.size(), {var}_b)")
            booked[var] = df.Histo2D(ROOT.RDF.TH2DModel(f"h_SigmaEffNew_{name}_{var}", "", n_b, b_bins, n_sel, -0.5, n_sel - 0.5),
                                     f"SEN_b_{var}", "SEN_sel", "SEN_w")
        return booked

    # backgrounds (BACKGROUNDS), subtracted from the DY data, each to xsec * lumi, in the order of SigmaEff()
    backgrounds = [(sample, df, scale) for samples in BackgroundDataframes(MCScale(df_MCDYJets_var, "MCDY", XSEC_DY), maxevents).values()
                   for sample, (df, scale) in samples.items()]
    data_label = "(Data DY $-$ MC Bkg.)/MinBias" if backgrounds else "Data DY/MinBias"
    mc_label = "MC DY/MinBias"
    dy_ptrs = {"SingleMuon": BookDY(df_SingleMuon_var, SIGMAEFFNEW_MAPS["MinBias"], "SingleMuon"),
               "MCDYJets": BookDY(df_MCDYJets_var, SIGMAEFFNEW_MAPS["MCMinBias"], "MCDYJets")}
    for sample, df, _ in backgrounds:
        dy_ptrs[sample] = BookDY(df, SIGMAEFFNEW_MAPS["MCMinBias"], sample)
    pointers = [p for ptrs in minbias_ptrs.values() for p in ptrs.values()] + [p for ptrs in dy_ptrs.values() for p in ptrs.values()]
    print(f"\nSigmaEffNew: {len(observables)} observables, {n_sel} DY selections ({len(per_obs_plots)} plots per observable, "
          f"{len(all_obs_plots)} plots of all observables; against b: {len(local_per_obs_plots)} per observable, "
          f"{len(local_all_obs_plots)} of all observables), one pass over {len(dy_ptrs)} DY samples"
          + (f" and the MinBias samples ({to_fill})" if to_fill else ", MinBias from the cache") + f": {len(pointers)} histograms...")
    ROOT.RDF.RunGraphs(pointers)
    t_loop = time.time()

    def Contents(h):
        # bin contents without under- / overflow: [b bin] for a TH1, [b bin, selection] for a TH2
        size = h.GetSize()
        content = h.GetArray()
        content.reshape((size,))
        content = np.array(content, copy=True)
        if h.GetDimension() == 2:
            return content.reshape((h.GetNbinsY() + 2, h.GetNbinsX() + 2))[1:-1, 1:-1].T
        return content[1:-1]

    # MinBias b histograms filled now: kept in the cache
    for var in to_fill:
        minbias_hists[var] = {name: Contents(minbias_ptrs[name][var].GetValue()) for name in minbias_dfs}
        key = cache_keys[var]
        if key is None:
            continue
        path = SigmaEffNewCachePath(key)
        os.makedirs(SIGMAEFFNEW_CACHE_DIR, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump({"key": key, "maps": {name: list(maps[var][name]) for name in minbias_dfs},
                       "b_hist": {name: minbias_hists[var][name].tolist() for name in minbias_dfs}}, f)
        os.replace(tmp, path)  # complete files only, also with several jobs at once
        print(f"SigmaEffNew: quantile maps and MinBias histograms of {var} saved in {path}")

    # ---- sigma_eff of every selection ----
    b_edges = np.array(b_bins)
    widths = np.diff(b_edges)
    areas = np.pi * (b_edges[1:] ** 2 - b_edges[:-1] ** 2)  # weight of each b bin: its area in the impact parameter plane

    def Enhancement(dy, mb):
        # E = DY / MinBias per b bin and selection (column of dy), as SigmaEff(): DY and MinBias normalised to unit area (and
        # divided by the bin width with binweight, which cancels), 0 where MinBias is empty (as TH1::Divide). And the DY sum
        # per selection
        scale = widths if binweight else np.ones_like(widths)
        mb_norm = (mb / mb.sum() / scale)[:, None]
        total = dy.sum(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            E = np.where(mb_norm != 0, (dy / total / scale[:, None]) / mb_norm, 0.0)
        return E, total

    def SigmaEffValues(dy, mb):
        # sigma_eff / sigma_0 for each selection, as SigmaEff(): sum_i w_i E_i / sum_i w_i E_i^2. NaN without DY (sum <= 0)
        # or with E = 0 in all bins
        E, total = Enhancement(dy, mb)
        with np.errstate(divide="ignore", invalid="ignore"):
            numerator, denominator = areas @ E, areas @ E ** 2
            return np.where((total > 0) & (denominator != 0), numerator / denominator, np.nan)

    LOCAL_MIN_DY = 10

    def LocalSigmaEff(dy, mb):
        # local sigma_eff(b) / sigma_0 = 1 / E(b) per b bin and selection [b bin, selection]. NaN where E <= 0, without DY
        # (sum <= 0), or with fewer than LOCAL_MIN_DY DY events in the b bin (sum of the weights, for the data after the
        # background subtraction): 1/E of a nearly empty bin is noise
        E, total = Enhancement(dy, mb)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where((E > 0) & (total > 0)[None, :] & (dy >= LOCAL_MIN_DY), 1.0 / E, np.nan)

    local = {}  # var: (Data [b bin, selection], MC [b bin, selection])

    sigma = {}  # var: (Data [selection], MC [selection])
    background_share = None
    for var in observables:
        if not all(minbias_hists[var][name].sum() > 0 for name in minbias_dfs):
            print(f"SigmaEffNew: empty MinBias b histogram of {var}, left out")
            continue
        data = Contents(dy_ptrs["SingleMuon"][var].GetValue())
        data_yield = data.sum(axis=0)
        background_yield = np.zeros(n_sel)
        for sample, _, scale in backgrounds:
            h_bkg = Contents(dy_ptrs[sample][var].GetValue()) * scale  # to xsec * lumi, as h_bkg.Scale(scale) in SigmaEff()
            background_yield += h_bkg.sum(axis=0)
            data = data - h_bkg
        if background_share is None:
            with np.errstate(divide="ignore", invalid="ignore"):
                background_share = background_yield / data_yield
        mc = Contents(dy_ptrs["MCDYJets"][var].GetValue())
        sigma[var] = (SigmaEffValues(data, minbias_hists[var]["MinBias"]), SigmaEffValues(mc, minbias_hists[var]["MCMinBias"]))
        if local_per_obs_plots or local_all_obs_plots:
            local[var] = (LocalSigmaEff(data, minbias_hists[var]["MinBias"]), LocalSigmaEff(mc, minbias_hists[var]["MCMinBias"]))
    if backgrounds and background_share is not None:
        print("\nSubtracted backgrounds, in % of the DY data, per selection:")
        for key, share in zip(selections, background_share):
            print(f"  {Describe(key)}: {share * 100:.2f}%")

    def DataOverMC(data, mc):
        # Data / MC of sigma_eff per point, NaN where one of them is not defined or not > 0
        data, mc = np.array(data, dtype=float), np.array(mc, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(np.isfinite(data) & np.isfinite(mc) & (data > 0) & (mc > 0), data / mc, np.nan)

    def RatioPad(ax_r, ratios, x_label):
        # the Data / MC pad below a sigma_eff plot against a kinematic quantity: y range around 1 (at most 0 to 3, points
        # above are cut off, as in the local sigma_eff plots), the x label of the plot
        ratios = [r for r in ratios if np.isfinite(r)]
        ax_r.axhline(1.0, color="grey", linewidth=1.0, zorder=1)
        if ratios:
            low, high = min(min(ratios), 1.0), max(max(ratios), 1.0)
            pad = 0.1 * (high - low) or 0.1
            ax_r.set_ylim(max(0.0, low - pad), min(high + pad, 3.0))
        ax_r.set_ylabel("Data / MC", fontsize=14)
        ax_r.set_xlabel(x_label, fontsize=22)
        ax_r.grid(which="both", alpha=0.5, zorder=0)
        ax_r.tick_params(axis="both", which="both", labelsize=14, length=6, width=0.8, direction="in")

    # ---- plots per observable, as SigmaEff(), with Data / MC below ----
    for var in observables:
        if var not in sigma:
            continue
        data_values, mc_values = sigma[var]
        var_name = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")  # as in Histograms()
        for plot in per_obs_plots:
            x_axis, second_slice, pt_cut = plot["x_axis"], plot["second"], plot["pt_cut"]
            x_bins, x_slices, series_slices = plot["x_bins"], plot["x_slices"], plot["series_slices"]
            sigma_eff = {pos: (float(data_values[i]), float(mc_values[i])) for pos, i in plot["sel"].items()}

            print(f"\n{var}, x axis {x_axis}, second slices {second_slice}, dimuon pT cut {pt_cut}:")
            for s_idx, s_bounds in enumerate(series_slices):
                series_tag = f" ({SliceFilter(second_slice, s_bounds)})" if s_bounds is not None else (" (inclusive)" if second_slice else "")
                print(f"Sigma_eff values for Data{series_tag}: {[sigma_eff[(s_idx, x_idx)][0] for x_idx in range(len(x_slices))]}")
                print(f"Sigma_eff values for MC{series_tag}: {[sigma_eff[(s_idx, x_idx)][1] for x_idx in range(len(x_slices))]}")
            positive = [v for pair in sigma_eff.values() for v in pair if np.isfinite(v) and v > 0]
            if not positive:
                print(f"SigmaEffNew: no positive sigma_eff of {var} (x axis {x_axis}, second slices {second_slice}, pT cut {pt_cut}), no plot")
                continue

            x_centers = [0.5 * (low + high) for low, high in x_bins]
            x_edges = sorted({edge for bounds in x_bins for edge in bounds})
            # sigma_eff above, Data / MC of every series below (filled circles in the colour of the series; black without
            # second slices, the inclusive pT ranges as horizontal lines in their line style)
            fig, (ax, ax_r) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
            plt.sca(ax)
            plt.grid(zorder=0)
            ratios = []
            if second_slice is None:
                data_series = [sigma_eff[(0, x_idx)][0] for x_idx in range(len(x_slices))]
                mc_series = [sigma_eff[(0, x_idx)][1] for x_idx in range(len(x_slices))]
                n_slices = len(x_bins)
                plt.plot(x_centers, data_series[:n_slices], 'o', label=data_label, color='blue', zorder=3)
                plt.plot(x_centers, mc_series[:n_slices], 'o', label=mc_label, color='red', zorder=3)
                # pT slices: the values after them are the inclusive pT ranges, horizontal lines
                for (low, high), data_incl, mc_incl, linestyle in zip(x_slices[n_slices:], data_series[n_slices:], mc_series[n_slices:], ['--', ':', '-.']):
                    if np.isfinite(data_incl):
                        plt.axhline(data_incl, color='blue', linestyle=linestyle, linewidth=1.5, label=fr'Data, $p^{{\mu\mu}}_{{\mathrm{{T}}}} < {high}$ GeV', zorder=2)
                    if np.isfinite(mc_incl):
                        plt.axhline(mc_incl, color='red', linestyle=linestyle, linewidth=1.5, label=fr'MC, $p^{{\mu\mu}}_{{\mathrm{{T}}}} < {high}$ GeV', zorder=2)
                ratio = DataOverMC(data_series[:n_slices], mc_series[:n_slices])
                ax_r.plot(x_centers, ratio, 'o', color='black', zorder=3)
                ratios += list(ratio)
                for data_incl, mc_incl, linestyle in zip(data_series[n_slices:], mc_series[n_slices:], ['--', ':', '-.']):
                    ratio_incl = DataOverMC([data_incl], [mc_incl])[0]
                    if np.isfinite(ratio_incl):
                        ax_r.axhline(ratio_incl, color='black', linestyle=linestyle, linewidth=1.5, zorder=2)
                        ratios.append(ratio_incl)
            else:
                # the inclusive series in black, one colour per second slice; Data filled circles, MC open squares, each
                # series shifted a little in x
                n_second = len(series_slices) - 1
                series_colours = ["black"] + SliceColours(n_second)
                shift_step = min(0.045, 0.7 / (len(series_slices) - 1))
                marker_size = 7 if len(series_slices) <= 10 else 5
                for s_idx, (s_bounds, colour) in enumerate(zip(series_slices, series_colours)):
                    shift = (s_idx - (len(series_slices) - 1) / 2) * shift_step
                    x_series = [centre + shift * (high - low) for centre, (low, high) in zip(x_centers, x_bins)]
                    series_label = SliceLabel(second_slice, s_bounds) if s_bounds is not None else f"Inclusive ${SLICES[second_slice]['label']}$"
                    plt.plot(x_series, [sigma_eff[(s_idx, x_idx)][0] for x_idx in range(len(x_bins))], 'o', color=colour,
                             markersize=marker_size, label=series_label, zorder=3)
                    plt.plot(x_series, [sigma_eff[(s_idx, x_idx)][1] for x_idx in range(len(x_bins))], 's', color=colour,
                             markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, zorder=3)
                    ratio = DataOverMC([sigma_eff[(s_idx, x_idx)][0] for x_idx in range(len(x_bins))],
                                       [sigma_eff[(s_idx, x_idx)][1] for x_idx in range(len(x_bins))])
                    ax_r.plot(x_series, ratio, 'o', color=colour, markersize=max(marker_size - 2, 4), zorder=3)
                    ratios += list(ratio)
                plt.plot([], [], 'o', color='0.5', markersize=marker_size, label=data_label)
                plt.plot([], [], 's', color='0.5', markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, label=mc_label)

            RatioPad(ax_r, ratios, f"${SLICES[x_axis]['label']}$" + (" [GeV]" if SLICES[x_axis]["unit"] else ""))
            ax_r.set_xticks(x_edges)
            ax.tick_params(axis='x', labelbottom=False)
            plt.ylabel(fr'$\frac{{\sigma_{{\mathrm{{eff}}}}}}{{\sigma_{{0}}}}$', fontsize=26)
            plt.yscale('log')
            plt.ylim(min(positive) * 0.95, max(positive) * 1.2)
            plt.grid(which='both', axis='y', zorder=0, alpha=0.5)
            plt.tick_params(axis='both', which='both', left=True, labelsize=14, length=6, width=0.8, direction='in')
            # cuts on the DY: the mZ analysis filters, the dimuon pT cut ("No cut on ..." without it, nothing when sliced)
            ptll_line = fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut:g}$ GeV" if pt_cut is not None else r"No cut on $p^{\mu\mu}_{\mathrm{T}}$"
            cut_lines = [
                VARIABLESFORPYTHON[var],
                fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV",
            ]
            if pt_cut is not None or "pt" not in (x_axis, second_slice):
                cut_lines.append(ptll_line)
            many_series = len(series_slices) > 10
            legend = plt.legend(title="\n".join(cut_lines), fontsize=11 if many_series else 14, ncol=2 if many_series else 1, loc='upper left',
                                bbox_to_anchor=(1.01, 1), borderaxespad=0, frameon=True, alignment="left", handletextpad=0.1, handlelength=1.3,
                                title_fontsize=12)
            legend.set_in_layout(False)
            fig.tight_layout()
            fig.subplots_adjust(hspace=0.06)  # the ratio pad right below the plot

            # file names as SigmaEff(): sigma_eff/<observable>/MZFilters_<X>Bins/<observable>_SigmaEff_MZFilters_<X>Bins[_<S>Slices]_<pT cut><suffix>.pdf
            zpt_tag = f"{pt_cut:g}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
            folder_tag = f"MZFilters_{SLICES[x_axis]['tag']}Bins"
            file_tag = folder_tag + (f"_{SLICES[second_slice]['tag']}Slices" if second_slice else "")
            path = f"Plots_BasedOnWMassSelection/sigma_eff/{var_name}/{folder_tag}"
            os.makedirs(path, exist_ok=True)
            output_name = f"{path}/{var_name}_SigmaEff_{file_tag}_{zpt_tag}{out_suffix}.pdf"
            plt.savefig(output_name, bbox_inches="tight", bbox_extra_artists=[legend])
            print(f"Saved plot: {output_name}")
            plt.close()

    # ---- plots of all observables, as SigmaEffAllObservables() ----
    obs_labels = {
        "PFCands_Ht": r"$H_{T}$",
        "PFCands_InvariantMass": r"$m_{\mathrm{inv}}$",
        "nPFCands": r"$N^{\mathrm{charged}}_{\mathrm{PF}}$",
        "PFCands_Pt2sum": r"$\sum p_{T}^{2}$",
        "PFCands_P2sum": r"$\sum p^{2}$",
        "PFCands_Psum": r"$\sum p$",
    }
    plotted = [var for var in observables if var in sigma]
    colours = dict(zip(plotted, SliceColours(len(plotted))))

    def Value(var, index):
        # (Data, MC) of a selection, None where not defined
        return tuple(float(v) if np.isfinite(v) else None for v in (sigma[var][0][index], sigma[var][1][index]))

    for (mz, kin, pt_cut), entries in all_obs_plots.items():
        # no Ht points in the plots of the Ht slices (each would be a piece of the Ht distribution)
        points = [(bounds, {var: Value(var, index) for var in plotted if not (kin == "Ht" and var == "PFCands_Ht")})
                  for bounds, index in entries]
        plot_obs = [var for var in plotted if any(var in values for _, values in points)]
        all_values = [v for _, values in points for pair in values.values() for v in pair if v is not None and v > 0]
        if not all_values:
            print(f"SigmaEffNew: no sigma_eff in the plot mZ filters {mz}, slices {kin}, dimuon pT cut {pt_cut}, left out")
            continue

        # against a kinematic quantity (slices on the x axis) Data / MC of every observable below (filled circles in its
        # colour); without slice (the observables on the x axis) no ratio pad
        if kin is None:
            fig, ax_r = plt.figure(figsize=(10, 6)), None
        else:
            fig, (ax, ax_r) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
            plt.sca(ax)
        plt.grid(zorder=0)
        marker_size = 7
        ratios = []
        if kin is None:
            # no slice: the observables on the x axis, Data left and MC right of each tick
            values = points[0][1]
            for i, var in enumerate(plot_obs):
                data, mc = values.get(var, (None, None))
                if data is not None and data > 0:
                    plt.plot(i - 0.12, data, 'o', color=colours[var], markersize=marker_size, zorder=3)
                if mc is not None and mc > 0:
                    plt.plot(i + 0.12, mc, 's', color=colours[var], markersize=marker_size, markerfacecolor='none', markeredgewidth=1.5, zorder=3)
            plt.xticks(range(len(plot_obs)), [obs_labels.get(var, var) for var in plot_obs], fontsize=18)
            plt.xlim(-0.6, len(plot_obs) - 0.4)
            plt.xlabel("Observable", fontsize=22)
            print(f"\nsigma_eff / sigma_0 without slice (mZ filters {mz}, dimuon pT cut {pt_cut}):")
            for var in plot_obs:
                print(f"  {var}: Data {values.get(var, (None, None))[0]}, MC {values.get(var, (None, None))[1]}")
        else:
            # slices on the x axis, one series per observable, shifted a little in x (at most 60% of the bin width)
            x_bins = [bounds for bounds, _ in points]
            shift_step = min(0.1, 0.6 / max(len(plot_obs) - 1, 1))
            for i, var in enumerate(plot_obs):
                shift = (i - (len(plot_obs) - 1) / 2) * shift_step
                for index, style in [(0, dict(marker='o')), (1, dict(marker='s', markerfacecolor='none', markeredgewidth=1.5))]:
                    xy = [(0.5 * (low + high) + shift * (high - low), values[var][index]) for (low, high), values in points
                          if var in values and values[var][index] is not None and values[var][index] > 0]
                    if xy:
                        plt.plot(*zip(*xy), linestyle='none', color=colours[var], markersize=marker_size, zorder=3, **style)
                xy_r = [(0.5 * (low + high) + shift * (high - low), values[var][0] / values[var][1]) for (low, high), values in points
                        if var in values and None not in values[var] and values[var][0] > 0 and values[var][1] > 0]
                if xy_r:
                    ax_r.plot(*zip(*xy_r), linestyle='none', marker='o', color=colours[var], markersize=5, zorder=3)
                    ratios += [r for _, r in xy_r]
                print(f"\nsigma_eff / sigma_0 of {var} in the {kin} slices {x_bins} (mZ filters {mz}, dimuon pT cut {pt_cut}):\n"
                      f"  Data {[values.get(var, (None, None))[0] for _, values in points]}\n"
                      f"  MC   {[values.get(var, (None, None))[1] for _, values in points]}")
            symbol, unit = KIN_LABEL_MPL[kin]
            RatioPad(ax_r, ratios, f"${symbol}$" + (f" [{unit.strip()}]" if unit else ""))
            ax_r.set_xticks(sorted({edge for bounds in x_bins for edge in bounds}))
            ax_r.set_xlim(x_bins[0][0], x_bins[-1][1])
            ax.tick_params(axis='x', labelbottom=False)

        plt.ylabel(r'$\frac{\sigma_{\mathrm{eff}}}{\sigma_{0}}$', fontsize=26)
        plt.yscale('log')
        plt.ylim(min(all_values) * 0.9, max(all_values) * 1.15)
        plt.grid(which='both', axis='y', zorder=0, alpha=0.5)
        plt.tick_params(axis='both', which='both', left=True, labelsize=14, length=6, width=0.8, direction='in')

        # legend right of the axes: the DY selection (title), the observables (their colour), Data and MC markers in gray
        cut_lines = ["DY selection:"]
        if mz:
            cut_lines += [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                          fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]
        else:
            cut_lines.append(r"No cut on $p^{\mu}_{\mathrm{T}}$")
            if kin != "mass":
                cut_lines.append(r"No cut on $m_{\mu\mu}$")
        if pt_cut is not None:
            cut_lines.append(fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut:g}$ GeV")
        elif kin != "pt":
            cut_lines.append(r"No cut on $p^{\mu\mu}_{\mathrm{T}}$")
        handles = [mlines.Line2D([], [], linestyle='none', marker='o', color=colours[var], markersize=marker_size, label=obs_labels.get(var, var))
                   for var in plot_obs]
        handles += [mlines.Line2D([], [], linestyle='none', marker='o', color='0.5', markersize=marker_size, label=data_label),
                    mlines.Line2D([], [], linestyle='none', marker='s', color='0.5', markersize=marker_size, markerfacecolor='none',
                                  markeredgewidth=1.5, label=mc_label)]
        if kin == "Ht" and "PFCands_Ht" in plotted:
            handles.append(mlines.Line2D([], [], linestyle='none', label=r"(no $H_{T}$: sliced in $H_{T}$)"))
        legend = plt.legend(handles=handles, title="\n".join(cut_lines), fontsize=14, loc='upper left', bbox_to_anchor=(1.01, 1),
                            borderaxespad=0, frameon=True, alignment="left", handletextpad=0.1, handlelength=1.3, title_fontsize=12)
        legend.set_in_layout(False)
        plt.tight_layout()
        if ax_r is not None:
            fig.subplots_adjust(hspace=0.06)  # the ratio pad right below the plot

        # file names as SigmaEffAllObservables()
        tags = (["MZFilters"] if mz else []) + ([f"{kin.capitalize()}Bins"] if kin else [])
        folder = "_".join(tags) or "NoFilter"
        zpt_tag = f"{pt_cut:g}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
        path = f"Plots_BasedOnWMassSelection/sigma_eff/AllObservables/{folder}"
        os.makedirs(path, exist_ok=True)
        output_name = f"{path}/{'_'.join(['SigmaEff_AllObservables'] + tags + [zpt_tag])}{out_suffix}.pdf"
        plt.savefig(output_name, bbox_inches="tight", bbox_extra_artists=[legend])
        print(f"Saved plot: {output_name}")
        plt.close()

    # ---- local sigma_eff(b) / sigma_0 against the impact parameter ----
    b_centres = 0.5 * (b_edges[1:] + b_edges[:-1])

    def DrawLocal(curves, cut_lines, output_name, description):
        # curves: [(label, colour, line width, observable, selection)]; Data (filled circles, solid lines) and MC (open
        # squares, dashed lines) on one plot, each curve in its colour, below it Data / MC of each curve (in the b bins where
        # both are defined); the legend (DY selection, the curves with their sigma_eff / sigma_0 over all b bins, Data /
        # MC, the Data and MC styles) right of it
        values = [v for _, _, _, var, i in curves for which in (0, 1) for v in local[var][which][:, i] if np.isfinite(v)]
        if not values:
            print(f"SigmaEffNew: no local sigma_eff for {description}, no plot")
            return
        print(f"\nLocal sigma_eff(b) / sigma_0 = 1/E(b), {description}, b bins {np.round(b_edges, 3).tolist()}:")
        styles = [dict(marker="o", linestyle="-"),                                                  # Data
                  dict(marker="s", linestyle="--", markerfacecolor="none", markeredgewidth=1.3)]   # MC
        fig, (ax, ax_ratio) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
        ax.axhline(1.0, color="grey", linewidth=1.0, zorder=1)  # sigma_eff(b) = sigma_0: E = 1, no enhancement
        for which in (0, 1):
            for label, colour, width, var, i in curves:
                y = local[var][which][:, i]
                ok = np.isfinite(y)
                ax.plot(b_centres[ok], y[ok], color=colour, linewidth=width, markersize=5, zorder=3, **styles[which])
                print(f"  {'Data' if which == 0 else 'MC  '} {label}: {[float(f'{v:.4g}') if np.isfinite(v) else None for v in y]}")
        ax.set_yscale("log")
        ax.set_ylabel(r'$\frac{\sigma_{\mathrm{eff}}}{\sigma_{0}}$', fontsize=26)  # in each IP bin
        ax.set_ylim(min(values) * 0.8, max(values) * 1.25)

        # Data / MC: the local values are > 0 where defined
        ratios = []
        ax_ratio.axhline(1.0, color="grey", linewidth=1.0, zorder=1)
        for label, colour, width, var, i in curves:
            data, mc = local[var][0][:, i], local[var][1][:, i]
            ok = np.isfinite(data) & np.isfinite(mc)
            ax_ratio.plot(b_centres[ok], data[ok] / mc[ok], color=colour, linewidth=width, markersize=4, zorder=3, **styles[0])
            ratios += (data[ok] / mc[ok]).tolist()
        if ratios:
            # around 1, at most up to 3 (points above are cut off)
            low, high = min(min(ratios), 1.0), max(max(ratios), 1.0)
            pad = 0.1 * (high - low) or 0.1
            ax_ratio.set_ylim(max(0.0, low - pad), min(high + pad, 3.0))
        ax_ratio.set_ylabel("Data / MC", fontsize=14)
        ax_ratio.set_xlabel(r"Impact parameter $b$", fontsize=16)
        ax_ratio.set_xlim(0, 1)
        for a in (ax, ax_ratio):
            a.grid(which="both", alpha=0.4, zorder=0)
            a.tick_params(axis="both", which="both", labelsize=13, length=6, width=0.8, direction="in")
        # sigma_eff / sigma_0 over all b bins of each curve (sum_i w_i E_i / sum_i w_i E_i^2, the value of the plots per
        # slice), Data / MC, in its legend entry
        def Integrated(var, i):
            return " / ".join(f"{v:.3f}" if np.isfinite(v) else "–" for v in (sigma[var][0][i], sigma[var][1][i]))
        print("  sigma_eff / sigma_0 over all b bins (Data / MC): "
              + ", ".join(f"{label}: {Integrated(var, i)}" for label, _, _, var, i in curves))
        handles = [mlines.Line2D([], [], color=colour, linewidth=width, label=f"{label}: {Integrated(var, i)}")
                   for label, colour, width, var, i in curves]
        handles += [mlines.Line2D([], [], color="0.5", linewidth=1.4, markersize=5, label=name, **style)
                    for name, style in zip((data_label, mc_label), styles)]
        many = len(handles) > 12
        cut_lines = list(cut_lines) + [r"$\sigma_{\mathrm{eff}}/\sigma_{0}$ over all $b$ (Data / MC):"]
        legend = ax.legend(handles=handles, title="\n".join(cut_lines), loc="upper left", bbox_to_anchor=(1.01, 1), borderaxespad=0,
                           fontsize=10 if many else 12, ncol=2 if len(handles) > 16 else 1, frameon=True, alignment="left",
                           title_fontsize=11, handlelength=2.2)
        legend.set_in_layout(False)
        fig.tight_layout()
        fig.subplots_adjust(hspace=0.06)  # the ratio pad right below the plot
        os.makedirs(os.path.dirname(output_name), exist_ok=True)
        fig.savefig(output_name, bbox_inches="tight", bbox_extra_artists=[legend])
        plt.close(fig)
        print(f"Saved plot: {output_name}")

    # per observable: one curve per slice of the quantity and the inclusive one, always the mZ filters
    for var in observables:
        if var not in local:
            continue
        var_name = "N_ch" if var == "nPFCands" else var.removeprefix("PFCands_")  # as in Histograms()
        for plot in local_per_obs_plots:
            quantity, pt_cut, slice_curves = plot["quantity"], plot["pt_cut"], plot["curves"]
            slice_colours = iter(SliceColours(len(slice_curves) - 1))
            curves = [(SliceLabel(quantity, bounds) if bounds is not None else f"Inclusive ${SLICES[quantity]['label']}$",
                       next(slice_colours) if bounds is not None else "black", 1.4 if bounds is not None else 2.4, var, index)
                      for bounds, index in slice_curves]
            cut_lines = [VARIABLESFORPYTHON[var],
                         fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                         fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]
            if quantity != "pt":
                cut_lines.append(fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut:g}$ GeV" if pt_cut is not None else r"No cut on $p^{\mu\mu}_{\mathrm{T}}$")
            zpt_tag = f"{pt_cut:g}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
            output_name = (f"Plots_BasedOnWMassSelection/sigma_eff/IP/{var_name}/"
                           f"{var_name}_SigmaEffVsIP_MZFilters_{SLICES[quantity]['tag']}Slices_{zpt_tag}{out_suffix}.pdf")
            DrawLocal(curves, cut_lines, output_name, f"{var}, {quantity} slices, mZ filters, dimuon pT cut {pt_cut}")

    # all observables on one plot, one per DY selection; no Ht curve in the plots of the Ht slices
    for mz, kin, bounds, pt_cut, index in local_all_obs_plots:
        curves = [(obs_labels.get(var, var), colours[var], 1.6, var, index) for var in plotted
                  if var in local and not (kin == "Ht" and var == "PFCands_Ht")]
        if not curves:
            continue
        cut_lines = ["DY selection:"]
        if mz:
            cut_lines += [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{\mathrm{{T}}}} < {MUON_PT_CUT[1]}$ GeV",
                          fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]
        else:
            cut_lines.append(r"No cut on $p^{\mu}_{\mathrm{T}}$")
            if kin != "mass":
                cut_lines.append(r"No cut on $m_{\mu\mu}$")
        if kin is not None:
            symbol, unit = KIN_LABEL_MPL[kin]
            low, high = bounds
            cut = fr"{symbol} < {high:g}" if low == 0 else fr"{low:g} \leq {symbol} < {high:g}"
            cut_lines.append(f"${cut}${unit}")
        if pt_cut is not None:
            cut_lines.append(fr"$p^{{\mu\mu}}_{{\mathrm{{T}}}} < {pt_cut:g}$ GeV")
        elif kin != "pt":
            cut_lines.append(r"No cut on $p^{\mu\mu}_{\mathrm{T}}$")
        tags = (["MZFilters"] if mz else []) + ([f"{kin.capitalize()}Bins"] if kin else [])
        folder = "_".join(tags) or "NoFilter"
        zpt_tag = f"{pt_cut:g}GeVZPtCut" if pt_cut is not None else "NoZPtCut"
        file_tags = (["MZFilters"] if mz else []) + ([f"{kin.capitalize()}{bounds[0]:g}-{bounds[1]:g}"] if kin else [])
        output_name = (f"Plots_BasedOnWMassSelection/sigma_eff/IP/AllObservables/{folder}/"
                       f"{'_'.join(['SigmaEffVsIP_AllObservables'] + file_tags + [zpt_tag])}{out_suffix}.pdf")
        DrawLocal(curves, cut_lines, output_name, f"all observables, mZ filters {mz}, {kin} slice {bounds}, dimuon pT cut {pt_cut}")

    t_end = time.time()
    print(f"\nSigmaEffNew: quantile maps {t_maps - t_start:.0f} s, event loop {t_loop - t_maps:.0f} s, sigma_eff and plots {t_end - t_loop:.0f} s")


def EnhancementFactorRatioToZ(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, pt_cuts, out_suffix, bins, b_bins, binweight, mass_rapidity):

    if mass_rapidity not in ["mass", "rapidity"]:
        raise ValueError("the flag \"--mass-rapidity\" must be either 'mass' or 'rapidity'")

    quantile_bins = array.array("d", bins)

    if b_bins is None:
        b_bins = array.array("d", np.linspace(0, 1, 10))
        # b_bins = array.array("d", np.concatenate([
        #                           np.arange(0.00, 0.10, 0.01),
        #                           np.arange(0.10, 0.20, 0.01),
        #                           np.arange(0.20, 1.05, 0.05)
        #                         ])
        #                     )
    else:
        b_bins = array.array("d", b_bins)

    pt_cuts = parse_pt_cuts(pt_cuts)

    def colors_func(n):
        base = [
            ROOT.kViolet - 6,
            ROOT.kBlue + 1,
            ROOT.kGreen + 2,
            ROOT.kMagenta + 1,
            ROOT.kOrange + 7,
            ROOT.kCyan + 1,
            ROOT.kViolet + 1,
            ROOT.kAzure + 1,
            ROOT.kPink + 7,
            ROOT.kTeal + 3,
            ROOT.kSpring + 5,
            ROOT.kYellow + 2,
            ROOT.kGray + 2,
            ROOT.kBlack,
            ROOT.kRed,
            ROOT.kOrange - 3,
            ROOT.kGreen - 3,
            ROOT.kMagenta - 3,
            ROOT.kCyan - 3,
            ROOT.kViolet - 3,
            ROOT.kAzure - 3,
            ROOT.kPink - 3,

        ]
        return [base[i % len(base)] for i in range(n)]

    colours = [
        ROOT.kViolet - 6,
        ROOT.kBlue + 1,
        ROOT.kGreen + 2,
        ROOT.kMagenta + 1,
        ROOT.kOrange + 7,
        ROOT.kCyan + 1,
        ROOT.kAzure + 1,
        ROOT.kPink + 7,
        ROOT.kTeal + 3,
        ROOT.kSpring + 5,
        ROOT.kYellow + 2,
        ROOT.kGray + 2,
        ROOT.kBlack,
        ROOT.kRed,
        ROOT.kOrange - 3,
        ROOT.kGreen - 3,
        ROOT.kMagenta - 3,
        ROOT.kCyan - 3,
        ROOT.kViolet - 3,
        ROOT.kAzure - 3,
        ROOT.kPink - 3,
        ]
    

    sigma0 = 70  # mb
    
    for var in variables:
        if var in ["PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality"]:
            continue

        label = VARIABLES[var]
        binning = BINNING[var]
        y_title = "DY/MinBias relative to (DY/MinBias)_{Z}"

        q_column = f"{var}_InvQ"
        plot_xlabel = f"impact parameter b"
        b_column = f"{var}_b"

        dummy = ROOT.TObject()


        canvas = ROOT.TCanvas(f"c_quantile_ptscan_{var}", "", 1500, 1400)
        canvas.cd()
        canvas.SetBottomMargin(0.1)
        canvas.SetRightMargin(0.05)
        canvas.SetLeftMargin(0.1)
        canvas.SetTopMargin(0.05)

        legend = ROOT.TLegend(0.35, 0.65, 0.55, 0.95)
        legend.SetTextSize(0.02)
        legend.SetBorderSize(0)
        legend.SetFillStyle(0)
        
        legend_var = ROOT.TLegend(0.15, 0.85, 0.55, 0.95)
        legend_var.SetTextSize(0.02)
        legend_var.SetBorderSize(0)
        legend_var.SetFillStyle(0)
        legend_var.AddEntry(dummy, f"#bf{{{label}}}", "")

        legend_DataStyle = ROOT.TLine(0.0, 0.0, 0.5, 0.0)
        legend_DataStyle.SetLineColor(ROOT.kBlack)
        legend_DataStyle.SetLineWidth(2)
        legend_DataStyle.SetLineStyle(1)

        legend_MCStyle = ROOT.TLine(0.0, 0.0, 0.5, 0.0)
        legend_MCStyle.SetLineColor(ROOT.kBlack)
        legend_MCStyle.SetLineWidth(2)
        legend_MCStyle.SetLineStyle(2)

        legend.AddEntry(legend_DataStyle, "#bf{Data}", "l")
        legend.AddEntry(legend_MCStyle, "#bf{MC}", "l")



        BuildQuantile(df_MinBias_var, var, "MB")
        BuildQuantile(df_MCMinBias_var, var, "MCMB")

        df_MinBias_q = ApplyQuantileAndIP(df_MinBias_var, var, "MB")
        df_MCMinBias_q = ApplyQuantileAndIP(df_MCMinBias_var, var, "MCMB")

        h_MinBias_ptr = df_MinBias_q.Histo1D((f"h_MinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)
        h_MCMinBias_ptr = df_MCMinBias_q.Histo1D((f"h_MCMinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)

        h_MinBias = h_MinBias_ptr.GetValue()
        h_MCMinBias = h_MCMinBias_ptr.GetValue()

        NormaliseHist(h_MinBias, binweight)
        NormaliseHist(h_MCMinBias, binweight)




        df_SingleMuon_Z = df_SingleMuon_var.Filter("DiMuon_Mass >= 86 && DiMuon_Mass < 96")
        df_MCDYJets_Z = df_MCDYJets_var.Filter("DiMuon_Mass >= 86 && DiMuon_Mass < 96")

        df_SingleMuon_Z = DiMuonPtCut(df_SingleMuon_Z, 4)
        df_MCDYJets_Z = DiMuonPtCut(df_MCDYJets_Z, 4)

        df_SingleMuon_Z = ApplyQuantileAndIP(df_SingleMuon_Z, var, "MB")
        df_MCDYJets_Z = ApplyQuantileAndIP(df_MCDYJets_Z, var, "MCMB")

        h_Z_ptr = df_SingleMuon_Z.Histo1D(
            (
                f"h_Z_{var}",
                f"; {plot_xlabel}; {y_title}",
                len(b_bins) - 1,
                b_bins
            ),
            b_column
        )

        h_MCZ_ptr = df_MCDYJets_Z.Histo1D(
            (
                f"h_MCZ_{var}",
                f"; {plot_xlabel}; {y_title}",
                len(b_bins) - 1,
                b_bins
            ),
            b_column
        )

        h_Z = h_Z_ptr.GetValue()
        h_MCZ = h_MCZ_ptr.GetValue()

        NormaliseHist(h_Z, binweight)
        NormaliseHist(h_MCZ, binweight)

        ratio_Z_Data = h_Z.Clone(f"ratio_Z_Data_{var}")
        ratio_Z_Data.Divide(h_MinBias)

        ratio_Z_MC = h_MCZ.Clone(f"ratio_Z_MC_{var}")
        ratio_Z_MC.Divide(h_MCMinBias)

        x_values = []

        sigma_eff_data_values = []
        sigma_eff_mc_values = []
        sigma_eff_data_errors = []
        sigma_eff_mc_errors = []
        # inv_mass = [(0, 15), (15, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 86), (86, 96), (96, 100), (100, 110), (110, 120), (120, 130), (130, 140), (140, 150)]
        # inv_mass = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 100), (100, 110), (110, 120), (120, 130), (130, 140), (140, 150)]
        inv_mass = [(86, 96), 
                    # (0, 10),
                    # # (10, 20), 
                    # # (20, 30), 
                    # # (30, 40), 
                    # # (40, 50), 
                    # (50, 60), 
                    # (60, 70), 
                    # (70, 86), 
                    # (96, 100), 
                    # (100, 110), 
                    # (110, 120), 
                    # (120, 130), 
                    # (130, 140), 
                    # (140, 150)
                    (0, 30),
                    (30, 70),
                    (70, 86),
                    (96, 110),
                    (110, 130),
                    (130, 150)
                    ]
        rapidity = [(-2.4, -2), (-2, -1), (-1, -0.5), (-0.5, 0), (0, 0.5), (0.5, 1), (1, 2), (2, 2.4)]

        ratios_Data = []
        ratios_MC = []
        ratios_toZ_Data = []
        ratios_toZ_MC = []


        

        

        for index, pt_cut in enumerate(pt_cuts):
        
            canvas.cd()          

            print(f"\n\nProcessing DiMuon pT cut: {pt_cut} GeV...\n")


            if pt_cut is None or len(pt_cuts) == 0:
                print(f"\n\nNo DiMuon pT cut specified for quantile plot.\n")

                df_SingleMuon_q = df_SingleMuon_var
                df_MCDYJets_q = df_MCDYJets_var

            else:
                pt_cut = int(pt_cut)
                print(f"\n\nApplying DiMuon pT cuts for quantile plot: {pt_cut} GeV...\n")

                df_SingleMuon_q = DiMuonPtCut(df_SingleMuon_var, pt_cut)
                df_MCDYJets_q = DiMuonPtCut(df_MCDYJets_var, pt_cut)
                
    
            df_SingleMuon_q = ApplyQuantileAndIP(df_SingleMuon_q, var, "MB")
            df_MCDYJets_q = ApplyQuantileAndIP(df_MCDYJets_q, var, "MCMB")

            
            for idx, mass_rap in enumerate(inv_mass) if mass_rapidity == "mass" else enumerate(rapidity):

                print(f"\n\nProcessing DiMuon {mass_rap} range:...\n")

                if mass_rapidity == "mass":
                    mass = mass_rap

                    print(f"{mass[0]} - {mass[1]} GeV...\n")
        
                    df_SingleMuon_massrap = df_SingleMuon_q.Filter(f"DiMuon_Mass >= {mass[0]} && DiMuon_Mass < {mass[1]}")
                    df_MCDYJets_massrap = df_MCDYJets_q.Filter(f"DiMuon_Mass >= {mass[0]} && DiMuon_Mass < {mass[1]}")


                elif mass_rapidity == "rapidity":
                    rapidity = mass_rap
                    
                    print(f"{rapidity[0]} - {rapidity[1]}...\n")
        
                    df_SingleMuon_massrap = df_SingleMuon_q.Filter(f"DiMuon_Rapidity >= {rapidity[0]} && DiMuon_Rapidity < {rapidity[1]}")
                    df_MCDYJets_massrap = df_MCDYJets_q.Filter(f"DiMuon_Rapidity >= {rapidity[0]} && DiMuon_Rapidity < {rapidity[1]}")
                
                colour = colours[idx]

        


                if mass_rapidity == "mass":                
                    h_SingleMuon_ptr = df_SingleMuon_massrap.Histo1D((f"h_SingleMuon_{var}_{mass[0]}_{mass[1]}_{pt_cut}", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)
                    h_MCDYJets_ptr = df_MCDYJets_massrap.Histo1D((f"h_MCDYJets_{var}_{mass[0]}_{mass[1]}_{pt_cut}", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)
                else:
                    h_SingleMuon_ptr = df_SingleMuon_massrap.Histo1D((f"h_SingleMuon_{var}_{rapidity[0]}_{rapidity[1]}_{pt_cut}", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)
                    h_MCDYJets_ptr = df_MCDYJets_massrap.Histo1D((f"h_MCDYJets_{var}_{rapidity[0]}_{rapidity[1]}_{pt_cut}", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)

                h_SingleMuon = h_SingleMuon_ptr.GetValue()
                h_MCDYJets = h_MCDYJets_ptr.GetValue()

                NormaliseHist(h_SingleMuon, binweight)
                NormaliseHist(h_MCDYJets, binweight)


                ratio_Data = h_SingleMuon.Clone(f"ratio_sigmaeff_ptscan_data_{var}_pt{pt_cut}")
                ratio_Data.Divide(h_MinBias)
                ratios_Data.append(ratio_Data)
                
                ratio_MC = h_MCDYJets.Clone(f"ratio_sigmaeff_ptscan_mc_{var}_pt{pt_cut}")
                ratio_MC.Divide(h_MCMinBias)
                ratios_MC.append(ratio_MC)


                ratio_toZ_Data = ratio_Data.Clone(f"ratio_toZ_sigmaeff_ptscan_data_{var}_pt{pt_cut}")
                ratio_toZ_MC = ratio_MC.Clone(f"ratio_toZ_sigmaeff_ptscan_mc_{var}_pt{pt_cut}")
                ratio_toZ_Data.Divide(ratio_Z_Data)
                ratio_toZ_MC.Divide(ratio_Z_MC)

                ratio_toZ_Data.SetLineColor(colour)
                ratio_toZ_Data.SetLineWidth(2)
                ratio_toZ_Data.SetMarkerColor(colour)
                ratio_toZ_Data.GetXaxis().SetTitle(plot_xlabel)
                ratio_toZ_Data.GetYaxis().SetTitle(y_title)
                ratios_toZ_Data.append(ratio_toZ_Data)

                ratio_toZ_MC.SetLineColor(colour)
                ratio_toZ_MC.SetLineWidth(2)
                ratio_toZ_MC.SetLineStyle(2)
                ratio_toZ_MC.SetMarkerColor(colour)
                ratios_toZ_MC.append(ratio_toZ_MC)

                if idx == 0:
                    ratio_toZ_Data.Draw("hist")
                else:
                    ratio_toZ_Data.Draw("hist same")
                ratio_toZ_MC.Draw("hist same")



                if mass_rapidity == "mass":
                    legend.AddEntry(dummy, f"#color[{colour}]{{{mass[0]} GeV #leq m_{{#mu#mu}} < {mass[1]} GeV}}", "")
                else:
                    legend.AddEntry(dummy, f"#color[{colour}]{{{rapidity[0]} #leq y_{{#mu#mu}} < {rapidity[1]}}}", "")

            legend_var.AddEntry(dummy, f"p^{{#mu#mu}}_{{T}} < {pt_cut} GeV", "")
            
            ratios_toZ_Data[0].SetMaximum(max(hist.GetMaximum() for hist in ratios_toZ_Data + ratios_toZ_MC if hist.GetMaximum() > 0) * 1.1)
            ratios_toZ_Data[0].SetMinimum(min(hist.GetMinimum() for hist in ratios_toZ_Data + ratios_toZ_MC if hist.GetMinimum() != 0) * 0.9)

            

        legend.Draw()
        legend_var.Draw()

        output_dir = f"new_plots/sigma_eff"
        os.makedirs(output_dir, exist_ok=True)

        if mass_rapidity == "mass":
            output_name = f"{output_dir}/{var}_EnhFactorRatioToZ_MassBins_{out_suffix}.pdf"
        else:
            output_name = f"{output_dir}/{var}_EnhFactorRatioToZ_RapidityBins_{out_suffix}.pdf"
        
        canvas.SaveAs(output_name)

        canvas.Close()


def MassRapPt3D(df_SingleMuon_var, df_MinBias_var, df_MCDYJets_var, df_MCMinBias_var, variables, out_suffix, bins, b_bins, binweight, axes):

    sigma0 = 70  # mb
    if len(axes) != 2:
        raise ValueError("The 'axes' argument must contain exactly two elements, e.g., ['mass', 'pt'], ['absrapidity', 'pt'].")

    # Apply di-muon pT cut of 4 GeV for the 3D plot if pt is not specified
    if "pt" not in axes:
        df_SingleMuon_var = DiMuonPtCut(df_SingleMuon_var, 4)
        df_MCDYJets_var = DiMuonPtCut(df_MCDYJets_var, 4)

    quantile_bins = array.array("d", bins)

    if b_bins is None:
        b_bins = array.array("d", np.linspace(0, 1, 20))
        # b_bins = array.array("d", np.concatenate([
        #                           np.arange(0.00, 0.10, 0.01),
        #                           np.arange(0.10, 0.20, 0.01),
        #                           np.arange(0.20, 1.05, 0.05)
        #                         ])
        #                     )
    else:
        b_bins = array.array("d", b_bins)

    # pt_cuts = parse_pt_cuts(pt_cuts)
    # inv_mass = [(0, 15), (15, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 86), (86, 96), (96, 100), (100, 110), (110, 120), (120, 130), (130, 140), (140, 150)]
    # inv_mass = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 100), (100, 110), (110, 120), (120, 130), (130, 140), (140, 150)]
    inv_mass = [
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
                (50, 70),
                (70, 86),
                (86, 96),
                (96, 110),
                (110, 130),
                (130, 150)
                ]
    pt_cuts = [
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
                # (10, 11), 
                # (11, 12), 
                # (12, 13), 
                # (13, 14), 
                # (14, 15), 
                # (15, 16), 
                # (16, 17), 
                # (17, 18), 
                # (18, 19), 
                # (19, 20)
                ]
    rapidity = [
                (-2.4, -2),
                (-2, -1),
                (-1, -0.5),
                (-0.5, 0),
                (0, 0.5),
                (0.5, 1),
                (1, 2),
                (2, 2.4)
                ]

    absrapidity = [
                (0, 0.5),
                (0.5, 1),
                (1, 1.5),
                (1.5, 2),
                (2, 2.4)
                ]


    
    colours = [
            ROOT.kBlue + 1,
            ROOT.kGreen + 2,
            ROOT.kMagenta + 1,
            ROOT.kOrange + 7,
            ROOT.kCyan + 1,
            ROOT.kViolet + 1,
            ROOT.kAzure + 1,
            ROOT.kPink + 7,
            ROOT.kTeal + 3,
            ROOT.kSpring + 5,
            ROOT.kYellow + 2,
            ROOT.kGray + 2,
            ROOT.kBlack,
            ROOT.kRed,
            ROOT.kOrange - 3,
            ROOT.kGreen - 3,
            ROOT.kMagenta - 3,
            ROOT.kCyan - 3,
            ROOT.kViolet - 3,
            ROOT.kAzure - 3,
            ROOT.kPink - 3,
        ]

    inv_mass_centers = [0.5 * (a + b) for a, b in inv_mass]
    pt_centers = [0.5 * (a + b) for a, b in pt_cuts]
    rapidity_centers = [0.5 * (a + b) for a, b in rapidity]
    absrapidity_centers = [0.5 * (a + b) for a, b in absrapidity]

    mass_edges = sorted(set(edge for bin_range in inv_mass for edge in bin_range))
    pt_edges = sorted(set(edge for bin_range in pt_cuts for edge in bin_range))
    rapidity_edges = sorted(set(edge for bin_range in rapidity for edge in bin_range))
    absrapidity_edges = sorted(set(edge for bin_range in absrapidity for edge in bin_range))

    mass_edges_arr = np.array(sorted(set(e for b in inv_mass for e in b)))
    pt_edges_arr = np.array(sorted(set(e for b in pt_cuts for e in b)))
    rapidity_edges_arr = np.array(sorted(set(e for b in rapidity for e in b)))
    absrapidity_edges_arr = np.array(sorted(set(e for b in absrapidity for e in b)))

    BIN_DEFS = {
                    "mass": inv_mass,
                    "pt": pt_cuts,
                    "rapidity": rapidity,
                    "absrapidity": absrapidity,
                }
    FILTER_COL = {
                    "mass": "DiMuon_Mass",
                    "pt": "DiMuon_Pt",
                    "rapidity": "DiMuon_Rapidity",
                    "absrapidity": "abs(DiMuon_Rapidity)",
                }

    AXIS_INFO = {
                    "mass": {
                        "label": r"$m_{\mu\mu}\,\mathrm{[GeV]}$",
                        "edges": mass_edges,
                        "edges_arr": mass_edges_arr,
                    },
                    "pt": {
                        "label": r"$p^{\mu\mu}_{T}\,\mathrm{[GeV]}$",
                        "edges": pt_edges,
                        "edges_arr": pt_edges_arr,
                    },
                    "rapidity": {
                        "label": r"$y_{\mu\mu}$",
                        "edges": rapidity_edges,
                        "edges_arr": np.array(rapidity_edges),
                    },
                    "absrapidity": {
                        "label": r"$|y_{\mu\mu}|$",
                        "edges": absrapidity_edges,
                        "edges_arr": absrapidity_edges_arr,
                    }
                }

    x_axis_name, y_axis_name = axes
    x_bins = BIN_DEFS[x_axis_name]
    y_bins = BIN_DEFS[y_axis_name]

    x_info = AXIS_INFO[x_axis_name]
    y_info = AXIS_INFO[y_axis_name]

    def sigma_eff_error(width_list, E_list, Eerror_list):
                """
                Gaussian error propagation for

                    sigma_eff = sum(width_i * E_i) / sum(width_i * E_i^2)

                assuming only E_i has an uncertainty and the E_i uncertainties are statistically independent.
                """

                normalization = sum(width * E for width, E in zip(width_list, E_list))

                integral = sum(width * E**2 for width, E in zip(width_list, E_list))

                if integral == 0:
                    return 0

                sigma_eff = normalization / integral

                error_squared = 0.0

                for width, E, Eerror in zip(width_list, E_list, Eerror_list):

                    derivative = (width * (1 - 2 * E * sigma_eff)/integral)

                    error_squared += (derivative * Eerror)**2

                return np.sqrt(error_squared)

    
    for var in variables:
        if var in ["PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality"]:
            continue

        label = VARIABLES[var]
        binning = BINNING[var]
        y_title = "#sigma_{eff}"

        q_column = f"{var}_InvQ"
        plot_xlabel = f"impact parameter b"
        b_column = f"{var}_b"

        BuildQuantile(df_MinBias_var, var, "MB")
        BuildQuantile(df_MCMinBias_var, var, "MCMB")

        df_MinBias_q = ApplyQuantileAndIP(df_MinBias_var, var, "MB")
        df_MCMinBias_q = ApplyQuantileAndIP(df_MCMinBias_var, var, "MCMB")

        h_MinBias_ptr = df_MinBias_q.Histo1D((f"h_MinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)
        h_MCMinBias_ptr = df_MCMinBias_q.Histo1D((f"h_MCMinBias_{var}_quantile", f"; {plot_xlabel}; {y_title}", len(b_bins) - 1, b_bins), b_column)

        h_MinBias = h_MinBias_ptr.GetValue()
        h_MCMinBias = h_MCMinBias_ptr.GetValue()

        NormaliseHist(h_MinBias, binweight)
        NormaliseHist(h_MCMinBias, binweight)



        ratios_Data = []
        ratios_MC = []

        sigma_eff_data_values = []
        sigma_eff_mc_values = []
        sigma_eff_data_errors = []
        sigma_eff_mc_errors = []

        integrals_Data = []
        integrals_MC = []

        counts_Data = []
        counts_MC = []


        for y_low, y_high in y_bins:
            print(f"\n\nProcessing {y_axis_name} range: {y_low}-{y_high}...\n")

            df_SingleMuon_y = df_SingleMuon_var.Filter(
                f"{FILTER_COL[y_axis_name]} >= {y_low} && {FILTER_COL[y_axis_name]} < {y_high}"
            )
            df_MCDYJets_y = df_MCDYJets_var.Filter(
                f"{FILTER_COL[y_axis_name]} >= {y_low} && {FILTER_COL[y_axis_name]} < {y_high}"
            )

            for x_low, x_high in x_bins:
                print(f"Processing {y_axis_name} {y_low}-{y_high}, {x_axis_name} {x_low}-{x_high}...\n")

                df_SingleMuon_xy = df_SingleMuon_y.Filter(
                    f"{FILTER_COL[x_axis_name]} >= {x_low} && {FILTER_COL[x_axis_name]} < {x_high}"
                )
                df_MCDYJets_xy = df_MCDYJets_y.Filter(
                    f"{FILTER_COL[x_axis_name]} >= {x_low} && {FILTER_COL[x_axis_name]} < {x_high}"
                )

                count_Data = df_SingleMuon_xy.Count().GetValue()
                count_MC   = df_MCDYJets_xy.Count().GetValue()
                
                counts_Data.append((y_low, y_high, x_low, x_high, count_Data))
                counts_MC.append((y_low, y_high, x_low, x_high, count_MC))

                df_SingleMuon_xy = ApplyQuantileAndIP(df_SingleMuon_xy, var, "MB")
                df_MCDYJets_xy = ApplyQuantileAndIP(df_MCDYJets_xy, var, "MCMB")

                tag = f"{y_axis_name}{y_low}-{y_high}_{x_axis_name}{x_low}-{x_high}"

                h_SingleMuon_ptr = df_SingleMuon_xy.Histo1D((f"h_SingleMuon_{var}_{tag}", "; impact parameter b; #sigma_{eff}", len(b_bins) - 1, b_bins), b_column)
                h_MCDYJets_ptr = df_MCDYJets_xy.Histo1D((f"h_MCDYJets_{var}_{tag}", "; impact parameter b; #sigma_{eff}", len(b_bins) - 1, b_bins), b_column)

                h_SingleMuon = h_SingleMuon_ptr.GetValue()
                h_MCDYJets = h_MCDYJets_ptr.GetValue()

                NormaliseHist(h_SingleMuon, binweight)
                NormaliseHist(h_MCDYJets, binweight)


                ratio_Data = h_SingleMuon.Clone(f"ratio_data_{tag}")
                ratio_Data.Divide(h_MinBias)
                ratios_Data.append(ratio_Data)

                ratio_MC = h_MCDYJets.Clone(f"ratio_mc_{tag}")
                ratio_MC.Divide(h_MCMinBias)
                ratios_MC.append(ratio_MC)

                # Extract total normalized counts (integral of normalized histogram)
                # integral_Data = ratio_Data.Integral()
                # integral_MC = ratio_MC.Integral()

                # integrals_Data.append((y_low, y_high, x_low, x_high, integral_Data))
                # integrals_MC.append((y_low, y_high, x_low, x_high, integral_MC))

                width_list, E_Data_list, E_MC_list = [], [], []
                EError_Data_list, EError_MC_list = [], []
                normalization_Data = normalization_MC = 0.0
                integral_Data = integral_MC = 0.0


                for i in range(1, ratio_Data.GetNbinsX() + 1):

                    b_low = ratio_Data.GetBinLowEdge(i)
                    b_high = ratio_Data.GetBinLowEdge(i) + ratio_Data.GetBinWidth(i)

                    # Calculate the width each bin
                    width = np.pi * (b_high**2 - b_low**2)
                    width_list.append(width)

                    # Enhancement factor (i.e. DY/MinBias) in each bin of the ratio histogram 
                    E_Data = ratio_Data.GetBinContent(i)
                    E_MC = ratio_MC.GetBinContent(i)
                    EError_Data = ratio_Data.GetBinError(i)
                    EError_MC = ratio_MC.GetBinError(i)
                    E_Data_list.append(E_Data)
                    E_MC_list.append(E_MC)
                    EError_Data_list.append(EError_Data)
                    EError_MC_list.append(EError_MC)

                    # Calculate the normalization and integral for Data and MC
                    normalization_Data += width * E_Data
                    normalization_MC += width * E_MC

                    integral_Data += width * E_Data**2
                    integral_MC += width * E_MC**2


                sigma_eff_Data = (normalization_Data / integral_Data if integral_Data != 0 else 0)
                sigma_eff_MC = (normalization_MC / integral_MC if integral_MC != 0 else 0)

                sigma_eff_error_Data = sigma_eff_error(width_list, E_Data_list, EError_Data_list)
                sigma_eff_error_MC = sigma_eff_error(width_list, E_MC_list, EError_MC_list)
                

                sigma_eff_data_values.append((y_low, y_high, x_low, x_high, sigma_eff_Data))
                sigma_eff_mc_values.append((y_low, y_high, x_low, x_high, sigma_eff_MC))

                

        nData = np.array(counts_Data)[:, 4].reshape(len(y_bins), len(x_bins))
        nMC = np.array(counts_MC)[:, 4].reshape(len(y_bins), len(x_bins))

        
        
                
        print(f"Sigma_eff values for Data: {sigma_eff_data_values}")
        print(f"Sigma_eff values for MC: {sigma_eff_mc_values}")

        # print(f"Sigma_eff values for Data: {integrals_Data}")
        # print(f"Sigma_eff values for MC: {integrals_MC}")          
    


        data = np.array(sigma_eff_data_values)[:, 4].reshape(len(y_bins), len(x_bins))
        mc = np.array(sigma_eff_mc_values)[:, 4].reshape(len(y_bins), len(x_bins))
        # data = np.array(integrals_Data)[:, 4].reshape(len(y_bins), len(x_bins))
        # mc = np.array(integrals_MC)[:, 4].reshape(len(y_bins), len(x_bins))

        x_centers = [0.5 * (lo + hi) for lo, hi in x_bins]
        y_centers = [0.5 * (lo + hi) for lo, hi in y_bins]

        fig, (ax, ax_mc) = plt.subplots(1, 2, figsize=(14, 6))

        # --- Data (left) ---
        mesh = ax.pcolormesh(x_info["edges_arr"], y_info["edges_arr"], data, cmap='viridis')
        ax.set_title("Data", fontsize=14, fontweight='bold')
        cbar = fig.colorbar(mesh, ax=ax)
        cbar.set_label(r"$\sigma_\mathrm{eff} / \sigma_\mathrm{0}$", fontsize=12)
        # cbar.set_label(r"Event Density $\frac{1}{N} \frac{dN}{db}$", fontsize=12)
        ax.set_xlabel(x_info["label"], fontsize=12)
        ax.set_ylabel(y_info["label"], fontsize=12)
        ax.set_xticks(x_info["edges"])
        ax.set_yticks(y_info["edges"])

        threshold = (data.max() + data.min()) / 2.0
        for i, y_c in enumerate(y_centers):
            for j, x_c in enumerate(x_centers):
                value = data[i, j]
                color = "white" if value < threshold else "black"
                # if value == 0:
                # ax.text(x_c, y_c, f"{value:.2f}", ha="center", va="center", color=color, fontsize=9)
                ax.text(x_c, y_c, f"{value:.2f}\nN={int(nData[i, j])}", ha="center", va="center", color=color, fontsize=8)

        # --- MC (right) ---
        mesh_mc = ax_mc.pcolormesh(x_info["edges_arr"], y_info["edges_arr"], mc, cmap='viridis')
        ax_mc.set_title("MC", fontsize=14, fontweight='bold')
        cbar_mc = fig.colorbar(mesh_mc, ax=ax_mc)
        cbar_mc.set_label(r"$\sigma_\mathrm{eff} / \sigma_\mathrm{0}$", fontsize=12)
        # cbar_mc.set_label(r"Event Density $\frac{1}{N} \frac{dN}{db}$", fontsize=12)
        ax_mc.set_xlabel(x_info["label"], fontsize=12)
        ax_mc.set_ylabel(y_info["label"], fontsize=12)
        ax_mc.set_xticks(x_info["edges"])
        ax_mc.set_yticks(y_info["edges"])

        threshold_mc = (mc.max() + mc.min()) / 2.0
        for i, y_c in enumerate(y_centers):
            for j, x_c in enumerate(x_centers):
                value = mc[i, j]
                color = "white" if value < threshold_mc else "black"
                # if value == 0:
                # ax_mc.text(x_c, y_c, f"{value:.2f}", ha="center", va="center", color=color, fontsize=9)
                ax_mc.text(x_c, y_c, f"{value:.2f}\nN={int(nMC[i, j])}", ha="center", va="center", color=color, fontsize=8)


        fig.suptitle(f"Event Activity Observable used here: {VARIABLESFORPYTHON[var]}", fontsize=14, fontweight='bold', y=0.96)
        fig.tight_layout()

        output = f"new_plots/sigma_eff/{var}_PtMassRapidity3DSigmaEff_{x_axis_name.capitalize()}{y_axis_name.capitalize()}{out_suffix}.pdf"
        # output = f"new_plots/sigma_eff/{var}_PtMassRapidity3DEventDensity_{x_axis_name.capitalize()}{y_axis_name.capitalize()}{out_suffix}.pdf"
        plt.savefig(output)
        plt.show()
        print(f"\n\nPlotted: {output}!\n\n")



# def PocketFormulaRatio(df_SingleMuon_var, df_MCDYJets_var, df_NoMPI_var, cz_cuts, out_suffix, jet_pt_col="Jet_pt", jet_eta_col="Jet_eta"):
#     """
#     r_{x/2} ratio of arXiv:2307.05693, Eq. (6):

#         r_{loose/tight}(ptj,min) = <n(ptj,min)>^{pure-MPI}_{loose} / <n(ptj,min)>^{pure-MPI}_{tight}

#     <n(ptj,min)>_{C_Z} is the average number of jets with p_T > ptj,min per event with p^{mumu}_T < C_Z (Eq. 2).
#     The pure-MPI part is <n>_{C_Z} minus <n>_{C_Z} of a DY sample without MPI (Eq. 3), subtracted from both
#     Data and MC as in Eq. (A16). Without a no-MPI sample the inclusive ratio is plotted instead.
#     The pocket formula predicts r = 1.
#     """

#     cz_tight, cz_loose = sorted(cz_cuts)
#     mass_window = (66, 116)
#     jet_eta_max = 2.0                        # paper uses |y_j| < 2
#     ptj_min_values = list(range(20, 62, 2))  # NanoAOD jets are only stored above 15 GeV

#     colour_tight = "#7B2D8B"
#     colour_loose = "#C84B00"
#     LINESTYLE = {"DY": "-", "MC DY": "--", "MC DY (no MPI)": ":"}

#     datasets = [("DY", df_SingleMuon_var), ("MC DY", df_MCDYJets_var)]
#     if df_NoMPI_var is not None:
#         datasets.append(("MC DY (no MPI)", df_NoMPI_var))
#     else:
#         print("WARNING: no no-MPI sample given (--nompi-file), plotting the inclusive ratio without the pure-MPI subtraction.")

#     for name, df in datasets:
#         if jet_pt_col not in list(df.GetColumnNames()):
#             print(f"Warning: column '{jet_pt_col}' not found in {name} DataFrame, skipping PocketFormulaRatio.")
#             return

#     # Build all result pointers for all datasets × C_Z cuts × ptj,min thresholds
#     stats_ptrs = {}   # {(name, cz): [ResultPtr, ...]}
#     for name, df in datasets:
#         df = df.Filter(f"DiMuon_Mass > {mass_window[0]} && DiMuon_Mass < {mass_window[1]}")
#         for ptj_min in ptj_min_values:
#             df = df.Define(f"nJets_ptjmin{ptj_min}", f"Sum({jet_pt_col} > {ptj_min} && abs({jet_eta_col}) < {jet_eta_max})")

#         for cz in (cz_tight, cz_loose):
#             df_cz = DiMuonPtCut(df, cz)
#             stats_ptrs[(name, cz)] = [df_cz.Stats(f"nJets_ptjmin{ptj_min}") for ptj_min in ptj_min_values]

#     # Single RunGraphs call — one event loop per df
#     all_ptrs = [p for ptrs in stats_ptrs.values() for p in ptrs]
#     ROOT.RDF.RunGraphs(all_ptrs)

#     # <n(ptj,min)>_{C_Z} and its statistical error for every (name, cz)
#     n_jets = {}
#     for (name, cz), ptrs in stats_ptrs.items():
#         stats = [ptr.GetValue() for ptr in ptrs]
#         n_jets[(name, cz)] = (np.array([s.GetMean() for s in stats]), np.array([s.GetMeanErr() for s in stats]))
#         print(f"{name}: {stats[0].GetN()} events with p_T^mumu < {cz:g} GeV")

#     def pure_mpi(name, cz):
#         mean, err = n_jets[(name, cz)]
#         if df_NoMPI_var is None:
#             return mean, err
#         mean_noMPI, err_noMPI = n_jets[("MC DY (no MPI)", cz)]
#         return mean - mean_noMPI, np.sqrt(err**2 + err_noMPI**2)

#     def ratio(name):
#         num, num_err = pure_mpi(name, cz_loose)
#         den, den_err = pure_mpi(name, cz_tight)
#         den = np.where(den != 0, den, np.nan)
#         # Errors treated as uncorrelated (conservative: the tight selection is a subset of the loose one)
#         r = num / den
#         r_err = np.sqrt((num_err / den)**2 + (num * den_err / den**2)**2)
#         return r, r_err

#     fig, (ax_n, ax_r) = plt.subplots(2, 1, figsize=(9, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1], "hspace": 0.05})

#     # Top: <n(ptj,min)>_{C_Z} for both C_Z cuts
#     for cz, colour in ((cz_tight, colour_tight), (cz_loose, colour_loose)):
#         for name, _ in datasets:
#             mean, err = n_jets[(name, cz)]
#             ax_n.errorbar(ptj_min_values, mean, yerr=err, color=colour, linestyle=LINESTYLE[name], marker="o", linewidth=1.8, markersize=4, label=f"{name}, $p^{{\\mu\\mu}}_T < {cz:g}$ GeV")

#     ax_n.set_yscale("log")
#     ax_n.set_ylabel(r"$\langle n(p_{T,j}^{\mathrm{min}}) \rangle_{C_Z}$", fontsize=13)
#     ax_n.legend(frameon=False, fontsize=10, ncol=2, loc="lower left")
#     ax_n.text(0.98, 0.95, f"AK4 jets, $|\\eta_j| < {jet_eta_max:g}$\n${mass_window[0]} < m_{{\\mu\\mu}} < {mass_window[1]}$ GeV", transform=ax_n.transAxes, fontsize=11, ha="right", va="top")

#     # Bottom: r_{loose/tight}
#     if df_NoMPI_var is not None:
#         r_label = rf"$r_{{{cz_loose:g}/{cz_tight:g}}}$"
#     else:
#         r_label = rf"$r^{{\mathrm{{incl}}}}_{{{cz_loose:g}/{cz_tight:g}}}$"

#     ax_r.axhline(1, color="black", linestyle="--", linewidth=0.8)
#     for name, colour, ls in (("DY", "black", "-"), ("MC DY", "dimgrey", "--")):
#         r, r_err = ratio(name)
#         ax_r.errorbar(ptj_min_values, r, yerr=r_err, color=colour, linestyle=ls, marker="o", linewidth=1.8, markersize=4, label=name)

#     ax_r.set_xlabel(r"$p_{T,j}^{\mathrm{min}}$ [GeV]", fontsize=13)
#     ax_r.set_ylabel(r_label, fontsize=13)
#     ax_r.set_xlim(ptj_min_values[0] - 1, ptj_min_values[-1] + 1)
#     if df_NoMPI_var is not None:
#         ax_r.set_ylim(0, 2)
#     else:
#         ax_r.set_ylim(bottom=0)
#     ax_r.legend(frameon=False, fontsize=10, ncol=2, loc="upper left")

#     output_dir = "new_plots/PocketFormulaRatio"
#     os.makedirs(output_dir, exist_ok=True)

#     tag = "PureMPI" if df_NoMPI_var is not None else "Inclusive"
#     output = f"{output_dir}/r{cz_loose:g}over{cz_tight:g}_{tag}{out_suffix}.pdf"
#     plt.savefig(output, bbox_inches='tight')
#     plt.close(fig)

#     print(f"\nSaved plot: {output}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Combined plotting driver for NanoAOD PF-candidate studies"
    )
    parser.add_argument(
        "--mode",
        choices=["compare", "compare-quantilebinning", "ptscan", "ptscan-quantilebinning", "quantile", "quantile-ptscan", "quantile-all", "DYMinBias", "quantile-all-ptscan", "quantiles", "momentumfractions", "mllyll", "sigmaeff", "sigmaeffnew", "enhfactorratiotoz", "massrappt", "histograms", "averageobservablesvszpt", "variancemethod", "efcomparison", "rapidityvariancekinematics3d", "weights", "all"],
        default="all",
        help="Run compare plots, diMuon pT scan plots, quantile plots, quantile pT scan plots, all-together quantile plots, all-together quantile pT-cut plots, or all",
    )
    parser.add_argument(
        "--maxevents",
        type=int,
        default=None,
        help="If set, process only the first N Events from each dataframe",
    )
    parser.add_argument(
        "--save-event-counts",
        action="store_true",
        help="Save total and selected event counts to a 'txt' file",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Print counts without producing plots",
    )

    parser.add_argument(
        "--pt-cuts",
        # type="*",
        nargs="+",
        default=[None],
        help="diMuon pT cuts (GeV) to scan in ptscan mode. variancemethod and efcomparison modes: one DY selection with "
             "dimuon pT < cut per value, 'None' without a dimuon pT cut (default: None)",
    )
    parser.add_argument(
        "--vars",
        nargs="+",
        default=VARIABLES.keys(),
        choices=sorted(VARIABLES.keys()),
        help="Variables to plot",
    )
    parser.add_argument(
        "--kin-filter",
        nargs="+",
        choices=["pt", "mass", "rapidity", "Ht"],
        default=[],
        help="Kinematic filter to apply to DY (two possible at the same time): 'pt', 'mass', 'rapidity'. efcomparison and variancemethod modes and sigmaeff --all-observables: the kinematic quantities sliced, one at a time, all in one event loop",
    )
    parser.add_argument(
        "--mz-filters",
        action="store_true",
        help="histograms mode: apply the filters of the mZ analysis (both muons 26 < pT < 60 GeV, 60 < m_mumu < 120 GeV) "
             "to the DY (Data and MC) of the observables compared to MinBias; the DiMuon_* plots always have them. "
             "variancemethod mode: not needed, it always makes the plots without and with these filters",
    )
    parser.add_argument(
        "--output-suffix",
        default="",
        help="Optional suffix appended to output plot filenames",
    )
    parser.add_argument(
        "--yscale",
        nargs="+",
        choices=["linear", "log"],
        default=["linear"],
        help="histograms mode: y axis of the first pad of the observables compared to MinBias, one file each: 'linear', "
             "'log' (file name + '_logY'), or both ('--yscale linear log'). The DiMuon_* plots are always linear",
    )
    parser.add_argument(
        "--oneplot",
        action="store_true",
        help="histograms mode: instead of one plot per slice, one plot per quantity of --kin-filter (each on its own) with "
             "Data and MC MinBias, the DY without slice and the DY in every slice of that quantity (file name "
             "'<Quantity>Slices'). Only the observables compared to MinBias",
    )
    parser.add_argument(
        "--ef-vs-ip",
        action="store_true",
        help="histograms mode: instead of the histograms, the enhancement factor DY / MinBias against the impact parameter b, "
             "all observables of --vars on one plot: one plot per DY selection, all in one run: no filter and no slice, each "
             "slice of the quantities of --kin-filter, the filters of the mZ analysis, the mZ filters and each slice "
             "(--mz-filters not needed). Data (DY - backgrounds) / MinBias as points, MC DY / MC MinBias as dashed lines. "
             "Always on the IP axis (--axis ignored)",
    )

    parser.add_argument(
        "--b-bins",
        type=float,
        nargs="+",
        default=None,
        help="Custom bin edges for impact parameter histograms",
    )
    parser.add_argument(
        "--q-bins",
        type=float,
        nargs="+",
        default=[0, 0.005, 0.01, 0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.045, 0.05, 0.055, 0.06, 0.065, 0.07, 0.075, 0.08, 0.085, 0.09, 0.095, 0.1, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16, 0.17, 0.18, 0.19, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 1],
        help="Custom bin edges for quantile histograms (alternative to --quantile-bins)",
    )
    parser.add_argument(
        "--quantile-reference",
        choices=["Data", "MC", "both"],
        default="both",
        help='Use "Data" or "MC" or "both" as the reference histogram when deriving quantile bin edges in compare-quantilebinning mode',
    )
    parser.add_argument(
        "--zoomxmax",
        type=float,
        default=140,
        help='Maximum x-axis value for the zoomed-in plot in compare-quantilebinning mode',
    )
    parser.add_argument(
        "--nthreads",
        type=int,
        default=1,
        help="Number of threads for RDataFrame processing (default: 1, set >1 to enable multithreading)",
    )
    parser.add_argument(
        "--slurm",
        action="store_true",
        help="If set, adjust file paths for running on the CERN SLURM cluster",
    )
    parser.add_argument(
        "--ratio-pt-cuts",
        choices=["DataMC", "DYZeroBias"],
        default="DataMC",
        help='Which ratio to use for the pt-cut scan (default: "DataMC")',
    )
    parser.add_argument(
        "--dimuonmassbins",
        type=float,
        nargs="+",
        default=None,
        help="Cuts on the di-muon mass histograms",
    )
    parser.add_argument(
        "--nobinweight",
        dest="binweight",
        action="store_false",
        default=True,
        help="Disable bin width weighting when normalizing histograms",
    )
    parser.add_argument(
        "--dimuonmass_cut",
        type=float,
        nargs=2,
        default=[86, 96],
        help="Cuts on the di-muon mass histograms (two values: min and max; excluding the edges)",
    )
    parser.add_argument(
        "--mass-rapidity",
        choices=["mass", "rapidity", "pt"],
        default="mass",
        help='Choose whether to scan over "mass" or "rapidity" ranges for the enhancement factor ratio to Z plot',
    )
    parser.add_argument(
        "--second-slice",
        choices=["mass", "rapidity", "pt"],
        default=None,
        help="sigmaeff mode: second slices of the DY in each slice of --mass-rapidity (x axis), one series of points per "
             "second slice on the same plot, plus the inclusive one without the second cut. E.g. '--mass-rapidity rapidity "
             "--second-slice mass': sigma_eff vs |y_mumu| for each dimuon mass slice and for the whole mass window",
    )
    parser.add_argument(
        "--x-axes",
        nargs="+",
        choices=["mass", "rapidity", "pt"],
        default=["mass", "rapidity", "pt"],
        help="sigmaeffnew mode: the x axes of the plots per observable (as --mass-rapidity of sigmaeff, all in one run)",
    )
    parser.add_argument(
        "--second-slices",
        nargs="+",
        choices=["none", "mass", "rapidity", "pt"],
        default=["none", "mass", "rapidity", "pt"],
        help="sigmaeffnew mode: the second slices of the plots per observable, 'none' without (as --second-slice of "
             "sigmaeff, all in one run); the one equal to the x axis is skipped",
    )
    parser.add_argument(
        "--variance-plots",
        nargs="+",
        choices=["perobservable", "allobservables"],
        default=["perobservable", "allobservables"],
        help="variancemethod and efcomparison modes: which plots, 'perobservable' (one observable per plot) and, with "
             "--axis IP, 'allobservables' (all observables of --vars on one plot against b, one plot per DY selection, in "
             "RapidityVarianceMethod/IP/AllObservables/ and EnhancementFactorComparison/IP/AllObservables/)",
    )
    parser.add_argument(
        "--sigmaeff-plots",
        nargs="+",
        choices=["perobservable", "allobservables", "localperobservable", "localallobservables"],
        default=["perobservable", "allobservables", "localperobservable", "localallobservables"],
        help="sigmaeffnew mode: which plots, 'perobservable' (those of sigmaeff), 'allobservables' (those of sigmaeff "
             "--all-observables, quantities of --kin-filter), and the local sigma_eff(b) / sigma_0 = 1/E(b) against the "
             "impact parameter: 'localperobservable' (per observable, one curve per slice of each quantity of --x-axes) and "
             "'localallobservables' (all observables on one plot, one plot per DY selection of 'allobservables')",
    )
    parser.add_argument(
        "--no-quantile-cache",
        action="store_true",
        help="sigmaeffnew mode: remake the quantile maps and MinBias histograms instead of reading them from "
             "QuantileMapCache/ (they are saved again)",
    )
    parser.add_argument(
        "--all-observables",
        action="store_true",
        help="sigmaeff mode: sigma_eff / sigma_0 of all observables of --vars on one plot (one colour each), for every DY "
             "selection in one run: no filter and no slice (observables on the x axis), the slices of each quantity of "
             "--kin-filter on the x axis, the filters of the mZ analysis, the mZ filters and the slices; each with the "
             "dimuon pT cuts of --pt-cuts (not with the dimuon pT slices). --mass-rapidity and --second-slice ignored",
    )
    parser.add_argument(
        "--axes",
        choices=["mass", "rapidity", "absrapidity", "pt"],
        default=["mass", "pt"],
        nargs="+",
        help='Choose which axes to use for the 3D enhancement factor plot: "mass", "rapidity", "absrapidity", or "pt"',
    )
    parser.add_argument(
        "--ratio",
        choices=["DataMC", "DYMinBias", "both", "DYZ"],
        default="DYMinBias",
        help="Choose which ratio to use for the pt-cut scan (default: 'DYMinBias'). histograms mode: the ratio pad(s) of the "
             "observables compared to MinBias, 'DYMinBias', 'DataMC', or 'both' (two ratio pads: Data / MC, then DY / MinBias; "
             "with --oneplot: Data / MC, then slice / inclusive)",
    )
    parser.add_argument(
        "--axis",
        choices=["raw", "quantile", "IP"],
        default="raw",
        help="Choose which axis to use for the plot: 'raw', 'quantile', or 'IP' (default: 'raw'). variancemethod and "
             "efcomparison modes: 'raw' or 'IP' (the impact parameter b of sigmaeffnew, plots in RapidityVarianceMethod/IP/ "
             "and EnhancementFactorComparison/IP/)",
    )
    parser.add_argument(
        "--weight",
        action = "store_true",
        help = "If passed, apply weight to variance method",
    )        
    # parser.add_argument(
    #     "--cz-cuts",
    #     type=float,
    #     nargs=2,
    #     default=[2, 15],
    #     help="Tight and loose p^{mumu}_T cuts C_Z (GeV) for the r_{loose/tight} pocket-formula ratio (default: 2 15)",
    # )
    # parser.add_argument(
    #     "--nompi-file",
    #     default=None,
    #     help="DY MC file produced without MPI, used for the pure-MPI subtraction in the pocket-formula ratio",
    # )
    return parser.parse_args()
    

def main():

    start = time.time()

    args = parse_args()

    if args.nthreads > 1:
        if args.maxevents is not None:
            print("WARNING: --maxevents uses RDataFrame.Range(), which is incompatible with EnableImplicitMT.")
            print("Running single-threaded for this test job.")
        else:
            ROOT.ROOT.EnableImplicitMT(args.nthreads)
            print("Number of threads:", args.nthreads, "\n")


    pprint.pprint(vars(args))

    df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias = MakeDataframes(args.maxevents)

    # df_SingleMuon = df_SingleMuon.Filter(f"DiMuon_Mass > {args.dimuonmass_cut[0]} && DiMuon_Mass < {args.dimuonmass_cut[1]}")
    # df_MCDYJets = df_MCDYJets.Filter(f"DiMuon_Mass > {args.dimuonmass_cut[0]} && DiMuon_Mass < {args.dimuonmass_cut[1]}")

    # if args.slurm == True:
    #     totalEvents = TotalEvents()
    #     selectedEvents = SelectedEvents(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias)
    # else:
    #     totalEvents = TotalEvents_local()
    #     selectedEvents = SelectedEvents_local(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias)


    # for df in [(df_SingleMuon, "Data_DY"), (df_MinBias, "Data_MinBias"), (df_MCDYJets, "MC_DY"), (df_MCMinBias, "MC_MinBias")]:
    #     total_entries = df[0].Count().GetValue()

    #     print(f"--------{df[1]}--------")

    #     df_Less120GeV = df[0].Filter("PFSelection_PFCands_Ht <= 120").Count().GetValue()
    #     df_Greater120GeV = df[0].Filter("PFSelection_PFCands_Ht >= 120").Count().GetValue()
    #     df_120370GeV = df[0].Filter("PFSelection_PFCands_Ht >= 120", "PFSelection_PFCands_Ht <= 370").Count().GetValue()
    #     df_Greater370GeV = df[0].Filter("PFSelection_PFCands_Ht >= 370").Count().GetValue()

    #     print(f"N_Events with Ht <= 120 GeV: {df_Less120GeV} ({(df_Less120GeV / total_entries) * 100:.2f}%)")
    #     print(f"N_Events with Ht >= 120 GeV: {df_Greater120GeV} ({(df_Greater120GeV / total_entries) * 100:.2f}%)")
    #     print(f"N_Events with 120 GeV <= Ht <= 370 GeV: {df_120370GeV} ({(df_120370GeV / total_entries) * 10:.2f}%)")
    #     print(f"N_Events with Ht >= 370 GeV: {df_Greater370GeV} ({(df_Greater370GeV / total_entries) * 100:.2f}%)")


    if args.no_plot:
        print("Selections finished. Plotting disabled by --no-plot.")
        return

    if args.mode in ["momentumfractions", "all"]:
        MomentumFractions(df_SingleMuon, df_MCDYJets, args.pt_cuts, args.output_suffix)

    if args.mode in ["mllyll", "all"]:
        MassRapidity(df_SingleMuon, df_MCDYJets, args.pt_cuts, args.output_suffix)

    if args.mode in ["sigmaeff", "all"]:
        SigmaEff(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.pt_cuts, args.output_suffix, args.binweight, args.mass_rapidity, maxevents=args.maxevents, second_slice=args.second_slice,
                 all_observables=args.all_observables, kin_filter=args.kin_filter)
    
    # the plots of sigmaeff and sigmaeff --all-observables (SigmaEff.sh) in one job, reading the input files far less often
    if args.mode == "sigmaeffnew":
        SigmaEffNew(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.pt_cuts, args.output_suffix, args.binweight,
                    x_axes=args.x_axes, second_slices=[None if s == "none" else s for s in args.second_slices],
                    kin_filter=args.kin_filter, kinds=args.sigmaeff_plots, maxevents=args.maxevents,
                    use_cache=not args.no_quantile_cache)

    if args.mode in ["enhfactorratiotoz", "all"]:
        EnhancementFactorRatioToZ(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.pt_cuts, args.output_suffix, args.q_bins, args.b_bins, args.binweight, args.mass_rapidity)

    if args.mode in ["massrappt", "all"]:
        MassRapPt3D(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.output_suffix, args.q_bins, args.b_bins, args.binweight, args.axes)
    
    if args.mode in ["histograms", "all"]:
        Histograms(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.kin_filter, args.ratio, args.axis, args.output_suffix, args.q_bins, args.b_bins, maxevents=args.maxevents, mz_filters=args.mz_filters, yscales=args.yscale, oneplot=args.oneplot, ef_vs_ip=args.ef_vs_ip)

    if args.mode in ["averageobservablesvszpt", "all"]:
        AverageObservablesVsZpT(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.output_suffix)
    
    if args.mode in ["variancemethod", "all"]:
        RapidityVarianceMethod(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.output_suffix, args.weight, maxevents=args.maxevents,
                               mz_filters=args.mz_filters, pt_cuts=args.pt_cuts, kin_filter=args.kin_filter, axis=args.axis,
                               plots=args.variance_plots)

    # enhancement factor from the histogram ratio and from the rapidity variance method on one plot, for every kinematic
    # variation (no slice, the --kin-filter slices, without and with the mZ filters, each --pt-cuts) in one event loop
    if args.mode == "efcomparison":
        EnhancementFactorComparison(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.vars, args.kin_filter, args.pt_cuts, args.output_suffix,
                                    maxevents=args.maxevents, axis=args.axis, plots=args.variance_plots)

    if args.mode in ["rapidityvariancekinematics3d", "all"]:
        RapidityVarianceKinematics3D(df_SingleMuon, df_MCDYJets, args.output_suffix, args.weight)

    if args.mode in ["weights", "all"]:
        WeightDistributions(df_SingleMuon, df_MinBias, df_MCDYJets, df_MCMinBias, args.output_suffix)

    # if args.mode in ["pocketformularatio", "all"]:
    #     df_NoMPI = None
    #     if args.nompi_file is not None:
    #         df_NoMPI = ROOT.RDataFrame("Events", args.nompi_file)
    #         if args.maxevents is not None:
    #             df_NoMPI = df_NoMPI.Range(args.maxevents)
    #     PocketFormulaRatio(df_SingleMuon, df_MCDYJets, df_NoMPI, args.cz_cuts, args.output_suffix)

    end = time.time()
    elapsed_time = end - start
    print(f"\nTotal execution time: {elapsed_time:.2f} seconds")
    # print("\nAll requested plots have been generated successfully.")

if __name__ == "__main__":
    main()
