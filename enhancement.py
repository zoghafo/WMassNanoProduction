"""Enhancement factor Omega and effective cross section sigma_eff from histograms, as the plotting code computes them.

Omega in a bin (of the observable, the quantile q or b~): the DY distribution divided by the MinBias one, each
normalised to unit area over the bins without under- and overflow (NormaliseHist(), TH1::Divide in Histograms()): 0
where MinBias is empty, NaN without DY. Its uncertainty from both statistical uncertainties in quadrature (independent
samples, as TH1::Divide).

sigma_eff / sigma_0 of a DY selection, as SigmaEffNew(): sum_i a_i E_i / sum_i a_i E_i^2 over the b~ bins, with
a_i = pi (b_high^2 - b_low^2) the area of b~ bin i in the impact parameter plane and E_i the enhancement factor in it,
DY and MinBias each normalised to unit area and, with binweight (the default of the plotting code), divided by the bin
width, which cancels up to rounding. NaN without DY (sum <= 0) or with E = 0 in all bins.
Local sigma_eff(b~) / sigma_0 = 1 / E(b~) per b~ bin: NaN where E <= 0, without DY, or with fewer than LOCAL_MIN_DY DY
events in the bin (sum of the weights, for the data after the background subtraction).

All functions take the bins without under- and overflow: DY [selection, bin], MinBias [bin].
"""
import numpy as np

LOCAL_MIN_DY = 10


def Omega(dy, dy_sumw2, mb, mb_sumw2):
    # (value, uncertainty) [selection, bin] of DY / MinBias
    dy, dy_sumw2 = np.asarray(dy, dtype=float), np.asarray(dy_sumw2, dtype=float)
    mb, mb_sumw2 = np.asarray(mb, dtype=float), np.asarray(mb_sumw2, dtype=float)
    dy_total = dy.sum(axis=-1, keepdims=True)
    mb_total = mb.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        dy_n, dy_e = dy / dy_total, np.sqrt(np.abs(dy_sumw2)) / dy_total
        mb_n, mb_e = mb / mb_total, np.sqrt(np.abs(mb_sumw2)) / mb_total
        value = np.where(mb_n != 0, dy_n / mb_n, 0.0)
        error = np.where(mb_n != 0, np.sqrt(dy_e ** 2 * mb_n ** 2 + mb_e ** 2 * dy_n ** 2) / mb_n ** 2, 0.0)
    no_dy = ~(dy_total > 0)
    return np.where(no_dy, np.nan, value), np.where(no_dy, np.nan, error)


def _Enhancement(dy, mb, b_edges, binweight):
    # E [selection, b~ bin] and the DY sum per selection, as Enhancement() of SigmaEffNew()
    widths = np.diff(b_edges)
    scale = widths if binweight else np.ones_like(widths)
    mb_norm = mb / mb.sum() / scale
    total = dy.sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        E = np.where(mb_norm != 0, (dy / total[:, None] / scale) / mb_norm, 0.0)
    return E, total


def SigmaEff(dy, mb, b_edges, binweight=True):
    # sigma_eff / sigma_0 [selection]
    dy, mb, b_edges = np.asarray(dy, dtype=float), np.asarray(mb, dtype=float), np.asarray(b_edges, dtype=float)
    areas = np.pi * (b_edges[1:] ** 2 - b_edges[:-1] ** 2)
    E, total = _Enhancement(dy, mb, b_edges, binweight)
    with np.errstate(divide="ignore", invalid="ignore"):
        numerator, denominator = E @ areas, E ** 2 @ areas
        return np.where((total > 0) & (denominator != 0), numerator / denominator, np.nan)


def LocalSigmaEff(dy, mb, b_edges, binweight=True):
    # local sigma_eff(b~) / sigma_0 [selection, b~ bin]
    dy, mb, b_edges = np.asarray(dy, dtype=float), np.asarray(mb, dtype=float), np.asarray(b_edges, dtype=float)
    E, total = _Enhancement(dy, mb, b_edges, binweight)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where((E > 0) & (total > 0)[:, None] & (dy >= LOCAL_MIN_DY), 1.0 / E, np.nan)
