"""Shadows of simple buildings, and direct sun on windows. Pure geometry: x and y in metres, y towards plan north."""
import math


def direction(azimuth, north):
    """Plan direction towards a compass bearing. `north` is the bearing that the plan's y axis points to."""
    a = math.radians(azimuth - north)
    return math.sin(a), math.cos(a)


def entry(point, way, polygon):
    """Distance along a horizontal ray to where it first enters the polygon, or None."""
    hits = []
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        ex, ey = x2 - x1, y2 - y1
        cross = way[0] * ey - way[1] * ex
        if abs(cross) < 1e-12:
            continue
        s = ((x1 - point[0]) * ey - (y1 - point[1]) * ex) / cross
        k = ((x1 - point[0]) * way[1] - (y1 - point[1]) * way[0]) / cross
        if s > 1e-9 and -1e-12 <= k <= 1 + 1e-12:
            hits.append(s)
    if inside(point, polygon):
        return 0.0
    return min(hits) if len(hits) > 1 else None


def inside(point, polygon):
    x, y, odd = point[0], point[1], False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            odd = not odd
    return odd


def blocked(point, height, sun, buildings, north):
    """True if a building stands between the point and the sun. The ray rises, so its first entry is its lowest."""
    elevation, azimuth = sun
    if elevation <= 0:
        return True
    way, rise = direction(azimuth, north), math.tan(math.radians(elevation))
    for b in buildings:
        s = entry(point, way, b["points"])
        if s is not None and height + s * rise < b["height"]:
            return True
    return False


def sunlit(window, sun, buildings, north):
    """Lit share of a window, 0 to 1. An overhang counts as wider than the window; buildings are tested at 9 points."""
    elevation, azimuth = sun
    turn = math.radians(azimuth - window["facing"])
    if elevation <= 0 or math.cos(turn) <= 1e-9:
        return 0.0
    top, bottom = window["sill"] + window["height"], window["sill"]
    shade = window.get("overhang")
    if shade:
        drop = shade["depth"] * math.tan(math.radians(elevation)) / math.cos(turn) - shade.get("gap", 0)
        top = max(bottom, top - max(0.0, drop))
    if top <= bottom:
        return 0.0
    out = direction(window["facing"], north)
    along = (out[1], -out[0])
    lit = 0
    for i in (-1, 0, 1):
        for j in (1, 3, 5):
            p = (window["x"] + out[0] * 0.02 + along[0] * i * window["width"] / 3,
                 window["y"] + out[1] * 0.02 + along[1] * i * window["width"] / 3)
            lit += not blocked(p, bottom + (top - bottom) * j / 6, sun, buildings, north)
    return lit / 9 * (top - bottom) / window["height"]


def shadow(building, sun, north):
    """Polygons that together cover the shadow on flat ground."""
    elevation, azimuth = sun
    if elevation <= 0:
        return []
    way, length = direction(azimuth, north), building["height"] / math.tan(math.radians(elevation))
    base = building["points"]
    moved = [(x - way[0] * length, y - way[1] * length) for x, y in base]
    n = len(base)
    return [base, moved] + [[base[i], base[(i + 1) % n], moved[(i + 1) % n], moved[i]] for i in range(n)]


def overhang_depth(window, sun):
    """Depth that just shades the whole window at this moment, or None when the sun does not face it."""
    elevation, azimuth = sun
    turn = math.cos(math.radians(azimuth - window["facing"]))
    if elevation <= 0 or turn <= 0:
        return None
    gap = window.get("overhang", {}).get("gap", 0)
    return (window["height"] + gap) * turn / math.tan(math.radians(elevation))
