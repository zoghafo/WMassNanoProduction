"""DY selections of the plotting code: the filters of the WRemnants mZ analysis, the kinematic slices of the DY, the dimuon
pT cuts, and the grid of DY selections of the plots.

The cuts and slices are in configurations/selections.yaml, read by config.py. A DY selection is (mz, kin, bounds, pt_cut):
without or with the mZ filters, a slice [low, high[ of the quantity kin (None: no slice; its expression KIN_EXPR[kin]), a
dimuon pT cut pT < pt_cut (None: no cut). MinBias is never cut.

The DY selections of make_histos.py (HistogramSelections()) are those of the plots: the grid of one slice at a time
(SelectionGrid(), the selections of the variance method and of the histograms), followed by the selections with two
slices at once of the plots of SigmaEffNew() per observable. Each has a key, the same for the same events
(SelectionKey()): with the mZ filters, a mass slice is cut to the mass window.
"""
from config import (HISTOGRAM_PT_CUTS, HISTOGRAM_SLICES, HISTOGRAM_TWO_SLICES, KIN_EXPR, KIN_LABEL_MPL, KIN_SLICES, MASS_WINDOW,
                    MUON_PT_CUT, SIGMAEFFNEW_SLICES)

# filters of the WRemnants mZ analysis: both muons inside the muon pT window (corrected pT, saved by
# NanoAOD_EventSelection2.py) and the dimuon mass window, as Filter expressions
MUON_PT_FILTER = " && ".join(f"{muons}_pt0 > {MUON_PT_CUT[0]} && {muons}_pt0 < {MUON_PT_CUT[1]}" for muons in ["trigMuons", "nonTrigMuons"])
MASS_WINDOW_FILTER = f"DiMuon_Mass > {MASS_WINDOW[0]} && DiMuon_Mass < {MASS_WINDOW[1]}"
MZ_FILTER = f"{MUON_PT_FILTER} && {MASS_WINDOW_FILTER}"

# their labels: ROOT (TLatex) and matplotlib (one line each)
MUON_PT_LABEL = f"{MUON_PT_CUT[0]} GeV < p^{{#mu}}_{{T}} < {MUON_PT_CUT[1]} GeV"
MASS_WINDOW_LABEL = f"{MASS_WINDOW[0]} GeV < m_{{#mu#mu}} < {MASS_WINDOW[1]} GeV"
MZ_LABEL_LINES_MPL = [fr"${MUON_PT_CUT[0]} < p^{{\mu}}_{{T}} < {MUON_PT_CUT[1]}$ GeV",
                      fr"${MASS_WINDOW[0]} < m_{{\mu\mu}} < {MASS_WINDOW[1]}$ GeV"]


def SliceExpr(kin, bounds):
    # Filter expression of the slice [low, high[ of the quantity kin
    return f"{KIN_EXPR[kin]} >= {bounds[0]} && {KIN_EXPR[kin]} < {bounds[1]}"


def OutsideMassWindow(bounds):
    # a mass slice with no events left after the mass window of the mZ filters
    return bounds[1] <= MASS_WINDOW[0] or bounds[0] >= MASS_WINDOW[1]


def Inclusive(bins):
    # the slices that contain other slices (dimuon pT 0-2, 0-4 GeV)
    return [b for b in bins if any(o != b and b[0] <= o[0] and o[1] <= b[1] for o in bins)]


def SliceLabelMpl(kin, bounds):
    # matplotlib label of the slice [low, high[ of the quantity kin, "<symbol> < high" for slices from 0
    symbol, unit = KIN_LABEL_MPL[kin]
    low, high = bounds
    cut = fr"{symbol} < {high:g}" if low == 0 else fr"{low:g} \leq {symbol} < {high:g}"
    return f"${cut}${unit}"


def SelectionGrid(kin_filter, pt_cuts, clip_mass=False, skip_inclusive_pt=False):
    # the DY selections (mz, kin, bounds, pt_cut) of the plots: without and with the mZ filters; no slice and each slice of
    # each quantity of kin_filter (one quantity at a time); each dimuon pT cut of pt_cuts (None: no cut), except with the
    # dimuon pT slices. With the mZ filters the mass slices outside the mass window are left out.
    # clip_mass: with the mZ filters, a mass slice reaching outside the mass window becomes the part inside of it.
    # skip_inclusive_pt: no dimuon pT slices that contain other slices (Inclusive())
    for mz in (False, True):
        for kin in [None] + list(kin_filter):
            bins = [None] if kin is None else KIN_SLICES[kin]
            if kin == "pt" and skip_inclusive_pt:
                bins = [b for b in bins if b not in Inclusive(KIN_SLICES["pt"])]
            for bounds in bins:
                if kin == "mass" and mz:
                    if OutsideMassWindow(bounds):
                        continue
                    if clip_mass:
                        bounds = (max(bounds[0], MASS_WINDOW[0]), min(bounds[1], MASS_WINDOW[1]))
                for pt_cut in ([None] if kin == "pt" else pt_cuts):
                    yield mz, kin, bounds, pt_cut


def DYSelection(mz, kin, bounds, pt_cut, no_cut_label="No cut on the DY"):
    # a DY selection of SelectionGrid() as {"expr" (C++ condition), "lines" (matplotlib cut label, one entry per line),
    # "tag" (file name), "folder", "kin"}. tag: the whole selection ("MZFilters", "<Quantity><low>-<high>",
    # "DiMuonPt<cut>GeV", "NoFilter" without all); folder as in Histograms(): "MZFilters", the kind of slice, "NoFilter"
    # without both
    parts, lines, tags = [], [], []
    if mz:
        parts += [MUON_PT_FILTER, MASS_WINDOW_FILTER]
        lines += MZ_LABEL_LINES_MPL
        tags.append("MZFilters")
    if kin is not None:
        parts.append(SliceExpr(kin, bounds))
        lines.append(SliceLabelMpl(kin, bounds))
        tags.append(f"{kin.capitalize()}{bounds[0]:g}-{bounds[1]:g}")
    if pt_cut is not None:
        parts.append(f"DiMuon_Pt < {pt_cut}")
        lines.append(fr"$p^{{\mu\mu}}_{{T}} < {pt_cut:g}$ GeV")
        tags.append(f"DiMuonPt{pt_cut:g}GeV")
    return {
        "expr": " && ".join(f"({p})" for p in parts) or "true",
        "lines": lines or [no_cut_label],
        "tag": "_".join(tags) or "NoFilter",
        "folder": "_".join((["MZFilters"] if mz else []) + ([kin.capitalize()] if kin else [])) or "NoFilter",
        "kin": kin,
    }


def SelectionCode(selections):
    # body of a C++ function (Define) returning the indices of the selections the event passes, as ROOT::RVecD
    return "ROOT::RVecD s; " + " ".join(f"if ({sel['expr']}) s.push_back({i});" for i, sel in enumerate(selections)) + " return s;"


def SelectionKey(mz, slices, pt_cut):
    # key of a DY selection, the same for selections of the same events: (mz, ((kin, low, high), ...) sorted, pt_cut), the
    # bounds and the cut as floats; with the mZ filters a mass slice cut to the mass window (the events outside it fail them)
    cuts = []
    for kin, (low, high) in slices:
        if mz and kin == "mass":
            low, high = max(low, MASS_WINDOW[0]), min(high, MASS_WINDOW[1])
        cuts.append((kin, float(low), float(high)))
    return (bool(mz), tuple(sorted(cuts)), None if pt_cut is None else float(pt_cut))


def TwoSliceGrid(quantities, pt_cuts):
    # the DY selections with one slice each of two quantities at once, those of the plots of SigmaEffNew() per observable
    # (an x axis in the slices of one quantity, a curve per slice of another one): for every pair of quantities, every
    # slice of the one (SIGMAEFFNEW_SLICES) with every slice of the other, always with the mZ filters; each dimuon pT cut
    # of pt_cuts unless one of the two is the dimuon pT. As (mz, ((kin, bounds), (kin, bounds)), pt_cut)
    for i, kin_a in enumerate(quantities):
        for kin_b in quantities[i + 1:]:
            for bounds_a in SIGMAEFFNEW_SLICES[kin_a]["bins"]:
                for bounds_b in SIGMAEFFNEW_SLICES[kin_b]["bins"]:
                    for pt_cut in ([None] if "pt" in (kin_a, kin_b) else pt_cuts):
                        yield True, ((kin_a, bounds_a), (kin_b, bounds_b)), pt_cut


def TwoSliceSelection(mz, slices, pt_cut):
    # a DY selection of TwoSliceGrid() as DYSelection() makes one with one slice: {"expr", "lines", "tag", "folder", "kin"}
    # ("kin": the quantities, joined by "_")
    parts, lines, tags = [], [], []
    if mz:
        parts += [MUON_PT_FILTER, MASS_WINDOW_FILTER]
        lines += MZ_LABEL_LINES_MPL
        tags.append("MZFilters")
    for kin, bounds in slices:
        parts.append(SliceExpr(kin, bounds))
        lines.append(SliceLabelMpl(kin, bounds))
        tags.append(f"{kin.capitalize()}{bounds[0]:g}-{bounds[1]:g}")
    if pt_cut is not None:
        parts.append(f"DiMuon_Pt < {pt_cut}")
        lines.append(fr"$p^{{\mu\mu}}_{{T}} < {pt_cut:g}$ GeV")
        tags.append(f"DiMuonPt{pt_cut:g}GeV")
    kins = [kin for kin, _ in slices]
    return {
        "expr": " && ".join(f"({p})" for p in parts),
        "lines": lines,
        "tag": "_".join(tags),
        "folder": "_".join((["MZFilters"] if mz else []) + [kin.capitalize() for kin in kins]),
        "kin": "_".join(kins),
    }


def HistogramSelections(slices=None, pt_cuts=None, two_slices=None):
    # the DY selections of make_histos.py (selections.yaml, histogram_selections), each once: the grid of one slice at a
    # time (SelectionGrid(), in its order: the selections of the variance method, "variance": True), then the selections
    # with two slices (TwoSliceGrid()). Each as DYSelection() makes it, with its "key" (SelectionKey())
    slices = HISTOGRAM_SLICES if slices is None else slices
    pt_cuts = HISTOGRAM_PT_CUTS if pt_cuts is None else pt_cuts
    two_slices = HISTOGRAM_TWO_SLICES if two_slices is None else two_slices
    selections, keys = [], set()

    def Add(selection, key, variance):
        if key in keys:
            return
        keys.add(key)
        selections.append({**selection, "key": key, "variance": variance})

    for mz, kin, bounds, pt_cut in SelectionGrid(slices, pt_cuts):
        Add(DYSelection(mz, kin, bounds, pt_cut), SelectionKey(mz, [(kin, bounds)] if kin else [], pt_cut), True)
    for mz, two, pt_cut in TwoSliceGrid(two_slices, pt_cuts):
        Add(TwoSliceSelection(mz, two, pt_cut), SelectionKey(mz, two, pt_cut), False)
    return selections
