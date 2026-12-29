"""Sun position from date, time and place. NOAA solar calculator equations (after Meeus), without refraction."""
import datetime, math

UTC = datetime.timezone.utc


def position(when, latitude, longitude):
    """Return (elevation, azimuth) in degrees. `when` needs a time zone. Azimuth: 0 north, 90 east."""
    if when.tzinfo is None:
        raise ValueError("the time needs a time zone")
    u = when.astimezone(UTC)
    minutes = u.hour * 60 + u.minute + u.second / 60
    days = (u.replace(tzinfo=None) - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    t = days / 36525
    sin, cos, tan, rad, deg = math.sin, math.cos, math.tan, math.radians, math.degrees
    mean_long = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    anomaly = rad(357.52911 + t * (35999.05029 - 0.0001537 * t))
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    center = (sin(anomaly) * (1.914602 - t * (0.004817 + 0.000014 * t)) + sin(2 * anomaly) * (0.019993 - 0.000101 * t)
              + sin(3 * anomaly) * 0.000289)
    node = rad(125.04 - 1934.136 * t)
    apparent = rad(mean_long + center - 0.00569 - 0.00478 * sin(node))
    tilt = rad(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * cos(node))
    declination = math.asin(sin(tilt) * sin(apparent))
    y = tan(tilt / 2) ** 2
    long2 = 2 * rad(mean_long)
    equation = 4 * deg(y * sin(long2) - 2 * ecc * sin(anomaly) + 4 * ecc * y * sin(anomaly) * cos(long2)
                       - 0.5 * y * y * sin(2 * long2) - 1.25 * ecc * ecc * sin(2 * anomaly))
    hour = rad((minutes + equation + 4 * longitude) / 4 % 360 - 180)
    lat = rad(latitude)
    up = sin(lat) * sin(declination) + cos(lat) * cos(declination) * cos(hour)
    east = -cos(declination) * sin(hour)
    north = cos(lat) * sin(declination) - sin(lat) * cos(declination) * cos(hour)
    return deg(math.asin(max(-1.0, min(1.0, up)))), deg(math.atan2(east, north)) % 360


def day(date, latitude, longitude, offset):
    """Sunrise, solar noon and sunset in local clock time, or None for a day without a crossing.

    Sunrise is the usual one: the upper edge of the sun with average refraction, 0.833 degrees below the horizon."""
    zone = datetime.timezone(datetime.timedelta(hours=offset))
    start = datetime.datetime(date.year, date.month, date.day, tzinfo=zone)

    def height(minute):
        return position(start + datetime.timedelta(minutes=minute), latitude, longitude)[0] + 0.833

    def cross(low, high):
        for _ in range(30):
            middle = (low + high) / 2
            if (height(low) < 0) == (height(middle) < 0):
                low = middle
            else:
                high = middle
        return start + datetime.timedelta(minutes=(low + high) / 2)
    marks = [height(m) for m in range(0, 1441, 10)]
    rise = next((cross(i * 10, i * 10 + 10) for i in range(144) if marks[i] < 0 <= marks[i + 1]), None)
    fall = next((cross(i * 10, i * 10 + 10) for i in range(143, -1, -1) if marks[i] >= 0 > marks[i + 1]), None)
    top = max(range(145), key=marks.__getitem__) * 10
    a, b = top - 10, top + 10
    for _ in range(40):
        c, d = a + (b - a) / 3, b - (b - a) / 3
        if height(c) < height(d):
            a = c
        else:
            b = d
    return rise, start + datetime.timedelta(minutes=(a + b) / 2), fall
