# Semi-automated offside: edge or cloud?

**What a club or league would do with this:** before signing a tracking contract, a competition has to decide where the compute lives: on the cameras, in a rack in the stadium, at a telco's metro edge, or in a cloud region. This model gives the latency budget for each tier, says which term dominates it, and shows what a lost uplink does to a matchday. Every assumption is a parameter, so a venue's real numbers (its uplink, its GPUs, its nearest region) drop straight in.

## Question

UEFA's semi-automated offside technology (SAOT) tracks 29 points on every player from 12 roof cameras at 50 fps, plus a ball sensor at 500 Hz. When a check is needed, where should the pose model run, and does distance to the data centre actually matter?

## Method

One offside check = the 5 frames either side of the kick point from 12 cameras (21 MB, 2.7 TFLOP of pose estimation), shipped to a tier, processed, and the verdict sent back.

`latency = propagation + transfer + queueing + compute (+ retransmits)`

| Term | Model |
| --- | --- |
| Propagation | 200 km per ms in fibre, routes 1.6x the great-circle distance, 0.05 ms per router hop |
| Transfer | bytes / uplink bandwidth |
| Queueing | M/M/1: mean wait ρ/(1-ρ) × service time. A shared cloud GPU on a nine-game matchday runs hot (ρ = 0.7 to 0.85) |
| Compute | FLOPs / effective throughput at the tier |
| Loss | binomial packet loss, about one round trip per lost burst |

A 20,000-run Monte Carlo adds jitter, queueing waits and losses to get p50 and p99. Ten big European stadiums are each matched to their nearest cloud region by haversine distance.

## Results (`python run.py`)

![Latency by tier](figures/latency_by_tier.png)

| Tier (Emirates) | Propagation | Transfer | Queueing | Compute | p50 | p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Camera (on-device) | 0 | 0 | 0 | 112.5 | 112 ms | 112 ms |
| Stadium edge | 0.2 | 16.8 | 11.2 | 45.0 | 62 ms | 227 ms |
| Metro edge (telco) | 0.7 | 168 | 15.0 | 22.5 | 192 ms | 326 ms |
| Nearest cloud (London) | 1.3 | 168 | 21.0 | 9.0 | 189 ms | 305 ms |
| Central cloud (Frankfurt) | 11.6 | 168 | 51.0 | 9.0 | 222 ms | 456 ms |

1. **It isn't the speed of light.** Moving the compute from London to Frankfurt (636 km) adds 10 ms of propagation. Lisbon's nearest region is 505 km away and its p99 is 314 ms, against 305 ms for a stadium in the same city as its region. **Transfer dominates every off-site tier**: 21 MB over a 1 Gbps uplink is 168 ms, whatever the distance.
2. **The offloading rule** (offload iff network + remote compute < local compute) says the cloud only beats the cameras above a 2.1 Gbps uplink, and only beats a stadium edge rack above 4.0 Gbps (`figures/offload_breakeven.png`).
3. **Continuous tracking is the real load.** Pose on every frame is 27 TFLOPS sustained, all match. Broadcast-compressed feeds need 240 Mbps of uplink, mezzanine-quality feeds 1.8 Gbps, and uncompressed 30 Gbps. Pose accuracy wants the higher-quality feeds, and that's what keeps the compute in the stadium.
4. **None of it matters next to the human.** SAOT's reported time to a decision is about 25 s with the VAR in the loop. Even the slowest tier's p99 is under 2% of that.
5. **Partitions do matter.** In a simulated 15-minute outage, a CP design that waits for the cloud as the single source of truth delays the 3 checks that fall inside it by up to 8 minutes. An AP design, where the edge decides and syncs afterwards, delays none. It pays for that by having to reconcile anything that changed in the cloud during the outage, such as a new model version (`figures/partition.png`).

**Conclusion:** put the pose model in a rack in the stadium, because of bandwidth and availability. Latency is not the reason. Use the cloud for what tolerates delay: model training, archives and the broadcast graphics.

## Architecture and least privilege

Cameras → stadium edge (pose + offside geometry, decides locally) → verdict to the VAR room. Asynchronous sync to the cloud: verdicts to object storage, sync events to a queue, signed model releases pulled down. The edge node's IAM policy (`config/edge-node-policy.json`) can only:

- write verdicts under its own stadium prefix
- read signed model releases
- publish sync events

It cannot delete anything or touch IAM.

## Limitations

- These are round, documented assumptions, not vendor benchmarks: the pose FLOPs, frame sizes, GPU throughput and utilisation are all parameters in `offside/tiers.py`.
- M/M/1 is the simplest queue. Real GPU batching changes the tail.
- The 25 s human-review figure is UEFA's publicly reported average for SAOT, not a measurement.
- Stadium and region coordinates are approximate.

## Exam corner (COMP30520)

- **Offloading:** with a 21 MB job, the cloud beats the cameras when 21 × 8 / B + RTT + queue + 9 ms < 112.5 ms. Solving for B gives about 2,070 Mbps.
- **CAP:** during a partition you choose consistency (block until the source of truth is reachable) or availability (answer from a local copy, reconcile later). Offside calls choose A.
- **The edge continuum:** device → edge → metro (MEC) → regional cloud → central cloud. Compute grows and gets cheaper as you move right, while the pipe to it gets thinner and more shared.

## Run it

```
pip install -r requirements.txt
python run.py          # figures/ + results.json, no downloads
pytest
```
