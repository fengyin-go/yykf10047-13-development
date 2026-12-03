"""按项目分配的批量领用专用接口。

与通用资源路由分开承载：批量提交、补发、按项目查询和回执签收需要跨模块事务，
领域服务已在同一条 BEGIN IMMEDIATE 内完成库存扣减、回执追加与台账同步。
路由顺序上本路由必须先于通用资源路由注册，避免被 /api/{module} 动态路径抢占。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.schemas import (
    ActionResult,
    BatchApplicationPayload,
    RestockPayload,
    SignReceiptPayload,
)
from app.services.consumable_batch import batch_service
from app.services.consumable_stock import stock_service
from app.services.errors import DomainError
from app.services.project_ledger import ledger_service

router = APIRouter(prefix="/api/consumable-batch", tags=["耗材批量领用"])


@router.get("/stock", response_model=None)
def list_stock(耗材名称: str | None = Query(default=None)) -> dict[str, Any]:
    """查询耗材库存与当前可用量。"""
    items = stock_service.list_entries(耗材名称)
    return {"ok": True, "items": items, "total": len(items)}


@router.post("/stock", response_model=ActionResult)
def restock(payload: RestockPayload) -> ActionResult:
    """耗材方登记新耗材或对现有耗材补货，补货后可办理未发分项的补发。"""
    try:
        entry, message = stock_service.restock(payload.model_dump())
    except (DomainError, ValueError) as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(ok=True, message=message, entry=entry)


@router.get("/applications", response_model=None)
def list_applications(
    耗材名称: str | None = Query(default=None),
    申请编号: str | None = Query(default=None),
    项目名称: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict[str, Any]:
    """批量领用申请列表，可按耗材、申请编号、项目、状态过滤。"""
    items = batch_service.list_entries(
        耗材名称=耗材名称, 申请编号=申请编号, 项目名称=项目名称, status=status
    )
    return {"ok": True, "items": items, "total": len(items)}


@router.post("/applications", response_model=ActionResult)
def submit_application(payload: BatchApplicationPayload) -> ActionResult:
    """提交一个按项目分配的批量领用申请并立即办理发放（同号申请幂等）。"""
    try:
        entry, message, duplicated = batch_service.submit_application(
            payload.model_dump()
        )
    except DomainError as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(ok=True, message=message, entry=entry, duplicated=duplicated)


@router.get("/applications/{entry_id}", response_model=None)
def get_application(entry_id: int) -> dict[str, Any]:
    """查看单张批量申请及其全部逐轮回执。"""
    entry = batch_service.get_entry(entry_id)
    if entry is None:
        return {"ok": False, "message": f"批量领用申请 {entry_id} 不存在或已归档"}
    return {"ok": True, "entry": entry}


@router.post("/applications/{entry_id}/reissue", response_model=ActionResult)
def reissue(entry_id: int) -> ActionResult:
    """对原申请的未发分项继续办理（补发），原回执分项保留并追加新一轮回执。"""
    try:
        entry, message = batch_service.reissue_remaining(entry_id)
    except DomainError as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(ok=True, message=message, entry=entry)


@router.get("/projects", response_model=None)
def project_view(项目名称: str = Query(...)) -> dict[str, Any]:
    """按项目查询成功项（台账明细）与未发数量、未发原因。"""
    try:
        view = batch_service.project_view(项目名称)
    except DomainError as exc:
        return {"ok": False, "message": str(exc)}
    return {"ok": True, **view}


@router.get("/project-ledger", response_model=None)
def list_ledger(
    项目名称: str | None = Query(default=None),
    回执编号: str | None = Query(default=None),
    耗材名称: str | None = Query(default=None),
    签收状态: str | None = Query(default=None),
) -> dict[str, Any]:
    """项目领用台账：耗材方发放结果按项目同步落账。"""
    items = ledger_service.list_entries(
        项目名称=项目名称,
        回执编号=回执编号,
        耗材名称=耗材名称,
        签收状态=签收状态,
    )
    return {"ok": True, "items": items, "total": len(items)}


@router.post("/project-ledger/sign", response_model=ActionResult)
def sign_ledger(payload: SignReceiptPayload) -> ActionResult:
    """项目负责人据相同的领用回执签收同号回执下的所有项目分项。"""
    try:
        rows, message = ledger_service.sign_receipt(
            payload.回执编号, payload.签收人
        )
    except DomainError as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(ok=True, message=message, entry={"回执编号": payload.回执编号, "分项": rows})
