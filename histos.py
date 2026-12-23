"""Histogram files of make_histos.py: one HDF5 file per sample, <HISTOGRAMS_DIR>/observables_<tag>/<sample>.h5.

Nothing in them is scaled: a file holds the sums of the event weights (nominal_weight) of its sample, and the scale of
the sample to xsec * lumi as an attribute. Every histogram has its under- and overflow bins (the first and last bin).

    attributes           format, sample, role, group, scale (NaN: none), label, colour, maxevents (-1: all events),
                         events (after the genWeight veto of the MC), commit, created
    config/<file>        the YAML files of configurations/ the histograms were made with (text)
    selections/          the DY selections (DY samples only): tag, key (JSON: [mz, [[quantity, low, high], ...], pT
                         cut]), expr, variance (True: also in the sums of the variance method)
    observables/<obs>/   edges (fine binning), sumw, sumw2: [selection, bin] (DY samples), [bin] (MinBias)
    variance/<obs>/      edges (fine binning), selections (index of each row in selections/), and per sum S0, S1, S2,
                         T0 ... T4: [row, bin] (DY samples), [bin] (MinBias)
    dimuon/<var>/        edges (binning of observables.yaml), sumw, sumw2: [bin], with the mZ filters (DY samples)

The sums of the variance method of the event rapidity y (y_had) and the weight w of the events in a bin: S_k = sum of
w*y^k (k = 0, 1, 2) and T_k = sum of w^2*y^k (k = 0 ... 4); events without y (no PF candidates) are left out.

    f = HistogramFile(path)
    f.meta["scale"], f.selections[i]["tag"]
    h = f.Observable("nPFCands")        # hist.Hist: [selection (tags), nPFCands] or [nPFCands], weighted
    edges, sumw, sumw2 = f.ObservableArrays("nPFCands")
    edges, rows, sums = f.VarianceSums("nPFCands")   # sums["S0"][row, bin]; rows: index in f.selections
    h = f.Dimuon("DiMuon_Mass")
"""
import json
import os
import subprocess

import h5py
import numpy as np

FORMAT = 1
SUMS = ("S0", "S1", "S2", "T0", "T1", "T2", "T3", "T4")
_COMPRESSION = {"compression": "gzip", "compression_opts": 4, "shuffle": True}


def GitCommit():
    # short commit of the code, "+uncommitted changes" if its Python files or configurations differ from it; "unknown"
    # outside of git (the copies of the validation jobs)
    from config import CODE_DIR
    try:
        commit = subprocess.run(["git", "-C", CODE_DIR, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", CODE_DIR, "status", "--porcelain", "--untracked-files=no", "--", "*.py", "configurations"],
                               capture_output=True, text=True).stdout.strip()
        return (commit or "unknown") + ("+uncommitted changes" if dirty else "")
    except OSError:
        return "unknown"


def _Strings(group, name, values):
    group.create_dataset(name, data=np.array(values, dtype=object), dtype=h5py.string_dtype())


def KeyJSON(key):
    # selection key (selection.py, SelectionKey()) as JSON text
    mz, cuts, pt_cut = key
    return json.dumps([mz, [list(c) for c in cuts], pt_cut])


def KeyFromJSON(text):
    mz, cuts, pt_cut = json.loads(text)
    return (bool(mz), tuple((kin, float(low), float(high)) for kin, low, high in cuts), None if pt_cut is None else float(pt_cut))


def WriteSampleFile(path, meta, selections, observables, variance, dimuon, configs):
    # meta: attributes; selections: [{"tag", "key", "expr", "variance"}] (empty for MinBias); observables {obs: (edges,
    # sumw, sumw2)}; variance {obs: (edges, rows, {sum: contents})}; dimuon {var: (edges, sumw, sumw2)}; configs {file:
    # text}. Written to a temporary file and then renamed: a file is complete or not there
    tmp = f"{path}.{os.getpid()}.tmp"
    with h5py.File(tmp, "w") as f:
        f.attrs["format"] = FORMAT
        for key, value in meta.items():
            f.attrs[key] = np.nan if value is None else value
        config = f.create_group("config")
        for name, text in configs.items():
            config.create_dataset(name, data=text, dtype=h5py.string_dtype())
        group = f.create_group("selections")
        _Strings(group, "tag", [s["tag"] for s in selections])
        _Strings(group, "key", [KeyJSON(s["key"]) for s in selections])
        _Strings(group, "expr", [s["expr"] for s in selections])
        group.create_dataset("variance", data=np.array([s["variance"] for s in selections], dtype=bool))
        group = f.create_group("observables")
        for obs, (edges, sumw, sumw2) in observables.items():
            g = group.create_group(obs)
            g.create_dataset("edges", data=np.asarray(edges, dtype=float))
            g.create_dataset("sumw", data=sumw, **_COMPRESSION)
            g.create_dataset("sumw2", data=sumw2, **_COMPRESSION)
        group = f.create_group("variance")
        for obs, (edges, rows, sums) in variance.items():
            g = group.create_group(obs)
            g.create_dataset("edges", data=np.asarray(edges, dtype=float))
            g.create_dataset("selections", data=np.asarray(rows, dtype=np.int64))
            for name in SUMS:
                g.create_dataset(name, data=sums[name], **_COMPRESSION)
        group = f.create_group("dimuon")
        for var, (edges, sumw, sumw2) in dimuon.items():
            g = group.create_group(var)
            g.create_dataset("edges", data=np.asarray(edges, dtype=float))
            g.create_dataset("sumw", data=sumw)
            g.create_dataset("sumw2", data=sumw2)
    os.replace(tmp, path)


class HistogramFile:
    # one file of make_histos.py, read into memory
    def __init__(self, path):
        self.path = path
        with h5py.File(path, "r") as f:
            if f.attrs.get("format") != FORMAT:
                raise ValueError(f"{path}: format {f.attrs.get('format')}, this code reads format {FORMAT}")
            self.meta = {key: (value.item() if isinstance(value, np.generic) else value) for key, value in f.attrs.items()}
            self.configs = {name: f["config"][name][()].decode() for name in f["config"]}
            sel = f["selections"]
            self.selections = [{"tag": tag.decode(), "key": KeyFromJSON(key.decode()), "expr": expr.decode(), "variance": bool(v)}
                               for tag, key, expr, v in zip(sel["tag"][:], sel["key"][:], sel["expr"][:], sel["variance"][:])]
            self._observables = {obs: tuple(g[name][:] for name in ("edges", "sumw", "sumw2")) for obs, g in f["observables"].items()}
            self._variance = {obs: (g["edges"][:], g["selections"][:], {name: g[name][:] for name in SUMS})
                              for obs, g in f["variance"].items()}
            self._dimuon = {var: tuple(g[name][:] for name in ("edges", "sumw", "sumw2")) for var, g in f["dimuon"].items()}
        self.index = {s["key"]: i for i, s in enumerate(self.selections)}  # selection key: row

    @property
    def observables(self):
        return list(self._observables)

    @property
    def dimuon_variables(self):
        return list(self._dimuon)

    def ObservableArrays(self, obs):
        return self._observables[obs]

    def VarianceSums(self, obs):
        return self._variance[obs]

    def DimuonArrays(self, var):
        return self._dimuon[var]

    def _Hist(self, name, edges, sumw, sumw2, with_selections):
        import hist  # only for the hist objects
        axes = [hist.axis.Variable(edges, name=name, underflow=True, overflow=True)]
        if with_selections:
            # a category axis has an overflow bin ("other"), which stays empty
            axes.insert(0, hist.axis.StrCategory([s["tag"] for s in self.selections], name="selection"))
        h = hist.Hist(*axes, storage=hist.storage.Weight())
        view = h.view(flow=True)
        rows = slice(0, len(self.selections)) if with_selections else slice(None)
        view["value"][rows] = sumw
        view["variance"][rows] = sumw2
        return h

    def Observable(self, obs):
        edges, sumw, sumw2 = self._observables[obs]
        return self._Hist(obs, edges, sumw, sumw2, with_selections=sumw.ndim == 2)

    def Dimuon(self, var):
        return self._Hist(var, *self._dimuon[var], with_selections=False)


def Rebin(sumw, fine_edges, coarse_edges):
    # contents of the fine bins (last axis, with under- and overflow) summed into coarse bins whose edges are fine edges:
    # the coarse underflow gets the fine bins below its first edge, its overflow those above its last edge
    fine_edges, coarse_edges = np.asarray(fine_edges), np.asarray(coarse_edges)
    positions = np.searchsorted(fine_edges, coarse_edges)
    if not np.array_equal(fine_edges[np.minimum(positions, len(fine_edges) - 1)], coarse_edges):
        raise ValueError(f"the coarse edges {coarse_edges} are not all fine edges")
    # fine bin i (1 ... n) is [edge i-1, edge i[; with flow index: underflow 0, bins 1 ... n, overflow n+1
    bounds = np.concatenate([[0], positions + 1, [sumw.shape[-1]]])  # fine flow indices where each coarse bin starts
    return np.stack([sumw[..., low:high].sum(axis=-1) for low, high in zip(bounds[:-1], bounds[1:])], axis=-1)
