import unittest
from unittest.mock import AsyncMock, patch

from amap import dorm_label
from dataclasses import replace
from bs4 import BeautifulSoup
from department_search import DepartmentSearch, Page, SECTION_ENTRIES, building_for_address, PAGE_CACHE
from planner import Destination, ai_tasks, identify, place_stop


class CampusChoices(unittest.IsolatedAsyncioTestCase):
    async def test_namesakes_survive_unavailable_homepage(self):
        lookup = identify("去电信院找张老师")[0][0][0]
        urls = ["https://eis.whu.edu.cn/info/test/1.htm", "https://eis.whu.edu.cn/info/test/2.htm"]
        directory = SECTION_ENTRIES[lookup.department]["faculty"][0]
        search = DepartmentSearch(None, None)
        search.search = AsyncMock(return_value=[])
        pages = {directory: Page(directory, "教师队伍", "", (), people=tuple(("张甲", u) for u in urls))}
        for i, url in enumerate(urls):
            pages[url] = Page(url, "张甲-电子信息学院", "", (),
                              profile_fields=(("research", str(i)), ("person_room", f"于刚宋晓楼A70{i}")))
        search.page = AsyncMock(side_effect=pages.get)
        options = (await search.lookup(lookup))["teacher_candidates"]
        self.assertEqual(len({item["candidate_id"] for item in options}), 2)
        for option in options:
            selected = replace(lookup, person_hint=option["name"], profile_url=option["source"])
            result = await search.lookup(selected)
            self.assertEqual(result["address"], "于刚宋晓楼A70" + option["research"])
        del pages[urls[0]]
        missing = await search.lookup(replace(lookup, person_hint="张甲", profile_url=urls[0]))
        self.assertNotIn("query", missing)

    async def test_profile_header_and_temporary_outage(self):
        url = "https://eis.whu.edu.cn/info/test/header.htm"
        self.addCleanup(PAGE_CACHE.pop, url, None)
        search = DepartmentSearch(None, None)
        html = '<title>张甲-电子信息学院</title><div class="ed1"><p>办公地点：武汉大学电子信息学院于刚宋晓楼A703室</p></div>'
        search.read = AsyncMock(side_effect=[BeautifulSoup(html + '<article>' + '简介'*80 + '</article>', 'html.parser'), None])
        page = await search.page(url)
        self.assertIn(("person_room", "武汉大学电子信息学院于刚宋晓楼A703室"), page.profile_fields)
        PAGE_CACHE[url] = (PAGE_CACHE[url][0] - 301, page)
        self.assertTrue((await search.page(url)).stale)

    def test_person_then_dorm(self):
        tasks, unknown = identify("去生科院找李老师再回信九")
        self.assertFalse(unknown)
        first, second = [task[0] for task in tasks]
        self.assertEqual((first.department, first.person_hint), ("生命科学学院", "李"))
        self.assertEqual(second, Destination("信九"))

    def test_missing_person_in_model_output(self):
        item = dict(source="去生科院", kind="place", place="生科院", place_terms=())
        with patch("planner.ask_intents", return_value=[item]):
            self.assertIsNone(ai_tasks(object(), "去生科院找李老师"))

    async def test_single_surname_match_still_requires_choice(self):
        lookup = identify("去生科院找李老师")[0][0][0]
        directory = Page(SECTION_ENTRIES[lookup.department]["faculty"][0], "专任教师", "", (),
                         people=(("李某某", "https://bio.whu.edu.cn/info/1/2.htm"),))
        search = DepartmentSearch(None, None)
        search.search = AsyncMock(return_value=[])
        search.pages = AsyncMock(side_effect=lambda urls: [directory] if directory.url in urls else [])
        card = await search.lookup(lookup)
        self.assertEqual(card["teacher_candidates"][0]["name"], "李某某")
        self.assertNotIn("query", card)

    def test_room_addresses(self):
        for address in ("生科院5005号房间", "武汉大学生命科学学院6008房间，武汉市"):
            self.assertEqual(building_for_address(address, "生命科学学院"), "生命科学学院")
        self.assertEqual(building_for_address("武汉大学医学研究院1408", "生命科学学院"), "医学研究院")

    async def test_dorm_options_and_confirm(self):
        for text in ("信九", "信9", "回信九", "信息学部第九舍", "信息学部学生宿舍9号楼"):
            self.assertEqual(dorm_label(identify(text)[0][0][0].name), "信息学部九舍")
        amap = AsyncMock()
        amap.place_candidates.return_value = [
            dict(name="武汉大学教学楼9号楼"), dict(name="信息学部学生宿舍19舍"),
            dict(name="武汉大学信息学部学生宿舍9舍", point=[114.35, 30.52], address="", poi_id="test"),
        ]
        dest = Destination("信九")
        card = await place_stop(amap, None, dest, "信九")
        self.assertIsNone(card["point"])
        self.assertEqual([p["name"] for p in card["place_candidates"]], ["信息学部九舍"])
        selected = await place_stop(amap, None, dest, "信九", card, "poi0")
        self.assertEqual(selected["_poi_id"], "test")

    async def test_no_fake_pin(self):
        amap = AsyncMock()
        amap.place_candidates.return_value = []
        card = await place_stop(amap, None, Destination("信九"), "信九")
        self.assertIsNone(card["place_candidates"][0]["point"])
