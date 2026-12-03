"""The continuum, from the camera to a cloud region on the other side of Europe. Figures are round,
documented assumptions (see README) rather than vendor benchmarks; every one is a parameter."""
from .geo import REGIONS, STADIUMS
from .model import Tier, haversine_km


def nearest_region(stadium: str) -> tuple[str, float]:
    s = STADIUMS[stadium]
    return min(((r, haversine_km(s, c)) for r, c in REGIONS.items()), key=lambda x: x[1])


def tiers_for(stadium: str, central: str = "Frankfurt") -> dict[str, Tier]:
    region, km = nearest_region(stadium)
    km_c = haversine_km(STADIUMS[stadium], REGIONS[central])
    return {
        # each smart camera runs pose on its own frames only: modelled as 12 small NPUs working in parallel
        "Camera (on-device)": Tier("Camera (on-device)", 0, 0, 0, tflops=2 * 12, load=0.0, jitter_ms=0.0, loss=0.0),
        "Stadium edge": Tier("Stadium edge", 0.3, 2, 10_000, tflops=60, load=0.2, jitter_ms=0.1, loss=1e-7),
        "Metro edge (telco)": Tier("Metro edge (telco)", 15, 5, 1_000, tflops=120, load=0.4, jitter_ms=0.5, loss=1e-6),
        f"Nearest cloud ({region})": Tier(f"Nearest cloud ({region})", km, 12, 1_000, tflops=300, load=0.7, jitter_ms=2.0, loss=1e-5),
        f"Central cloud ({central})": Tier(f"Central cloud ({central})", km_c, 14, 1_000, tflops=300, load=0.85, jitter_ms=3.0, loss=1e-5),
    }
