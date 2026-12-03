"""耗材库存领域服务：维护耗材总量、已发量和可用量。

库存只由批量领用的发放回执占用，可用数量 = 库存数量 - 已发数量，
从而保证同一份可用量不会被两个项目（或两张申请）重复领走。
"""
from __future__ import annotations

from typing import Any

from app.store import store

STOCK_MODULE = "consumable_stock"


class ConsumableStockService:
    MODULE = STOCK_MODULE
    ENTITY = "耗材库存"

    def list_entries(self, 耗材名称: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(self.MODULE))
        if 耗材名称:
            keyword = 耗材名称.strip()
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("耗材名称", "")).casefold()
            ]
        return rows

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def find_by_name(self, 耗材名称: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows(self.MODULE) if row.get("耗材名称") == 耗材名称),
            None,
        )

    def restock(self, values: dict[str, Any]) -> tuple[dict[str, Any], str]:
        with store.edit_many((self.MODULE,)):
            rows = store.rows(self.MODULE)
            name = str(values.get("耗材名称") or "").strip()
            if not name:
                raise ValueError("耗材名称不能为空")
            amount = values.get("增加数量")
            if not isinstance(amount, int) or amount <= 0:
                raise ValueError("增加数量必须是正整数")
            entry = self.find_by_name(name)
            if entry is None:
                entry = {
                    "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                    "耗材名称": name,
                    "耗材编码": values.get("耗材编码") or "",
                    "单位": values.get("单位") or "份",
                    "库存数量": 0,
                    "已发数量": 0,
                    "可用数量": 0,
                    "负责人": values.get("负责人") or "",
                    "附注": values.get("附注") or "",
                }
                rows.append(entry)
            entry["库存数量"] += amount
            entry["可用数量"] = entry["库存数量"] - entry["已发数量"]
            if values.get("附注"):
                entry["附注"] = values["附注"]
            return entry, f"{name}库存已增加 {amount}{entry['单位']}"


stock_service = ConsumableStockService()
