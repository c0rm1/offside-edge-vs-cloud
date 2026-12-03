"""Rebuild every number and figure (no downloads needed).    python run.py  ->  figures/*.png, results.json"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from offside.geo import STADIUMS
from offside.model import Job, expected_ms, simulate, breakeven_mbps, Tier
from offside.partition import matchday, verdict_delay
from offside.tiers import tiers_for, nearest_region

ROOT = Path(__file__).parent; FIG = ROOT / "figures"; FIG.mkdir(exist_ok=True)
NAVY, NIGHT, CHALK, ORANGE, BLUE, GREY = "#10223a", "#0c1522", "#e8edf5", "#ff5a1f", "#5aa9ff", "#8a97ab"
PARTS = {"propagation": BLUE, "transfer": ORANGE, "queueing": "#ffd23f", "compute": CHALK}
plt.rcParams.update({"figure.facecolor": NIGHT, "axes.facecolor": NAVY, "axes.edgecolor": GREY, "axes.labelcolor": CHALK,
                     "xtick.color": CHALK, "ytick.color": CHALK, "text.color": CHALK, "font.size": 11,
                     "axes.titleweight": "bold", "legend.frameon": False, "savefig.dpi": 160})
STADIUM = "Emirates (London)"
HUMAN_REVIEW_S = 25.0      # SAOT's reported time to a decision with the VAR in the loop


def latency_part(res, job):
    tiers = tiers_for(STADIUM)
    rows = []
    for name, t in tiers.items():
        e = expected_ms(job, t); sim = simulate(job, t)
        rows.append({"tier": name, **{k: round(v, 1) for k, v in e.items()},
                     "p50_ms": round(float(np.percentile(sim, 50)), 1), "p99_ms": round(float(np.percentile(sim, 99)), 1)})
    res["per_check"] = {"stadium": STADIUM, "job_mb": job.mb, "job_tflop": job.gflop / 1e3, "tiers": rows}
    fig, ax = plt.subplots(figsize=(10, 4.8))
    y = np.arange(len(rows))[::-1]
    for yi, r in zip(y, rows):
        left = 0
        for p, col in PARTS.items():
            ax.barh(yi, r[p], left=left, color=col, height=.55, label=p if yi == y[0] else None); left += r[p]
        ax.plot([r["p99_ms"]], [yi], marker="|", ms=18, mew=2.5, color=ORANGE)
        ax.text(max(left, r["p99_ms"]) + 6, yi, f"{r['p50_ms']:.0f} ms (p99 {r['p99_ms']:.0f})", va="center", fontsize=10)
    ax.set_yticks(y, [r["tier"] for r in rows]); ax.set_xlabel("Milliseconds from kick point to verdict (one offside check)")
    ax.set_title(f"{STADIUM}: where the time goes at each tier")
    ax.legend(loc="upper right", ncol=2, fontsize=9); ax.grid(axis="x", color=GREY, alpha=.15)
    ax.set_xlim(0, max(r["p99_ms"] for r in rows) * 1.35)
    fig.tight_layout(); fig.savefig(FIG / "latency_by_tier.png"); plt.close(fig)


def stadiums_part(res, job):
    out = []
    for s in STADIUMS:
        tiers = tiers_for(s); region, km = nearest_region(s)
        edge = simulate(job, tiers["Stadium edge"]); cloud = simulate(job, [t for n, t in tiers.items() if n.startswith("Nearest")][0])
        central = simulate(job, [t for n, t in tiers.items() if n.startswith("Central")][0])
        out.append({"stadium": s, "nearest_region": region, "km": round(km), "edge_p99_ms": round(float(np.percentile(edge, 99)), 1),
                    "nearest_cloud_p99_ms": round(float(np.percentile(cloud, 99)), 1), "central_cloud_p99_ms": round(float(np.percentile(central, 99)), 1)})
    res["stadiums"] = out


def offload_part(res, job):
    t = tiers_for(STADIUM); edge = t["Stadium edge"]; cam = t["Camera (on-device)"]
    cloud = [v for k, v in t.items() if k.startswith("Nearest")][0]
    bw = np.geomspace(50, 20_000, 120); lat = []
    for b in bw:
        c = Tier(**{**cloud.__dict__, "uplink_mbps": b}); lat.append(expected_ms(job, c)["total"])
    res["offload"] = {"camera_ms": expected_ms(job, cam)["total"], "edge_ms": expected_ms(job, edge)["total"],
                      "breakeven_mbps_cloud_vs_camera": breakeven_mbps(job, cam, cloud),
                      "breakeven_mbps_cloud_vs_edge": breakeven_mbps(job, edge, cloud)}
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.plot(bw, lat, color=ORANGE, lw=2.5, label="Offload to the nearest cloud")
    ax.axhline(res["offload"]["camera_ms"], color=BLUE, lw=2, ls="--", label="Run on the cameras")
    ax.axhline(res["offload"]["edge_ms"], color=CHALK, lw=2, ls="--", label="Run on the stadium edge")
    be = res["offload"]["breakeven_mbps_cloud_vs_camera"]
    if np.isfinite(be):
        ax.axvline(be, color=GREY, ls=":"); ax.text(be * 1.05, ax.get_ylim()[1] * .9 if False else max(lat) * .6, f"offloading beats\nthe cameras above\n{be:,.0f} Mbps", fontsize=9, color=GREY)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("Stadium uplink (Mbps)"); ax.set_ylabel("Check latency (ms)")
    ax.set_title("The offloading rule: ship the work only if the network is fast enough"); ax.legend(); ax.grid(color=GREY, alpha=.15, which="both")
    fig.tight_layout(); fig.savefig(FIG / "offload_breakeven.png"); plt.close(fig)


def stream_part(res):
    """Tracking runs on every frame, all match, not just on checks: can the uplink carry it?"""
    cams, fps = 12, 50
    feeds = {"Compressed broadcast (20 Mbps/camera)": 20, "Mezzanine contribution (150 Mbps/camera)": 150, "Uncompressed 1080p50 (~2,500 Mbps/camera)": 2500}
    res["stream"] = {"cameras": cams, "fps": fps, "pose_tflops_sustained": cams * fps * Job().gflop_per_frame / 1e3,
                     "uplink_needed_mbps": {k: v * cams for k, v in feeds.items()}}


def partition_part(res):
    arr = matchday(); out = (1800, 2700)
    cp, ap = verdict_delay(arr, out, 25, "CP"), verdict_delay(arr, out, 25, "AP")
    hit = int(((arr >= out[0]) & (arr < out[1])).sum())
    res["partition"] = {"checks": len(arr), "during_outage": hit, "cp_worst_s": float(cp.max()), "ap_worst_s": float(ap.max())}
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.axvspan(out[0] / 60, out[1] / 60, color=ORANGE, alpha=.15); ax.text(out[0] / 60 + .5, max(cp) / 60 * .9, "link to the cloud down", color=ORANGE, fontsize=9)
    ax.scatter(arr / 60, cp / 60, color=ORANGE, s=40, label="CP: wait for the cloud"); ax.scatter(arr / 60, ap / 60 + .05, color=BLUE, s=40, marker="s", label="AP: edge decides, syncs later")
    ax.set_xlabel("Match clock (min, half-time break included)"); ax.set_ylabel("Minutes to a verdict"); ax.legend(loc="upper left"); ax.grid(color=GREY, alpha=.15)
    ax.set_title("A 15-minute outage: consistency or availability?"); fig.tight_layout(); fig.savefig(FIG / "partition.png"); plt.close(fig)


def main():
    job = Job(); res = {"assumptions": {"job": job.__dict__, "human_review_s": HUMAN_REVIEW_S}}
    latency_part(res, job); stadiums_part(res, job); offload_part(res, job); stream_part(res); partition_part(res)
    (ROOT / "results.json").write_text(json.dumps(res, indent=2, default=float))
    for r in res["per_check"]["tiers"]:
        print(f"{r['tier']:<28} p50 {r['p50_ms']:>7.1f} ms   p99 {r['p99_ms']:>7.1f} ms")
    print(json.dumps(res["offload"], indent=1)); print(res["stream"]); print(res["partition"])


if __name__ == "__main__":
    main()
