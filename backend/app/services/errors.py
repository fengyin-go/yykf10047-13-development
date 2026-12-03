"""领域异常：服务层用它表达可预期的业务拒绝，路由层转成 ok=False 的回执。"""
from __future__ import annotations


class DomainError(Exception):
    """请求在业务上不成立（状态不符、数量不足、签收人不一致等）。"""
