from datetime import date
from difflib import SequenceMatcher
from itertools import zip_longest
from math import asin, ceil, cos, radians, sin, sqrt
import asyncio
import re

import httpx

from catalog import ANCHORS

PLACE_ALIASES = {"万林博物馆": "万林艺术博物馆", "万林艺术馆": "万林艺术博物馆"}
ENGINEERING_DORM_3 = ("工学部三舍", "https://news.whu.edu.cn/info/1641/435017.htm")
CAMPUS_PLACE_OPTIONS = {
    "工3": (ENGINEERING_DORM_3, ("工学部3教学楼", None)),
    "工3舍": (ENGINEERING_DORM_3,),
    "工学部3舍": (ENGINEERING_DORM_3,),
    "工3教": (("工学部3教学楼", None),),
}


class Amap:
    def __init__(self, client: httpx.AsyncClient, key: str):
        self.client = client
        self.key = key

    async def get(self, path: str, **params):
        if not self.key:
            return {}
        try:
            delays = (0, .55, 1.05) if path.startswith("v5/direction/") else (0,)
            for delay in delays:
                if delay:
                    await asyncio.sleep(delay)
                response = await self.client.get(
                    f"https://restapi.amap.com/{path}", params={"key": self.key, **params}
                )
                data = response.json()
                if not isinstance(data, dict):
                    break
                if response.is_success and data.get("status") == "1":
                    return data
                if data.get("info") != "CUQPS_HAS_EXCEEDED_THE_LIMIT":
                    break
        except (ValueError, httpx.RequestError):
            pass
        return {}

    async def gps_to_amap(self, longitude: float, latitude: float):
        data = await self.get(
            "v3/assistant/coordinate/convert",
            locations=f"{longitude:.6f},{latitude:.6f}",
            coordsys="gps",
        )
        point = parse_point(data.get("locations", ""))
        return [round(value, 6) for value in point] if point is not None else None

    async def point(self, name: str):
        if name in ANCHORS:
            return ANCHORS[name]
        data = await self.get("v3/place/text", keywords=name, city="武汉", citylimit="true", offset=5)
        needle = name.removeprefix("武汉大学")
        for place in data.get("pois", []):
            if needle not in place.get("name", ""):
                continue
            location = parse_point(place.get("location", ""))
            if location and 114.30 < location[0] < 114.46 and 30.48 < location[1] < 30.59:
                return location
        return None

    async def destination(self, name: str, *, strict=False):
        needle = poi_name(name)
        if not needle:
            return None
        name = PLACE_ALIASES.get(needle, name)
        needle = poi_name(name)
        for official, location in ANCHORS.items():
            if poi_name(official) == needle or (strict and building_key(official) == building_key(name)):
                return {"name": official, "address": "", "point": location}
        for keywords in dict.fromkeys(("武汉大学" + name.removeprefix("武汉大学"), name)):
            data = await self.get("v3/place/text", keywords=keywords, city="武汉", citylimit="true", offset=15)
            matches = []
            for poi in data.get("pois", []):
                label = poi.get("name", "")
                location = parse_point(poi.get("location"))
                if not isinstance(label, str) or not location:
                    continue
                campus = 114.30 < location[0] < 114.46 and 30.48 < location[1] < 30.59
                normal = poi_name(label)
                if strict and building_key(label) != building_key(name):
                    continue
                within_name = len(needle) >= 2 and (needle in normal or (normal and normal in needle))
                score = SequenceMatcher(None, needle, normal).ratio()
                if (not campus and normal != needle) or (normal != needle and not within_name and score < .72):
                    continue
                address = poi.get("address")
                address = address if isinstance(address, str) else ""
                matches.append(((normal == needle, within_name, "武汉大学" in label + address, score),
                                {"name": label, "address": address, "point": location, "poi_id": poi.get("id")}))
            if matches:
                return max(matches, key=lambda entry: entry[0])[1]
        return None

    async def place_candidates(self, queries):
        async def search(query):
            keywords = "武汉大学" + query.removeprefix("武汉大学").removeprefix("武大")
            payload = await self.get("v3/place/text", keywords=keywords, city="武汉", citylimit="true", offset=12)
            results = []
            for entry in payload.get("pois", []):
                label = entry.get("name")
                point = parse_point(entry.get("location"))
                if not isinstance(label, str) or not label.strip() or not point:
                    continue
                address = entry.get("address")
                address = address[:140] if isinstance(address, str) else ""
                if not (114.30 < point[0] < 114.46 and 30.48 < point[1] < 30.59) and building_key(label) != building_key(query):
                    continue
                category = entry.get("type")
                results.append({"name": label[:100], "address": address, "point": point,
                                "category": category[:80] if isinstance(category, str) else "", "keyword": query,
                                "poi_id": entry.get("id")})
            return results

        batches = await asyncio.gather(*(search(query) for query in tuple(dict.fromkeys(queries))[:5]))
        unique = {}
        for row in zip_longest(*batches):
            for item in row:
                if item:
                    key = (building_key(item["name"]), tuple(item["point"]))
                    unique.setdefault(key, item)
        return list(unique.values())[:16]

    async def route(self, origin, destination, mode, *, origin_id=None, destination_id=None):
        if not origin or not destination:
            return None
        if origin == destination:
            return {"minutes": 0, "meters": 0, "path": [], "estimated": False}
        endpoint = f"v5/direction/{mode}"
        params = dict(
            origin=f"{origin[0]:.6f},{origin[1]:.6f}",
            destination=f"{destination[0]:.6f},{destination[1]:.6f}",
            show_fields="cost,polyline",
            alternative_route=3,
        )
        # Coordinates can snap a campus gate or building to the wrong side of a road.
        poi_params = {key: value for key, value in {"origin_id": origin_id, "destination_id": destination_id}.items() if value}
        if mode == "walking" and poi_params:
            data = await self.get(endpoint, **params, **poi_params)
            result = shortest_route(data)
            if result:
                return result
        data = await self.get(endpoint, **params)
        result = shortest_route(data)
        if result and mode == "walking" and poi_params:
            result["coordinate_fallback"] = True
        if result or mode == "bicycling":
            return result
        lng1, lat1, lng2, lat2 = map(radians, (*origin, *destination))
        distance = 12_742_000 * asin(sqrt(
            sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
        ))
        return {"minutes": max(1, ceil(distance * 1.3 / 70)), "meters": None, "path": [], "estimated": True}

    async def weather(self, day: date):
        data = await self.get("v3/weather/weatherInfo", city="420106", extensions="all")
        for forecast in data.get("forecasts", []):
            for cast in forecast.get("casts", []):
                if cast.get("date") != day.isoformat():
                    continue
                try:
                    high, low = int(cast["daytemp"]), int(cast["nighttemp"])
                    condition = cast["dayweather"]
                    night = cast.get("nightweather", "")
                    advice = []
                    if "雨" in condition:
                        advice.append("白天有雨，带伞并给步行多留几分钟。")
                    elif "雨" in night:
                        advice.append("夜间预报有雨，晚归可带伞。")
                    if high <= 12 or low <= 7:
                        advice.append("早晚偏冷，出门多带一件外套。")
                    if high >= 28 and "晴" in condition:
                        advice.append("日晒较强时，记得防晒并带水。")
                    return {"condition": condition, "night": night, "high": high, "low": low,
                            "advice": advice or ["按体感穿衣，出门前再看一眼最新天气。"]}
                except (KeyError, TypeError, ValueError):
                    return None
        return None


def shortest_route(data):
    candidates = []
    for path in data.get("route", {}).get("paths", []):
        try:
            meters = int(path["distance"])
            cost = path.get("cost") or {}
            seconds = int(cost.get("duration", path.get("duration")))
            points = [
                point
                for step in path.get("steps", [])
                for value in step.get("polyline", "").split(";")
                if (point := parse_point(value))
            ]
            if meters >= 0 and seconds >= 0 and len(points) > 1:
                candidates.append((meters, seconds, points))
        except (KeyError, TypeError, ValueError):
            pass
    if not candidates:
        return None
    meters, seconds, points = min(candidates, key=lambda candidate: candidate[:2])
    return {"minutes": ceil(seconds / 60), "meters": meters, "path": points, "estimated": False}


def parse_point(value):
    try:
        lng, lat = map(float, value.split(","))
        if -180 <= lng <= 180 and -90 <= lat <= 90:
            return [lng, lat]
    except (AttributeError, ValueError):
        pass
    return None


def poi_name(value):
    return re.sub(r"[\W_]", "", value.casefold()).removeprefix("武汉大学").removeprefix("武大")


def building_key(value):
    key = re.sub(r"[一二三四五六七八九]?十[一二三四五六七八九]?", _tens, poi_name(value))
    key = key.translate(str.maketrans("一二三四五六七八九", "123456789"))
    return re.sub(r"(?:第|学生)(?=\d)|(?<=\d)号(?=教学楼|楼|舍)", "", key)


def _tens(match):
    digits = "零一二三四五六七八九"
    left, right = match.group().split("十")
    return str((digits.index(left) if left else 1) * 10 + digits.index(right))


def dorm_label(value):
    """Normalize campus shorthand and Amap dorm POIs without matching shops or other buildings."""
    match = re.fullmatch(r"(信|信息|信息学部|信息科学部|工|工学部|文理|文理学部|医|医学部)"
                         r"(?:校区)?(?:学生)?(?:宿舍|公寓)?(?:学生)?第?([1-9]\d?)(?:号)?(舍|宿舍|栋|楼|公寓)?",
                         building_key(value))
    if not match:
        return ""
    prefix, number, suffix = match.groups()
    if suffix in ("栋", "楼") and not re.search("宿舍|公寓", value):
        return ""
    if not suffix and prefix != "信" and not re.search("宿舍|公寓", value):
        return ""
    campus = {"信": "信息学部", "工": "工学部", "文": "文理学部", "医": "医学部"}[prefix[0]]
    tens, units = divmod(int(number), 10)
    digits = " 一二三四五六七八九"
    numeral = (digits[tens] if tens > 1 else "") + ("十" if tens else "") + digits[units].strip()
    return campus + numeral + "舍"

