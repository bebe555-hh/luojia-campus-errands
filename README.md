# 珞珈每步路

面向武汉大学的校园办事路径规划助手。输入待办事项、出发地点和时间后，可以核对办事地点与联系人，查看分段路线、办理时间和出行建议。

- **办事规划**支持多事项拆解、校园简称识别、同姓人员与地点候选确认。
- **路线与天气**通过高德地图获取步行、骑行、地点和天气信息。路线按已确认的站点顺序计算。
- **日历提醒**可将计划导出为 `.ics` 文件，由日历应用提醒。
- **信息来源**以武汉大学各单位公开资料为主，[校内信息入口清单](whu-information-sources.md)收录了检索入口。

## 本地启动

使用 Python 3.12 和 Node.js 22 或更高版本。下列命令以 Windows PowerShell 为例。

### 后端

在仓库根目录打开终端，执行下列命令，随后编辑 `backend/.env` 填入服务配置。

```powershell
Set-Location backend
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

```powershell
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
```

后端配置中的 `AMAP_API_KEY` 使用高德 Web 服务 Key。需要启用 DeepSeek 时，填写 `LLM_API_KEY`、`LLM_BASE_URL` 和 `LLM_MODEL_ID`。未配置模型时，仍可使用本地规则拆解事项。

### 前端

在另一个终端从仓库根目录执行配置和安装命令，编辑 `frontend/.env`，为 `VITE_AMAP_WEB_JS_KEY` 配置高德 Web 端（JS API）Key。

```powershell
Set-Location frontend
Copy-Item .env.example .env
npm.cmd ci
npm.cmd run dev
```

在浏览器打开 [http://127.0.0.1:5174](http://127.0.0.1:5174)。Vite 将 `/api` 请求转发到本机 8001 端口。

## 测试与构建

在 `backend` 目录运行 `python -m unittest test_campus_choices`，使用已安装后端依赖的 Python 环境。在 `frontend` 目录运行 `npm.cmd run build` 验证前端构建。运行完整应用需要同时启动后端与前端。

## 来源

项目在 [Datawhale HelloAgents 第 13 章实践项目](https://github.com/datawhalechina/hello-agents/tree/main/code/chapter13/helloagents-trip-planner)基础上改编，保留上游随附的[许可文本](LICENSE.txt)。首页照片与校标来自项目现有素材，照片原帖可由首页轮播点击查看，相关素材的权利归原权利人。

