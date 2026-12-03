# 按项目分配的批量领用测试：库存占用、跨申请冲突、幂等重放、补发与台账签收。
from __future__ import annotations

import pytest

from app.seed import SEED_ROWS
from app.services.consumable_batch import (
    BATCH_MODULE,
    LEDGER_MODULE,
    batch_service,
)
from app.services.consumable_stock import STOCK_MODULE, stock_service
from app.services.errors import DomainError
from app.services.project_ledger import ledger_service
from app.store import store

MATERIAL = "移液枪头"
DATE = "2026-12-03"


@pytest.fixture(autouse=True)
def reset_batch_modules():
    """每个用例前把三个新模块恢复为种子状态，库存回到 9 份。"""
    with store.edit_many((BATCH_MODULE, LEDGER_MODULE, STOCK_MODULE)):
        snapshots = store.active.get()[2]
        for module in (BATCH_MODULE, LEDGER_MODULE, STOCK_MODULE):
            snapshots[module] = [dict(row) for row in SEED_ROWS[module]]
    yield


def _application(no: str, lines: list[tuple[str, int]]) -> dict:
    return {
        "申请编号": no,
        "耗材名称": MATERIAL,
        "领用日期": DATE,
        "领用员": "领用员小王",
        "分项": [
            {"项目名称": project, "申请数量": qty, "负责人": f"{project}负责人"}
            for project, qty in lines
        ],
    }


def _stock() -> dict:
    return stock_service.find_by_name(MATERIAL)


def _line(entry: dict, project: str) -> dict:
    return next(line for line in entry["分项"] if line["项目名称"] == project)


class TestBatchAllocation:
    def test_one_application_splits_by_project(self):
        """一张单领给甲 4、乙 3，两个项目各自查到收到数量。"""
        entry, message, duplicated = batch_service.submit_application(
            _application("BAT-001", [("项目甲", 4), ("项目乙", 3)])
        )
        assert duplicated is False
        assert entry["status"] == "已全部发放"
        assert _line(entry, "项目甲")["已发数量"] == 4
        assert _line(entry, "项目乙")["已发数量"] == 3
        assert len(entry["回执"]) == 1
        assert entry["回执"][0]["本轮发放"] == 7

        view_a = batch_service.project_view("项目甲")
        view_b = batch_service.project_view("项目乙")
        assert view_a["累计收到数量"] == 4
        assert view_b["累计收到数量"] == 3
        assert view_a["待补发数量"] == 0
        assert view_b["待补发数量"] == 0

        # 库存只被扣一次 7 份。
        assert _stock()["已发数量"] == 7
        assert _stock()["可用数量"] == 2

    def test_conflicting_applications_never_oversell_stock(self):
        """两张申请份额冲突：成功行合计始终不超过 9，同一份可用量不被重复领走。"""
        first, _, _ = batch_service.submit_application(
            _application("BAT-101", [("项目甲", 4), ("项目乙", 3)])
        )
        assert first["status"] == "已全部发放"

        # 第二张又向乙报领 4 份，但此时只剩 2 份。
        second, _, _ = batch_service.submit_application(
            _application("BAT-102", [("项目乙", 4)])
        )
        line_b = _line(second, "项目乙")
        assert line_b["已发数量"] == 2
        assert line_b["未发数量"] == 2
        assert "库存不足" in line_b["未发原因"]
        assert second["status"] == "部分发放"

        # 全局成功行合计 = 7 + 2 = 9，没有超过初始库存。
        stock = _stock()
        assert stock["已发数量"] == 9
        assert stock["可用数量"] == 0
        assert stock["已发数量"] <= stock["库存数量"]

        success_total = sum(
            row["发放数量"] for row in store.rows(LEDGER_MODULE)
            if row["耗材名称"] == MATERIAL
        )
        assert success_total == 9

    def test_duplicate_submission_deducts_only_once(self):
        """模拟第一次回包中断后重送同一申请：甲的 4 份不能被扣第二次。"""
        first, _, duplicated_first = batch_service.submit_application(
            _application("BAT-201", [("项目甲", 4), ("项目乙", 3)])
        )
        issued_before = _stock()["已发数量"]
        ledger_before = len(store.rows(LEDGER_MODULE))
        assert issued_before == 7
        assert duplicated_first is False

        # 客户端没收到回包，原样重发同一申请编号与分项。
        again, message, duplicated = batch_service.submit_application(
            _application("BAT-201", [("项目甲", 4), ("项目乙", 3)])
        )
        assert duplicated is True
        assert again["id"] == first["id"]
        assert "未重复扣减" in message
        assert _stock()["已发数量"] == issued_before
        assert len(store.rows(LEDGER_MODULE)) == ledger_before
        # 原回执仍只有一轮，甲仍是 4 份，没有变成 8。
        assert len(again["回执"]) == 1
        assert _line(again, "项目甲")["已发数量"] == 4

    def test_same_number_with_different_content_is_rejected(self):
        batch_service.submit_application(
            _application("BAT-301", [("项目甲", 4)])
        )
        with pytest.raises(DomainError):
            batch_service.submit_application(
                _application("BAT-301", [("项目甲", 5)])
            )
        # 拒绝后库存维持首次发放结果。
        assert _stock()["已发数量"] == 4

    def test_project_view_shows_unissued_reason_and_quantity(self):
        """部分可办理时，按项目能查到成功项和未发原因、具体数量。"""
        batch_service.submit_application(
            _application("BAT-401", [("项目甲", 4), ("项目乙", 3)])
        )
        batch_service.submit_application(
            _application("BAT-402", [("项目乙", 4)])
        )
        view_b = batch_service.project_view("项目乙")
        assert view_b["累计收到数量"] == 5  # 3 + 2
        assert view_b["待补发数量"] == 2
        assert len(view_b["成功项"]) == 2
        unissued = view_b["未发项"]
        assert len(unissued) == 1
        assert unissued[0]["申请编号"] == "BAT-402"
        assert unissued[0]["未发数量"] == 2
        assert unissued[0]["未发原因"]

    def test_reissue_after_restock_keeps_original_receipt(self):
        """从乙项目查到未领数量，补货后补领；原回执保留已有分项，仅追加新轮次。"""
        batch_service.submit_application(
            _application("BAT-501", [("项目甲", 4), ("项目乙", 3)])
        )
        second, _, _ = batch_service.submit_application(
            _application("BAT-502", [("项目乙", 4)])
        )
        assert _line(second, "项目乙")["未发数量"] == 2
        original_receipt_count = len(second["回执"])
        assert original_receipt_count == 1

        # 无库存时补发被拒绝，未发分项继续保留。
        with pytest.raises(DomainError):
            batch_service.reissue_remaining(second["id"])
        assert _line(second, "项目乙")["未发数量"] == 2

        # 耗材方补货 5 份。
        stock_service.restock(
            {
                "耗材名称": MATERIAL,
                "增加数量": 5,
                "单位": "份",
                "负责人": "耗材管理员",
            }
        )
        assert _stock()["库存数量"] == 14
        assert _stock()["可用数量"] == 5

        updated, message = batch_service.reissue_remaining(second["id"])
        assert "补发完成" in message
        assert _line(updated, "项目乙")["已发数量"] == 4
        assert _line(updated, "项目乙")["未发数量"] == 0
        assert updated["status"] == "已全部发放"

        # 原回执保留，新增一轮补发回执。
        assert len(updated["回执"]) == 2
        assert updated["回执"][0]["本轮发放"] == 2
        assert updated["回执"][1]["轮次"] == 2
        assert updated["回执"][1]["本轮发放"] == 2

        # 乙项目最终收到 3（申请1）+ 4（申请2）= 7，没有未发项。
        view_b = batch_service.project_view("项目乙")
        assert view_b["累计收到数量"] == 7
        assert view_b["待补发数量"] == 0
        assert view_b["未发项"] == []

    def test_ledger_synced_per_successful_line(self):
        """发放结果按项目同步到领用台账，只记录成功行。"""
        batch_service.submit_application(
            _application("BAT-601", [("项目甲", 4), ("项目乙", 3)])
        )
        batch_service.submit_application(
            _application("BAT-602", [("项目乙", 4)])
        )
        rows = ledger_service.list_entries(项目名称="项目乙")
        assert [row["发放数量"] for row in rows] == [3, 2]
        assert all(row["签收状态"] == "待签收" for row in rows)
        # 完全未发放的行不会进台账。
        no_stock_view = batch_service.project_view("项目丙")
        assert no_stock_view["成功项"] == []

    def test_sign_by_same_receipt_id(self):
        """项目负责人据相同领用回执签收，同号回执分项一次签收。"""
        entry, _, _ = batch_service.submit_application(
            _application("BAT-701", [("项目甲", 4), ("项目乙", 3)])
        )
        receipt_no = entry["回执"][0]["回执编号"]
        rows, message = ledger_service.sign_receipt(receipt_no, "项目甲负责人")
        assert "已签收" in message
        assert len(rows) == 2
        assert all(row["签收状态"] == "已签收" for row in rows)

        # 重复签收幂等：同一签收人可重放，不同签收人拒绝。
        again, _ = ledger_service.sign_receipt(receipt_no, "项目甲负责人")
        assert all(row["签收状态"] == "已签收" for row in again)
        with pytest.raises(DomainError):
            ledger_service.sign_receipt(receipt_no, "其他人")

    def test_allocation_order_and_partial_first_line(self):
        """库存不足以覆盖首个分项时，先部分满足前序项目，后续项目登记未发原因。"""
        batch_service.submit_application(
            _application("BAT-801", [("项目甲", 5), ("项目乙", 5)])
        )
        entry = batch_service.list_entries(申请编号="BAT-801")[0]
        assert _line(entry, "项目甲")["已发数量"] == 5
        assert _line(entry, "项目乙")["已发数量"] == 4
        assert _line(entry, "项目乙")["未发数量"] == 1
        assert entry["status"] == "部分发放"
        assert _stock()["已发数量"] == 9

    def test_invalid_application_is_rejected(self):
        with pytest.raises(DomainError):
            batch_service.submit_application(
                {
                    "申请编号": "BAT-901",
                    "耗材名称": MATERIAL,
                    "领用日期": DATE,
                    "领用员": "领用员小王",
                    "分项": [{"项目名称": "项目甲", "申请数量": 0}],
                }
            )
        with pytest.raises(DomainError):
            batch_service.submit_application(
                {
                    "申请编号": "BAT-902",
                    "耗材名称": MATERIAL,
                    "领用日期": DATE,
                    "领用员": "领用员小王",
                    "分项": [
                        {"项目名称": "项目甲", "申请数量": 1},
                        {"项目名称": "项目甲", "申请数量": 2},
                    ],
                }
            )
        # 非法申请不产生任何库存占用。
        assert _stock()["已发数量"] == 0
        assert store.rows(BATCH_MODULE) == []

    def test_unknown_material_rejected_without_side_effect(self):
        payload = _application("BAT-903", [("项目甲", 1)])
        payload["耗材名称"] = "不存在的耗材"
        with pytest.raises(DomainError):
            batch_service.submit_application(payload)
        assert store.rows(BATCH_MODULE) == []

    def test_restock_creates_new_material(self):
        entry, message = stock_service.restock(
            {
                "耗材名称": "离心管",
                "耗材编码": "TUBE-15",
                "增加数量": 30,
                "单位": "个",
            }
        )
        assert entry["库存数量"] == 30
        assert entry["可用数量"] == 30
        assert "30" in message
        # 新耗材可以独立办理，不影响移液枪头库存。
        payload = _application("BAT-904", [("项目甲", 10)])
        payload["耗材名称"] = "离心管"
        entry_b, _, _ = batch_service.submit_application(payload)
        assert entry_b["status"] == "已全部发放"
        assert _stock()["可用数量"] == 9  # 移液枪头未被动用

    def test_reissue_fully_fulfilled_application_rejected(self):
        entry, _, _ = batch_service.submit_application(
            _application("BAT-1001", [("项目甲", 2)])
        )
        with pytest.raises(DomainError):
            batch_service.reissue_remaining(entry["id"])

    def test_global_invariant_under_conflicts(self):
        """冲突场景下，任意时点成功行合计都不超过 9。"""
        batch_service.submit_application(
            _application("BAT-1101", [("项目甲", 6), ("项目乙", 6)])
        )
        batch_service.submit_application(
            _application("BAT-1102", [("项目甲", 3), ("项目乙", 3)])
        )
        stock = _stock()
        issued = sum(
            line["已发数量"]
            for app in store.rows(BATCH_MODULE)
            for line in app["分项"]
        )
        assert issued == stock["已发数量"] == 9
        assert stock["可用数量"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
