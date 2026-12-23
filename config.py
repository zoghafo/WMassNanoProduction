"""Configuration of the plotting code, read from the YAML files in configurations/.

    paths.yaml        input folder, scratch folder, folder of the quantile-map cache, folder of the histogram files
    samples.yaml      the four main samples and their roles, the DY cross section, the backgrounds
    selections.yaml   cuts of the mZ analysis, kinematic slices, slices of SigmaEffNew(), DY selections of make_histos.py
    observables.yaml  labels and binning of the observables, binning of the variance method, b~ and quantile bins,
                      binning of the CDF of the b~ map, fine binning
    plots.yaml        yield printout and the CMS reference yields

Each file is checked when it is read (missing and unknown keys, numbers, bin edges, colours, names that refer to other
entries); a problem stops the program with the file and the entry. The values become the Python objects the plotting
code uses, under the names it uses (tuples where it expects tuples, computed values computed as before).
"""
import os
import re

import numpy as np
import yaml

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.join(CODE_DIR, "configurations")


class ConfigError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------------------------------
# Reading and checking
# ---------------------------------------------------------------------------------------------------------------------

def Load(name):
    path = os.path.join(CONFIG_DIR, name)
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping of keys to values")
    return data


def Keys(where, data, required, optional=()):
    # a mapping with every key of required and no other keys than those of required and optional (a misspelt key)
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected a mapping, got {data!r}")
    missing = [key for key in required if key not in data]
    unknown = [key for key in data if key not in required and key not in optional]
    if missing or unknown:
        problems = ([f"missing {missing}"] if missing else []) + ([f"unknown {unknown}"] if unknown else [])
        raise ConfigError(f"{where}: {', '.join(problems)}")
    return data


def Mapping(where, data):
    # a mapping with at least one entry, any keys
    if not isinstance(data, dict) or not data:
        raise ConfigError(f"{where}: expected a mapping with at least one entry, got {data!r}")
    return data


def Number(where, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{where}: expected a number, got {value!r}")
    return value


def Text(where, value):
    if not isinstance(value, str):
        raise ConfigError(f"{where}: expected text, got {value!r}")
    return value


def Names(where, value):
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}: expected a list of names, got {value!r}")
    return [Text(where, name) for name in value]


def Pair(where, value, increasing=True):
    # [a, b] -> (a, b); with increasing, a < b
    if not (isinstance(value, list) and len(value) == 2):
        raise ConfigError(f"{where}: expected [low, high], got {value!r}")
    low, high = Number(where, value[0]), Number(where, value[1])
    if increasing and not low < high:
        raise ConfigError(f"{where}: {low} is not below {high}")
    return (low, high)


def Slices(where, value):
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}: expected a list of slices [low, high], got {value!r}")
    return [Pair(where, bounds) for bounds in value]


def Edges(where, value, min_edges=2):
    if not (isinstance(value, list) and len(value) >= min_edges):
        raise ConfigError(f"{where}: expected a list of at least {min_edges} bin edges, got {value!r}")
    edges = [Number(where, x) for x in value]
    if any(high <= low for low, high in zip(edges, edges[1:])):
        raise ConfigError(f"{where}: the bin edges do not increase: {edges}")
    return edges


def Binning(where, value):
    # {n_bins, min, max} -> [n_bins, min, max], which MakeHist() reads as a number of bins and a range; a list of bin
    # edges -> the list. Three edges would also be read as a number of bins and a range: at least 4
    if isinstance(value, dict):
        Keys(where, value, ("n_bins", "min", "max"))
        n_bins = value["n_bins"]
        if isinstance(n_bins, bool) or not isinstance(n_bins, int) or n_bins < 1:
            raise ConfigError(f"{where}: n_bins must be a positive integer, got {n_bins!r}")
        low, high = Pair(where, [value["min"], value["max"]])
        return [n_bins, low, high]
    return Edges(where, value, min_edges=4)


COLOUR = re.compile(r"#[0-9A-Fa-f]{6}")


def Colour(where, value):
    if not (isinstance(value, str) and COLOUR.fullmatch(value)):
        raise ConfigError(f"{where}: expected a colour '#rrggbb' (quoted: # starts a comment), got {value!r}")
    return value


# ---------------------------------------------------------------------------------------------------------------------
# paths.yaml
# ---------------------------------------------------------------------------------------------------------------------

_paths = Keys("paths.yaml", Load("paths.yaml"), ("input_dir", "scratch_dir", "quantile_map_cache", "histograms_dir"))
INPUT_DIR = Text("paths.yaml: input_dir", _paths["input_dir"]).rstrip("/")

scratch_path = os.environ.get("SCRATCH_DIR", Text("paths.yaml: scratch_dir", _paths["scratch_dir"]))
print(f"Using scratch path: {scratch_path}")

# quantile maps and MinBias impact parameter histograms of SigmaEffNew(), kept between runs, one JSON file per observable
SIGMAEFFNEW_CACHE_DIR = os.path.join(CODE_DIR, Text("paths.yaml: quantile_map_cache", _paths["quantile_map_cache"]))

# histogram files of make_histos.py: <HISTOGRAMS_DIR>/observables_<tag>/<sample>.h5
HISTOGRAMS_DIR = Text("paths.yaml: histograms_dir", _paths["histograms_dir"]).rstrip("/")


# ---------------------------------------------------------------------------------------------------------------------
# samples.yaml
# ---------------------------------------------------------------------------------------------------------------------

_samples = Keys("samples.yaml", Load("samples.yaml"),
                ("main_samples", "xsec_dy", "tau_branching_ratios", "background_suffix", "backgrounds"))

# the four main samples by role: MAIN_SAMPLES {role: name}, and their names (DATASETS) and selected-event files (FILES) in
# the order of ROLES, the order in which MakeDataframes() reads FILES
ROLES = ("data_DY", "data_MB", "MC_DY", "MC_MB")
MAIN_SAMPLES = {}
_files = {}
NORMALISATION_FILES = {}  # event-count files: "lumi" row (/fb) of the DY data, "weight_sum" row of the DY MC and the backgrounds
for _name, _sample in Mapping("samples.yaml: main_samples", _samples["main_samples"]).items():
    _where = f"samples.yaml: main_samples: {_name}"
    Keys(_where, _sample, ("role", "events"), ("normalisation",))
    _role = Text(f"{_where}: role", _sample["role"])
    if _role not in ROLES:
        raise ConfigError(f"{_where}: role must be one of {list(ROLES)}, got {_role!r}")
    if _role in MAIN_SAMPLES:
        raise ConfigError(f"{_where}: role {_role} is also the role of {MAIN_SAMPLES[_role]}")
    MAIN_SAMPLES[_role] = _name
    _files[_role] = f"{INPUT_DIR}/{Text(f'{_where}: events', _sample['events'])}"
    if "normalisation" in _sample:
        NORMALISATION_FILES[_name] = f"{INPUT_DIR}/{Text(f'{_where}: normalisation', _sample['normalisation'])}"
_missing = [_role for _role in ROLES if _role not in MAIN_SAMPLES]
if _missing:
    raise ConfigError(f"samples.yaml: main_samples: no sample with the role {_missing}")
MAIN_SAMPLES = {_role: MAIN_SAMPLES[_role] for _role in ROLES}
DATASETS = list(MAIN_SAMPLES.values())
FILES = [_files[_role] for _role in ROLES]
for _role in ("data_DY", "MC_DY"):
    if MAIN_SAMPLES[_role] not in NORMALISATION_FILES:
        raise ConfigError(f"samples.yaml: main_samples: {MAIN_SAMPLES[_role]} ({_role}) needs a normalisation file")

# absolute DY MC normalisation as WRemnants (datagroups.py): MC * xsec * lumi * 1000 / weight_sum
XSEC_DY = Number("samples.yaml: xsec_dy", _samples["xsec_dy"])  # pb

# Z -> tautau with at least one tau -> mu or e (WRemnants utilities/common.py, Z_TAU_TO_LEP_RATIO)
_br = Keys("samples.yaml: tau_branching_ratios", _samples["tau_branching_ratios"], ("tau_to_mu", "tau_to_e"))
Z_TAU_TO_LEP_RATIO = 1.0 - (1.0 - Number("samples.yaml: tau_to_mu", _br["tau_to_mu"])
                            - Number("samples.yaml: tau_to_e", _br["tau_to_e"])) ** 2

# backgrounds, the first one at the bottom of the stack: {name: {"samples": {sample: xsec [pb]}, "label", "colour"}}, and
# the selected-event and event-count file of each sample
BACKGROUND_SUFFIX = Text("samples.yaml: background_suffix", _samples["background_suffix"])
BACKGROUNDS = {}
BACKGROUND_FILES = {}
for _name, _background in Mapping("samples.yaml: backgrounds", _samples["backgrounds"]).items():
    _where = f"samples.yaml: backgrounds: {_name}"
    Keys(_where, _background, ("samples", "label", "colour"))
    _xsecs = {}
    for _sample, _xsec in Mapping(f"{_where}: samples", _background["samples"]).items():
        if _sample in DATASETS or _sample in BACKGROUND_FILES or _sample in _xsecs:
            raise ConfigError(f"{_where}: sample {_sample} appears twice")
        # "z_tautau": the DY cross section times the Z -> tautau -> mu or e fraction
        _xsecs[_sample] = XSEC_DY * Z_TAU_TO_LEP_RATIO if _xsec == "z_tautau" else Number(f"{_where}: {_sample}", _xsec)
        BACKGROUND_FILES[_sample] = f"{INPUT_DIR}/{_sample}_SelectedEvents_{BACKGROUND_SUFFIX}.root"
    BACKGROUNDS[_name] = {"samples": _xsecs, "label": Text(f"{_where}: label", _background["label"]),
                          "colour": Colour(f"{_where}: colour", _background["colour"])}
for _background in BACKGROUNDS.values():
    for _sample in _background["samples"]:
        NORMALISATION_FILES[_sample] = f"{INPUT_DIR}/{_sample}_TotalEvents_{BACKGROUND_SUFFIX}.txt"


# ---------------------------------------------------------------------------------------------------------------------
# selections.yaml
# ---------------------------------------------------------------------------------------------------------------------

_selections = Keys("selections.yaml", Load("selections.yaml"),
                   ("muon_pt_cut", "mass_window", "kin_slices", "sigmaeffnew_slices", "histogram_selections"))

MUON_PT_CUT = Pair("selections.yaml: muon_pt_cut", _selections["muon_pt_cut"])  # (low, high) GeV, both muons
MASS_WINDOW = Pair("selections.yaml: mass_window", _selections["mass_window"])  # (low, high) GeV

# kinematic slices [low, high[ of the DY: the slices of each kind, the quantity it cuts on (Filter expression), and its
# matplotlib symbol and unit
KIN_SLICES, KIN_EXPR, KIN_LABEL_MPL = {}, {}, {}
for _kind, _slice in Keys("selections.yaml: kin_slices", _selections["kin_slices"], ("mass", "pt", "rapidity", "Ht")).items():
    _where = f"selections.yaml: kin_slices: {_kind}"
    Keys(_where, _slice, ("expr", "label", "unit", "bins"))
    KIN_SLICES[_kind] = Slices(f"{_where}: bins", _slice["bins"])
    KIN_EXPR[_kind] = Text(f"{_where}: expr", _slice["expr"])
    KIN_LABEL_MPL[_kind] = (Text(f"{_where}: label", _slice["label"]), Text(f"{_where}: unit", _slice["unit"]))

# slices of SigmaEffNew(): {kind: {"bins", "expr", "tag", "label", "unit"}}
SIGMAEFFNEW_SLICES = {}
for _kind, _slice in Keys("selections.yaml: sigmaeffnew_slices", _selections["sigmaeffnew_slices"],
                          ("mass", "rapidity", "pt")).items():
    _where = f"selections.yaml: sigmaeffnew_slices: {_kind}"
    Keys(_where, _slice, ("expr", "tag", "label", "unit", "bins"))
    SIGMAEFFNEW_SLICES[_kind] = {"bins": Slices(f"{_where}: bins", _slice["bins"]),
                                 **{key: Text(f"{_where}: {key}", _slice[key]) for key in ("expr", "tag", "label", "unit")}}

# DY selections of make_histos.py (selection.py, HistogramSelections()): the quantities sliced one at a time (KIN_SLICES),
# the dimuon pT cuts (None: no cut) and the quantities sliced two at a time (SIGMAEFFNEW_SLICES)
_hist_sel = Keys("selections.yaml: histogram_selections", _selections["histogram_selections"],
                 ("slices", "dimuon_pt_cuts", "two_slices"))
HISTOGRAM_SLICES = Names("selections.yaml: histogram_selections: slices", _hist_sel["slices"])
HISTOGRAM_TWO_SLICES = Names("selections.yaml: histogram_selections: two_slices", _hist_sel["two_slices"])
for _key, _kinds, _allowed in (("slices", HISTOGRAM_SLICES, KIN_SLICES), ("two_slices", HISTOGRAM_TWO_SLICES, SIGMAEFFNEW_SLICES)):
    for _kind in _kinds:
        if _kind not in _allowed:
            raise ConfigError(f"selections.yaml: histogram_selections: {_key}: {_kind} is not one of {list(_allowed)}")
    if len(set(_kinds)) != len(_kinds):
        raise ConfigError(f"selections.yaml: histogram_selections: {_key}: {_kinds} has a quantity twice")
_pt_cuts = _hist_sel["dimuon_pt_cuts"]
if not isinstance(_pt_cuts, list) or not _pt_cuts:
    raise ConfigError(f"selections.yaml: histogram_selections: dimuon_pt_cuts: expected a list, got {_pt_cuts!r}")
HISTOGRAM_PT_CUTS = [None if _cut is None else float(Number("selections.yaml: histogram_selections: dimuon_pt_cuts", _cut))
                     for _cut in _pt_cuts]
if len(set(HISTOGRAM_PT_CUTS)) != len(HISTOGRAM_PT_CUTS):
    raise ConfigError(f"selections.yaml: histogram_selections: dimuon_pt_cuts: {_pt_cuts} has a cut twice")


# ---------------------------------------------------------------------------------------------------------------------
# observables.yaml
# ---------------------------------------------------------------------------------------------------------------------

_observables = Keys("observables.yaml", Load("observables.yaml"),
                    ("observables", "variance_binning", "btilde_bins", "quantile_bins", "btilde_map", "fine_binning"))

# ROOT label, matplotlib label and binning of each observable ([n_bins, min, max] or bin edges)
VARIABLES, VARIABLESFORPYTHON, BINNING = {}, {}, {}
for _var, _observable in Mapping("observables.yaml: observables", _observables["observables"]).items():
    _where = f"observables.yaml: observables: {_var}"
    Keys(_where, _observable, ("label", "label_mpl", "binning"))
    VARIABLES[_var] = Text(f"{_where}: label", _observable["label"])
    VARIABLESFORPYTHON[_var] = Text(f"{_where}: label_mpl", _observable["label_mpl"])
    BINNING[_var] = Binning(f"{_where}: binning", _observable["binning"])

# bin edges of the rapidity variance method
VARIANCE_EDGES = {}
for _var, _edges in Mapping("observables.yaml: variance_binning", _observables["variance_binning"]).items():
    if _var not in VARIABLES:
        raise ConfigError(f"observables.yaml: variance_binning: {_var} is not in observables")
    VARIANCE_EDGES[_var] = Edges(f"observables.yaml: variance_binning: {_var}", _edges)

# bins of the estimated impact parameter b~ of the plots against it outside of SigmaEffNew() (its b bins)
_btilde = Keys("observables.yaml: btilde_bins", _observables["btilde_bins"], ("n_bins", "min", "max"))
_n_bins, _low, _high = Binning("observables.yaml: btilde_bins", _btilde)
IP_B_BINS = np.linspace(_low, _high, _n_bins + 1)

# bins of the quantile q = 1 - CDF(x) (--axis quantile): numpy.arange segments, as the plotting code makes them
_segments = _observables["quantile_bins"]
if not isinstance(_segments, list) or not _segments:
    raise ConfigError(f"observables.yaml: quantile_bins: expected a list of segments {{start, stop, step}}, got {_segments!r}")
_parts = []
for _i, _segment in enumerate(_segments):
    _where = f"observables.yaml: quantile_bins: segment {_i + 1}"
    Keys(_where, _segment, ("start", "stop", "step"))
    _start, _stop = Pair(_where, [_segment["start"], _segment["stop"]])
    _step = Number(f"{_where}: step", _segment["step"])
    if _step <= 0:
        raise ConfigError(f"{_where}: step must be positive, got {_step}")
    _parts.append(np.arange(_start, _stop, _step))
QUANTILE_BINS = np.concatenate(_parts)
if np.any(np.diff(QUANTILE_BINS) <= 0) or QUANTILE_BINS[0] < 0 or QUANTILE_BINS[-1] > 1 + 1e-9:
    raise ConfigError(f"observables.yaml: quantile_bins: the edges must increase within [0, 1], got {QUANTILE_BINS.tolist()}")

# the b~ map of make_enhancement.py: CDF of MinBias linear between the edges of BINNING ("binning") or FINE_EDGES ("fine")
_btilde_map = Keys("observables.yaml: btilde_map", _observables["btilde_map"], ("cdf_binning",))
CDF_BINNING = _btilde_map["cdf_binning"]
if CDF_BINNING not in ("binning", "fine"):
    raise ConfigError(f"observables.yaml: btilde_map: cdf_binning is 'binning' or 'fine', not {CDF_BINNING!r}")

# fine binning of the event-activity observables in make_histos.py: FINE_EDGES {observable: bin edges}, regular bins of
# width step from min to max. Every edge of BINNING and VARIANCE_EDGES must be one of them (exactly, as a number), so
# that their histograms are sums of fine bins
# FINE_DISCRETE: the observables with integer values (discrete: true), all events of a fine bin at its lower edge
FINE_EDGES, FINE_DISCRETE = {}, set()
for _var, _fine in Mapping("observables.yaml: fine_binning", _observables["fine_binning"]).items():
    _where = f"observables.yaml: fine_binning: {_var}"
    if _var not in VARIABLES:
        raise ConfigError(f"{_where}: {_var} is not in observables")
    Keys(_where, _fine, ("step", "min", "max"), optional=("discrete",))
    _step = Number(f"{_where}: step", _fine["step"])
    _low, _high = Pair(_where, [_fine["min"], _fine["max"]])
    _n = round((_high - _low) / _step)
    if _step <= 0 or _n < 1 or _low + _n * _step != _high:
        raise ConfigError(f"{_where}: max - min = {_high - _low} is not a whole number of steps {_step}")
    _discrete = _fine.get("discrete", False)
    if not isinstance(_discrete, bool):
        raise ConfigError(f"{_where}: discrete is true or false, got {_discrete!r}")
    if _discrete:
        if _step != 1 or _low != int(_low):
            raise ConfigError(f"{_where}: a discrete observable needs step 1 and an integer min")
        FINE_DISCRETE.add(_var)
    FINE_EDGES[_var] = [float(_low + _k * _step) for _k in range(_n + 1)]
    _fine_set = set(FINE_EDGES[_var])
    for _name, _coarse in (("binning", BINNING[_var]), ("variance_binning", VARIANCE_EDGES.get(_var, []))):
        if len(_coarse) == 3 and _name == "binning":
            _coarse = list(np.linspace(_coarse[1], _coarse[2], int(_coarse[0]) + 1))
        _outside = [_x for _x in _coarse if _x not in _fine_set]
        if _outside:
            raise ConfigError(f"{_where}: the edges {_outside} of its {_name} are not edges of the fine binning (step "
                              f"{_step} from {_low} to {_high})")


# ---------------------------------------------------------------------------------------------------------------------
# plots.yaml
# ---------------------------------------------------------------------------------------------------------------------

_plots = Keys("plots.yaml", Load("plots.yaml"), ("yield_variables", "cms_yields_mll", "cms_groups_mll"))

# yields printed in the terminal for these plots
YIELD_VARIABLES = Names("plots.yaml: yield_variables", _plots["yield_variables"])
for _var in YIELD_VARIABLES:
    if _var not in VARIABLES:
        raise ConfigError(f"plots.yaml: yield_variables: {_var} is not in observables.yaml")

# CMS m(mumu) yields {group: (yield, uncertainty)} and the members of each group (Zmumu: the DY MC, and backgrounds)
CMS_YIELDS_MLL = {_group: Pair(f"plots.yaml: cms_yields_mll: {_group}", _value, increasing=False)
                  for _group, _value in Mapping("plots.yaml: cms_yields_mll", _plots["cms_yields_mll"]).items()}
if "Data" not in CMS_YIELDS_MLL:
    raise ConfigError("plots.yaml: cms_yields_mll needs Data")
CMS_GROUPS_MLL = {}
for _group, _members in Mapping("plots.yaml: cms_groups_mll", _plots["cms_groups_mll"]).items():
    _where = f"plots.yaml: cms_groups_mll: {_group}"
    if _group not in CMS_YIELDS_MLL:
        raise ConfigError(f"{_where}: no yield of this group in cms_yields_mll")
    CMS_GROUPS_MLL[_group] = Names(_where, _members)
    for _member in CMS_GROUPS_MLL[_group]:
        if _member != "Zmumu" and _member not in BACKGROUNDS:
            raise ConfigError(f"{_where}: {_member} is neither Zmumu nor a background of samples.yaml")
