#!/bin/bash

# sigma_eff of the observables (SigmaEff in NanoAOD_Plotting.py). Submits the two kinds of plots at once (9 + 1 = 10 jobs):
#   ./SigmaEff.sh
#
# 1) One plot per observable, one job per combination of
#      x axis (--mass-rapidity):    dimuon mass, dimuon |rapidity|, dimuon pT
#      second slices (--second-slice): none, or one of mass, |rapidity|, pT other than the x axis (one series each on the
#                                      same plot, plus the inclusive series)
#    -> 3 x 3 = 9 jobs, all observables in each, always with the filters of the mZ analysis. The dimuon pT cuts (one plot
#    each) only when the dimuon pT is not sliced: with pT on the x axis or as second slices no dimuon pT cut (SigmaEff
#    also ignores it then)
#
# 2) All observables on one plot (--all-observables), one colour each: Data (DY - Bkg.) filled circles, MC open squares.
#    One job, the four kinds of DY selections of Histograms.sh in one run:
#      - no filter, no slice                    (the observables on the x axis)
#      - no filter, the slices of each quantity of kin_filters on the x axis (one quantity at a time)
#      - the filters of the mZ analysis (both muons 26 < pT < 60 GeV, 60 < m_mumu < 120 GeV), no slice
#      - the mZ filters and the slices
#    each once per dimuon pT cut of pt_cuts (not with the dimuon pT slices). Files
#    Plots_BasedOnWMassSelection/sigma_eff/AllObservables/<folder>/SigmaEff_AllObservables[_MZFilters][_<Quantity>Bins]_<pT cut><suffix>.pdf,
#    folder NoFilter, <Quantity>Bins, MZFilters or MZFilters_<Quantity>Bins
#
# Only one kind:
#   ./SigmaEff.sh --perobservable
#   ./SigmaEff.sh --allobservables

do_perobservable="true"
do_allobservables="true"
for arg in "$@"; do
    case "$arg" in
        --perobservable) do_allobservables="false" ;;
        --allobservables) do_perobservable="false" ;;
        *) echo "Unknown argument: $arg (use --perobservable or --allobservables, or nothing for both kinds)"; exit 1 ;;
    esac
done

# Source bashrc to load sbw command
source ~/.bashrc

x_axes=("mass" "rapidity" "pt")
second_slices=("" "mass" "rapidity" "pt")   # "": no second slices
vars=("PFCands_Ht" "PFCands_InvariantMass" "nPFCands" "PFCands_Pt2sum" "PFCands_Psum" "PFCands_P2sum")
pt_cuts=("None" "4")   # dimuon pT cuts [GeV] without pT slices, one plot each; "None": no cut
kin_filters=("pt" "mass" "Ht" "rapidity")   # 2) the quantities sliced on the x axis, as in Histograms.sh
slurm_flag="--slurm"
nthreads="32"
# output_suffix_args=(--output-suffix "_mysuffix")
output_suffix_args=()

# 2) all observables on one plot: one job for all quantities, without and with the mZ filters
if [[ "$do_allobservables" == "true" ]]; then
    echo "Running: all observables on one plot, without and with the mZ filters, quantities ${kin_filters[*]}, pT cuts ${pt_cuts[*]}"

    sbw --job-name="SigmaEff_AllObservables" PlottingSubmission.sh \
        --mode sigmaeff \
        --all-observables \
        --vars "${vars[@]}" \
        --kin-filter "${kin_filters[@]}" \
        --pt-cuts "${pt_cuts[@]}" \
        "${output_suffix_args[@]}" \
        "$slurm_flag" \
        --nthreads "$nthreads"
fi

# 1) one plot per observable
if [[ "$do_perobservable" == "true" ]]; then
    for x_axis in "${x_axes[@]}"; do
        for second in "${second_slices[@]}"; do
            [[ "$second" == "$x_axis" ]] && continue   # the second slices differ from the x axis

            second_args=()
            [[ -n "$second" ]] && second_args=(--second-slice "$second")

            # no dimuon pT cut when the dimuon pT is sliced: it would empty the slices above it
            if [[ "$x_axis" == "pt" || "$second" == "pt" ]]; then
                pt_cut_args=(--pt-cuts None)
            else
                pt_cut_args=(--pt-cuts "${pt_cuts[@]}")
            fi

            echo "Running: x axis=$x_axis, second slices=${second:-none}, ${pt_cut_args[*]}"

            # job name (and slurm_log/<name>_<id>.out) per combination
            sbw --job-name="SigmaEff_${x_axis}_${second:-none}" PlottingSubmission.sh \
                --mode sigmaeff \
                --vars "${vars[@]}" \
                --mass-rapidity "$x_axis" \
                "${second_args[@]}" \
                "${pt_cut_args[@]}" \
                "${output_suffix_args[@]}" \
                "$slurm_flag" \
                --nthreads "$nthreads"
        done
    done
fi
