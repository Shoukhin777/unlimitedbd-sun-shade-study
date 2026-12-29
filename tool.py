"""Sun and shade study for a small building.

  python tool.py day site.json 2026-06-21            sunrise, sunset and the sun every hour
  python tool.py windows site.json --year 2026       direct sun on each window, month by month
  python tool.py shadows site.json 2026-12-21 -o shadows.svg
  python tool.py overhang site.json 2026-04-15 14:00 depth that shades each window at that time

Created and owned by Shoukhin."""
import argparse, csv, datetime, json, math, re, sys
from pathlib import Path
from xml.sax.saxutils import escape
import shade, sun


def number(data, name, low, high, default=None):
    v = data.get(name, default)
    if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError(f"{name} must be a number from {low} to {high}")
    return v


def read(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    site = {"latitude": number(data, "latitude", -90, 90), "longitude": number(data, "longitude", -180, 180),
            "utc_offset": number(data, "utc_offset", -12, 14), "north": number(data, "north", -360, 360, 0),
            "name": str(data.get("name", "Site"))[:80], "buildings": [], "windows": []}
    for b in data.get("buildings", []):
        points = [tuple(map(float, p)) for p in b["points"]]
        if len(points) < 3 or any(len(p) != 2 for p in points):
            raise ValueError("a building needs three or more [x, y] points")
        site["buildings"].append({"name": str(b.get("name", "Building"))[:40], "points": points, "height": number(b, "height", 0.1, 1000)})
    for w in data.get("windows", []):
        window = {k: number(w, k, -1e5, 1e5) for k in ("x", "y", "facing")}
        window.update(name=str(w["name"])[:40], sill=number(w, "sill", 0, 1000), width=number(w, "width", 0.05, 100), height=number(w, "height", 0.05, 50))
        if "overhang" in w:
            window["overhang"] = {"depth": number(w["overhang"], "depth", 0, 20), "gap": number(w["overhang"], "gap", 0, 10, 0)}
        site["windows"].append(window)
    return site


def moment(site, date, hour, minute=0):
    zone = datetime.timezone(datetime.timedelta(hours=site["utc_offset"]))
    return datetime.datetime(date.year, date.month, date.day, tzinfo=zone) + datetime.timedelta(hours=hour, minutes=minute)


def at(site, when):
    return sun.position(when, site["latitude"], site["longitude"])


def monthly(site, year, step=15):
    """Hours of direct sun per window and month. A half-lit window counts as half the time."""
    out = {w["name"]: [0.0] * 12 for w in site["windows"]}
    date = datetime.date(year, 1, 1)
    while date.year == year:
        for m in range(step // 2, 1440, step):
            s = at(site, moment(site, date, 0, m))
            if s[0] > 0:
                for w in site["windows"]:
                    out[w["name"]][date.month - 1] += shade.sunlit(w, s, site["buildings"], site["north"]) * step / 60
        date += datetime.timedelta(days=1)
    return out


def draw(site, date, hours):
    """Plan with one shadow layer per hour. Darker means shaded for longer."""
    if not site["buildings"]:
        raise ValueError("the site has no buildings")
    layers = [(h, at(site, moment(site, date, h))) for h in hours]
    layers = [(h, s) for h, s in layers if s[0] > 3]
    base = [p for b in site["buildings"] for p in b["points"]]
    x0, x1, y0, y1 = min(p[0] for p in base), max(p[0] for p in base), min(p[1] for p in base), max(p[1] for p in base)
    m = max(x1 - x0, y1 - y0, 2 * max(b["height"] for b in site["buildings"]))
    cover = [q for _, s in layers for b in site["buildings"] for p in shade.shadow(b, s, site["north"]) for q in p] + base
    # Show every shadow, but cut the very long ones near sunrise and sunset.
    x0, x1 = max(x0 - m, min(p[0] for p in cover)) - m / 15, min(x1 + m, max(p[0] for p in cover)) + m / 15
    y0, y1 = max(y0 - m, min(p[1] for p in cover)) - m / 15, min(y1 + m, max(p[1] for p in cover)) + m / 15
    k = 900 / (x1 - x0)

    def path(poly):
        return "M" + "L".join(f"{(x - x0) * k:.1f},{(y1 - y) * k:.1f}" for x, y in poly) + "Z"
    high = (y1 - y0) * k
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {high + 60:.0f}" font-family="sans-serif">',
           f'<rect width="900" height="{high + 60:.0f}" fill="#fbfaf6"/><clipPath id="c"><rect width="900" height="{high:.0f}"/></clipPath><g clip-path="url(#c)">']
    for h, s in layers:
        shapes = "".join(f'<path d="{path(p)}"/>' for b in site["buildings"] for p in shade.shadow(b, s, site["north"]))
        out.append(f'<g fill="#27364b" opacity="{min(0.4, 0.9 / len(layers)):.3f}"><title>{h:02d}:00</title>{shapes}</g>')
    for b in site["buildings"]:
        cx, cy = sum(p[0] for p in b["points"]) / len(b["points"]), sum(p[1] for p in b["points"]) / len(b["points"])
        out.append(f'<path d="{path(b["points"])}" fill="#e2b04a" stroke="#27364b"/><text x="{(cx - x0) * k:.0f}" y="{(y1 - cy) * k:.0f}" '
                   f'text-anchor="middle" font-size="13">{escape(b["name"])} {b["height"]:g} m</text>')
    nx, ny = shade.direction(0, site["north"])
    out.append(f'</g><path d="M850,60L{850 + nx * 38:.0f},{60 - ny * 38:.0f}" stroke="#b3261e" stroke-width="3"/><text x="{850 + nx * 50:.0f}" '
               f'y="{65 - ny * 50:.0f}" text-anchor="middle" font-size="14" fill="#b3261e">N</text>')
    shown = ", ".join(f"{h:02d}:00" for h, _ in layers) or "no sun"
    out.append(f'<text x="14" y="{high + 26:.0f}" font-size="16">{escape(site["name"])}, {date.isoformat()}</text>'
               f'<text x="14" y="{high + 47:.0f}" font-size="13">Shadows on flat ground at {shown}. Darker means shaded for longer.</text></svg>')
    return "".join(out)


def clock(t):
    return (t + datetime.timedelta(seconds=30)).strftime("%H:%M") if t else "none"


def main(argv=None):
    p = argparse.ArgumentParser(description="Sun and shade study for a small building")
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("day", "windows", "shadows", "overhang"):
        s = sub.add_parser(name)
        s.add_argument("site")
        if name != "windows":
            s.add_argument("date", type=datetime.date.fromisoformat)
        if name == "windows":
            s.add_argument("--year", type=int, required=True)
            s.add_argument("--csv", type=Path)
        if name == "shadows":
            s.add_argument("--hours", default="9,11,13,15")
            s.add_argument("-o", "--output", type=Path, required=True)
        if name == "overhang":
            s.add_argument("time")
    a = p.parse_args(argv)
    try:
        site = read(a.site)
        if a.action == "day":
            rise, noon, fall = sun.day(a.date, site["latitude"], site["longitude"], site["utc_offset"])
            print(f"{site['name']}, {a.date}: sunrise {clock(rise)}, solar noon {clock(noon)}, sunset {clock(fall)}")
            for h in range(24):
                e, z = at(site, moment(site, a.date, h))
                if e > 0:
                    print(f"{h:02d}:00  {e:5.1f} degrees high, bearing {z:5.1f}")
        elif a.action == "windows":
            if not 1901 <= a.year <= 2099:
                raise ValueError("year must be from 1901 to 2099")
            if not site["windows"]:
                raise ValueError("the site has no windows")
            table = monthly(site, a.year)
            print(f"{'Hours of direct sun':22}" + "".join(f"{m:>6}" for m in "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec Year".split()))
            for name, v in table.items():
                print(f"{name:22}" + "".join(f"{x:6.0f}" for x in v) + f"{sum(v):6.0f}")
            if a.csv:
                with a.csv.open("w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["window", *range(1, 13)])
                    w.writerows([n, *(round(x, 2) for x in v)] for n, v in table.items())
        elif a.action == "shadows":
            hours = [int(h) for h in a.hours.split(",")]
            if not hours or not all(0 <= h < 24 for h in hours):
                raise ValueError("hours must be from 0 to 23")
            a.output.write_text(draw(site, a.date, hours), encoding="utf-8")
            print("wrote", a.output)
        else:
            t = re.fullmatch(r"(\d{1,2}):(\d{2})", a.time)
            if not t or int(t[1]) > 23 or int(t[2]) > 59:
                raise ValueError("time must look like 14:00")
            s = at(site, moment(site, a.date, int(t[1]), int(t[2])))
            for w in site["windows"]:
                d = shade.overhang_depth(w, s)
                print(f"{w['name']:22}" + ("no direct sun" if d is None else f"{d:.2f} m" + ("  (too deep to be practical)" if d > 2.5 else "")))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("error:", ("missing " + str(e)) if isinstance(e, KeyError) else e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
