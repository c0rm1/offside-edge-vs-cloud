"""Latency model for one offside check, from camera frame to verdict, at each tier of the continuum.

A check = (1) ship the frames that matter from the stadium to wherever the model runs, (2) run pose
estimation + the offside geometry there, (3) send the verdict back to the VAR room.

    latency = propagation + transfer + queueing + compute (+ retransmits on loss)

* propagation: light in fibre covers ~200 km per ms; real routes are longer than the great circle
  (ROUTE_STRETCH) and every router hop adds a little.
* transfer: bytes / bandwidth on the uplink.
* queueing: an M/M/1 server at utilisation rho waits rho / (mu - lambda) on average; it's what makes a
  shared cloud GPU slow on a busy matchday even though it's fast when idle.
* compute: FLOPs / effective throughput of the hardware at that tier.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

import numpy as np

FIBRE_KM_PER_MS = 200.0
ROUTE_STRETCH = 1.6          # fibre paths vs great-circle distance (typical 1.4-2.0)
HOP_MS = 0.05


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2, dl, dp = radians(la1), radians(la2), radians(lo2 - lo1), radians(la2 - la1)
    h = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def rtt_ms(km: float, hops: int) -> float:
    return 2 * (km * ROUTE_STRETCH / FIBRE_KM_PER_MS + hops * HOP_MS)


@dataclass
class Tier:
    name: str
    km: float                 # distance from the stadium
    hops: int
    uplink_mbps: float        # bandwidth from the stadium to this tier
    tflops: float             # effective throughput for the pose model
    load: float               # utilisation of the shared server at kick-off (0-1)
    jitter_ms: float          # sd of network jitter
    loss: float               # packet loss probability (each loss costs one RTT to retransmit)


@dataclass
class Job:
    """One offside check: the frames around the kick point from the cameras that see the line."""
    cameras: int = 12
    frames: int = 5           # either side of the kick point the ball sensor flags
    mb_per_frame: float = 0.35   # 1080p H.264 intra frame, roughly
    gflop_per_frame: float = 45  # 2D pose (29 points per player) on a 1080p frame
    verdict_kb: float = 4

    @property
    def mb(self) -> float:
        return self.cameras * self.frames * self.mb_per_frame

    @property
    def gflop(self) -> float:
        return self.cameras * self.frames * self.gflop_per_frame


def compute_ms(job: Job, tier: Tier) -> float:
    return job.gflop / (tier.tflops * 1e3) * 1e3


def transfer_ms(job: Job, tier: Tier) -> float:
    if tier.km == 0:
        return 0.0
    return job.mb * 8 / tier.uplink_mbps * 1e3 + job.verdict_kb * 8 / 1e3 / tier.uplink_mbps * 1e3


def queue_ms(job: Job, tier: Tier) -> float:
    """M/M/1 mean wait in queue: rho / (mu - lambda), with mu = 1 / service time."""
    s = compute_ms(job, tier)
    if tier.load <= 0:
        return 0.0
    return tier.load / (1 - tier.load) * s


def expected_ms(job: Job, tier: Tier) -> dict:
    parts = {"propagation": rtt_ms(tier.km, tier.hops), "transfer": transfer_ms(job, tier),
             "queueing": queue_ms(job, tier), "compute": compute_ms(job, tier)}
    parts["total"] = sum(parts.values())
    return parts


def simulate(job: Job, tier: Tier, n: int = 20000, seed: int = 0) -> np.ndarray:
    """Monte Carlo latency (ms): jitter on the network, exponential queueing waits, Bernoulli losses."""
    rng = np.random.default_rng(seed)
    base = rtt_ms(tier.km, tier.hops) + transfer_ms(job, tier) + compute_ms(job, tier)
    net = rng.normal(0, tier.jitter_ms, n).clip(min=-0.5 * rtt_ms(tier.km, tier.hops))
    s = compute_ms(job, tier)
    if tier.load > 0:   # M/M/1: wait is 0 with prob 1 - rho, else exponential with mean s / (1 - rho)
        busy = rng.random(n) < tier.load
        wait = np.where(busy, rng.exponential(s / (1 - tier.load), n), 0.0)
    else:
        wait = np.zeros(n)
    packets = max(1, int(job.mb * 1e6 / 1400)) if tier.km else 0
    losses = rng.binomial(packets, tier.loss, n) if packets else np.zeros(n)
    retrans = np.minimum(losses, 3) * rtt_ms(tier.km, tier.hops)   # TCP recovers a burst in ~1 RTT each, capped
    return base + net + wait + retrans


def should_offload(job: Job, local: Tier, remote: Tier) -> bool:
    """The lecture's offloading rule: offload iff the remote path (network + remote compute) beats local compute."""
    return expected_ms(job, remote)["total"] < expected_ms(job, local)["total"]


def breakeven_mbps(job: Job, local: Tier, remote: Tier) -> float:
    """The uplink bandwidth at which offloading starts to pay (inf if it never does)."""
    fixed = rtt_ms(remote.km, remote.hops) + queue_ms(job, remote) + compute_ms(job, remote)
    budget = expected_ms(job, local)["total"] - fixed
    return float("inf") if budget <= 0 else (job.mb * 8 + job.verdict_kb * 8 / 1e3) / budget * 1e3
