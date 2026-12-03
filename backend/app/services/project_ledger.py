"""实验项目领用台账领域服务。

耗材方每一轮发放都会把成功分项同步到这里；项目负责人据同一张领用回执签收，
即同一回执编号下的所有项目分项用同一个签收人一次性签收。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.errors import DomainError
from app.store import store

LEDGER_MODULE = "project_ledger"


class ProjectLedgerService:
    MODULE = LEDGER_MODULE
    ENTITY = "项目领用台账"

    def list_entries(
        self,
        *,
        项目名称: str | None = None,
        回执编号: str | None = None,
        耗材名称: str | None = None,
        签收状态: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(self.MODULE))
        for field, raw in (
            ("项目名称", 项目名称),
            ("回执编号", 回执编号),
            ("耗材名称", 耗材名称),
        ):
            if raw:
                keyword = raw.strip()
                rows = [
                    row for row in rows
                    if keyword.casefold() in str(row.get(field, "")).casefold()
                ]
        if 签收状态:
            rows = [row for row in rows if row.get("签收状态") == 签收状态]
        return rows

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def sign_receipt(self, 回执编号: str, 签收人: str) -> tuple[list[dict[str, Any]], str]:
        """项目负责人按领用回执签收：同号回执的全部分项一次性签收。"""
        receipt_no = str(回执编号 or "").strip()
        signer = str(签收人 or "").strip()
        if not receipt_no:
            raise DomainError("回执编号不能为空")
        if not signer:
            raise DomainError("签收人不能为空")

        with store.edit_many((self.MODULE,)):
            matched = [
                row for row in store.rows(self.MODULE)
                if row.get("回执编号") == receipt_no
            ]
            if not matched:
                raise DomainError(f"回执 {receipt_no} 在领用台账中没有对应分项")
            signed = [row for row in matched if row.get("签收状态") == "已签收"]
            if signed:
                # 回执签收幂等：重复签收必须是同一个负责人，内容不允许被改写。
                if any(row.get("签收人") != signer for row in signed):
                    raise DomainError(
                        f"回执 {receipt_no} 已由 {signed[0]['签收人']} 签收，签收人需一致"
                    )
                return matched, f"回执 {receipt_no} 已签收，无需重复办理"
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for row in matched:
                row["签收状态"] = "已签收"
                row["签收人"] = signer
                row["签收时间"] = stamp
            return matched, f"回执 {receipt_no} 已签收，共 {len(matched)} 个项目分项"


ledger_service = ProjectLedgerService()
