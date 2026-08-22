# Rainfall Pattern Segmentation for HRU-Based Optimization

## Problem

We have daily rainfall data over five years for a geographic area divided into `n` Hydrologic Response Units (HRUs), indexed by `i = 1, ..., n`.

The objective is to construct `k` representative rainfall patterns/scenarios for use in an optimization model. Each pattern must specify rainfall across HRUs, while preserving rare but consequential rainfall events. Pattern weights should reflect their historical frequency, so extreme scenarios may receive small probabilities without being omitted.

### Available representations

1. **Daily rainfall fields**: one vector per day,

   \[
   r_d = (r_{d1}, r_{d2}, \ldots, r_{dn})
   \]

2. **Rainfall events**: consecutive wet days are combined into an event when at least 80% of HRUs exceed 2 mm on a day.

## Key issue

Ordinary k-means on raw daily rainfall is not appropriate as the final scenario method. Rainfall is zero-heavy and right-skewed, so minimizing average squared error prioritizes frequent low-to-moderate rainfall. Rare, extreme storms have little effect on the objective, even though they may have large hydrologic or operational consequences.

This is fundamentally a **scenario-reduction problem with tail preservation**, not merely a standard clustering problem.

## Recommended approach

Use this pipeline:

> **Event extraction → event feature construction → severity stratification → custom-distance k-medoids → probability assignment → hydrologic/optimization validation**

The final rainfall pattern should usually be a **real historical event**, selected as a medoid, rather than an artificial average storm.

## 1. Define a rainfall pattern as a storm scenario

Use the event data rather than independent daily rainfall vectors whenever possible.

For event `e`, retain the full spatiotemporal rainfall tensor:

\[
R_e(t,i), \qquad t=1,\ldots,T_e, \quad i=1,\ldots,n
\]

where:

- `T_e` is the event duration
- `R_e(t,i)` is rainfall at event time `t` in HRU `i`

This is preferable to clustering days because a three-day event and three isolated wet days can have materially different runoff, storage, or flood implications.

## 2. Construct event features

For each event `e`, calculate the following.

### HRU-level accumulated rainfall

\[
A_{ei} = \sum_{t=1}^{T_e} R_e(t,i)
\]

This gives the rainfall accumulation over the full event in each HRU.

### Total event volume

\[
V_e = \sum_{i=1}^{n} A_{ei}
\]

This represents overall event severity across the study area.

### Normalized spatial footprint

\[
s_{ei} = \frac{A_{ei}}{\sum_{j=1}^{n} A_{ej}}
\]

The vector `s_e` describes *where* rainfall occurred independently of its total magnitude.

### Other recommended features

For every event, also calculate:

- Duration: `T_e`
- Maximum accumulated rainfall across HRUs: `max_i A_ei`
- Maximum daily rainfall across all HRUs and event days
- Spatial coverage: fraction of HRUs exceeding a specified rainfall threshold
- Season or month
- Optional: timing of the rainfall peak within the event
- Optional: runoff/peak-flow features, if a hydrologic model is available

This feature design separates:

1. **Spatial shape**: where rainfall occurred
2. **Magnitude**: how much rain fell
3. **Temporal structure**: how long it lasted and when peak rainfall occurred

## 3. Transform magnitude variables

Use a skew-reducing transform for positive rainfall-volume and intensity variables. A good default is:

\[
\tilde{x} = \log(1+x)
\]

Apply this to total volume, maximum HRU rainfall, and other magnitude variables before scaling or distance calculation.

Possible alternatives:

- Square-root transform: useful when preserving moderate differences is important
- Box-Cox transform: appropriate only for strictly positive quantities; zero values require preprocessing or a shifted transform

Do not normalize away total magnitude entirely. Normalize only the spatial footprint when measuring spatial shape; retain transformed volume as a separate feature.

## 4. Preserve rare events through severity stratification

K-medoids alone is more suitable than k-means because it returns actual observations. However, it still minimizes an average distance and may underallocate patterns to rare extremes.

Before clustering, partition events into severity strata. For example:

| Stratum | Example definition | Scenario treatment |
|---|---|---|
| Small/common | Below the 80th percentile of total volume | Cluster into several patterns |
| Heavy | 80th–95th percentile | Allocate dedicated medoid patterns |
| Extreme | Above 95th percentile, or above an impact threshold | Keep all events or cluster only lightly |

Severity can be based on one or more of:

- Total event rainfall `V_e`
- Maximum rainfall at any HRU
- Spatial extent / coverage
- Peak modeled flow or total modeled runoff
- Flooded area, surcharge, or another impact metric

If a localized convective event can be important, do not rely only on the current “80% of HRUs exceed 2 mm” event definition. Maintain a supplementary definition for intense low-coverage storms, such as events triggered when at least one HRU or a smaller region exceeds a high threshold.

## 5. Use a custom event distance

Avoid Euclidean distance on raw rainfall vectors. Define event similarity as a combination of spatial footprint, magnitude, duration, and coverage.

A practical composite distance is:

\[
D(e,f) =
w_s D_{\mathrm{shape}}(s_e,s_f)
+ w_v D_{\mathrm{volume}}(V_e,V_f)
+ w_T D_{\mathrm{duration}}(T_e,T_f)
+ w_c D_{\mathrm{coverage}}(c_e,c_f)
\]

where the weights `w_s`, `w_v`, `w_T`, and `w_c` reflect modeling priorities.

### Suggested components

Spatial-shape dissimilarity:

\[
D_{\mathrm{shape}}(s_e,s_f) = 1 - \operatorname{corr}(s_e,s_f)
\]

Volume dissimilarity:

\[
D_{\mathrm{volume}}(V_e,V_f) =
\left|
\frac{\log(1+V_e)-\log(1+V_f)}{\sigma_{\log(1+V)}}
\right|
\]

Duration and coverage can be standardized absolute differences:

\[
D_{\mathrm{duration}}(T_e,T_f)=\frac{|T_e-T_f|}{\sigma_T}
\]

\[
D_{\mathrm{coverage}}(c_e,c_f)=\frac{|c_e-c_f|}{\sigma_c}
\]

Choose weights based on the optimization application:

- Flood/peak-flow objective: give more weight to volume, peak intensity, and duration
- Spatial allocation or distributed infrastructure objective: give more weight to spatial shape and coverage
- Storage/reliability objective: give more weight to total volume and temporal sequencing

Weights can also be calibrated by testing which combination best reproduces hydrologic-model outputs.

## 6. Cluster using k-medoids

Run k-medoids separately within severity strata using the precomputed custom distance matrix.

K-medoids is recommended because each cluster representative is an observed event. This means the final pattern has:

- Physically observed HRU rainfall values
- A plausible spatial footprint
- A real duration and temporal sequence
- No artificial averaging of unrelated storms

For each cluster `k`, choose its medoid event as the rainfall scenario:

\[
R_k(t,i) = R_{e_k}(t,i)
\]

where `e_k` is the medoid event.

If the optimization only permits one rainfall vector per pattern, use the medoid event’s cumulative HRU rainfall:

\[
A_k = (A_{e_k1}, \ldots, A_{e_kn})
\]

However, retain the full time sequence if the optimization or hydrologic model can use it.

## 7. Assign scenario probabilities

After clustering, assign the probability of pattern `k` based on the historical frequency of events assigned to its cluster:

\[
p_k = \frac{N_k}{N_{\mathrm{events}}}
\]

where:

- `N_k` is the number of historical events represented by pattern `k`
- `N_events` is the total number of events

Then:

\[
\sum_{k=1}^{K} p_k = 1
\]

Extreme scenarios will naturally have low probability but remain explicitly represented.

### Important optimization issue

If the optimization is risk-neutral and uses only an expected-value objective, low-probability extreme events may still have little effect. If protection against severe rainfall is required, augment the expected-value objective with one of:

- CVaR / conditional value-at-risk
- Chance constraints
- A minimum performance constraint under severe-event scenarios
- A weighted tail-loss penalty

Keep empirical probabilities for descriptive accuracy, but use a risk-aware formulation when the decision problem requires tail protection.

## 8. Role of HRU correlation

Cross-correlation or dependence analysis is useful, but it answers a different question from event clustering.

| Analysis | Question answered |
|---|---|
| HRU clustering using rainfall dependence | Which HRUs tend to experience rainfall together? |
| Event clustering using rainfall fields | Which storms have similar footprints, magnitude, and duration? |

Use HRU dependence analysis as a preliminary dimensionality-reduction step if `n` is large:

1. Build an HRU dependence matrix.
2. Cluster HRUs into `g` rainfall regions, where `g << n`.
3. Aggregate or summarize event rainfall by region.
4. Cluster events in this lower-dimensional regional feature space.
5. Keep the original HRU-level medoid event as the final scenario.

Do not use raw Pearson correlation of daily rainfall as the only dependence measure. Shared dry days can create misleadingly high similarity. A two-part approach is preferable:

- Wet/dry occurrence dependence
- Conditional positive-rainfall intensity dependence

Spatial adjacency and physical distance between HRUs can also be incorporated into a spatially regularized distance metric.

## 9. Assessment of alternative methods

| Method | Best use in this project | Limitation |
|---|---|---|
| Log / square-root / Box-Cox transform | Reduce skew in rainfall magnitude features | Does not itself protect rare events |
| k-means | Fast baseline only | Centroids may be physically unrealistic; average-loss objective favors common storms |
| k-medoids | Final scenario selection using custom distance | Still needs severity stratification to preserve tails |
| DBSCAN | Identify dense groups and unusual events | Needs `eps`; unusual events may be labeled noise |
| HDBSCAN | Explore variable-density common-event regimes and identify unusual storms | Noise should be retained as rare-event candidates, not deleted |
| SOM | Visualize a continuum of event types in 2D and explore topology | More useful for exploratory analysis than final scenario reduction |
| Hierarchical clustering | Explore the number and nesting of event regimes | Cluster cutting still requires a choice of level |

HDBSCAN can be helpful for exploratory work because it identifies density-based clusters without requiring a fixed number of clusters, but its noise points may be hydrologically important rare storms and must not be discarded.

## 10. Choosing the number of patterns

Do not choose `K` solely using silhouette score, inertia, or within-cluster sum of squares. These metrics emphasize compact average clusters and can reward omission of tail behavior.

Instead, test several values of `K` and choose the smallest one that adequately reproduces the full event record under scenario weights.

Evaluate whether the weighted reduced scenario set preserves:

- HRU wet-day frequency
- Rainfall quantiles by HRU: 50th, 90th, 95th, and 99th percentiles
- Total event-rainfall distribution
- Event-duration distribution
- Spatial coverage distribution
- Pairwise HRU dependence / spatial correlation
- Seasonal rainfall characteristics
- Extreme-event frequency and severity
- Modeled runoff, peak flow, flooding, or other relevant hydrologic impacts
- The distribution of the optimization objective or decisions relative to the full historical record

The best value of `K` is the smallest scenario set that reproduces the important hydrologic and decision-relevant behavior, especially in the upper tail.

## Implementation outline

```python
# Pseudocode

# 1. Extract events and retain full HRU-by-time rainfall tensors
# events = [R_e for e in extracted_events]

# 2. Create event features
# A_e: cumulative rainfall vector across HRUs
# V_e: total rainfall volume
# s_e: normalized spatial footprint
# T_e: duration
# c_e: coverage

# 3. Divide events into severity strata
# common, heavy, extreme = stratify(events, severity_metric)

# 4. For each stratum, build a custom pairwise distance matrix
# D[e, f] = w_shape * shape_distance + w_volume * volume_distance + ...

# 5. Run k-medoids on each stratum using the precomputed distance matrix
# medoids identify actual historical events

# 6. Store each medoid's complete rainfall tensor as a scenario
# scenario[k] = R_medoid_k

# 7. Assign probability based on historical cluster size
# p[k] = number_of_events_in_cluster_k / total_number_of_events

# 8. Validate weighted reduced scenarios against original events
```

## Recommended first experiment

1. Keep the event representation, while adding a separate rule to capture localized high-intensity storms.
2. For every event, compute accumulated HRU rainfall, total volume, duration, coverage, peak intensity, and season.
3. Use `log1p` for magnitude features.
4. Divide events into common, heavy, and extreme severity strata.
5. Define a composite distance using normalized spatial footprint, log-transformed volume, duration, and coverage.
6. Run k-medoids independently by stratum.
7. Retain each medoid’s full historical HRU-by-time rainfall field.
8. Set each medoid’s probability from the fraction of historical events it represents.
9. Compare the reduced scenarios with the original data using rainfall distributions and hydrologic/optimization outputs.

## Bottom line

The preferred final method is **stratified, custom-distance k-medoids on rainfall events**, with empirical scenario probabilities and explicit retention of extreme events.

Use transformations to make distances more stable, HRU dependence analysis to reduce or structure spatial dimensions, and HDBSCAN/SOMs primarily for exploratory analysis. Do not rely on a clustering score alone: validate the selected scenario set against the rainfall-tail, spatial-dependence, hydrologic-response, and optimization-performance properties that matter for the final application.