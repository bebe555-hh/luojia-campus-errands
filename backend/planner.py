import asyncio
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from time import monotonic
from uuid import uuid4

from amap import CAMPUS_PLACE_OPTIONS, PLACE_ALIASES, building_key, dorm_label, poi_name
from catalog import ANCHORS, PICKUPS, SERVICES, STARTS
from department_search import (ENTRIES, DepartmentSearch, Lookup, compact, department_in, identify_department,
                               normalize_unit_names, school_lookup)
from intent_ai import ask_intents, filter_map_places

CHINA = timezone(timedelta(hours=8))
CLAUSE = re.compile(r"[，。；,;、\n]+|然后|之后再|接着|随后|顺便|最后|并且|还要|(?=再(?:回|去|找|到|办|取|买|联系|问|补|打印))|(?<=递)再")
CLOCK_NUMBER = r"(?:\d{1,2}|[零〇一二两三四五六七八九十]{1,3})"
CLOCK = re.compile(rf"({CLOCK_NUMBER})\s*(?:[:：]\s*(\d{{2}})|[点时]\s*(?:({CLOCK_NUMBER})分?)?(半)?)")
DEADLINE = re.compile(r"((?:上午|下午|晚上|傍晚)?\s*" + CLOCK.pattern + r")\s*(?:前|以前|之前)")
VISIT = re.compile(r"(?:导航(?:到|去)|前往|走到|去往|去|到)\s*(?P<place>[^，。；,;、\n]{1,48})")
ACTION = re.compile(r"办理|咨询|申请|领取|申领|提交|补办|报销|报账|盖章|用印|问|办|取|买|领|交|补|打印|开|借|寄")
PERSON_ACTION = r"找|联系|拜访|请教|见|约"
TITLED_PERSON = re.compile(rf"(?:{PERSON_ACTION})\s*([\u4e00-\u9fff]{{1,4}}?)(?:老师|副教授|教授|研究员|辅导员)")
BARE_PERSON = re.compile(rf"(?:{PERSON_ACTION})\s*([\u4e00-\u9fff]{{2,4}}?)(?=聊|谈|盖章|签字|咨询|办理|$)")
ROLE_PERSON = re.compile(rf"(?:{PERSON_ACTION})\s*(?:一下|本院的|学院的)?(辅导员|教学秘书|教务老师|学工老师|行政秘书|办事人员)")
ROLE_TERMS = {"教务老师": "教务|教学秘书", "学工老师": "辅导员|学工|学生工作", "办事人员": "主任|科长|行政秘书"}
PLACE_END = re.compile(r"(?:大门|门口|校园|校区|食堂|图书馆|博物馆|教学楼|办公楼|实验室|办公室|体育馆|中心|学院|分馆|操场|宿舍|公园|广场|站|楼|门|园|[A-Z]?\d{2,4}室?)$")


class InvalidTeacherChoice(ValueError):
    pass


class InvalidDestinationChoice(ValueError):
    pass


@dataclass(frozen=True)
class Destination:
    name: str
    terms: tuple[str, ...] = ()


@dataclass
class PlanProgress:
    expires: float
    text: str
    pickup: str | None
    tasks: list
    unknown: list
    choices: dict
    destinations: dict
    stops: list
    routes: dict
    intent_mode: str


RECENT_PLANS = {}


def remember_plan(text, pickup, tasks, unknown, choices, destinations, stops, routes, intent_mode):
    now = monotonic()
    for key, value in list(RECENT_PLANS.items()):
        if value.expires <= now:
            del RECENT_PLANS[key]
    if len(RECENT_PLANS) >= 48:
        del RECENT_PLANS[next(iter(RECENT_PLANS))]
    token = uuid4().hex
    RECENT_PLANS[token] = PlanProgress(now + 1800, text, pickup, tasks, unknown, choices, destinations, stops, routes, intent_mode)
    return token


def clock_number(value):
    if value.isdecimal():
        return int(value)
    digits = {char: i for i, char in enumerate("零一二三四五六七八九")}
    digits.update({"〇": 0, "两": 2})
    if "十" in value:
        tens, _, ones = value.partition("十")
        return digits.get(tens, 1) * 10 + digits.get(ones, 0)
    return int("".join(str(digits[char]) for char in value))


def clock(text: str):
    match = CLOCK.search(text)
    if not match:
        return None
    hour, colon, minute, half = match.groups()
    hour = clock_number(hour)
    if any(part in text for part in ("下午", "晚上", "傍晚")) and hour < 12:
        hour += 12
    minutes = clock_number(colon or minute or ("30" if half else "0"))
    return time(hour, minutes) if hour < 24 and minutes < 60 else None


def requested_slot(text, day=None, departure=None):
    now = datetime.now(CHINA)
    if day is None:
        iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
        if iso:
            day = date.fromisoformat(iso.group())
        else:
            day = now.date() + timedelta(days=2 if "后天" in text else 1 if "明天" in text else 0)
    if departure is None:
        prefix = re.split(r"[，,。；;\n]|然后|接着|随后", text, maxsplit=1)[0]
        window = re.split(r"前|之前", prefix, maxsplit=1)
        exact = clock(window[0]) if len(window) == 1 else None
        if exact:
            departure = exact
        else:
            default = time(14) if "下午" in prefix else time(18) if "晚上" in prefix else time(9)
            if day == now.date() and "上午" not in prefix and "早上" not in prefix:
                default = max(default, now.time().replace(second=0, microsecond=0))
            departure = default
    start = datetime.combine(day, departure.replace(tzinfo=None), CHINA)
    return start


def place_text(text):
    text = DEADLINE.sub("", text).strip()
    found = VISIT.search(text)
    target = found["place"].strip() if found else ""
    target = re.split(r"\s*(?:看书|自习|参观|散步|看看|转转|走走|吃饭|等人|集合)(?:一下|一会儿)?$", target)[0]
    return target.rstrip("吧呀呢 ")


def person_lookup(clause, unit):
    role = ROLE_PERSON.search(clause)
    if role:
        key = unit or school_lookup(role[1])
        return replace(key, person_hint="", mode="admin", role_hint=ROLE_TERMS.get(role[1], role[1]),
                       requested_place=place_text(clause[:role.start()]))
    person = TITLED_PERSON.search(clause) or BARE_PERSON.search(clause)
    hint = unit.person_hint if unit and unit.person_hint else person[1] if person else ""
    if not hint or PLACE_END.search(hint) or dorm_label(hint) or department_in(hint)[0] == hint:
        return None
    prefix = re.split(rf"(?:{PERSON_ACTION})", clause, maxsplit=1)[0]
    if prefix == clause and hint in prefix:
        prefix = prefix.split(hint, 1)[0].rstrip("的 ")
    destination = place_text(prefix)
    if not destination and person:
        after_person = place_text(clause[person.end():])
        if after_person and PLACE_END.search(after_person):
            destination = after_person
    key = unit or school_lookup("办事指南", hint)
    return replace(key, person_hint=hint, requested_place=destination, mode="both" if len(hint) == 1 else key.mode)


def identify(text):
    tasks = []
    unmatched = []
    normalized = normalize_unit_names(text)
    # A location followed by a person or an action in the same phrase describes one stop.
    normalized = re.sub(rf"((?:去|到|前往)[^，,。；]{{1,24}})[，,]\s*(?=(?:{PERSON_ACTION})[^，,。；]{{1,12}}(?:老师|教授|辅导员))", r"\1", normalized)
    for clause in CLAUSE.split(normalized):
        clause = clause.strip()
        if not clause:
            continue
        unit = identify_department(clause)
        person = person_lookup(clause, unit)
        limit = DEADLINE.search(clause)
        deadline = clock(limit.group(1)) if limit else None
        if person:
            tasks.append((person, clause, deadline))
            continue
        matches = sorted(
            (match.start(), key)
            for key, record in SERVICES.items()
            if (match := re.search(record["keywords"], clause))
        )
        target = place_text(clause)
        short_place = re.sub(r"^(?:再)?(?:回到|返回|回|找一下|找|查一下|查)", "", clause)
        if not target and dorm_label(short_place):
            target = short_place
        if not target:
            locate = re.fullmatch(r"(?:帮我)?(?:找|查)(?:一下)?(.{2,24})", clause)
            if locate and PLACE_END.search(locate[1]):
                target = locate[1]
        alias, _ = department_in(target)
        meaningful = ACTION.search(clause)
        if target and not matches and (not meaningful or target == alias or PLACE_END.search(target)):
            tasks.append((Destination(target), clause, deadline))
            continue
        if unit and (not matches or len(matches) == 1):
            tasks.append((unit, clause, deadline))
            continue
        if not matches:
            if meaningful:
                task = clause[meaningful.start():].strip()
                if len(task) > 1:
                    tasks.append((school_lookup(task), clause, deadline))
            elif re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9·\- ]{2,30}", clause) and (
                PLACE_END.search(clause) or building_key(clause) in CAMPUS_PLACE_OPTIONS
            ):
                tasks.append((Destination(clause), clause, deadline))
            elif not re.search(r"出发|^(?:今|明|后)天|^[上下]午", clause):
                unmatched.append(clause)
        for index, (position, key) in enumerate(matches):
            if key == "student_card" and "研究生" in clause:
                unmatched.append("研究生证相关事项")
                continue
            end = matches[index + 1][0] if index + 1 < len(matches) else len(clause)
            before = clause[:end] if index == 0 else clause[position:end]
            deadline = None
            limit = DEADLINE.search(before)
            if limit:
                deadline = clock(limit.group(1))
            tasks.append((key, before, deadline))
    return tasks, unmatched


def ai_tasks(llm, text):
    intents = ask_intents(llm, text)
    if not intents:
        return None
    tasks = []
    for item in intents:
        clause = item["source"]
        kind = item["kind"]
        known_unit = identify_department(clause)
        known_person = person_lookup(clause, known_unit)
        if known_person and kind != "person":
            return None
        if kind == "place" and re.search(r"报销|报账|办理|申请|补办|取件|(?:拿|取).{0,8}快递|盖章", clause):
            kind = "service"
        if kind == "place":
            if not item["place"]:
                return None
            key = Destination(item["place"], item["place_terms"])
        else:
            _, unit = department_in(item["unit"])
            action = ACTION.search(clause)
            purpose = item["purpose"] or (known_unit.topic if known_unit else clause[action.start():] if action else "办事指南")
            if kind == "person":
                person = item["person"]
                role = item["role"]
                if not re.fullmatch(r"[\u4e00-\u9fff]{1,4}", person) and not role:
                    return None
                if known_person and known_person.person_hint and person != known_person.person_hint:
                    return None
                key = school_lookup(purpose, person)
                role_hint = ROLE_TERMS.get(role, re.escape(role)) if not person else ""
                if known_person and known_person.role_hint and not known_person.person_hint:
                    if person:
                        return None
                    role_hint = known_person.role_hint
                mode = "admin" if role and not person else item["mode"]
                if len(person) == 1:
                    mode = "both"
                key = replace(key, mode=mode,
                              requested_place=item["place"] or (known_person.requested_place if known_person else ""),
                              role_hint=role_hint, place_terms=item["place_terms"])
            else:
                service = next((name for name, record in SERVICES.items() if re.search(record["keywords"], clause)), "")
                if service == "student_card" and "研究生" in clause:
                    service = ""
                key = replace(school_lookup(purpose), catalog_service=service)
            if known_unit and (not unit or kind == "person"):
                unit = known_unit.department
            if unit in ENTRIES:
                key = replace(key, department=unit, url=ENTRIES[unit])
            key = replace(key, search_terms=item["search_terms"])
        limit = DEADLINE.search(clause)
        tasks.append((key, clause, clock(limit.group(1)) if limit else None))
    # Keep independently recognized requests when the model omitted or merged them.
    baseline, _ = identify(text)
    if len(tasks) < len(baseline):
        return None
    # A model can return only the college fragment, dropping the person's name.
    for key, clause, _ in baseline:
        if isinstance(key, Lookup) and key.person_hint:
            if not any(isinstance(other, Lookup) and other.person_hint == key.person_hint
                       and (key.department == "武汉大学" or other.department == key.department)
                       and compact(source) in compact(clause) for other, source, _ in tasks):
                return None
        if isinstance(key, Destination) and (label := dorm_label(key.name)):
            if not any(isinstance(other, Destination) and dorm_label(other.name) == label for other, _, _ in tasks):
                return None
    return tasks


def make_stop(key, clause, pickup):
    record = SERVICES[key].copy()
    record["id"] = key
    if key == "parcel":
        area = next((area for area in PICKUPS if area in clause), pickup)
        if area:
            record["place"], record["address"], record["query"] = PICKUPS[area]
        else:
            record.update(place="取件点待确认", address="请在办事需求中写明取件园区", status="待补充取件地点")
    return record


def location_key(name):
    key = re.sub(r"[\W_]", "", compact(name)).removeprefix("武汉大学")
    return re.sub(r"(?<=\d)(?:办公室|房间|室)$", "", key)


def same_place(requested, office, unit):
    requested_key, office_key = map(location_key, (requested, office))
    if not requested_key or not office_key:
        return False
    if requested_key == office_key:
        return True
    if re.search(r"\d{2,4}(?:办公室|房间|室)?$", requested_key):
        return False
    alias, department = department_in(requested_key)
    room = re.fullmatch(r"[a-z]?\d{2,4}|[一二三四五六七八九十]+楼", office_key.removeprefix(requested_key))
    return (office_key.startswith(requested_key) and bool(room)) or (alias == requested_key and department == unit)


async def resolve_place_options(amap, llm, name, terms, context):
    if label := dorm_label(name):
        campus, number = building_key(label).split("部", 1)
        queries = [label, f"{campus}部学生宿舍{number}", f"{campus}部{number}", name, *terms]
        results = await amap.place_candidates(queries)
        matches = [{**item, "name": label, "map_name": item["name"]} for item in results
                   if dorm_label(item["name"]) == label]
        # Keep the inferred name selectable even when the provider has no precise pin.
        return matches[:3] or [{"name": label, "address": "", "point": None}], True
    known = CAMPUS_PLACE_OPTIONS.get(building_key(name), ())
    if len(known) == 1:
        label, source = known[0]
        match = await amap.destination(label, strict=True)
        return ([{**(match or {"name": label, "address": "", "point": None}), "source": source}]
                if match or source else []), False
    target = PLACE_ALIASES.get(poi_name(name), name)
    if not known:
        anchor = next((label for label in ANCHORS if building_key(label) == building_key(target)), None)
        if anchor:
            return [{"name": anchor, "address": "", "point": ANCHORS[anchor]}], False
    queries = [target, *(label for label, _ in known), *terms]
    candidates = await amap.place_candidates(queries)
    exact = [item for item in candidates if building_key(item["name"]) == building_key(target)]
    if not known and len(exact) == 1 and len(poi_name(target)) > 3:
        return exact, False
    ids = await asyncio.to_thread(filter_map_places, llm, name, context, candidates) if llm and candidates else None
    if ids is None:
        keys = {building_key(query) for query in queries}
        matches = [item for item in candidates if building_key(item["name"]) in keys]
    else:
        matches = [candidates[i] for i in ids]
    matches = [item for item in matches if building_key(item["name"]) == building_key(target)
               or not re.search(r"(?:武汉大学|武大)(?:(?:文理|工学|信息(?:科学)?|医学)部)?(?:校区)?$", compact(item["name"]))]
    options = matches[:2] if known else matches[:3]
    for label, source in known:
        if source and all(building_key(item["name"]) != building_key(label) for item in options):
            options.append({"name": label, "address": "", "point": None, "source": source})
    return options, bool(options)


async def place_stop(amap, llm, destination, clause, original=None, choice=None, manual=None):
    name = destination.name
    alias, department = department_in(name)
    candidates = (original or {}).get("_place_candidates", [])
    needs_choice = False
    if not choice:
        matches, needs_choice = await resolve_place_options(amap, llm, department if alias == name else name,
                                                           destination.terms, clause)
        candidates = [{**match, "id": f"poi{index}"} for index, match in enumerate(matches)]
    match = next((item for item in candidates if item["id"] == choice), None)
    if choice and choice != "manual" and not match:
        raise InvalidDestinationChoice
    if not choice and not needs_choice and len(candidates) == 1:
        match = candidates[0]
    point = manual or (match["point"] if match else None)
    place = match["name"] if match else name
    card = {
        "id": "destination", "title": name, "place": place,
        "address": "地图选点" if manual else ((match["address"] or "高德地图点位") if point else "高德暂未找到可用点位"),
        "materials": [], "contact": None, "phone": None, "minutes": 0, "sources": [],
        "point": point, "status": "地点待核实" if not point else None,
        "note": f"高德匹配到 {place}。" if point and not manual and location_key(name) != location_key(place) else "",
        "_place_candidates": candidates,
    }
    if match and match.get("source"):
        card["sources"] = [("武大公开资料 · " + place, match["source"])]
    if needs_choice:
        card.update(place_candidates=candidates, status="请选择地点", address="请确认地图目的地")
    if match:
        card["selected_place"] = match["id"]
        if not manual:
            card["_poi_id"] = match.get("poi_id")
    return card


async def check_person_destination(amap, llm, lookup, stop, choice, clause):
    requested = lookup.requested_place
    if not requested or stop.get("teacher_candidates"):
        if choice:
            raise InvalidDestinationChoice
        return
    official = stop.get("person_address")
    if not choice and official and same_place(requested, official, stop.get("person_unit")):
        return
    alias, department = department_in(requested)
    if choice and choice.startswith("poi"):
        options = stop.get("_place_candidates", [])
        needs_choice = True
        match = next((item for item in options if item["id"] == choice and item["point"]), None)
        if not match:
            raise InvalidDestinationChoice
    else:
        options, needs_choice = (await resolve_place_options(amap, llm, department if alias == requested else requested,
                                                            lookup.place_terms, clause)
                                 if choice != "official" else ([], False))
        options = [dict(item, id=f"poi{index}") for index, item in enumerate(options)]
        match = options[0] if not needs_choice and len(options) == 1 and options[0]["point"] else None
    if not choice and match and official and stop.get("query") and not re.search(r"\d{2,4}$", location_key(requested)):
        official_point = await amap.point(stop["query"])
        if official_point and tuple(official_point) == tuple(match["point"]):
            stop["point"] = official_point
            stop["_poi_id"] = match.get("poi_id")
            return
    if choice == "official" and official and stop.get("query"):
        stop["note"] += "本次按已确认的公开地点规划。"
        return
    if choice and (choice == "requested" or choice.startswith("poi")) and match:
        stop.update(place=match["name"], address=match["address"] or requested, point=match["point"],
                    _poi_id=match.get("poi_id"))
        stop["note"] += "本次按你确认的目的地规划。"
        return
    if choice == "requested" and not match:
        stop["note"] += "高德暂未匹配到你指定的地点。"
    stop["point"] = None
    stop["_place_candidates"] = options
    stop["destination_confirmation"] = {
        "requested": requested, "official": official,
        "can_use_requested": bool(match), "can_use_official": bool(official and stop.get("query")),
        "requested_candidates": [item for item in options if item["point"]] if needs_choice else [],
    }
    stop["status"] = "请选择前往地点"


def timeline(stops, departure, legs):
    cursor = departure
    result = []
    for stop, leg in zip(stops, legs):
        visit = {k: v for k, v in stop.items() if not k.startswith("_") and k not in {"query", "keywords", "windows", "deadline"}}
        deadline = stop["deadline"]
        if deadline:
            visit["deadline"] = deadline.isoformat(timespec="minutes")
        visit.update(arrival=None, end=None, wait=0, warning=None, leg=leg)
        if not cursor or not leg or leg.get("provisional"):
            if stop.get("teacher_candidates"):
                visit["warning"] = "请先确认这站要找的老师"
            elif stop.get("destination_confirmation") or stop.get("place_candidates"):
                visit["warning"] = "请先确认此站的目的地"
            elif leg:
                visit["warning"] = "步行路线已显示，办理时间需等前面的站点确定"
            else:
                visit["warning"] = "点位或步行时间待确认"
            cursor = None
        else:
            arrival = cursor + timedelta(minutes=leg["minutes"])
            duration = timedelta(minutes=stop["minutes"])
            windows = stop.get("windows")
            if windows:
                times = [
                    (datetime.combine(departure.date(), time.fromisoformat(opens), CHINA),
                     datetime.combine(departure.date(), time.fromisoformat(closes), CHINA))
                    for opens, closes in windows
                ] if departure.weekday() < 5 else []
                viable = next((max(arrival, opens) for opens, closes in times
                               if max(arrival, opens) + duration <= closes), None)
                if viable is None:
                    visit["warning"] = "无法在已知的当日窗口时段内办完"
                else:
                    visit["wait"] = int((viable - arrival).total_seconds() / 60)
                    arrival = viable
            end = arrival + duration
            if deadline and end > datetime.combine(departure.date(), deadline, CHINA):
                visit["warning"] = "预计无法在要求的时间前办完"
            if end.date() != departure.date():
                visit["warning"] = "预计超过当天可用时间"
            if visit["warning"]:
                cursor = None
            else:
                visit.update(arrival=arrival.isoformat(), end=end.isoformat())
                cursor = end
        result.append(visit)
    return result


async def route_legs(amap, origin, stops, routes, mode):
    last, last_index = (origin, None), -1
    requests = []
    for index, stop in enumerate(stops):
        point = stop["point"]
        if not point:
            continue
        end = (point, stop.get("_poi_id") if mode == "walking" else None)
        if last[0]:
            requests.append((index, last_index, last, end))
        last, last_index = end, index
    async def route(start, end):
        start_point, start_id = start
        end_point, end_id = end
        key = (mode, tuple(start_point), start_id, tuple(end_point), end_id)
        if key not in routes:
            result = await amap.route(start_point, end_point, mode, origin_id=start_id, destination_id=end_id)
            if result and not result["estimated"] and not result.pop("coordinate_fallback", False):
                routes[key] = result
            return result
        return routes[key]

    paths = await asyncio.gather(*(route(start, end) for _, _, start, end in requests))
    legs = [None] * len(stops)
    for (index, previous, _, _), path in zip(requests, paths):
        if path:
            legs[index] = {**path, "provisional": previous != index - 1}
    return legs


async def cycling_visits(amap, origin, stops, start, routes):
    legs = await route_legs(amap, origin, stops, routes, "bicycling")
    return timeline(stops, start, legs) if all(legs) else None


async def plan(amap, text, origin, pickup, day, departure, llm, *, origin_point=None, teacher_choices=None,
               search_slots=None, plan_token=None, retry_stop=None, destination_choices=None):
    start = requested_slot(text, day, departure)
    previous = RECENT_PLANS.get(plan_token)
    if previous and (previous.expires <= monotonic() or previous.text != text or previous.pickup != pickup):
        previous = None
    if previous is not None:
        tasks, unknown, intent_mode = previous.tasks, previous.unknown, previous.intent_mode
    else:
        interpreted = await asyncio.to_thread(ai_tasks, llm, text) if llm is not None else None
        tasks, unknown = (interpreted, []) if interpreted else identify(text)
        intent_mode = "ai" if interpreted else "fallback" if llm is not None else "rules"
    search = DepartmentSearch(amap.client, llm, search_slots)
    selected = {i: (*value, None) if len(value) == 2 else value for i, value in (teacher_choices or {}).items()}
    confirmed_destinations = {index: (value, None) if isinstance(value, str) else value
                              for index, value in (destination_choices or {}).items()}
    routes = previous.routes.copy() if previous else {}
    for index, (name, _, candidate_id) in selected.items():
        lookup = tasks[index][0] if 0 <= index < len(tasks) else None
        sources = previous.stops[index].get("_candidate_sources", {}) if previous and 0 <= index < len(previous.stops) else {}
        matches = [ident for ident, (person, _) in sources.items() if person == name]
        if (candidate_id and candidate_id not in matches) or (not candidate_id and len(matches) > 1):
            raise InvalidTeacherChoice
        if not isinstance(lookup, Lookup) or not (
            matches or (not sources and len(lookup.person_hint) == 1 and name.startswith(lookup.person_hint))
        ):
            raise InvalidTeacherChoice
    for index, (choice, point) in confirmed_destinations.items():
        lookup = tasks[index][0] if 0 <= index < len(tasks) else None
        if isinstance(lookup, Destination) and (choice.startswith("poi") or choice == "manual" and point):
            continue
        if (not isinstance(lookup, Lookup) or not (lookup.person_hint or lookup.role_hint)
                or not lookup.requested_place or point or choice == "manual"):
            raise InvalidDestinationChoice

    async def resolve_stop(index, key, clause, deadline):
        original = previous.stops[index] if previous else None
        same_teacher = original and previous.choices.get(index) == selected.get(index)
        selection = confirmed_destinations.get(index)
        choice, place_pin = selection or (None, None)
        if same_teacher and index != retry_stop and previous.destinations.get(index) == selection:
            return original.copy()
        teacher, manual_point, candidate_id = selected.get(index, (None, None, None))
        candidate_sources = (original or {}).get("_candidate_sources", {})
        if teacher:
            source = next((url for ident, (name, url) in candidate_sources.items()
                           if name == teacher and (not candidate_id or ident == candidate_id)), None)
            key = replace(key, person_hint=teacher, profile_url=source)
        if same_teacher and choice and original.get("destination_confirmation"):
            stop = original.copy()
            stop.pop("destination_confirmation", None)
            stop["status"] = "已确认目的地"
        elif isinstance(key, Destination):
            stop = await place_stop(amap, llm, key, clause, original, choice, place_pin)
        elif isinstance(key, Lookup):
            stop = await search.lookup(key)
            if len(key.person_hint) > 1 and not teacher and not stop.get("person_address") and key.department != "武汉大学":
                wider = await search.lookup(replace(school_lookup(key.topic, key.person_hint), search_terms=key.search_terms))
                if wider.get("person_address"):
                    stop = wider
        else:
            stop = await search.lookup(school_lookup(SERVICES[key]["title"]))
            if "query" not in stop or key == "parcel":
                stop = make_stop(key, clause, pickup)
        if isinstance(key, Lookup) and not key.person_hint and not key.role_hint:
            service = key.catalog_service
            if not service and key.department == "财务部":
                service = next((name for name in ("research", "finance")
                                if re.search(SERVICES[name]["keywords"], clause)), "")
            if service and ("query" not in stop or service == "parcel"):
                reference = make_stop(service, clause, pickup)
                reference["sources"] = list(dict.fromkeys([*reference["sources"], *stop["sources"]]))
                stop = reference
        if same_teacher and previous.destinations.get(index) == selection:
            lost_identity = original.get("contact") and not stop.get("contact")
            lost_candidates = original.get("teacher_candidates") and not stop.get("teacher_candidates")
            lost_address = teacher and original.get("query") and not stop.get("query")
            if lost_identity or lost_candidates or lost_address:
                return original.copy()
            if original.get("point") and original.get("query") == stop.get("query"):
                stop["point"] = original["point"]
        stop["_candidate_sources"] = {
            **candidate_sources, **{item["candidate_id"]: (item["name"], item["source"])
                                    for item in stop.get("teacher_candidates", [])},
        }
        stop["deadline"] = deadline
        stop["stop_index"] = index
        if teacher:
            stop["selected_teacher"] = teacher
            stop["selected_candidate_id"] = candidate_id
            if stop["contact"] and stop["contact"].startswith("候选：" + teacher):
                stop["contact"] = stop["contact"].removeprefix("候选：")
        if isinstance(key, Lookup) and len(key.person_hint) == 1:
            stop.pop("query", None)
            stop["point"] = None
            if not stop.get("teacher_candidates"):
                stop["note"] += "请重查此站或补充老师全名，暂不按学院位置规划。"
        elif isinstance(key, Lookup) and key.person_hint and not manual_point:
            await check_person_destination(amap, llm, key, stop, choice, clause)
        if manual_point:
            stop["point"] = manual_point
            stop["note"] += "此站按你在地图上选择的地点规划。"
            stop.pop("query", None)
        return stop

    stops = await asyncio.gather(*(resolve_stop(index, *task) for index, task in enumerate(tasks[:6])))
    origin_query = STARTS.get(origin, origin)
    queries = list(dict.fromkeys([
        *([origin_query] if origin_point is None else []),
        *(stop["query"] for stop in stops if "query" in stop and not stop.get("point")
          and not stop.get("destination_confirmation")),
    ]))
    fetches = [amap.point(query) for query in queries]
    responses = await asyncio.gather(*fetches, amap.weather(start.date()))
    points = dict(zip(queries, responses[:-1]))
    if origin_point is None:
        origin_point = points[origin_query]
    for stop in stops:
        if not stop.get("point") and not stop.get("destination_confirmation"):
            stop["point"] = points.get(stop.get("query"))
        if stop.get("selected_teacher") and stop.get("query") and not stop.get("point") and not stop.get("destination_confirmation"):
            warning = "高德暂未匹配到此地址的校园点位。"
            if warning not in stop["note"]:
                stop["note"] += warning
    travel_ready = bool(origin_point and stops) and all(
        stop["point"] and not (stop.get("teacher_candidates") or stop.get("place_candidates")
                               or stop.get("destination_confirmation")) for stop in stops
    )
    walking = route_legs(amap, origin_point, stops, routes, "walking")
    cycling = None
    if travel_ready:
        legs, cycling = await asyncio.gather(walking, cycling_visits(amap, origin_point, stops, start, routes))
    else:
        legs = await walking
    visits = timeline(stops, start, legs)
    problems = []
    if intent_mode == "fallback":
        problems.append("DeepSeek 暂未返回可用的事项拆分，本次已用本地规则继续规划。")
    alternative = None
    alternative_cycling = None
    if len(tasks) > 6:
        problems.append("一次最多安排 6 项，其余事项可另做一个计划。")
    if unknown:
        problems.append("暂未匹配到办事资料：" + "、".join(unknown))
    if not stops:
        problems.append("请试试报销咨询、科研经费上账、取快递、买作业纸或补办证件。")
    if not origin_point:
        problems.append("高德未定位到出发点。请换一个明确的校园地标。")
    if start < datetime.now(CHINA).replace(second=0, microsecond=0):
        problems.append("出发时间已过，可调整为稍晚的时间。")
    missing_pickup = any(stop["id"] == "parcel" and "query" not in stop for stop in stops)
    if missing_pickup:
        problems.append("请在办事需求中补充取件通知上的园区（例如「去梅园取快递」），再生成计划。")
    if any(leg and leg["estimated"] for leg in legs):
        problems.append("部分步行时间按点位间距离估算，地图仅绘制高德返回的步行轨迹。")
    if any(leg and leg["provisional"] for leg in legs):
        problems.append("临时路线从最近一个已定位的站点或出发点开始。前面的站点确定后会自动更新。")
    if any(visit["warning"] and "无法" in visit["warning"] for visit in visits):
        problems.append("当前顺序有时间冲突。可调整出发时间，或先去受时间限制的窗口。")
        reordered = sorted(stops, key=lambda stop: (
            stop["deadline"] or (time(16, 30) if stop.get("windows") else time(23, 59))
        ))
        if reordered != stops:
            alt_legs = await route_legs(amap, origin_point, reordered, routes, "walking")
            alt_visits = timeline(reordered, start, alt_legs)
            if all(visit["arrival"] for visit in alt_visits):
                alternative = alt_visits
                if travel_ready:
                    alternative_cycling = await cycling_visits(amap, origin_point, reordered, start, routes)
    token = remember_plan(text, pickup, tasks, unknown, selected, confirmed_destinations, stops, routes, intent_mode)
    return {"departure": start.isoformat(), "origin": origin, "origin_point": origin_point, "plan_token": token,
            "stops": visits, "problems": problems, "weather": responses[-1], "alternative": alternative,
            "intent_mode": intent_mode, "travel_ready": travel_ready,
            "cycling": cycling, "alternative_cycling": alternative_cycling}

