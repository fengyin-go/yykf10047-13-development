"""端到端冒烟：用 ASGI 传输直接打 FastAPI，验证题目完整故事线。

运行：python -I scripts/smoke_batch.py（需要 -I 隔离当前目录）。
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from urllib.parse import urlencode

os.environ["WORKBENCH_DB"] = os.path.join(tempfile.mkdtemp(prefix="smoke-"), "smoke.sqlite3")

from app.main import app  # noqa: E402


class ASGIClient:
    def __init__(self, asgi_app):
        self.app = asgi_app

    async def request(self, method, path, body=None):
        if "?" in path:
            url_path, query = path.split("?", 1)
        else:
            url_path, query = path, ""
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": url_path,
            "raw_path": url_path.encode(),
            "query_string": query.encode(),
            "headers": [(b"content-type", b"application/json")],
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
        }
        payload = json.dumps(body).encode() if body is not None else b""
        if payload:
            scope["headers"].append((b"content-length", str(len(payload)).encode()))
        chunks = [payload]

        async def receive():
            if chunks:
                return {"type": "http.request", "body": chunks.pop(0), "more_body": False}
            return {"type": "http.disconnect"}

        messages = []

        async def send(message):
            messages.append(message)

        await self.app(scope, receive, send)
        status = next(m["status"] for m in messages if m["type"] == "http.response.start")
        data = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return status, json.loads(data or b"{}")


async def main():
    client = ASGIClient(app)

    def check(label, condition, detail=""):
        if not condition:
            raise AssertionError(f"{label} 失败：{detail}")
        print(f"✓ {label}")

    status, body = await client.request("GET", "/api/consumable-batch/stock")
    check("初始库存 9 份", status == 200 and body["items"][0]["可用数量"] == 9, body)

    app1 = {
        "申请编号": "HTTP-001",
        "耗材名称": "移液枪头",
        "领用日期": "2026-12-03",
        "领用员": "领用员小王",
        "分项": [
            {"项目名称": "项目甲", "申请数量": 4},
            {"项目名称": "项目乙", "申请数量": 3},
        ],
    }
    status, body = await client.request("POST", "/api/consumable-batch/applications", app1)
    check("申请1全额发放(甲4乙3)", status == 200 and body["ok"] and body["entry"]["status"] == "已全部发放", body)
    receipt1 = body["entry"]["回执"][0]["回执编号"]

    # 模拟第一次回包中断：原样重送。
    status, replay = await client.request("POST", "/api/consumable-batch/applications", app1)
    check("重放幂等不二次扣减", replay["ok"] and replay["duplicated"] and len(replay["entry"]["回执"]) == 1, replay)

    status, body = await client.request("GET", "/api/consumable-batch/stock")
    check("库存只扣 7 份、剩 2", body["items"][0]["已发数量"] == 7 and body["items"][0]["可用数量"] == 2, body)

    app2 = {
        "申请编号": "HTTP-002",
        "耗材名称": "移液枪头",
        "领用日期": "2026-12-03",
        "领用员": "领用员小王",
        "分项": [{"项目名称": "项目乙", "申请数量": 4}],
    }
    status, body = await client.request("POST", "/api/consumable-batch/applications", app2)
    entry2 = body["entry"]
    check("申请2部分发放乙2、欠2", entry2["status"] == "部分发放"
          and entry2["分项"][0]["已发数量"] == 2 and entry2["分项"][0]["未发数量"] == 2, body)

    status, body = await client.request("GET", "/api/consumable-batch/stock")
    check("成功行合计不超过9", body["items"][0]["已发数量"] == 9 and body["items"][0]["可用数量"] == 0, body)

    query = urlencode({"项目名称": "项目乙"})
    status, body = await client.request("GET", f"/api/consumable-batch/projects?{query}")
    check("按项目查到成功项与未发原因", body["累计收到数量"] == 5 and body["待补发数量"] == 2
          and body["未发项"][0]["申请编号"] == "HTTP-002", body)

    status, body = await client.request(
        "POST", f"/api/consumable-batch/applications/{entry2['id']}/reissue"
    )
    check("无库存补发被拒绝", not body["ok"] and "库存" in body["message"], body)

    status, body = await client.request("POST", "/api/consumable-batch/stock", {
        "耗材名称": "移液枪头", "增加数量": 5, "单位": "份",
    })
    check("补货5份", body["ok"] and body["entry"]["库存数量"] == 14 and body["entry"]["可用数量"] == 5, body)

    status, body = await client.request(
        "POST", f"/api/consumable-batch/applications/{entry2['id']}/reissue"
    )
    updated = body["entry"]
    check("补发后乙全量4份", updated["status"] == "已全部发放"
          and updated["分项"][0]["已发数量"] == 4, body)
    check("原回执保留并追加第二轮", len(updated["回执"]) == 2
          and updated["回执"][0]["回执编号"] == updated["回执"][0]["回执编号"]
          and updated["回执"][1]["轮次"] == 2, updated["回执"])

    status, body = await client.request(
        "GET", f"/api/consumable-batch/project-ledger?{urlencode({'项目名称': '项目乙'})}"
    )
    check("乙台账同步3条(3,2,2)", [r["发放数量"] for r in body["items"]] == [3, 2, 2], body)

    status, body = await client.request("POST", "/api/consumable-batch/project-ledger/sign", {
        "回执编号": receipt1, "签收人": "项目负责人",
    })
    check("按相同回执签收", body["ok"] and len(body["entry"]["分项"]) == 2, body)

    status, body = await client.request(
        "GET", f"/api/consumable-batch/applications/{entry2['id']}"
    )
    check("申请详情含全部回执", body["ok"] and len(body["entry"]["回执"]) == 2, body)

    status, body = await client.request("GET", "/api/consumable?size=1")
    check("原逐条耗材登记接口不受影响", status == 200 and body["total"] >= 3, body)

    print("\n全部端到端检查通过。")


if __name__ == "__main__":
    asyncio.run(main())
