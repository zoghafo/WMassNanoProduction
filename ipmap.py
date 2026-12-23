"""The quantile q and the estimated impact parameter b~ from the fine-binned histograms of make_histos.py.

The method of the plotting code (BuildQuantile(), ApplyQuantileAndIP(), SigmaEffNewQuantileMap()):
  - the CDF of the observable x in MinBias: the bin contents of its MinBias histogram (without under- and overflow)
    cumulated and divided by their sum, at the bin edges, linear in between; CDF(x) = 0 at or below the first edge and 1
    at or above the last edge
  - the quantile q = 1 - CDF(x) and the impact parameter b~ = sqrt(q)
The CDF is made in the binning of observables.yaml (cdf_binning: binning, as the plotting code) or in the fine binning
(cdf_binning: fine). Both are fine edges, so the CDF, q and b~ change linearly (q) within a fine bin.

The plotting code computes b~ for every event. Here only the fine-binned histograms are known, so each fine bin is moved
as a whole, with a transfer matrix from the fine bins to the bins of q or b~:
  - discrete observables (observables.yaml, discrete: true): all events of a fine bin are at its lower edge, so at one q;
    the bin goes into the q or b~ bin of that value, as each of its events would (the same as per event)
  - the others: the events are taken as spread evenly over the fine bin, so evenly over its q interval [q(high edge),
    q(low edge)]; the bin is split over the q or b~ bins in proportion to the overlap. Only the fine bins across a q or
    b~ bin edge are split: the approximation of working on histograms
  - under- and overflow of the fine binning: one value each (below the first edge q = 1, above the last the value at the
    last edge)
Bins of q and b~ as TH1::FindBin: [low, high[, below the first edge the underflow, at or above the last the overflow.

    edges, cdf = QuantileMap(mb_sumw, fine_edges, CDFEdges("nPFCands", "binning"))
    M = TransferMatrix(fine_edges, edges, cdf, IP_B_BINS, "btilde", discrete=True)
    sumw_b = sumw @ M          # [..., fine bin with flows] -> [..., b~ bin with flows]
"""
import numpy as np

from config import BINNING, FINE_EDGES
from histos import Rebin

AXES = ("quantile", "btilde")


def CDFEdges(var, cdf_binning):
    # the edges at which the CDF is known: the binning of observables.yaml ("binning") or the fine binning ("fine")
    if cdf_binning == "binning":
        binning = BINNING[var]
        if len(binning) == 3:  # [n_bins, min, max]: the edges as TAxis::GetBinLowEdge computes them
            n, low, high = int(binning[0]), float(binning[1]), float(binning[2])
            width = (high - low) / n
            return np.array([low + i * width for i in range(n + 1)])
        return np.array(binning, dtype=float)
    if cdf_binning == "fine":
        return np.array(FINE_EDGES[var], dtype=float)
    raise ValueError(f"cdf_binning is 'binning' or 'fine', not {cdf_binning!r}")


def QuantileMap(fine_sumw, fine_edges, cdf_edges):
    # (edges, cdf) of the CDF of a MinBias histogram in the fine binning [bin with under- and overflow], summed into the
    # bins of cdf_edges; None if it is empty. Cumulated bin by bin, as the plotting code
    contents = Rebin(np.asarray(fine_sumw, dtype=float), fine_edges, cdf_edges)[1:-1]
    total = 0.0
    for c in contents:  # as TH1::Integral: one bin after the other
        total += c
    if total <= 0:
        return None
    cdf, cumulative = [0.0], 0.0
    for c in contents:
        cumulative += c
        cdf.append(cumulative / total)
    return np.asarray(cdf_edges, dtype=float), np.array(cdf)


def Quantile(x, edges, cdf):
    # q = 1 - CDF(x), with the arithmetic of the C++ map of the plotting code
    x = np.asarray(x, dtype=float)
    i = np.clip(np.searchsorted(edges, x, side="right"), 1, len(edges) - 1)  # edges[i-1] <= x < edges[i]
    x1, x2, y1, y2 = edges[i - 1], edges[i], cdf[i - 1], cdf[i]
    value = y1 + (x - x1) * (y2 - y1) / (x2 - x1)
    value = np.where(x <= edges[0], 0.0, np.where(x >= edges[-1], 1.0, value))
    return 1.0 - value


def TransferMatrix(fine_edges, edges, cdf, target_edges, axis, discrete):
    # [fine bin, target bin], both with under- and overflow: the share of each fine bin that goes into each bin of q
    # (axis "quantile") or b~ (axis "btilde", b~ = sqrt(q)) with the map (edges, cdf)
    if axis not in AXES:
        raise ValueError(f"axis is one of {AXES}, not {axis!r}")
    fine = np.asarray(fine_edges, dtype=float)
    target = np.asarray(target_edges, dtype=float)
    n, m = len(fine) - 1, len(target) - 1

    def Bin(q):
        # flow index of the target bin of the value q (as TH1::FindBin: [low, high[)
        return np.searchsorted(target, np.sqrt(q) if axis == "btilde" else q, side="right")

    q_at = Quantile(fine, edges, cdf)  # q at every fine edge, decreasing
    q_high, q_low = q_at[:-1], q_at[1:]  # q at the low and the high edge of each fine bin
    M = np.zeros((n + 2, m + 2))
    M[0, Bin(1.0)] = 1.0  # underflow (x below the first fine edge): CDF 0
    M[n + 1, Bin(q_at[-1])] = 1.0  # overflow: the value at the last fine edge
    point = np.full(n, bool(discrete)) | (q_high == q_low)  # all events at one q
    rows = np.arange(1, n + 1)
    M[rows[point], Bin(q_high[point])] = 1.0
    spread = ~point
    if spread.any():
        target_q = target ** 2 if axis == "btilde" else target  # the target edges in q
        low, high = q_low[spread][:, None], q_high[spread][:, None]
        below = np.clip((target_q[None, :] - low) / (high - low), 0.0, 1.0)  # share of the fine bin below each edge
        shares = np.concatenate([below[:, :1], np.diff(below, axis=1), 1.0 - below[:, -1:]], axis=1)
        M[rows[spread]] = shares
    return M


def Move(sumw, M):
    # contents [..., fine bin with flows] moved into the target bins [..., target bin with flows]
    return np.asarray(sumw, dtype=float) @ M
