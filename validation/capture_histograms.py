#!/usr/bin/env python3
"""Run NanoAOD_Plotting.py and keep a copy of every histogram it fills, right after its event loop: before it is scaled,
backgrounds are subtracted or it is normalised. For the check of make_histos.py (compare_histos.py).

Run in a folder with a copy of the code (run_histos_check.py makes them), with the arguments of NanoAOD_Plotting.py:
    python3 capture_histograms.py --mode variancemethod --vars nPFCands --maxevents 10000
Writes captured.root (every histogram under its name; a repeated name gets "__2", "__3", ...) and declared.txt (the C++
code the plotting code declared, which holds the selections of SigmaEffNew()). The plots are made as usual.

How: the plotting code books its histograms with MakeHist() or RDataFrame and runs the event loops with
ROOT.RDF.RunGraphs() or GetValue(). Its module gets a MakeHist() whose result keeps a copy at its first GetValue(), and a
ROOT whose RDF.RunGraphs() keeps a copy of each histogram after running, and whose gInterpreter.Declare() keeps the code.
Nothing of the plotting code is changed.
"""
import os
import sys

sys.path.insert(0, os.getcwd())  # the code of the job folder

import ROOT  # noqa: E402

import NanoAOD_Plotting as plotting  # noqa: E402

captured = {}  # name: copy
declared = []  # code given to gInterpreter.Declare


def Keep(h):
    if not isinstance(h, ROOT.TH1):
        return
    name = h.GetName()
    if name in captured:
        n = 2
        while f"{name}__{n}" in captured:
            n += 1
        name = f"{name}__{n}"
    copy = h.Clone(name)
    copy.SetDirectory(ROOT.nullptr)
    captured[name] = copy


class Result:
    # result of MakeHist(): a copy of the histogram at the first GetValue() (after its event loop)
    def __init__(self, ptr):
        self._ptr = ptr
        self._kept = False

    def GetValue(self):
        h = self._ptr.GetValue()
        if not self._kept:
            Keep(h)
            self._kept = True
        return h

    def __getattr__(self, name):
        return getattr(self._ptr, name)


def Unwrap(handle):
    return handle._ptr if isinstance(handle, Result) else handle


_MakeHist = plotting.MakeHist


def MakeHist(*args, **kwargs):
    return Result(_MakeHist(*args, **kwargs))


class RDF:
    # ROOT.RDF whose RunGraphs() keeps a copy of each histogram after running
    def __getattr__(self, name):
        return getattr(ROOT.RDF, name)

    @staticmethod
    def RunGraphs(handles):
        handles = list(handles)
        n = ROOT.RDF.RunGraphs([Unwrap(h) for h in handles])
        for h in handles:
            if isinstance(h, Result):
                h.GetValue()
            else:
                Keep(h.GetValue())
        return n


class Interpreter:
    # ROOT.gInterpreter whose Declare() keeps the code
    def __getattr__(self, name):
        return getattr(ROOT.gInterpreter, name)

    @staticmethod
    def Declare(code):
        declared.append(code)
        return ROOT.gInterpreter.Declare(code)


class ROOTModule:
    RDF = RDF()
    gInterpreter = Interpreter()

    def __getattr__(self, name):
        return getattr(ROOT, name)


plotting.MakeHist = MakeHist
plotting.ROOT = ROOTModule()

if __name__ == "__main__":
    sys.argv = ["NanoAOD_Plotting.py"] + sys.argv[1:]
    try:
        plotting.main()
    finally:
        out = ROOT.TFile("captured.root.tmp", "RECREATE")
        for h in captured.values():
            h.Write(h.GetName())
        out.Close()
        os.replace("captured.root.tmp", "captured.root")
        with open("declared.txt", "w") as f:
            f.write("\n// ---- next Declare ----\n".join(declared))
        print(f"capture_histograms.py: {len(captured)} histograms in captured.root, {len(declared)} declarations in declared.txt")
