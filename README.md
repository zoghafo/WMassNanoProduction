# NanoAOD_Plotting.py: modes, flags and submission scripts

`NanoAOD_Plotting.py` makes all plots of the event-activity study (DY vs. MinBias, Data vs. MC, enhancement factor,
σ_eff, rapidity variance method) from the selected-event files written by `NanoAOD_EventSelection2.py`.

Each plot type is selected with `--mode`, which calls one function. This README lists every mode, the flags it reads,
the bash scripts that submit it, and the helper functions behind it.

---

## 1. Inputs and common setup

| What | Where (top of `NanoAOD_Plotting.py`) |
|---|---|
| Input files: Data DY (SingleMuon), Data MinBias, MC DY, MC MinBias | `FILES`, in `/pnfs/psi.ch/cms/trivcat/store/user/zoghafoo/crabsubmission_files/selEvents_new` |
| Backgrounds: tt̄, single top, Z→ττ, di-boson, photon induced (cross sections, colours) | `BACKGROUNDS`, files `<sample>_SelectedEvents_<BACKGROUND_SUFFIX>.root` |
| MC normalisation (lumi, weight sums) | `NORMALISATION_FILES` (`*_TotalEvents_*.txt`), `XSEC_DY` |
| mZ-analysis filters | `MUON_PT_CUT = (26, 60)` for both muons, `MASS_WINDOW = (60, 120)` |
| Observables, labels and binning | `VARIABLES`, `BINNING` |
| Kinematic slices for `--kin-filter` | `KIN_SLICES` (`mass`, `pt`, `rapidity` = \|y_μμ\|, `Ht`) |
| Impact-parameter bins | `IP_B_BINS = np.linspace(0, 1, 20)` |
| Quantile-map cache (σ_eff, variance method) | `QuantileMapCache/` |

`MakeDataframes()` opens the four samples as RDataFrames and vetoes the MC DY events with |genWeight| ≥ 1e6.

**Impact parameter b.** For each observable x, b is defined from the MinBias distribution as b = √(1 − CDF_MB(x)).
High activity gives small b. Data samples use the map of the Data MinBias, MC samples use the map of the MC MinBias.
The map is built by `BuildQuantile` / `IPQuantileMaps` and applied by `ApplyQuantileAndIP`.

**Output.** Most plots go to `Plots_BasedOnWMassSelection/…`. Some older modes still write to `new_plots/…`.

---

## 2. Running

### Locally (tests)

```bash
python3 NanoAOD_Plotting.py --mode <mode> [flags] --maxevents 100000
```

`--maxevents` uses `RDataFrame.Range()`, so the job runs single-threaded even when `--nthreads` is set.

### On Slurm (T3 PSI)

Every plotting job goes through `PlottingSubmission.sh`, which passes all of its arguments on to `NanoAOD_Plotting.py`:

```bash
sbw --job-name=<Name> [--mem=<N>gb] [--cpus-per-task=<N>] PlottingSubmission.sh --mode <mode> [flags] --slurm --nthreads 32
```

- `sbw` (defined in `~/.bashrc`) is `sbatch --parsable` plus `watch squeue` when run in an interactive terminal.
- Slurm options must come **before** `PlottingSubmission.sh`; options after it go to the Python script.
- Logs are written to `slurm_log/<job-name>_<jobid>.out` / `.err`.
- Check memory use afterwards with
  `sacct -j <jobid> --format=JobID,JobName%14,State,ReqMem,MaxRSS,Elapsed`.

**Memory.** `PlottingSubmission.sh` asks for 8 GB by default. Raise it for the large one-loop modes:

| Mode | Measured peak | Recommended |
|---|---|---|
| `sigmaeffnew` | 8.4 GB | `--mem=16gb` |
| `variancemethod` (all kinematic variations) | ≈ 16 GB, right at the limit | `--mem=32gb` |
| `efcomparison` (all kinematic variations) | 8 GB with 4 sums per bin, right at the limit; now 9 sums | `--mem=32gb` |

After the plots are made, `plotup` (an alias in `~/.bashrc`) syncs `Plots_BasedOnWMassSelection/` to the EOS plot browser
(see `Tier3ToEOSPlotbrowser.sh` below).

---

## 3. Flags

### General

| Flag | Values (default) | Meaning |
|---|---|---|
| `--mode` | see Section 4 (`all`) | Which plots to make |
| `--vars` | names in `VARIABLES` (all) | Observables, e.g. `PFCands_Ht PFCands_InvariantMass nPFCands PFCands_Pt2sum PFCands_Psum PFCands_P2sum` |
| `--maxevents` | int (`None`) | Only the first N events of each sample (forces single-threaded running) |
| `--nthreads` | int (1) | RDataFrame threads (use 32 on Slurm) |
| `--slurm` | switch | Passed by all scripts. Currently has no effect (its only use is commented out) |
| `--output-suffix` | string (`""`) | Appended to the output file names |
| `--no-plot` | switch | Load the samples and stop, without plots |

### Selection and slicing

| Flag | Values (default) | Used by |
|---|---|---|
| `--kin-filter` | `pt mass rapidity Ht` (none) | `histograms`: slices of the DY. `variancemethod`, `efcomparison`, `sigmaeff --all-observables`, `sigmaeffnew`: the quantities sliced, one at a time, all in one run |
| `--mz-filters` | switch | `histograms`: apply the mZ filters (both muons 26–60 GeV, 60 < m_μμ < 120 GeV) to the DY. `variancemethod` ignores it, because it always makes both versions |
| `--pt-cuts` | numbers or `None` (`None`) | Dimuon pT cuts, one plot or selection per value (`p_T^μμ < cut`). `None` means no cut |
| `--mass-rapidity` | `mass rapidity pt` (`mass`) | `sigmaeff`: quantity on the x axis. `enhfactorratiotoz`: `mass` or `rapidity` only |
| `--second-slice` | `mass rapidity pt` (none) | `sigmaeff`: one series per second slice on the same plot, plus the inclusive series |
| `--x-axes` | `mass rapidity pt` (all) | `sigmaeffnew`: the x axes of the per-observable plots |
| `--second-slices` | `none mass rapidity pt` (all) | `sigmaeffnew`: the second slices; a slice equal to the x axis is skipped |
| `--axes` | two of `mass rapidity absrapidity pt` (`mass pt`) | `massrappt`: the two axes of the 2D map |

### Axis, binning and ratios

| Flag | Values (default) | Used by |
|---|---|---|
| `--axis` | `raw quantile IP` (`raw`) | `histograms`: x axis (observable, MinBias quantile, or b). `variancemethod`, `efcomparison`: `raw` or `IP` only |
| `--ratio` | `DYMinBias DataMC both DYZ` (`DYMinBias`) | `histograms`: ratio pad(s). `both` gives Data/MC, then DY/MinBias. With `--oneplot`, `DYMinBias` gives slice/inclusive |
| `--q-bins` | floats (fine 0–1 grid) | Quantile bins: `histograms --axis quantile`, `enhfactorratiotoz`, `massrappt` |
| `--b-bins` | floats (`None` = per-mode default) | Impact-parameter bins: `histograms --axis IP`, `enhfactorratiotoz` (default 10 bins), `massrappt` (default 20 bins) |
| `--nobinweight` | switch | Normalise histograms without dividing by the bin width (`sigmaeff`, `sigmaeffnew`, `enhfactorratiotoz`, `massrappt`) |
| `--yscale` | `linear log` (`linear`) | `histograms`: first pad linear and/or log (the log file gets `_logY`) |

### Mode-specific switches

| Flag | Values (default) | Used by |
|---|---|---|
| `--oneplot` | switch | `histograms`: one plot per quantity of `--kin-filter` showing all its slices, instead of one plot per slice |
| `--ef-vs-ip` | switch | `histograms`: the enhancement factor DY/MinBias against b, all observables on one plot, every DY selection in one run (`--axis` is ignored) |
| `--all-observables` | switch | `sigmaeff`: σ_eff of all observables on one plot, every DY selection in one run |
| `--sigmaeff-plots` | `perobservable allobservables localperobservable localallobservables` (all) | `sigmaeffnew`: which plot kinds |
| `--no-quantile-cache` | switch | `sigmaeffnew`: rebuild the quantile maps instead of reading `QuantileMapCache/` |
| `--variance-plots` | `perobservable allobservables` (both) | `variancemethod`, `efcomparison`: per observable, and (only with `--axis IP`) all observables on one plot |
| `--weight` | switch | Passed to `VarianceCalculation`, which does not use it. The variance method always uses `nominal_weight` |

### Flags that are parsed but have no effect

`--save-event-counts`, `--ratio-pt-cuts`, `--dimuonmassbins`, `--dimuonmass_cut`, `--quantile-reference`, `--zoomxmax`
and `--slurm` are parsed but not used anywhere.

The `--mode` values `compare`, `compare-quantilebinning`, `ptscan`, `ptscan-quantilebinning`, `quantile`,
`quantile-ptscan`, `quantile-all`, `quantile-all-ptscan`, `quantiles` and `DYMinBias` are still accepted, but they no
longer call any function.

---

## 4. Modes

`--mode all` runs every mode marked "yes" in the last column. `sigmaeffnew` and `efcomparison` only run when chosen
explicitly.

| `--mode` | Function | What it plots | Main flags | Script | In `all` |
|---|---|---|---|---|---|
| `histograms` | `Histograms` | Observable distributions, DY vs. MinBias and Data vs. MC, with ratio pads; DiMuon_* Data vs. MC with stacked backgrounds; enhancement factor vs. b | `--vars --axis --ratio --kin-filter --mz-filters --oneplot --ef-vs-ip --yscale --q-bins --b-bins` | `Histograms.sh` | yes |
| `sigmaeff` | `SigmaEff` / `SigmaEffAllObservables` | σ_eff/σ₀ in kinematic slices; all observables on one plot with `--all-observables` | `--vars --mass-rapidity --second-slice --pt-cuts --all-observables --kin-filter --nobinweight` | `SigmaEff.sh` | yes |
| `sigmaeffnew` | `SigmaEffNew` | All `sigmaeff` plots in one job, plus the local σ_eff(b)/σ₀ = 1/E(b) against b | `--vars --x-axes --second-slices --kin-filter --pt-cuts --sigmaeff-plots --no-quantile-cache` | `SigmaEffNew.sh` | no |
| `variancemethod` | `RapidityVarianceMethod` | 1/Var(y_had) per observable bin or per b bin, DY and MinBias, Data and MC, raw and normalised to ⟨1/Var⟩_MB | `--vars --axis raw\|IP --kin-filter --pt-cuts --variance-plots` | by hand (Section 5) | yes |
| `efcomparison` | `EnhancementFactorComparison` | Enhancement factor from the cross section ratio and from the variance method on one plot, Data and MC, with Data/MC | `--vars --axis raw\|IP --kin-filter --pt-cuts --variance-plots` | `EnhancementFactorComparison.sh` | no |
| `enhfactorratiotoz` | `EnhancementFactorRatioToZ` | Enhancement factor in mass or rapidity bins divided by the one in the Z peak (86–96 GeV) | `--vars --mass-rapidity mass\|rapidity --q-bins --b-bins --nobinweight` | by hand | yes |
| `massrappt` | `MassRapPt3D` | 2D map of σ_eff/σ₀ in two dimuon quantities (Data and MC); a 4 GeV dimuon pT cut when pt is not an axis | `--vars --axes <a> <b> --q-bins --b-bins --nobinweight` | by hand | yes |
| `averageobservablesvszpt` | `AverageObservablesVsZpT` | Mean observable vs. dimuon pT (profile), Data and MC DY, with a zoomed inset | `--vars` | by hand | yes |
| `rapidityvariancekinematics3d` | `RapidityVarianceKinematics3D` | Heatmap of H_T × dimuon mass/pT × 1/Var(y_had), DY only | none | by hand | yes |
| `momentumfractions` | `MomentumFractions` | 2D x_max^ll vs. x_min^ll, Data and MC DY | `--pt-cuts` | by hand | yes |
| `mllyll` | `MassRapidity` | 2D m_μμ vs. y_μμ, Data and MC DY | `--pt-cuts` | by hand | yes |
| `weights` | `WeightDistributions` | genWeight and nominal_weight of all four samples | none | by hand | yes |

### 4.1 `histograms`: `Histograms()`

Observables compared to MinBias. DY Data minus the backgrounds and MC DY are drawn against Data and MC MinBias.

- **Ratio pad** (`--ratio`): DY/MinBias, Data/MC, or both. The Data/MC pads (per slice and `--oneplot`) have a fixed y range of 0.5 to 1.5;
  points outside it are cut off.
- **x axis** (`--axis`): `raw`, `quantile` (`--q-bins`) or `IP` (`--b-bins`).
- **DiMuon_\* variables:** always drawn as Data vs. MC with the backgrounds stacked. They always have the mZ filters and
  print yields.
- **`--kin-filter q`:** one plot per slice of `KIN_SLICES[q]`.
- **`--kin-filter q --oneplot`:** one plot per quantity, with all its slices on it.
- **`--ef-vs-ip`:** the enhancement factor against b, all observables on one plot, every DY selection in one run.
  Below it a Data/MC pad (one colour per observable, error bars from the data, y range 0.5 to 1.5).
- **Output:**
  - Per observable: `Plots_BasedOnWMassSelection/<obs>/<Raw|Quantile|IP>/<NoFilter|MZFilters|…>/`
  - `--ef-vs-ip`: `Plots_BasedOnWMassSelection/EnhancementFactorVsIP/<folder>/`

### 4.2 `sigmaeff`: `SigmaEff()` and `SigmaEffAllObservables()`

The formula is σ_eff/σ₀ = Σᵢ wᵢEᵢ / Σᵢ wᵢEᵢ², where:

- Eᵢ is DY/MinBias in impact-parameter bin i, both normalised;
- wᵢ = π(b_high² − b_low²);
- data is Data DY minus the scaled backgrounds;
- every sample uses its own MinBias (Data or MC) for the quantile map and as reference.

There is one point per slice of `--mass-rapidity`, always with the mZ filters, and one plot per `--pt-cuts` value.
The `--pt-cuts` values are not applied when pT is sliced.

**With `--all-observables`:** all observables go on one plot, for every DY selection: no filter or mZ filters, × no
slice or each slice of every `--kin-filter` quantity, × each pT cut. `--mass-rapidity` and `--second-slice` are ignored.

**Output:** `Plots_BasedOnWMassSelection/sigma_eff/<obs>/MZFilters_<X>Bins/` and
`Plots_BasedOnWMassSelection/sigma_eff/AllObservables/<folder>/`.

### 4.3 `sigmaeffnew`: `SigmaEffNew()`

Makes the same plots and file names as `sigmaeff` (both kinds) in **one** job, with one pass over each DY sample.
The quantile maps are cached in `QuantileMapCache/`, so later runs do not read the MinBias samples at all.

It also plots the local σ_eff(b)/σ₀ = 1/E(b) against b. Bins with fewer than 10 DY events are left out. The legend
entry of each curve also gives its σ_eff/σ₀ over all b bins (Data / MC), the value of the plots per slice.

| Kind (`--sigmaeff-plots`) | Content | Output |
|---|---|---|
| `perobservable` | as `sigmaeff`, with a Data/MC pad below (one point per series in its colour; with the pT x axis the inclusive pT ranges as lines) | `sigma_eff/<obs>/…` |
| `allobservables` | as `sigmaeff --all-observables`; the plots with slices on the x axis with a Data/MC pad below (the plots without slice, observables on the x axis, without) | `sigma_eff/AllObservables/…` |
| `localperobservable` | 1/E(b) per observable, one curve per slice of each `--x-axes` quantity; σ_eff over all b in the legend | `sigma_eff/IP/<obs>/` |
| `localallobservables` | 1/E(b), all observables on one plot, one plot per DY selection; σ_eff over all b in the legend | `sigma_eff/IP/AllObservables/<folder>/` |

Helpers: `SigmaEffNewQuantileMap`, `SigmaEffNewDeclareMap`, `SigmaEffNewBookMinBias`, `SigmaEffNewCacheKey`,
`SigmaEffNewCachePath`, `IPQuantileMaps`.

### 4.4 `variancemethod`: `RapidityVarianceMethod()`

1/Var of the event rapidity y_had (the rapidity of the summed PF candidates) per bin of the observable (`--axis raw`)
or of b (`--axis IP`).

- **Samples:** DY (Data minus backgrounds, and MC) and MinBias (Data and MC). Each is drawn raw and normalised to the
  MinBias mean ⟨1/Var⟩_MB.
- **Ratio pad:** Data/MC below each plot.
- **DY/MinBias pad** at the bottom (log y axis): 1/Var of the DY divided by 1/Var of MinBias in each bin, Data
  (diamonds, both statistical uncertainties in quadrature) and MC (dash-dotted line). The normalisation to ⟨1/Var⟩_MB
  cancels, so it is the same in the raw and the normalised plots.
- **Uncertainties:** statistical, from the weighted moments. Bins with fewer than 10 effective events are left out.
- **DY selections, all in one event loop:** no filter or mZ filters, × no slice or each slice of every `--kin-filter`
  quantity, × each `--pt-cuts` value. MinBias is never cut.
- **Supported observables:** `PFCands_Ht`, `PFCands_Pt2sum`, `PFCands_Psum`, `PFCands_P2sum`, `nPFCands`,
  `PFCands_InvariantMass`.

| `--variance-plots` | Content | Output |
|---|---|---|
| `perobservable` | One observable per plot: DY and MinBias, Data and MC | `RapidityVarianceMethod/[IP/]<obs>/<folder>/` |
| `allobservables` (only with `--axis IP`) | All observables against b, one plot per DY selection (DY and MinBias, Data and MC) | `RapidityVarianceMethod/IP/AllObservables/<folder>/` |

### 4.5 `efcomparison`: `EnhancementFactorComparison()`

The enhancement factor from two methods, Data and MC, on one plot per observable and DY selection:

- **Cross section ratio:** (1/N_DY dN_DY/dx)/(1/N_MB dN_MB/dx), as the ratio pad of `histograms`.
- **Rapidity variance method:** Var⁻¹/⟨Var⁻¹⟩_MB, of the DY and of MinBias.

Both have a MinBias-weighted mean of 1, so they are on the same scale. The DY selections and the inputs are the same as
in `variancemethod`:

- Data DY minus the MC backgrounds, subtracted sum by sum; `nominal_weight` on every event; MinBias never cut.
- Statistical uncertainties: on 1/Var from the Σw²yᵏ sums (shared function `InverseRapidityVariance`, bins with fewer
  than 10 effective events left out); on the cross section ratio from Σw². The uncertainty of ⟨1/Var⟩_MB is common to
  all points, so it is printed, not drawn.
- Data as points with error bars, MC as lines. Its uncertainties are printed in the log.
- **Data/MC pad** below each plot: the cross section ratio (black), 1/Var of the DY (purple) and of MinBias (orange).
  Error bars come from the data alone, as in `variancemethod`. A legend right of the pad ("Data / MC of:") gives the
  marker of each method; in the all-observables plot it is grey, since the colours there are those of the observables.
- **Second ratio pad** below it (linear y axis, at most 0 to 3; points above are cut off): the cross section ratio divided by Var⁻¹/⟨Var⁻¹⟩_MB of the DY and by that
  of MinBias, Data (points) and MC (lines) each on their own. The data error bars add both relative uncertainties in
  quadrature, treating them as independent; for the DY they come from the same events, so this is approximate. The
  values are also in the log.
- **DY/MinBias pad** at the bottom (log y axis), for the rapidity variance method only: Var⁻¹ of the DY divided by
  Var⁻¹ of MinBias in each bin (the normalisation cancels), Data (diamonds, both uncertainties in quadrature: independent
  samples) and MC (dash-dotted line). One colour per observable in the all-observables plot.

| `--axis` / `--variance-plots` | Content | Output |
|---|---|---|
| `raw`, `perobservable` | Against the observable, one plot per observable | `EnhancementFactorComparison/<obs>/<folder>/` |
| `IP`, `perobservable` | Against b of each observable (same maps and bins as `variancemethod`) | `EnhancementFactorComparison/IP/<obs>/<folder>/` |
| `IP`, `allobservables` | All observables against b on one plot: per observable (colour) the cross section ratio and the 1/Var of the DY and of MinBias (marker and MC line style per method), log y axis, Data/MC and the second ratio pad below | `EnhancementFactorComparison/IP/AllObservables/<folder>/` |

There is also a standalone version, `EnhancementFactorComparison.py`. It uses a fixed selection (mZ filters and
p_T^μμ < 4 GeV) and can redraw the plots from its saved `.npz` with `--replot`.

### 4.6 Older modes (output in `new_plots/`)

| Mode | Output |
|---|---|
| `enhfactorratiotoz` | `new_plots/sigma_eff/<var>_EnhFactorRatioToZ_<Mass\|Rapidity>Bins_<suffix>.pdf` |
| `massrappt` | `new_plots/sigma_eff/<var>_PtMassRapidity3DSigmaEff_<X><Y><suffix>.pdf` |
| `averageobservablesvszpt` | `new_plots/AverageVsZpT/<var><suffix>.pdf` |
| `rapidityvariancekinematics3d` | `new_plots/RapidityVarianceMethod/RapidityVarianceKinematics3D_Ht_<Mass\|Pt><suffix>.pdf` |
| `momentumfractions` | `new_plots/xmaxllxminll_MllYll/xmaxll_xminll_*.pdf` |
| `mllyll` | `new_plots/xmaxllxminll_MllYll/Mll_Yll_*.pdf` |
| `weights` | `new_plots/Weights/WeightDistributions[_Normalised]<suffix>.pdf` |

---

## 5. Bash scripts

All submission scripts run `source ~/.bashrc` to get `sbw`, then submit `PlottingSubmission.sh` jobs. Run them from
`WMassNanoProduction/`. Each script has its variables at the top: `vars`, `kin_filters`, `pt_cuts`, `nthreads`,
`output_suffix_args`. Edit those to change what is run.

### `PlottingSubmission.sh`: Slurm wrapper for plotting

- **Defaults:** `#SBATCH -p long`, `--account=t3`, `--cpus-per-task=32`, `--mem=8gb`, `--time=23:00:00`.
- **What it does:** sets `SCRATCH_DIR=/scratch/$USER/<jobid>` and runs `python3 NanoAOD_Plotting.py "$@"`, so all its
  arguments go to the plotting script. It then copies `*.txt` from scratch to PNFS and deletes the scratch folder.
- **Changing resources:** override them in the `sbw` call, before the script name, e.g.
  `sbw --mem=32gb --job-name=X PlottingSubmission.sh …`.

### `Histograms.sh`: `--mode histograms` (37 jobs)

```bash
./Histograms.sh              # all three kinds
./Histograms.sh --perslice   # 1) only
./Histograms.sh --oneplot    # 2) only
./Histograms.sh --efvsip     # 3) only
```

1. **One plot per slice:** (no slice + pt, mass, Ht, rapidity) × (without and with `--mz-filters`) × (`--axis raw`,
   `quantile`, `IP`) = 30 jobs, with `--ratio both`.
2. **All slices on one plot:** `--oneplot --ratio DYMinBias`, 2 mz options × 3 axes = 6 jobs.
3. **Enhancement factor vs. b:** `--ef-vs-ip`, all quantities, 1 job.

All jobs use `--yscale linear log` and `--output-suffix _WithBackground`.

### `SigmaEff.sh`: `--mode sigmaeff` (10 jobs)

```bash
./SigmaEff.sh                   # both kinds
./SigmaEff.sh --perobservable   # 1) only
./SigmaEff.sh --allobservables  # 2) only
```

1. **Per observable:** `--mass-rapidity` mass, rapidity or pt × `--second-slice` none or one of the other two = 9 jobs,
   with `--pt-cuts None 4`. Only `None` is used when pT is sliced.
2. **All observables:** `--all-observables --kin-filter pt mass Ht rapidity --pt-cuts None 4`, 1 job.

### `SigmaEffNew.sh`: `--mode sigmaeffnew` (1 job)

Makes the plots of `SigmaEff.sh` and the local σ_eff(b) plots in one job, submitted with `--mem=16gb` and
`PYTHONUNBUFFERED=1`.

```bash
./SigmaEffNew.sh                          # all four kinds
./SigmaEffNew.sh --perobservable          # any combination of
./SigmaEffNew.sh --allobservables         #   these four flags
./SigmaEffNew.sh --localperobservable
./SigmaEffNew.sh --localallobservables
```

### `EnhancementFactorComparison.sh`: `--mode efcomparison` (2 jobs)

```bash
./EnhancementFactorComparison.sh         # both x axes
./EnhancementFactorComparison.sh --raw   # against the observable only
./EnhancementFactorComparison.sh --ip    # against b only (per observable and all observables)
```

One job per x axis (`--axis raw`, `--axis IP`), each with `--mem=32gb` and `PYTHONUNBUFFERED=1`. It uses
`--vars PFCands_Ht PFCands_InvariantMass nPFCands PFCands_Pt2sum PFCands_Psum PFCands_P2sum`,
`--kin-filter pt mass Ht rapidity` and `--pt-cuts None 4`.

### Variance method (no script: submit by hand)

```bash
# against the observable
sbw --job-name="RapVar" --mem=32gb PlottingSubmission.sh --mode variancemethod \
    --vars PFCands_Ht PFCands_InvariantMass nPFCands PFCands_Pt2sum PFCands_Psum PFCands_P2sum \
    --kin-filter pt mass Ht rapidity --pt-cuts None 4 --slurm --nthreads 32

# against b, per observable and all observables
sbw --job-name="RapVarIP" --mem=32gb PlottingSubmission.sh --mode variancemethod --axis IP \
    --vars PFCands_Ht PFCands_InvariantMass nPFCands PFCands_Pt2sum PFCands_Psum PFCands_P2sum \
    --kin-filter pt mass Ht rapidity --pt-cuts None 4 --slurm --nthreads 32

# against b, only all observables on one plot
sbw --job-name="RapVarIPAll" --mem=32gb PlottingSubmission.sh --mode variancemethod --axis IP --variance-plots allobservables \
    --vars PFCands_Ht PFCands_InvariantMass nPFCands PFCands_Pt2sum PFCands_Psum PFCands_P2sum \
    --kin-filter pt mass Ht rapidity --pt-cuts None 4 --slurm --nthreads 32
```

### `EventSelectionSubmission.sh`: event selection (not plotting)

```bash
sbw --job-name=EventSelection EventSelectionSubmission.sh <dataset> <output-suffix> <nthreads>
```

- **Before submitting:** you need a grid proxy valid for at least 24 h
  (`voms-proxy-init --voms cms --valid 192:00`).
- **What it runs:** `NanoAOD_EventSelection2.py --dataset <dataset>` inside the WRemnants container (wmassdevrolling:v68,
  `/work/zoghafoo/WRemnants/setup.sh`).
- **Output:** `<dataset>_SelectedEvents_<suffix>.root` and `<dataset>_TotalEvents_<suffix>.txt`, copied to `selEvents_new`
  on PNFS. These are the inputs in `FILES`, `BACKGROUNDS` and `NORMALISATION_FILES`.

### `Tier3ToEOSPlotbrowser.sh`: sync plots to the EOS plot browser

Defines `syncplots`, which mirrors `Plots_BasedOnWMassSelection/` to `/eos/user/z/zoghafoo/www`:

- it copies new or changed files (since the last sync) and any files missing on EOS;
- it adds an `index.php` to new folders;
- it deletes on EOS whatever no longer exists locally.

Use it through the alias:

```bash
plotup    # kinit if needed, source the script, run syncplots
```

---

## 6. Helper functions

| Function | Purpose |
|---|---|
| `MakeDataframes` | Open the four samples (optionally `Range(maxevents)`), veto genWeight outliers in MC DY |
| `TotalEvents`, `SelectedEvents`, `*_local` | Event counts before and after the selection (currently not called) |
| `DiMuonPtCut` | Filter `DiMuon_Pt < cut` |
| `MakeHist` | 1D histogram of an observable on the raw, quantile or IP axis, weighted by `nominal_weight` |
| `NormaliseHist` | Normalise to unit area, optionally divided by the bin width |
| `MCScale`, `BackgroundDataframes` | Absolute MC normalisation xsec × lumi / weight_sum; background dataframes with their scales |
| `LumiLabel`, `YieldAndError`, `PrintYields` | Luminosity label; yields printed as in the WRemnants logs |
| `parse_pt_cuts` | Turn `--pt-cuts` strings into numbers or `None` |
| `BuildQuantile`, `ApplyQuantileAndIP` | MinBias CDF map as C++; define `<var>_InvQ` and `<var>_b` |
| `inverse_cdf_from_hist`, `quantile_edges_from_hist` | Bin edges from quantiles |
| `BuildAverageEventActivityObservable` | Per-event mean of a PF-candidate quantity (`AverageObservablesVsZpT`) |
| `InverseRapidityVariance` | 1/Var of the event rapidity and its statistical uncertainty from Σwyᵏ and Σw²yᵏ, for `variancemethod` and `efcomparison` |
| `VarianceCalculation` | Define the PF-candidate energy, four-vectors, summed four-vector and event rapidity `PFSelection_PFCands_EventRapidity` |
| `Cuts` | Slice bounds from a list of edges |
| `PlotDataMCCMS` | CMS-style Data vs. MC plot with stacked backgrounds (DiMuon_* in `Histograms`) |
| `CopyLegend`, `CopyLegendStyle` | ROOT legend utilities |
| `SliceColours` | Colours for n slices or observables on one plot |
| `IPQuantileMaps` | Quantile maps for the IP axis, from `QuantileMapCache/` or one MinBias pass (`sigmaeffnew`, `variancemethod`) |
