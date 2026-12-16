"""Lighting and render presets as plain data. Values are starting points to tune on the first
run; exposure is fixed (EV100) so a walkthrough does not pump as it moves between bright and
dark areas.
"""
LIGHTING = {
    "exterior_day": {
        "sun": {"elevation_deg": 42, "azimuth_deg": 150, "lux": 75000, "temperature_k": 5800},
        "sky": True, "fog_density": 0.01, "clouds": True, "ev100": 13.5,
        "interior_lights": False,
    },
    "exterior_overcast": {
        "sun": {"elevation_deg": 55, "azimuth_deg": 180, "lux": 12000, "temperature_k": 6500},
        "sky": True, "fog_density": 0.03, "clouds": True, "ev100": 11.5,
        "interior_lights": False,
    },
    "exterior_dusk": {
        "sun": {"elevation_deg": 3, "azimuth_deg": 260, "lux": 8000, "temperature_k": 3600},
        "sky": True, "fog_density": 0.02, "clouds": True, "ev100": 9.0,
        "interior_lights": True,
    },
    "interior_data_hall": {
        "sun": {"elevation_deg": 42, "azimuth_deg": 150, "lux": 75000, "temperature_k": 5800},
        "sky": True, "fog_density": 0.0, "clouds": False, "ev100": 7.5,
        "interior_lights": True,
    },
}

INTERIOR_LIGHTS = {"spacing_cm": 300.0, "below_ceiling_cm": 40.0, "lumens": 4500.0,
                   "temperature_k": 4000.0, "size_cm": [120.0, 30.0], "max_lights": 400}

RENDER = {
    "preview": {"renderer": "lumen", "resolution": [1280, 720], "spatial_samples": 1,
                "temporal_samples": 4, "warm_up_frames": 16, "format": "jpg"},
    "final_lumen": {"renderer": "lumen", "resolution": [1920, 1080], "spatial_samples": 1,
                    "temporal_samples": 16, "warm_up_frames": 32, "format": "png"},
    "final_4k_lumen": {"renderer": "lumen", "resolution": [3840, 2160], "spatial_samples": 1,
                       "temporal_samples": 16, "warm_up_frames": 32, "format": "png"},
    "stills_path_tracer": {"renderer": "path_tracer", "resolution": [3840, 2160], "spatial_samples": 256,
                           "temporal_samples": 1, "warm_up_frames": 8, "format": "exr"},
}


def lighting(name, overrides=None):
    if name not in LIGHTING:
        raise ValueError(f"unknown lighting preset {name!r}; use one of {sorted(LIGHTING)}")
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in LIGHTING[name].items()}
    for k, v in (overrides or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def render(name, overrides=None):
    if name not in RENDER:
        raise ValueError(f"unknown render preset {name!r}; use one of {sorted(RENDER)}")
    out = dict(RENDER[name])
    out.update(overrides or {})
    if out["renderer"] not in ("lumen", "path_tracer"):
        raise ValueError("renderer must be lumen or path_tracer")
    return out


def interior_light_grid(bounds, spacing_cm, below_ceiling_cm, max_lights):
    """Positions for a regular grid of ceiling lights inside bounds (cm)."""
    (x0, y0, _), (x1, y1, z1) = bounds["min"], bounds["max"]
    spacing = float(spacing_cm)
    while True:
        nx = max(1, int((x1 - x0) // spacing))
        ny = max(1, int((y1 - y0) // spacing))
        if nx * ny <= max_lights:
            break
        spacing *= 1.25
    z = z1 - below_ceiling_cm
    return [[x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny, z]
            for i in range(nx) for j in range(ny)]
