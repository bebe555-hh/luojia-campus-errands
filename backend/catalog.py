"""Verified public campus records and explicitly labelled candidates."""

WINDOWS = ("武大综合事务服务中心 · 窗口与咨询电话", "https://service.whu.edu.cn/info/1012/17611.htm")
GUIDES = ("武大综合事务服务中心 · 办理指南", "https://service.whu.edu.cn/zlxiazai.htm")
PARCELS = ("武汉大学 · 校园快递服务介绍", "https://en.whu.edu.cn/info/5331/51631.htm")
BOOKSHOP = ("武汉大学出版社 · 文理学部书店", "https://wdp.com.cn/newslist/1/2024-05-05/252.html")
CENTER = "武汉大学综合事务服务中心"

STARTS = {
    "万林艺术博物馆": "武汉大学万林艺术博物馆",
    "梅园食堂": "武汉大学梅园食堂",
    "枫园食堂": "武汉大学枫园食堂",
    "桂园食堂": "武汉大学桂园食堂",
}

PICKUPS = {
    "梅园": ("梅园快递服务点", "文理学部梅园食堂对面", "武汉大学文理学部梅园快递站"),
    "枫园": ("枫园快递服务点", "文理学部枫园食堂旁", "武汉大学枫园食堂"),
    "桂园": ("桂园快递服务点", "文理学部桂园宿舍 3 栋楼下", "菜鸟驿站(武汉大学桂园学生宿舍店)"),
    "湖滨": ("湖滨快递服务点", "文理学部湖滨宿舍 2 栋楼下", "菜鸟驿站(武大湖滨二舍一号店)"),
}

# GCJ-02 coordinates verified through Amap POI search.
ANCHORS = {
    CENTER: [114.359669, 30.533193],
    "武汉大学万林艺术博物馆": [114.363056, 30.536666],
    "武汉大学文理学部梅园快递站": [114.365325, 30.536975],
    "武汉大学梅园食堂": [114.364624, 30.535593],
    "武汉大学枫园食堂": [114.37176, 30.537077],
    "武汉大学桂园食堂": [114.358978, 30.53844],
    "武汉大学工学部3教学楼": [114.363094, 30.543968],
    "菜鸟驿站(武汉大学桂园学生宿舍店)": [114.358722, 30.5392],
    "菜鸟驿站(武大湖滨二舍一号店)": [114.370307, 30.541534],
}

SERVICES = {
    "finance": {
        "title": "报销咨询", "keywords": r"报销|报账|报帐",
        "place": CENTER, "address": "中心办公室 301（咨询）", "query": CENTER,
        "materials": ["先确认报销类型和经费归属，再向受理部门核对材料清单。"],
        "contact": "综合事务服务中心办公室（业务咨询）", "phone": "027-68773295",
        "note": "这里只安排咨询。实际受理地点、材料和时间视报销类型而定。",
        "sources": [WINDOWS, GUIDES], "minutes": 15, "status": "先确认报销类型",
    },
    "research": {
        "title": "科研经费上账", "keywords": r"(?:科研)?经费上账",
        "place": CENTER, "address": "财务部 19 号窗口", "query": CENTER,
        "materials": ["先查看官方上账流程。指南列有线上办理入口，现场办理前可电话核对。"],
        "contact": "财务部 19 号窗口", "phone": "027-68774976",
        "note": "公开窗口时间按工作日常规时段估算，夏季与节假日请以当期公告为准。",
        "hours": "工作日 08:00–11:00、14:00–16:30；夏季下午 14:30–17:00",
        "windows": [("08:00", "11:00"), ("14:00", "16:30")],
        "sources": [WINDOWS, GUIDES], "minutes": 20,
    },
    "parcel": {
        "title": "取快递", "keywords": r"取.{0,10}快递|拿.{0,8}快递|取件|快递",
        "materials": ["在手机上准备取件通知或取件码，具体要求以取件点为准。"],
        "contact": "武汉大学校园邮政与快递服务咨询", "phone": "027-67120258",
        "note": "以你的取件通知为准。校园地图点位可能标在相邻食堂或宿舍楼。",
        "sources": [PARCELS], "minutes": 8,
    },
    "paper": {
        "title": "买武汉大学作业纸", "keywords": r"作业纸|作业本|文具",
        "place": "武汉大学出版社文理学部书店", "address": "枫园食堂负一层，自强超市旁",
        "query": "武汉大学枫园食堂",
        "materials": ["可带一张样纸或照片，方便核对规格。"],
        "note": "出版社公开资料支持店址。营业时间、是否售卖和当前库存均待确认。",
        "sources": [BOOKSHOP], "minutes": 10, "status": "候选店铺 · 库存待确认",
    },
    "student_card": {
        "title": "补办本科生学生证", "keywords": r"学生证",
        "place": CENTER, "address": "本科生院 6 号窗口", "query": CENTER,
        "materials": ["材料清单待确认，出门前请电话核对申请表、照片及是否需要院系盖章。"],
        "contact": "本科生院 6 号窗口", "phone": "027-68774346",
        "note": "适用于本科生学生证补办。研究生证单独受理。",
        "sources": [WINDOWS], "minutes": 20,
    },
    "campus_card": {
        "title": "补办校园卡", "keywords": r"校园卡|一卡通",
        "place": CENTER, "address": "智慧校园部 4 号窗口", "query": CENTER,
        "materials": ["证件及费用要求待确认，可先致电窗口询问。"],
        "contact": "智慧校园部 4 号窗口", "phone": "027-68775546",
        "note": "校园卡补办、挂失和解挂均列在该窗口的公开服务事项中。",
        "sources": [WINDOWS], "minutes": 15,
    },
}

