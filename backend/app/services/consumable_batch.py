"""按项目分配的批量领用领域服务。

一个批量申请包含同一耗材面向多个实验项目的分项，提交时在同一个写事务里完成：
按分项顺序占用库存、写逐轮回执、把发放结果同步到项目领用台账。

关键约束：
- 库存占用以「已发数量」为准，成功行合计永远不超过当前可用量；
- 申请编号是幂等键，重复提交同号申请只返回原回执、不再扣减库存；
- 回执按轮次追加（首轮 + 历次补发），原回执分项始终保留；
- 未发数量留在原申请分项上，补货到库后可继续办理（补发）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.consumable_stock import STOCK_MODULE, stock_service
from app.services.errors import DomainError
from app.store import store

BATCH_MODULE = "consumable_batch"
LEDGER_MODULE = "project_ledger"

# 申请状态：待办理/部分发放/已全部发放 都保留未发分项，可继续办理；已关闭为终态。
STATUS_PENDING = "待办理"
STATUS_PARTIAL = "部分发放"
STATUS_FULFILLED = "已全部发放"
STATUS_CLOSED = "已关闭"
OPEN_STATUSES = (STATUS_PENDING, STATUS_PARTIAL)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class ConsumableBatchService:
    MODULE = BATCH_MODULE
    ENTITY = "批量领用申请"

    # ------------------------------------------------------------------ 查询
    def list_entries(
        self,
        *,
        耗材名称: str | None = None,
        申请编号: str | None = None,
        项目名称: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(self.MODULE))
        if 耗材名称:
            keyword = 耗材名称.strip()
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("耗材名称", "")).casefold()
            ]
        if 申请编号:
            keyword = 申请编号.strip()
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get("申请编号", "")).casefold()
            ]
        if 项目名称:
            keyword = 项目名称.strip()
            rows = [
                row
                for row in rows
                if any(
                    keyword.casefold() in str(line.get("项目名称", "")).casefold()
                    for line in row.get("分项", [])
                )
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        return rows

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def _find_by_no(self, 申请编号: str) -> dict[str, Any] | None:
        return next(
            (
                row
                for row in store.rows(self.MODULE)
                if row.get("申请编号") == 申请编号
            ),
            None,
        )

    # ------------------------------------------------------------- 申请提交
    def submit_application(self, payload: dict[str, Any]) -> tuple[dict[str, Any], str, bool]:
        """提交批量申请并立即办理发放。

        返回 (申请记录, 说明, 是否为重复提交)。重复提交不再扣减任何库存。
        """
        申请编号 = str(payload.get("申请编号") or "").strip()
        耗材名称 = str(payload.get("耗材名称") or "").strip()
        领用日期 = str(payload.get("领用日期") or "").strip()
        领用员 = str(payload.get("领用员") or "").strip()
        raw_lines = payload.get("分项") or []

        errors: list[str] = []
        if not 申请编号:
            errors.append("申请编号")
        if not 耗材名称:
            errors.append("耗材名称")
        if not 领用日期:
            errors.append("领用日期")
        if not 领用员:
            errors.append("领用员")
        if not raw_lines:
            errors.append("分项")
        lines: list[dict[str, Any]] = []
        for index, raw in enumerate(raw_lines, start=1):
            项目名称 = str((raw or {}).get("项目名称") or "").strip()
            数量 = (raw or {}).get("申请数量")
            if not 项目名称:
                errors.append(f"第{index}行项目名称")
            if not isinstance(数量, int) or isinstance(数量, bool) or 数量 <= 0:
                errors.append(f"第{index}行申请数量")
            else:
                lines.append(
                    {
                        "项目名称": 项目名称,
                        "申请数量": 数量,
                        "负责人": str((raw or {}).get("负责人") or "").strip(),
                    }
                )
        if errors:
            raise DomainError(f"批量领用申请字段不合法：{'、'.join(errors)}")
        if len({line["项目名称"] for line in lines}) != len(lines):
            raise DomainError("同一申请内项目名称不能重复，请合并该项目的申请数量")

        fingerprint = "|".join(
            f"{line['项目名称']}:{line['申请数量']}" for line in lines
        )
        with store.edit_many((BATCH_MODULE, STOCK_MODULE, LEDGER_MODULE)):
            existing = self._find_by_no(申请编号)
            if existing is not None:
                # 幂等：同号同内容直接返回原回执；同号不同内容属于冲突，拒绝。
                if existing.get("内容指纹") != fingerprint or existing.get("耗材名称") != 耗材名称:
                    raise DomainError(f"申请编号 {申请编号} 已存在且内容不一致，不能重复提交")
                return existing, "该批量申请已提交过，返回原回执，未重复扣减库存", True

            batch_rows = store.rows(BATCH_MODULE)
            entry = {
                "id": _next_id(batch_rows),
                "申请编号": 申请编号,
                "耗材名称": 耗材名称,
                "领用日期": 领用日期,
                "领用员": 领用员,
                "附注": str(payload.get("附注") or "").strip(),
                "内容指纹": fingerprint,
                "分项": [
                    {
                        "项目名称": line["项目名称"],
                        "申请数量": line["申请数量"],
                        "已发数量": 0,
                        "未发数量": line["申请数量"],
                        "未发原因": "尚未办理",
                        "负责人": line["负责人"],
                    }
                    for line in lines
                ],
                "回执": [],
                "status": STATUS_PENDING,
                "pending": True,
                "abnormal": False,
                "创建时间": _now(),
                "更新时间": _now(),
            }
            batch_rows.append(entry)
            self._allocate(entry, round_no=1, reason_prefix="首次发放")
            return entry, f"批量申请 {申请编号} 已受理：{entry['status']}", False

    # ------------------------------------------------------------- 核心分配
    def _allocate(
        self, entry: dict[str, Any], *, round_no: int, reason_prefix: str
    ) -> dict[str, Any]:
        """在已开启的写事务内，按分项顺序占用库存并追加一轮回执。"""
        stock = stock_service.find_by_name(entry["耗材名称"])
        if stock is None:
            raise DomainError(f"耗材「{entry['耗材名称']}」未登记库存，无法办理领用")

        available = stock["库存数量"] - stock["已发数量"]
        if available < 0:
            available = 0
        before_issued = stock["已发数量"]

        receipt_lines: list[dict[str, Any]] = []
        ledger_rows = store.rows(LEDGER_MODULE)
        issued_total = 0
        shortage_remaining = available

        for line in entry["分项"]:
            requested = line["未发数量"]
            if requested <= 0:
                receipt_lines.append(
                    self._receipt_line(line, 0, line["未发原因"] or "已全部发放")
                )
                continue

            give = min(requested, shortage_remaining)
            shortage_remaining -= give
            issued_total += give
            line["已发数量"] += give
            line["未发数量"] = requested - give

            if give == requested:
                line["未发原因"] = ""
                reason = "发放成功"
            elif give > 0:
                line["未发原因"] = f"库存不足，仅发放 {give}，剩余 {line['未发数量']} 待补发"
                reason = line["未发原因"]
            else:
                line["未发原因"] = f"可用库存不足，{line['未发数量']} 份待补发"
                reason = line["未发原因"]

            if give > 0:
                ledger_rows.append(self._ledger_row(entry, line, give, round_no))
            receipt_lines.append(self._receipt_line(line, give, reason))

        # 只在真正发放时增加库存已发量；重复办理不会产生第二次扣减。
        stock["已发数量"] += issued_total
        stock["可用数量"] = stock["库存数量"] - stock["已发数量"]

        success_total = sum(line["已发数量"] for line in entry["分项"])
        request_total = sum(line["申请数量"] for line in entry["分项"])
        if success_total >= request_total:
            entry["status"] = STATUS_FULFILLED
            entry["pending"] = False
        elif success_total > 0:
            entry["status"] = STATUS_PARTIAL
            entry["pending"] = True
        else:
            entry["status"] = STATUS_PENDING
            entry["pending"] = True
        entry["abnormal"] = entry["status"] != STATUS_FULFILLED

        receipt = {
            "回执编号": f"{entry['申请编号']}-R{round_no}",
            "轮次": round_no,
            "办理类型": reason_prefix,
            "办理时间": _now(),
            "耗材名称": entry["耗材名称"],
            "申请合计": request_total,
            "本轮发放": issued_total,
            "累计发放": success_total,
            "累计未发": request_total - success_total,
            "办理前可用库存": available,
            "办理后可用库存": stock["可用数量"],
            "分项回执": receipt_lines,
        }
        entry["回执"].append(receipt)
        entry["更新时间"] = _now()

        # 不变量自检：该耗材全局成功发放量不得超过库存总量。
        if stock["已发数量"] > stock["库存数量"]:
            raise RuntimeError("库存占用超过库存总量，事务回滚")
        if before_issued + issued_total != stock["已发数量"]:
            raise RuntimeError("库存扣减与回执发放量不一致，事务回滚")
        return receipt

    @staticmethod
    def _receipt_line(line: dict[str, Any], issued: int, reason: str) -> dict[str, Any]:
        return {
            "项目名称": line["项目名称"],
            "申请数量": line["申请数量"],
            "本轮发放": issued,
            "累计已发": line["已发数量"],
            "未发数量": line["未发数量"],
            "办理结果": reason,
        }

    @staticmethod
    def _ledger_row(
        entry: dict[str, Any], line: dict[str, Any], issued: int, round_no: int
    ) -> dict[str, Any]:
        return {
            "id": _next_id(store.rows(LEDGER_MODULE)),
            "回执编号": f"{entry['申请编号']}-R{round_no}",
            "申请编号": entry["申请编号"],
            "耗材名称": entry["耗材名称"],
            "项目名称": line["项目名称"],
            "发放数量": issued,
            "领用日期": entry["领用日期"],
            "领用员": entry["领用员"],
            "负责人": line.get("负责人") or "",
            "轮次": round_no,
            "签收状态": "待签收",
            "签收人": "",
            "签收时间": "",
            "入账时间": _now(),
        }

    # ------------------------------------------------------------------ 补发
    def reissue_remaining(self, entry_id: int) -> tuple[dict[str, Any], str]:
        """对未发分项继续办理：补货到库后按原申请分项补发，原回执完整保留。"""
        with store.edit_many((BATCH_MODULE, STOCK_MODULE, LEDGER_MODULE)):
            entry = store.find(BATCH_MODULE, entry_id)
            if entry is None:
                raise DomainError(f"批量领用申请 {entry_id} 不存在或已归档")
            if entry["status"] not in OPEN_STATUSES:
                raise DomainError(
                    f"申请 {entry['申请编号']} 当前状态为「{entry['status']}」，没有待发分项"
                )
            remaining = sum(line["未发数量"] for line in entry["分项"])
            if remaining <= 0:
                raise DomainError(f"申请 {entry['申请编号']} 已全部发放，无需补发")
            round_no = len(entry["回执"]) + 1
            receipt = self._allocate(entry, round_no=round_no, reason_prefix="补发")
            if receipt["本轮发放"] == 0:
                raise DomainError(
                    f"耗材「{entry['耗材名称']}」可用库存仍为 0，{remaining} 份未发分项继续保留"
                )
            return entry, f"补发完成，本轮发放 {receipt['本轮发放']} 份"

    # ------------------------------------------------------------ 项目维度查询
    def project_view(self, 项目名称: str) -> dict[str, Any]:
        """按项目汇总：成功发放明细 + 仍未领到的具体数量与原因。"""
        name = 项目名称.strip()
        if not name:
            raise DomainError("项目名称不能为空")
        ledger = [
            row
            for row in store.rows(LEDGER_MODULE)
            if row.get("项目名称") == name
        ]
        unissued: list[dict[str, Any]] = []
        for entry in store.rows(BATCH_MODULE):
            for line in entry.get("分项", []):
                if line.get("项目名称") == name and line.get("未发数量", 0) > 0:
                    unissued.append(
                        {
                            "申请编号": entry["申请编号"],
                            "耗材名称": entry["耗材名称"],
                            "申请数量": line["申请数量"],
                            "已发数量": line["已发数量"],
                            "未发数量": line["未发数量"],
                            "未发原因": line["未发原因"],
                        }
                    )
        received_total = sum(int(row["发放数量"]) for row in ledger)
        waiting_total = sum(int(row["未发数量"]) for row in unissued)
        return {
            "项目名称": name,
            "累计收到数量": received_total,
            "待补发数量": waiting_total,
            "成功项": ledger,
            "未发项": unissued,
        }


batch_service = ConsumableBatchService()
