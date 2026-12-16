"""Geometry helpers in Unreal units: centimetres, X forward, Y right, Z up (left-handed).

Rotations are dicts {"pitch", "yaw", "roll"} in degrees, as Unreal's Rotator uses them:
yaw turns from +X towards +Y, positive pitch looks up.
"""
import math
from datetime import datetime, timezone


def look_at(eye, target):
    dx, dy, dz = (target[i] - eye[i] for i in range(3))
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
    return {"pitch": round(pitch, 4), "yaw": round(yaw, 4), "roll": 0.0}


def bounds_center(b):
    return [(b["min"][i] + b["max"][i]) / 2 for i in range(3)]


def bounds_size(b):
    return [b["max"][i] - b["min"][i] for i in range(3)]


def union_bounds(boxes):
    boxes = list(boxes)
    if not boxes:
        raise ValueError("no boxes")
    return {"min": [min(b["min"][i] for b in boxes) for i in range(3)],
            "max": [max(b["max"][i] for b in boxes) for i in range(3)]}


def hfov_deg(focal_mm, sensor_width_mm=36.0):
    return math.degrees(2 * math.atan(sensor_width_mm / (2 * focal_mm)))


def unwrap_yaws(yaws):
    """Make a yaw sequence continuous so Sequencer never spins the long way round."""
    out = []
    for y in yaws:
        if out:
            while y - out[-1] > 180:
                y -= 360
            while y - out[-1] < -180:
                y += 360
        out.append(y)
    return out


def sun_position(lat_deg, lon_deg, when):
    """Approximate sun elevation and azimuth (degrees; azimuth clockwise from true north).

    `when` is an aware datetime or an ISO 8601 string with an offset. Accurate to about
    a degree, which is plenty for lighting a render.
    """
    if isinstance(when, str):
        when = datetime.fromisoformat(when)
    if when.tzinfo is None:
        raise ValueError("datetime needs a UTC offset, for example 2026-12-21T10:30:00+04:00")
    t = when.astimezone(timezone.utc)
    jd = t.timestamp() / 86400.0 + 2440587.5
    n = jd - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam)))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    gmst = (18.697374558 + 24.06570982441908 * n) % 24
    ha = math.radians((gmst * 15 + lon_deg - ra) % 360)
    lat = math.radians(lat_deg)
    elev = math.asin(math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(lat) - math.sin(lat) * math.cos(ha))
    return round(math.degrees(elev), 3), round(math.degrees(az) % 360, 3)


def sun_light_rotation(elevation_deg, azimuth_deg, north_yaw_deg=0.0):
    """Rotation for a directional light: it points from the sun towards the ground.

    north_yaw_deg is the Unreal yaw that faces true north in this model (0 means +X is north
    and +Y is east). Check it once per model against a facade whose orientation you know.
    """
    yaw = (north_yaw_deg + azimuth_deg + 180.0) % 360
    if yaw > 180:
        yaw -= 360
    return {"pitch": -elevation_deg, "yaw": round(yaw, 4), "roll": 0.0}
