"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None
    duplicated: bool = False


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class BatchAllocationLine(BaseModel):
    """批量领用申请中的单个项目分项。"""

    项目名称: str
    申请数量: int = Field(ge=1)
    负责人: str | None = None


class BatchApplicationPayload(BaseModel):
    """一个申请同时处理多个项目对同一耗材各自的领用数量。"""

    申请编号: str
    耗材名称: str
    领用日期: str
    领用员: str
    分项: list[BatchAllocationLine] = Field(min_length=1)
    附注: str | None = None


class RestockPayload(BaseModel):
    """耗材方登记/补充库存。"""

    耗材名称: str
    耗材编码: str | None = None
    单位: str = "份"
    增加数量: int = Field(ge=1)
    负责人: str | None = None
    附注: str | None = None


class SignReceiptPayload(BaseModel):
    """项目负责人按领用回执签收。"""

    回执编号: str
    签收人: str
