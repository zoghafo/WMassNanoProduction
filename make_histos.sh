#!/bin/bash
# Submit make_histos.py to Slurm, all jobs at the same time: one per main sample (DY data, MinBias data, DY MC, MinBias
# MC) and one for all backgrounds (small files). They write one HDF5 file per sample into
# <histograms_dir>/observables_<tag>/ (configurations/paths.yaml); logs in slurm_log/make_histos_<samples>_<job id>.out
#
#   ./make_histos.sh                       # all events: observables_full/
#   ./make_histos.sh --maxevents 10000     # the first 10000 events of each sample: observables_10000events/
#   ./make_histos.sh --tag test            # into observables_test/
# Other arguments go to make_histos.py. Slurm settings from the environment: PARTITION (default standard), MEM (8G),
# TIME (12:00:00), EXCLUDE (nodes not to use, e.g. t3wn85,t3wn86)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
mkdir -p slurm_log

LCG=/cvmfs/sft.cern.ch/lcg/views/LCG_108/x86_64-el9-gcc14-opt
PARTITION=${PARTITION:-standard}
MEM=${MEM:-8G}
TIME=${TIME:-12:00:00}
EXCLUDE=${EXCLUDE:-}
extra_args=""
[[ $# -gt 0 ]] && extra_args=$(printf ' %q' "$@")

for samples in data_DY data_MB MC_DY MC_MB backgrounds; do
    job_id=$(sbatch --parsable --job-name="make_histos_${samples}" --partition="$PARTITION" --mem="$MEM" --time="$TIME" \
                    --cpus-per-task=1 ${EXCLUDE:+--exclude="$EXCLUDE"} --output="slurm_log/%x_%j.out" \
                    --wrap="source $LCG/setup.sh && python3 make_histos.py --samples ${samples}${extra_args}")
    echo "make_histos.py --samples ${samples}${extra_args}: Slurm job ${job_id}"
done
