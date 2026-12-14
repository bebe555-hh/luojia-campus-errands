import asyncio
from datetime import date, time
from pathlib import Path
from typing import Annotated

from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException
import httpx
from pydantic import BaseModel, Field

from amap import Amap
from catalog import PICKUPS, SERVICES, STARTS
from planner import InvalidDestinationChoice, InvalidTeacherChoice, plan

app = FastAPI(title="珞珈办事 · 校园路径规划")
public_page_slots = asyncio.Semaphore(8)
settings = dotenv_values(Path(__file__).with_name(".env"))
llm = None
if all(settings.get(key) for key in ("LLM_API_KEY", "LLM_MODEL_ID", "LLM_BASE_URL")):
    from hello_agents import HelloAgentsLLM

    llm = HelloAgentsLLM(
        model=settings["LLM_MODEL_ID"], api_key=settings["LLM_API_KEY"],
        base_url=settings["LLM_BASE_URL"], provider="custom", timeout=10,
        temperature=0, max_tokens=120,
    )


Coordinate = tuple[
    Annotated[float, Field(ge=-180, le=180)],
    Annotated[float, Field(ge=-90, le=90)],
]


class LocationRequest(BaseModel):
    gps: Coordinate


class TeacherChoice(BaseModel):
    candidate_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")
    stop_index: int = Field(ge=0, lt=6)
    name: str = Field(pattern=r"^[\u4e00-\u9fff]{2,4}$")
    point: Coordinate | None = None


class DestinationChoice(BaseModel):
    stop_index: int = Field(ge=0, lt=6)
    place: str = Field(pattern=r"^(?:requested|official|manual|poi[0-2])$")
    point: Coordinate | None = None


class PlanRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500, pattern=r"\S")
    origin: str = Field(min_length=1, max_length=80, pattern=r"\S")
    origin_point: Coordinate | None = None
    pickup: str | None = None
    day: date | None = None
    departure: time | None = None
    teacher_choices: list[TeacherChoice] = Field(default_factory=list, max_length=6)
    destination_choices: list[DestinationChoice] = Field(default_factory=list, max_length=6)
    plan_token: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    retry_stop: int | None = Field(default=None, ge=0, lt=6)


@app.get("/api/health")
def health():
    return {"status": "healthy"}


@app.get("/api/options")
def options():
    return {
        "starts": list(STARTS), "pickups": list(PICKUPS),
        "services": [service["title"] for service in SERVICES.values()],
    }


@app.post("/api/location/convert")
async def convert_location(request: LocationRequest):
    async with httpx.AsyncClient(timeout=6) as client:
        amap = Amap(client, settings.get("AMAP_API_KEY") or "")
        point = await amap.gps_to_amap(*request.gps)
    if point is None:
        raise HTTPException(status_code=502, detail="已取得设备位置，但高德坐标转换失败。请重试或使用地图选点。")
    return {"point": point}


@app.post("/api/plan")
async def create_plan(request: PlanRequest):
    if request.pickup and request.pickup not in PICKUPS:
        raise HTTPException(status_code=422, detail="请选择支持的取件园区。")
    choices = {choice.stop_index: (choice.name, list(choice.point) if choice.point else None, choice.candidate_id)
               for choice in request.teacher_choices}
    if len(choices) != len(request.teacher_choices):
        raise HTTPException(status_code=422, detail="每站只能选择一位老师。")
    destinations = {choice.stop_index: (choice.place, list(choice.point) if choice.point else None)
                    for choice in request.destination_choices}
    if len(destinations) != len(request.destination_choices):
        raise HTTPException(status_code=422, detail="每站只能确认一个目的地。")
    async with httpx.AsyncClient(timeout=6) as client:
        try:
            return await plan(Amap(client, settings.get("AMAP_API_KEY") or ""), request.text,
                              request.origin.strip(), request.pickup, request.day, request.departure, llm,
                              origin_point=list(request.origin_point) if request.origin_point else None,
                              teacher_choices=choices, search_slots=public_page_slots,
                              plan_token=request.plan_token, retry_stop=request.retry_stop, destination_choices=destinations)
        except InvalidTeacherChoice:
            raise HTTPException(status_code=422, detail="所选老师与这站的院系和姓名线索不匹配，请重新生成计划。") from None
        except InvalidDestinationChoice:
            raise HTTPException(status_code=422, detail="这站的目的地需要重新核对，请重新查询此站。") from None
        except ValueError:
            raise HTTPException(status_code=422, detail="请检查日期或出发时间。") from None

