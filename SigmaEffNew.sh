#!/bin/bash

# sigma_eff of the observables: all plots of SigmaEff.sh in ONE job (SigmaEffNew in NanoAOD_Plotting.py, --mode sigmaeffnew)
#   ./SigmaEffNew.sh
#
# The same plots, contents and file names as SigmaEff.sh (9 + 1 jobs there):
#   1) one plot per observable (as --mode sigmaeff): x axis dimuon mass, |rapidity|, pT; second slices none, mass,
#      |rapidity|, pT (not the x axis); one plot per dimuon pT cut (none with the pT slices); always the mZ filters
#      -> 13 plots per observable in Plots_BasedOnWMassSelection/sigma_eff/<observable>/MZFilters_<X>Bins/
#   2) all observables on one plot (as --mode sigmaeff --all-observables): without / with the mZ filters, without slice /
#      the slices of each quantity of kin_filters, each dimuon pT cut -> 18 plots in sigma_eff/AllObservables/
# but much faster: one pass over each DY sample for all plots, and the MinBias samples are read only while their
# quantile maps are not yet in QuantileMapCache/ (made by the first run, remade when the MinBias files change).
#
# And against the impact parameter b (the IP of SigmaEff, 0-1): sigma_eff / sigma_0 calculated in each IP bin, Data and MC
# on one plot (Data filled circles and solid lines, MC open squares and dashed lines), Data / MC below.
# From the same histograms, no extra pass over the files:
#   3) per observable: one curve per slice of the dimuon mass, |rapidity|, pT (x_axes) and the inclusive one, always the
#      mZ filters, one plot per dimuon pT cut (none with the pT slices)
#      -> 5 plots per observable in Plots_BasedOnWMassSelection/sigma_eff/IP/<observable>/
#   4) all observables on one plot (one curve each), one plot per DY selection of 2) (each slice its own plot)
#      -> in Plots_BasedOnWMassSelection/sigma_eff/IP/AllObservables/<folder>/
#
# Only some kinds (any combination of the flags; nothing: all four):
#   ./SigmaEffNew.sh --perobservable            1)
#   ./SigmaEffNew.sh --allobservables           2)
#   ./SigmaEffNew.sh --localperobservable       3)
#   ./SigmaEffNew.sh --localallobservables      4)
#   e.g. only the plots against b: ./SigmaEffNew.sh --localperobservable --localallobservables

plots=()
for arg in "$@"; do
    case "$arg" in
        --perobservable) plots+=("perobservable") ;;
        --allobservables) plots+=("allobservables") ;;
        --localperobservable) plots+=("localperobservable") ;;
        --localallobservables) plots+=("localallobservables") ;;
        *) echo "Unknown argument: $arg (use --perobservable, --allobservables, --localperobservable, --localallobservables, or nothing for all)"; exit 1 ;;
    esac
done
[[ ${#plots[@]} -eq 0 ]] && plots=("perobservable" "allobservables" "localperobservable" "localallobservables")

# Source bashrc to load sbw command
source ~/.bashrc

vars=("PFCands_Ht" "PFCands_InvariantMass" "nPFCands" "PFCands_Pt2sum" "PFCands_Psum" "PFCands_P2sum")
x_axes=("mass" "rapidity" "pt")                    # 1) x axes, 3) the quantities sliced
second_slices=("none" "mass" "rapidity" "pt")      # 1) second slices, "none": without
pt_cuts=("None" "4")                               # dimuon pT cuts [GeV], one plot each; "None": no cut
kin_filters=("pt" "mass" "Ht" "rapidity")          # 2), 4) the quantities sliced
slurm_flag="--slurm"
# the job mostly waits for the input files: 32 CPUs are enough (PlottingSubmission.sh asks for 32 by default)
nthreads="32"
# output_suffix_args=(--output-suffix "_mysuffix")
output_suffix_args=()

echo "Running: sigma_eff, plots ${plots[*]}, x axes ${x_axes[*]}, second slices ${second_slices[*]}, quantities ${kin_filters[*]}, pT cuts ${pt_cuts[*]}"

# --cpus-per-task replaces the 32 CPUs of PlottingSubmission.sh, --mem=16gb its 8 GB (job 543835 needed 8.4 GB);
# PYTHONUNBUFFERED=1: the log is written as the job goes
# (otherwise only at its end)
sbw --job-name="SigmaEffNew" --cpus-per-task="$nthreads" --mem=16gb --export=ALL,PYTHONUNBUFFERED=1 PlottingSubmission.sh \
    --mode sigmaeffnew \
    --sigmaeff-plots "${plots[@]}" \
    --vars "${vars[@]}" \
    --x-axes "${x_axes[@]}" \
    --second-slices "${second_slices[@]}" \
    --kin-filter "${kin_filters[@]}" \
    --pt-cuts "${pt_cuts[@]}" \
    "${output_suffix_args[@]}" \
    "$slurm_flag" \
    --nthreads "$nthreads"
