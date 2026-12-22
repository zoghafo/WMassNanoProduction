"""Event-activity observables of the plotting code: which observables a kind of plot uses, the column of each, and the
event rapidity y_had of the variance method.

The observables are the per-event quantities of the PF candidates saved by NanoAOD_EventSelection2.py as
PFSelection_<observable>; their labels and binning are in configurations/observables.yaml, read by config.py. The event
rapidity y_had (the rapidity of the sum of the massless PF candidates) has two implementations with the same definition:
VarianceCalculation() (four-vectors, RapidityVarianceMethod()) and EFCEventRapidity (C++, EnhancementFactorComparison()).
They agree up to rounding; they are merged with the port of the variance method (step 11).
"""
import ROOT

from config import VARIANCE_EDGES

# per PF candidate, not per event: no event-activity observables
PER_CANDIDATE = ("PFCands_pt", "PFCands_eta", "PFCands_phi", "PFCands_pvAssocQuality")


def EventActivityObservables(variables):
    # the event-activity observables of variables (compared to MinBias): not the DiMuon_* variables, not per candidate
    return [v for v in variables if not v.startswith("DiMuon_") and v not in PER_CANDIDATE]


def VarianceObservables(variables):
    # the observables of variables with a binning of the variance method (observables.yaml, variance_binning)
    return [v for v in variables if v in VARIANCE_EDGES]


def Column(var):
    # column of the observable in the selected-event files
    return f"PFSelection_{var}"


def DeclareEventRapidity():
    # EFCEventRapidity(pt, eta): rapidity of the sum of the massless PF candidates (E = pT cosh(eta), as
    # VarianceCalculation()): only E and pz enter, so it equals PFSelection_PFCands_SumP.Rapidity() without building the
    # four-vectors. NaN without candidates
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
