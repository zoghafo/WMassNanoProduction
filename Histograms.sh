#!/bin/bash

# Histograms of the observables compared to MinBias. Submits the three kinds of plots at once (6 + 30 + 1 = 37 jobs):
#   ./Histograms.sh
#
# 1) One plot per slice, with two ratio pads: Data / MC, then DY / MinBias (--ratio both). One job per case, mz option and
#    axis (5 cases x 2 mz options x 3 axes = 30 jobs):
#      - no slice
#      - the slices in dimuon pT, dimuon mass, Ht, dimuon |rapidity| (one quantity at a time, one slice per plot)
#    each without and with the filters of the mZ analysis (both muons 26 < pT < 60 GeV, 60 < m_mumu < 120 GeV).
#    File names "<observable>_<axis>[_MZFilters][_<slice>]_DataMC_DYMinBias<suffix>[_logY].pdf"
#
# 2) All slices of a quantity on one plot (--oneplot), with the ratio pad (DY - Bkg.) in the slice / (DY - Bkg.) without
#    slice (--ratio DYMinBias). One job per mz option and axis (2 x 3 = 6 jobs), each with all quantities of kin_filters:
#    per observable, one plot per quantity with the Data and MC MinBias, the DY without slice and the DY in every slice of
#    that quantity (KIN_SLICES in NanoAOD_Plotting.py). File names
#    "<observable>_<axis>[_MZFilters]_<Quantity>Slices_SliceInclusive<suffix>[_logY].pdf"
#
# 3) The enhancement factor DY / MinBias against the impact parameter b, all observables on one plot (--ef-vs-ip). One job
#    with all quantities of kin_filters, one plot per DY selection, the four kinds of the plots per slice in one run:
#      - no filter, no slice
#      - no filter, each slice of each quantity (one quantity at a time)
#      - the filters of the mZ analysis, no slice
#      - the filters of the mZ analysis and each slice
#    Folders and file names as the plots per slice: Plots_BasedOnWMassSelection/EnhancementFactorVsIP/<folder>/
#    "EnhancementFactorVsIP[_MZFilters][_<slice>]<suffix>[_logY].pdf", folder NoFilter, <Quantity>, MZFilters or
#    MZFilters_<Quantity>. All observables as points (filled circles), one colour each.
#
# Data as points with their statistical uncertainty (the distributions and the ratios), MC as lines.
# Only one kind:
#   ./Histograms.sh --perslice
#   ./Histograms.sh --oneplot
#   ./Histograms.sh --efvsip

do_oneplot="true"
do_perslice="true"
do_efvsip="true"
for arg in "$@"; do
    case "$arg" in
        --perslice) do_oneplot="false"; do_efvsip="false" ;;
        --oneplot) do_perslice="false"; do_efvsip="false" ;;
        --efvsip) do_oneplot="false"; do_perslice="false" ;;
        *) echo "Unknown argument: $arg (use --perslice, --oneplot or --efvsip, or nothing for all kinds)"; exit 1 ;;
    esac
done

# Source bashrc to load sbw command
source ~/.bashrc

# kin_filters=("pt" "mass" "Ht")
kin_filters=("pt" "mass" "Ht" "rapidity")   # "rapidity": slices in the absolute dimuon rapidity |y_mumu|
mz_options=("" "--mz-filters")   # without / with the filters of the mZ analysis
axes=("raw" "quantile" "IP")

vars=("PFCands_Ht" "PFCands_InvariantMass" "nPFCands" "PFCands_Pt2sum" "PFCands_Psum" "PFCands_P2sum")
# 3) enhancement factor vs. impact parameter: all observables on one plot, also the sum of the momenta (PFCands_Psum)
efvsip_vars=("PFCands_Ht" "PFCands_InvariantMass" "nPFCands" "PFCands_Pt2sum" "PFCands_Psum" "PFCands_P2sum")
# vars=("DiMuon_Mass" "DiMuon_Pt")   # always Data / Pred.
perslice_ratio="both"        # plots per slice: Data / MC and DY / MinBias
oneplot_ratio="DYMinBias"    # plots with all slices: (DY - Bkg.) in the slice / (DY - Bkg.) without slice
slurm_flag="--slurm"
nthreads="32"
# every job with --mem=16gb instead of the 8 GB of PlottingSubmission.sh: many jobs of Nov. 2026 peaked at that limit
# output_suffix_args=(--output-suffix "_mysuffix")
output_suffix_args=(--output-suffix "_WithBackground")
# y axis of the first pad: each job saves every plot once per scale, linear as before and log with "_logY" in the name
yscales=("linear" "log")

# 3) enhancement factor against the impact parameter, all observables on one plot: one job for all quantities, without and
#    with the mZ filters (both made by --ef-vs-ip in one run)
if [[ "$do_efvsip" == "true" ]]; then
    echo "Running: enhancement factor vs. impact parameter, without and with the mZ filters, quantities ${kin_filters[*]}"

    sbw --job-name="Histograms_EFvsIP" --mem=16gb PlottingSubmission.sh \
        --mode histograms \
        --vars "${efvsip_vars[@]}" \
        --kin-filter "${kin_filters[@]}" \
        --ef-vs-ip \
        "${output_suffix_args[@]}" \
        --yscale "${yscales[@]}" \
        "$slurm_flag" \
        --nthreads "$nthreads"
fi

for mz in "${mz_options[@]}"; do
    mz_args=()
    [[ -n "$mz" ]] && mz_args=("$mz")

    # 2) all slices of each quantity on one plot: one job per mz option and axis, with all quantities of kin_filters
    if [[ "$do_oneplot" == "true" ]]; then
        for axis in "${axes[@]}"; do
            echo "Running: all slices on one plot, mz-filters=${mz:-no}, quantities ${kin_filters[*]}, axis=$axis, ratio=$oneplot_ratio"

            sbw --job-name="Histograms_OnePlot_${axis}${mz:+_MZFilters}" --mem=16gb PlottingSubmission.sh \
                --mode histograms \
                --vars "${vars[@]}" \
                --kin-filter "${kin_filters[@]}" \
                --oneplot \
                "${mz_args[@]}" \
                --ratio "$oneplot_ratio" \
                --axis "$axis" \
                "${output_suffix_args[@]}" \
                --yscale "${yscales[@]}" \
                "$slurm_flag" \
                --nthreads "$nthreads"
        done
    fi

    # 1) one plot per slice: no slice, then the slices of each quantity of kin_filters on its own (one slice per plot)
    if [[ "$do_perslice" == "true" ]]; then
        for kin in "" "${kin_filters[@]}"; do
            kf_args=()
            [[ -n "$kin" ]] && kf_args=(--kin-filter "$kin")

            for axis in "${axes[@]}"; do
                echo "Running: one plot per slice, mz-filters=${mz:-no}, kin-filter=${kin:-none}, axis=$axis, ratio=$perslice_ratio"

                sbw --job-name="Histograms_${kin:-NoSlice}_${axis}${mz:+_MZFilters}" --mem=16gb PlottingSubmission.sh \
                    --mode histograms \
                    --vars "${vars[@]}" \
                    "${kf_args[@]}" \
                    "${mz_args[@]}" \
                    --ratio "$perslice_ratio" \
                    --axis "$axis" \
                    "${output_suffix_args[@]}" \
                    --yscale "${yscales[@]}" \
                    "$slurm_flag" \
                    --nthreads "$nthreads"
            done
        done
    fi
done

# echo "All combinations finished!"
