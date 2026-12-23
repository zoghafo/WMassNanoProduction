#!/usr/bin/env python3
"""Enhancement factors from the histogram files of make_histos.py, without an event loop: one file enhancement_<tag>.h5.

Reads every <sample>.h5 of a folder of make_histos.py (<histograms_dir>/observables_<tag>/) and, per event-activity
observable:
  1. the b~ maps (ipmap.py): the CDF of the observable in MinBias data and in MinBias MC, linear between the edges of
     the binning of observables.yaml or of the fine binning (btilde_map: cdf_binning, or --cdf-binning)
  2. the histograms of every sample on three axes: the observable (binning of observables.yaml), the quantile q
     (quantile_bins) and b~ (btilde_bins). As in the plotting code, the DY data and MinBias data with the data map, the
     DY MC, the backgrounds and MinBias MC with the MC map
  3. background subtraction on each axis: the DY data minus each background scaled to xsec * lumi, in the order of
     BACKGROUNDS (on the q and b~ axes after mapping, as in the plotting code: the backgrounds with the MC map)
  4. Omega = DY / MinBias on each axis, each normalised to unit area: data (minus the backgrounds) and MC (enhancement.py)
  5. sigma_eff / sigma_0 and the local sigma_eff(b~) / sigma_0 of every DY selection, data and MC (enhancement.py)

Output, <histograms_dir>/enhancement_<tag>.h5 (arrays with under- and overflow unless noted):
    attributes                   format, tag, input, cdf_binning, maxevents (-1: all events), mc_scale (DY MC, to
                                 xsec * lumi), commit, created
    config/<file>                the YAML files of this run (text)
    selections/                  tag, key, expr of the DY selections (the rows of the DY arrays), from make_histos.py
    backgrounds/                 sample, group, scale of the subtracted backgrounds
    <obs>/maps/{data,MC}/        edges, cdf of the b~ maps
    <obs>/<axis>/edges           axis: observable, quantile or btilde
    <obs>/<axis>/<series>/       sumw, sumw2; series: data_DY (DY data), data_DY_sub (DY data minus the backgrounds),
                                 MC_DY (scaled to xsec * lumi), bkg_<group> (each background group, scaled), all
                                 [selection, bin]; data_MB, MC_MB [bin]
    <obs>/<axis>/omega_{data,MC}/  value, error [selection, bin] without under- and overflow
    <obs>/btilde/sigma_eff/{data,MC}        [selection]
    <obs>/btilde/local_sigma_eff/{data,MC}  [selection, b~ bin] without under- and overflow

Usage:
    python3 make_enhancement.py                                  # observables_full/ -> enhancement_full.h5
    python3 make_enhancement.py --tag 10000events                # observables_10000events/ -> enhancement_10000events.h5
    python3 make_enhancement.py --input <folder> --out <file>    # any folder of make_histos.py
    python3 make_enhancement.py --cdf-binning binning            # the CDF in the binning of the plotting code
"""
import argparse
import glob
import os
import time

import h5py
import numpy as np

from background import AddSquared, Subtract
from config import BACKGROUNDS, BINNING, CDF_BINNING, CONFIG_DIR, FINE_DISCRETE, HISTOGRAMS_DIR, IP_B_BINS, QUANTILE_BINS, ROLES
from enhancement import LocalSigmaEff, Omega, SigmaEff
from histos import KeyJSON, GitCommit, HistogramFile, Rebin
from ipmap import CDFEdges, Move, QuantileMap, TransferMatrix

FORMAT = 1
_COMPRESSION = {"compression": "gzip", "compression_opts": 4, "shuffle": True}


def AxisEdges(obs):
    # the edges of the three axes of an observable
    return {"observable": np.array(BINNING[obs], dtype=float) if len(BINNING[obs]) != 3 else CDFEdges(obs, "binning"),
            "quantile": np.asarray(QUANTILE_BINS, dtype=float), "btilde": np.asarray(IP_B_BINS, dtype=float)}


def LoadFiles(folder):
    # {role: HistogramFile} of the main samples and [(group, sample, HistogramFile)] of the backgrounds in the order of
    # BACKGROUNDS; the DY files must have the same selections
    files = [HistogramFile(path) for path in sorted(glob.glob(os.path.join(folder, "*.h5")))]
    if not files:
        raise SystemExit(f"no histogram files of make_histos.py in {folder}")
    main = {f.meta["role"]: f for f in files if f.meta["role"] in ROLES}
    missing = [role for role in ROLES if role not in main]
    if missing:
        raise SystemExit(f"{folder}: no file of {missing}")
    by_name = {f.meta["sample"]: f for f in files if f.meta["role"] == "background"}
    backgrounds = [(group, sample, by_name[sample]) for group, b in BACKGROUNDS.items() for sample in b["samples"] if sample in by_name]
    absent = [sample for b in BACKGROUNDS.values() for sample in b["samples"] if sample not in by_name]
    if absent:
        print(f"Warning: no file of the backgrounds {absent}: not subtracted")
    tags = [s["tag"] for s in main["data_DY"].selections]
    for f in [main["MC_DY"]] + [f for _, _, f in backgrounds]:
        if [s["tag"] for s in f.selections] != tags:
            raise SystemExit(f"{f.path}: other DY selections than {main['data_DY'].path}")
    maxevents = {f.meta.get("maxevents") for f in files}
    if len(maxevents) > 1:
        print(f"Warning: the files were made with different --maxevents: {sorted(maxevents)}")
    return main, backgrounds


def Scaled(f, sumw, sumw2):
    scale = f.meta["scale"]
    return sumw * scale, sumw2 * scale ** 2


def Observable(obs, main, backgrounds, cdf_binning):
    # all results of one observable: {"maps": {...}, axis: {...}}; None without MinBias
    fine_edges = main["data_DY"].ObservableArrays(obs)[0]
    for f in list(main.values()) + [f for _, _, f in backgrounds]:
        if not np.array_equal(f.ObservableArrays(obs)[0], fine_edges):
            raise SystemExit(f"{f.path}: other fine bins of {obs} than {main['data_DY'].path}")
    cdf_edges = CDFEdges(obs, cdf_binning)
    maps = {"data": QuantileMap(main["data_MB"].ObservableArrays(obs)[1], fine_edges, cdf_edges),
            "MC": QuantileMap(main["MC_MB"].ObservableArrays(obs)[1], fine_edges, cdf_edges)}
    if any(m is None for m in maps.values()):
        print(f"{obs}: empty MinBias histogram, left out")
        return None
    result = {"maps": maps}
    for axis, edges in AxisEdges(obs).items():
        if axis == "observable":
            def MoveTo(sumw, which, edges=edges):
                return Rebin(sumw, fine_edges, edges)
        else:
            matrices = {which: TransferMatrix(fine_edges, *maps[which], edges, axis, obs in FINE_DISCRETE) for which in maps}

            def MoveTo(sumw, which, matrices=matrices):
                return Move(sumw, matrices[which])

        def Series(f, which):
            _, sumw, sumw2 = f.ObservableArrays(obs)
            return MoveTo(sumw, which), MoveTo(sumw2, which)

        series = {"data_DY": Series(main["data_DY"], "data"), "MC_DY": Scaled(main["MC_DY"], *Series(main["MC_DY"], "MC")),
                  "data_MB": Series(main["data_MB"], "data"), "MC_MB": Series(main["MC_MB"], "MC")}
        moved = [(f.meta["scale"], group, Series(f, "MC")) for group, _, f in backgrounds]
        data, data_w2 = series["data_DY"]
        series["data_DY_sub"] = (Subtract(data, [(scale, w) for scale, _, (w, _) in moved]),
                                 AddSquared(data_w2, [(scale, w2) for scale, _, (_, w2) in moved]))
        for group in BACKGROUNDS:
            parts = [(scale, w, w2) for scale, g, (w, w2) in moved if g == group]
            if parts:
                series[f"bkg_{group}"] = (sum(scale * w for scale, w, _ in parts), sum(scale ** 2 * w2 for scale, _, w2 in parts))
        inner = {name: (w[..., 1:-1], w2[..., 1:-1]) for name, (w, w2) in series.items()}
        result[axis] = {"edges": edges, "series": series,
                        "omega_data": Omega(*inner["data_DY_sub"], *inner["data_MB"]),
                        "omega_MC": Omega(*inner["MC_DY"], *inner["MC_MB"])}
        if axis == "btilde":
            for name, dy, mb in (("data", inner["data_DY_sub"][0], inner["data_MB"][0]), ("MC", inner["MC_DY"][0], inner["MC_MB"][0])):
                result[axis].setdefault("sigma_eff", {})[name] = SigmaEff(dy, mb, edges)
                result[axis].setdefault("local_sigma_eff", {})[name] = LocalSigmaEff(dy, mb, edges)
    return result


def Write(path, meta, selections, backgrounds, results, configs):
    tmp = f"{path}.{os.getpid()}.tmp"
    with h5py.File(tmp, "w") as f:
        f.attrs["format"] = FORMAT
        for key, value in meta.items():
            f.attrs[key] = value
        group = f.create_group("config")
        for name, text in configs.items():
            group.create_dataset(name, data=text, dtype=h5py.string_dtype())
        group = f.create_group("selections")
        for name, values in (("tag", [s["tag"] for s in selections]), ("key", [KeyJSON(s["key"]) for s in selections]),
                             ("expr", [s["expr"] for s in selections])):
            group.create_dataset(name, data=np.array(values, dtype=object), dtype=h5py.string_dtype())
        group = f.create_group("backgrounds")
        for name, values in (("sample", [s for _, s, _ in backgrounds]), ("group", [g for g, _, _ in backgrounds])):
            group.create_dataset(name, data=np.array(values, dtype=object), dtype=h5py.string_dtype())
        group.create_dataset("scale", data=np.array([b.meta["scale"] for _, _, b in backgrounds], dtype=float))
        for obs, result in results.items():
            g_obs = f.create_group(obs)
            for which, (edges, cdf) in result["maps"].items():
                g = g_obs.create_group(f"maps/{which}")
                g.create_dataset("edges", data=edges)
                g.create_dataset("cdf", data=cdf)
            for axis in ("observable", "quantile", "btilde"):
                r = result[axis]
                g_axis = g_obs.create_group(axis)
                g_axis.create_dataset("edges", data=r["edges"])
                for name, (sumw, sumw2) in r["series"].items():
                    g = g_axis.create_group(name)
                    g.create_dataset("sumw", data=sumw, **_COMPRESSION)
                    g.create_dataset("sumw2", data=sumw2, **_COMPRESSION)
                for name in ("omega_data", "omega_MC"):
                    g = g_axis.create_group(name)
                    g.create_dataset("value", data=r[name][0], **_COMPRESSION)
                    g.create_dataset("error", data=r[name][1], **_COMPRESSION)
                for kind in ("sigma_eff", "local_sigma_eff"):
                    for which, values in r.get(kind, {}).items():
                        g_axis.create_dataset(f"{kind}/{which}", data=values)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tag", default="full", help="the folder observables_<tag> of make_histos.py (default: full)")
    parser.add_argument("--input", default=None, help="folder of make_histos.py (default: <histograms_dir>/observables_<tag>)")
    parser.add_argument("--out", default=None, help="output file (default: <histograms_dir>/enhancement_<tag>.h5)")
    parser.add_argument("--cdf-binning", choices=("binning", "fine"), default=CDF_BINNING,
                        help=f"binning of the CDF of the b~ maps (default from observables.yaml: {CDF_BINNING})")
    args = parser.parse_args()

    start = time.time()
    folder = os.path.abspath(args.input or os.path.join(HISTOGRAMS_DIR, f"observables_{args.tag}"))
    name = os.path.basename(folder.rstrip("/"))
    tag = name.removeprefix("observables_") if args.input else args.tag
    out = os.path.abspath(args.out or os.path.join(HISTOGRAMS_DIR, f"enhancement_{tag}.h5"))
    main_files, backgrounds = LoadFiles(folder)
    selections = main_files["data_DY"].selections
    observables = [obs for obs in main_files["data_DY"].observables if all(obs in f.observables for f in main_files.values())]
    print(f"make_enhancement.py: {folder}, {len(observables)} observables, {len(selections)} DY selections, "
          f"{len(backgrounds)} backgrounds, CDF of the b~ maps in the "
          f"{'fine binning' if args.cdf_binning == 'fine' else 'binning of observables.yaml'}")

    results = {}
    for obs in observables:
        result = Observable(obs, main_files, backgrounds, args.cdf_binning)
        if result is None:
            continue
        results[obs] = result
        sigma = result["btilde"]["sigma_eff"]
        inclusive = [i for i, s in enumerate(selections) if s["key"] == (False, (), None)]
        if inclusive:
            i = inclusive[0]
            print(f"  {obs}: sigma_eff / sigma_0 without selection: data {sigma['data'][i]:.4f}, MC {sigma['MC'][i]:.4f}")

    configs = {n: open(os.path.join(CONFIG_DIR, n)).read() for n in sorted(os.listdir(CONFIG_DIR)) if n.endswith(".yaml")}
    meta = {"tag": tag, "input": folder, "cdf_binning": args.cdf_binning,
            "maxevents": int(main_files["data_DY"].meta.get("maxevents", -1)), "mc_scale": float(main_files["MC_DY"].meta["scale"]),
            "commit": GitCommit(), "created": time.strftime("%Y-%m-%d %H:%M:%S")}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    Write(out, meta, selections, backgrounds, results, configs)
    print(f"make_enhancement.py: {out} ({os.path.getsize(out) / 1e6:.1f} MB) after {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()
