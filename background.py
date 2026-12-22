"""Background subtraction of the plotting code: the MC backgrounds of the DY (samples.py), each scaled to its
xsec * lumi, subtracted from the DY data, so that the DY data is Z -> mumu only, as the DY MC.

Two forms: ROOT histograms (Histograms()) and arrays of bin contents or sums (RapidityVarianceMethod(),
EnhancementFactorComparison(), SigmaEffNew()). In both the backgrounds are subtracted one after the other, in the order of
BACKGROUNDS, and the statistical uncertainties of data and backgrounds add in quadrature.
"""
import numpy as np


def SubtractHists(h_data, backgrounds):
    # h_data minus each background histogram times its scale, in place: backgrounds [(histogram, scale)], scale 1.0 for a
    # histogram already scaled to xsec * lumi. TH1::Add: the errors of data and backgrounds in quadrature (Sumw2)
    for h_bkg, scale in backgrounds:
        h_data.Add(h_bkg, -scale)


def PrintHistShare(name, h_data, background_hists, data_integral):
    # print the share of the subtracted backgrounds (histograms scaled to xsec * lumi) in the DY data (data_integral: before
    # the subtraction), and the number of bins of h_data below 0 after it
    if background_hists and data_integral > 0:
        background_share = sum(h.Integral() for h in background_hists) / data_integral
        n_negative = sum(h_data.GetBinContent(i) < 0 for i in range(1, h_data.GetNbinsX() + 1))
        print(f"{name}: subtracted backgrounds are {background_share * 100:.2f}% of the DY data"
              + (f", {n_negative} bins < 0 after the subtraction" if n_negative else ""))


def Subtract(data, backgrounds):
    # data minus the backgrounds: backgrounds [(scale, contents)], arrays of the same shape as data (sums of weights, sums
    # of w * y^k, bin contents)
    for scale, contents in backgrounds:
        data = data - scale * contents
    return data


def AddSquared(sumw2, backgrounds):
    # sums of squared weights (statistical uncertainty) of the data plus those of the backgrounds times scale^2
    for scale, contents in backgrounds:
        sumw2 = sumw2 + scale ** 2 * contents
    return sumw2


def Yield(backgrounds, n):
    # summed contents of the backgrounds times their scale along the first axis (the bins): an array of length n
    total = np.zeros(n)
    for scale, contents in backgrounds:
        total += (contents * scale).sum(axis=0)
    return total


def SubtractedShare(before, after):
    # share of the DY data removed by the subtraction: the yields before and after it
    return 1 - after / before
