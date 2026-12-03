"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import consumable_batch, resource

# 批量领用的固定路径必须先注册，否则会被通用 /api/{module} 动态路径抢先匹配。
ROUTERS = [consumable_batch, resource]
