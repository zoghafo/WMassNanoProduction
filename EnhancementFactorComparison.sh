#!/bin/bash

# Enhancement factor from the cross section ratio and from the rapidity variance method on one plot (mode efcomparison of
# NanoAOD_Plotting.py), Data and MC, with Data / MC below, for all kinematic variations of Histograms.sh in one event loop
# per job:
#   - no slice, and each slice of KIN_SLICES of the quantities in kin_filters (one quantity at a time)
#   - each without and with the mZ analysis filters (muon pT window, dimuon mass window)
#   - each dimuon pT cut of pt_cuts ("None": no cut; never with the dimuon pT slices)
# Submits one job per x axis (2 jobs):
#   raw: against the observable, one plot per observable and DY selection
#        -> Plots_BasedOnWMassSelection/EnhancementFactorComparison/<observable>/<folder>/
#   IP:  against the impact parameter b of each observable, one plot per observable and DY selection, and all observables
#        on one plot per DY selection (one column per method)
#        -> Plots_BasedOnWMassSelection/EnhancementFactorComparison/IP/<observable>/<folder>/ and IP/AllObservables/<folder>/
#
# Only one x axis:
#   ./EnhancementFactorComparison.sh --raw
#   ./EnhancementFactorComparison.sh --ip

do_raw="true"
do_ip="true"
for arg in "$@"; do
    case "$arg" in
        --raw) do_ip="false" ;;
        --ip) do_raw="false" ;;
        *) echo "Unknown argument: $arg (use --raw or --ip, or nothing for both)"; exit 1 ;;
    esac
done

# Source bashrc to load sbw command
source ~/.bashrc

vars=("PFCands_Ht" "PFCands_InvariantMass" "nPFCands" "PFCands_Pt2sum" "PFCands_Psum" "PFCands_P2sum")
kin_filters=("pt" "mass" "Ht" "rapidity")
pt_cuts=("None" "4")
slurm_flag="--slurm"
nthreads="32"
# output_suffix_args=(--output-suffix "_mysuffix")
output_suffix_args=()

axes=()
[[ "$do_raw" == "true" ]] && axes+=("raw")
[[ "$do_ip" == "true" ]] && axes+=("IP")

for axis in "${axes[@]}"; do
    echo "Running: enhancement factor comparison, x axis $axis, quantities ${kin_filters[*]}, pT cuts ${pt_cuts[*]}"

    # --mem=32gb instead of the 8 GB of PlottingSubmission.sh: job 410922 reached its 8 GB with 4 sums per bin, now 9
    # (the sums for the statistical uncertainties of 1/Var); PYTHONUNBUFFERED=1: the log is written as the job goes
    sbw --job-name="EFComparison_${axis}" --mem=32gb --export=ALL,PYTHONUNBUFFERED=1 PlottingSubmission.sh \
        --mode efcomparison \
        --axis "$axis" \
        --vars "${vars[@]}" \
        --kin-filter "${kin_filters[@]}" \
        --pt-cuts "${pt_cuts[@]}" \
        "${output_suffix_args[@]}" \
        "$slurm_flag" \
        --nthreads "$nthreads"
done
