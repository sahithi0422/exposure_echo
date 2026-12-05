"""
Geographic + time-based potential hotspot detection.

This is a deliberately simple prototype algorithm, not a scientific model.

1. Keep only reports with valid coordinates inside the time window.
2. Use the Haversine formula to measure real-world distance in metres.
3. For each report, collect the reports within the configured radius.
4. Keep groups that meet the minimum report and contributor thresholds.
5. Remove duplicate/overlapping groups so the map does not show the same
   cluster several times.
6. Return the centre of each group as a potential hotspot.
"""

import math
from datetime import datetime, timedelta, timezone

EARTH_RADIUS_M = 6_371_000

HOTSPOT_LABEL = "Potential hotspot – further investigation required."


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance between two points in metres."""
    lat1, lon1, lat2, lon2 = map(float, (lat1, lon1, lat2, lon2))
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def parse_timestamp(value):
    """Parse the timestamp formats used by SQLite and Python."""
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        parsed = None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    parsed = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
        if parsed is None:
            return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _prepare_reports(reports, cutoff, now):
    prepared = []
    for report in reports:
        try:
            report_id = report["report_id"]
            user_id = report["user_id"]
            category = report["category"]
        except (KeyError, IndexError, TypeError):
            continue

        lat = _as_float(report["latitude"] if "latitude" in report.keys() else None)
        lng = _as_float(report["longitude"] if "longitude" in report.keys() else None)
        if lat is None or lng is None:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            continue

        try:
            created_raw = report["created_at"]
        except (KeyError, IndexError, TypeError):
            continue
        created = parse_timestamp(created_raw)
        if created is None or created < cutoff or created > now + timedelta(minutes=5):
            continue

        prepared.append(
            {
                "report_id": report_id,
                "user_id": user_id,
                "category": category,
                "latitude": lat,
                "longitude": lng,
                "created_at": created,
            }
        )
    return prepared


def _build_hotspot(group, radius_m):
    count = len(group)
    center_lat = sum(item["latitude"] for item in group) / count
    center_lng = sum(item["longitude"] for item in group) / count
    contributors = {item["user_id"] for item in group}
    times = [item["created_at"] for item in group]
    categories = sorted({item["category"] for item in group})

    return {
        "center_lat": center_lat,
        "center_lng": center_lng,
        "radius_m": radius_m,
        "report_count": count,
        "contributor_count": len(contributors),
        "categories": categories,
        "report_ids": sorted(item["report_id"] for item in group),
        "first_report_at": min(times).isoformat(),
        "last_report_at": max(times).isoformat(),
        "label": HOTSPOT_LABEL,
    }


def _is_duplicate(candidate, existing, radius_m):
    """Reject a candidate group that describes essentially the same cluster."""
    center_distance = haversine_m(
        candidate["center_lat"],
        candidate["center_lng"],
        existing["center_lat"],
        existing["center_lng"],
    )
    if center_distance <= radius_m * 0.75:
        return True

    candidate_ids = set(candidate["report_ids"])
    existing_ids = set(existing["report_ids"])
    overlap = len(candidate_ids & existing_ids)
    smaller = max(1, min(len(candidate_ids), len(existing_ids)))
    return (overlap / smaller) >= 0.6


def find_hotspots(
    reports,
    radius_m=500,
    window_days=7,
    min_reports=3,
    min_contributors=2,
    now=None,
):
    """
    Return a list of potential hotspots computed from report rows.

    ``reports`` may be sqlite3.Row objects or plain dicts with the keys
    report_id, user_id, category, latitude, longitude, created_at.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(days=window_days)

    valid_reports = _prepare_reports(reports, cutoff, now)
    if len(valid_reports) < min_reports:
        return []

    candidates = []
    for seed in valid_reports:
        group = [
            other
            for other in valid_reports
            if haversine_m(
                seed["latitude"],
                seed["longitude"],
                other["latitude"],
                other["longitude"],
            )
            <= radius_m
        ]
        if len(group) < min_reports:
            continue
        if len({item["user_id"] for item in group}) < min_contributors:
            continue
        candidates.append(_build_hotspot(group, radius_m))

    # Largest groups first, then drop groups that overlap an accepted hotspot.
    candidates.sort(
        key=lambda item: (item["report_count"], item["contributor_count"]),
        reverse=True,
    )

    hotspots = []
    for candidate in candidates:
        if any(_is_duplicate(candidate, kept, radius_m) for kept in hotspots):
            continue
        hotspots.append(candidate)

    return hotspots
