# Day 7 · Why offside calls can't wait for the cloud

## Short (~55 s)

| # | Time | Camera | On screen | Line |
| --- | --- | --- | --- | --- |
| 1 | 0-4s | HEAD | – | Champions League this week. Every offside call runs on a computer. The question is where that computer lives. |
| 2 | 4-10s | SCREEN | latency_by_tier.png, bars growing in tier by tier | I modelled one check, twelve cameras and five frames each side of the kick, at every tier from the camera to Frankfurt. |
| 3 | 10-18s | SCREEN | zoom on the blue propagation slivers | Everyone assumes the speed of light is the problem. London to Frankfurt costs ten milliseconds. Nothing. |
| 4 | 18-27s | SCREEN | zoom on the orange transfer bars | The problem is the pipe. Twenty-one megabytes on a gig uplink is 168 milliseconds, whatever the distance. |
| 5 | 27-35s | SCREEN | stream numbers: 240 Mbps / 1.8 Gbps / 30 Gbps | And tracking runs every frame, all match. Good-quality feeds need almost two gigabits, all night. |
| 6 | 35-45s | SCREEN | partition.png, orange dots jumping up | Then the link drops. Wait for the cloud and a call takes eight minutes. Decide in the stadium and it's still 25 seconds. |
| 7 | 45-55s | HEAD | – | So it lives in a rack under the stand. Not because of physics, because of bandwidth and outages. Code's in my bio. |

## Walkthrough (~3.5 min)
1. **What SAOT does (0:00-0:25).** 12 cameras, 29 points, 50 fps, a 500 Hz ball sensor. A check is a few frames around the kick point.
2. **The latency equation (0:25-1:05).** Propagation, transfer, queueing, compute: one line each, and the M/M/1 wait on a busy matchday GPU.
3. **The chart (1:05-1:45).** Why the camera is slow (small NPUs), why the edge wins, why the cloud tiers all look alike.
4. **The offloading rule (1:45-2:20).** The breakeven bandwidth, worked out by hand (exam corner).
5. **CAP on a matchday (2:20-3:00).** The outage simulation: CP vs AP, and what AP has to reconcile afterwards.
6. **Least privilege (3:00-3:30).** The edge node's IAM policy, line by line, and what it can't do.
