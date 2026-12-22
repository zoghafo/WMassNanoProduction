"""Samples of the plotting code: the selected-event files of NanoAOD_EventSelection2.py as RDataFrames.

Every sample has a role: data_DY (DY data), data_MB (MinBias data), MC_DY (DY MC), MC_MB (MinBias MC) or background (an MC
background of the DY, in a group such as TTbar). Files, roles, cross sections, labels and colours are in
configurations/samples.yaml, read by config.py.

    sample_set = LoadSamples(maxevents)      # the four main samples, opened once
    sample_set["MC_DY"].df                   # a sample by its role
    sample_set.DataFrames()                  # the four dataframes: DY data, MinBias data, DY MC, MinBias MC
    mc_scale_DY = sample_set.MCScale()       # xsec * lumi * 1000 / weight_sum of the DY MC, printed (None: no normalisation)
    sample_set.Backgrounds(mc_scale_DY)      # the backgrounds: {group: {sample: (dataframe, scale)}}

The DY MC scale and the backgrounds are made where a plot needs them, not when the samples are loaded: both print the
normalisation of each sample.
"""
import functools
import os
from dataclasses import dataclass

import pandas as pd
import ROOT

from config import BACKGROUND_FILES, BACKGROUNDS, FILES, MAIN_SAMPLES, NORMALISATION_FILES, ROLES, XSEC_DY


@dataclass
class Sample:
    name: str              # dataset name of the selection: SingleMuon, MCDY, MCTTbar, ...
    role: str              # data_DY, data_MB, MC_DY, MC_MB or background
    df: object             # ROOT.RDataFrame of its selected events, with Range(maxevents) and the genWeight veto of the MC
    group: str = None      # background: the background it belongs to (key of BACKGROUNDS); main samples: None
    scale: float = None    # background: xsec * lumi * 1000 / weight_sum; main samples: None (the DY MC: MCScale())
    label: str = None      # background: label of its group in the plots
    colour: str = None     # background: colour of its group in the plots


class Samples:
    # the four main samples, by role, and the backgrounds on request
    def __init__(self, maxevents=None):
        self.maxevents = maxevents
        self.main = {role: Sample(MAIN_SAMPLES[role], role, df) for role, df in zip(ROLES, MakeDataframes(maxevents))}

    def __getitem__(self, role):
        return self.main[role]

    def DataFrames(self):
        # DY data, MinBias data, DY MC, MinBias MC
        return tuple(self.main[role].df for role in ROLES)

    def MCScale(self):
        # absolute normalisation of the DY MC (printed), None if it is not available
        return MCScale(self["MC_DY"].df, self["MC_DY"].name, XSEC_DY)

    def BackgroundSamples(self, mc_scale_DY):
        # the background samples (BackgroundDataframes(): none without the DY MC normalisation), opened anew on every call
        return [Sample(sample, "background", df, group=group, scale=scale, label=BACKGROUNDS[group]["label"],
                       colour=BACKGROUNDS[group]["colour"])
                for group, samples in BackgroundDataframes(mc_scale_DY, self.maxevents).items()
                for sample, (df, scale) in samples.items()]

    def Backgrounds(self, mc_scale_DY):
        # the background samples as {group: {sample: (dataframe, scale)}}, the first group at the bottom of the stack
        backgrounds = {}
        for s in self.BackgroundSamples(mc_scale_DY):
            backgrounds.setdefault(s.group, {})[s.name] = (s.df, s.scale)
        return backgrounds


def LoadSamples(maxevents=None):
    return Samples(maxevents)


@functools.cache
def Lumi():
    # integrated luminosity [/fb] of the DY data: "lumi" row of its event-count file, read once (FileNotFoundError or
    # KeyError if it is not there, NaN if it is empty)
    return pd.read_csv(NORMALISATION_FILES[MAIN_SAMPLES["data_DY"]], delimiter="\t", index_col=0).loc["lumi"].iloc[0]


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


def MCScale(df_MC, sample=MAIN_SAMPLES["MC_DY"], xsec=XSEC_DY):
    # xsec [pb] * lumi [/fb] * 1000 / weight_sum of the MC sample (key of NORMALISATION_FILES), or None (MC is then scaled to the data yield)
    files = {name: NORMALISATION_FILES[name] for name in [MAIN_SAMPLES["data_DY"], sample]}
    if "nominal_weight" not in df_MC.GetColumnNames():
        print(f"Absolute MC normalisation off: the {sample} file has no nominal_weight")
        return None
    try:
        lumi = Lumi()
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
    # "<lumi> fb^{-1} (13 TeV)" from the event-count file of the DY data, "(13 TeV)" if the lumi is not available
    try:
        lumi = Lumi()
    except (FileNotFoundError, KeyError):
        return "(13 TeV)"
    return "(13 TeV)" if pd.isna(lumi) else f"{float(lumi):.1f} fb^{{-1}} (13 TeV)"
