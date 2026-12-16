"""Sun, sky, fog, interior lights and a post process volume with fixed exposure."""
import unreal

from ..core import geom, presets
from . import util

LIGHT_TAG = "BIMja.Lighting"


def _movable(actor):
    root = actor.get_editor_property("root_component")
    if root:
        root.set_mobility(unreal.ComponentMobility.MOVABLE)


def setup(preset="exterior_day", overrides=None, model_bounds=None, interior=None):
    """Replace any earlier BIMja lighting with the preset.

    overrides may hold "sun": {...}, "ev100", "fog_density", "north_yaw_deg", and
    "location": {"lat", "lon"} with "datetime" (ISO with offset) to place the sun for a real date.
    interior: True/False to force ceiling lights on/off (default: the preset decides).
    """
    cfg = presets.lighting(preset, overrides)
    removed = util.destroy_tagged(LIGHT_TAG)
    sun = cfg["sun"]
    if cfg.get("location") and cfg.get("datetime"):
        el, az = geom.sun_position(cfg["location"]["lat"], cfg["location"]["lon"], cfg["datetime"])
        sun["elevation_deg"], sun["azimuth_deg"] = el, az
    made = []

    if sun and sun.get("lux", 0) > 0 and sun["elevation_deg"] > -2:
        r = geom.sun_light_rotation(sun["elevation_deg"], sun["azimuth_deg"], cfg.get("north_yaw_deg", 0.0))
        a = util.spawn(unreal.DirectionalLight, (0, 0, 1000), r, "BIMja Sun", LIGHT_TAG, "BIMja/Lighting")
        _movable(a)
        c = a.get_component_by_class(unreal.DirectionalLightComponent)
        util.setp(c, "intensity", float(sun["lux"]))
        util.setp(c, "use_temperature", True)
        util.setp(c, "temperature", float(sun["temperature_k"]))
        util.setp(c, "atmosphere_sun_light", True)
        util.setp(c, "cast_shadows", True)
        made.append("sun")
    if cfg.get("sky"):
        util.spawn(unreal.SkyAtmosphere, (0, 0, 0), None, "BIMja Sky Atmosphere", LIGHT_TAG, "BIMja/Lighting")
        s = util.spawn(unreal.SkyLight, (0, 0, 500), None, "BIMja Sky Light", LIGHT_TAG, "BIMja/Lighting")
        _movable(s)
        sc = s.get_component_by_class(unreal.SkyLightComponent)
        util.setp(sc, "real_time_capture", True)
        made += ["sky atmosphere", "sky light"]
    if cfg.get("fog_density", 0) > 0:
        f = util.spawn(unreal.ExponentialHeightFog, (0, 0, 0), None, "BIMja Height Fog", LIGHT_TAG, "BIMja/Lighting")
        fc = f.get_component_by_class(unreal.ExponentialHeightFogComponent)
        util.setp(fc, "fog_density", float(cfg["fog_density"]))
        made.append("height fog")
    if cfg.get("clouds"):
        util.spawn(unreal.VolumetricCloud, (0, 0, 0), None, "BIMja Clouds", LIGHT_TAG, "BIMja/Lighting")
        made.append("clouds")

    want_interior = cfg.get("interior_lights") if interior is None else interior
    n_lights = 0
    if want_interior and model_bounds:
        n_lights = _interior_lights(model_bounds, cfg.get("interior", {}))
        made.append(f"{n_lights} ceiling lights")

    _post_process(cfg["ev100"])
    made.append(f"post process (fixed exposure EV100 {cfg['ev100']})")
    return {"preset": preset, "removed_previous": removed, "added": made, "sun": sun}


def _interior_lights(bounds, opts):
    o = {**presets.INTERIOR_LIGHTS, **opts}
    pts = presets.interior_light_grid(bounds, o["spacing_cm"], o["below_ceiling_cm"], o["max_lights"])
    for i, p in enumerate(pts):
        a = util.spawn(unreal.RectLight, p, {"pitch": -90, "yaw": 0, "roll": 0}, f"BIMja Ceiling Light {i + 1:03d}",
                       LIGHT_TAG, "BIMja/Lighting/Ceiling")
        _movable(a)
        c = a.get_component_by_class(unreal.RectLightComponent)
        util.setp(c, "intensity_units", unreal.LightUnits.LUMENS)
        util.setp(c, "intensity", float(o["lumens"]))
        util.setp(c, "use_temperature", True)
        util.setp(c, "temperature", float(o["temperature_k"]))
        util.setp(c, "source_width", float(o["size_cm"][0]))
        util.setp(c, "source_height", float(o["size_cm"][1]))
        util.setp(c, "attenuation_radius", float(o["spacing_cm"]) * 4)
    return len(pts)


def _post_process(ev100):
    ppv = util.spawn(unreal.PostProcessVolume, (0, 0, 0), None, "BIMja Post Process", LIGHT_TAG, "BIMja/Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.get_editor_property("settings")
    # Fixed exposure: auto exposure with min = max. With the project setting "Extend default
    # luminance range" on (set in Config/DefaultEngine.ini), both values are EV100, so the
    # camera sits at exactly this EV100 and never adapts during a walkthrough.
    pairs = [
        ("override_auto_exposure_method", True), ("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM),
        ("override_auto_exposure_bias", True), ("auto_exposure_bias", 0.0),
        ("override_auto_exposure_min_brightness", True), ("auto_exposure_min_brightness", float(ev100)),
        ("override_auto_exposure_max_brightness", True), ("auto_exposure_max_brightness", float(ev100)),
        ("override_motion_blur_amount", True), ("motion_blur_amount", 0.0),
        ("override_vignette_intensity", True), ("vignette_intensity", 0.15),
        ("override_dynamic_global_illumination_method", True),
        ("dynamic_global_illumination_method", unreal.DynamicGlobalIlluminationMethod.LUMEN),
        ("override_reflection_method", True), ("reflection_method", unreal.ReflectionMethod.LUMEN),
        ("override_lumen_final_gather_quality", True), ("lumen_final_gather_quality", 2.0),
        ("override_path_tracing_max_bounces", True), ("path_tracing_max_bounces", 8),
    ]
    for k, v in pairs:
        util.setp(s, k, v)
    ppv.set_editor_property("settings", s)
    return ppv
