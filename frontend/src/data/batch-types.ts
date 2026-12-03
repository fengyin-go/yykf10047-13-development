/** 按项目分配的批量领用相关类型。 */

export type AllocationInput = {
  项目名称: string
  申请数量: number
  负责人?: string
}

export type ApplicationPayload = {
  申请编号: string
  耗材名称: string
  领用日期: string
  领用员: string
  分项: AllocationInput[]
  附注?: string
}

export type ApplicationLine = {
  项目名称: string
  申请数量: number
  已发数量: number
  未发数量: number
  未发原因: string
  负责人?: string
}

export type ReceiptLine = {
  项目名称: string
  申请数量: number
  本轮发放: number
  累计已发: number
  未发数量: number
  办理结果: string
}

export type Receipt = {
  回执编号: string
  轮次: number
  办理类型: string
  办理时间: string
  耗材名称: string
  申请合计: number
  本轮发放: number
  累计发放: number
  累计未发: number
  办理前可用库存: number
  办理后可用库存: number
  分项回执: ReceiptLine[]
}

export type BatchApplication = {
  id: number
  申请编号: string
  耗材名称: string
  领用日期: string
  领用员: string
  附注?: string
  分项: ApplicationLine[]
  回执: Receipt[]
  status: string
  pending: boolean
  abnormal: boolean
  创建时间: string
  更新时间: string
}

export type StockRow = {
  id: number
  耗材名称: string
  耗材编码: string
  单位: string
  库存数量: number
  已发数量: number
  可用数量: number
  负责人?: string
  附注?: string
}

export type LedgerRow = {
  id: number
  回执编号: string
  申请编号: string
  耗材名称: string
  项目名称: string
  发放数量: number
  领用日期: string
  领用员: string
  负责人: string
  轮次: number
  签收状态: string
  签收人: string
  签收时间: string
  入账时间: string
}

export type ProjectView = {
  项目名称: string
  累计收到数量: number
  待补发数量: number
  成功项: LedgerRow[]
  未发项: {
    申请编号: string
    耗材名称: string
    申请数量: number
    已发数量: number
    未发数量: number
    未发原因: string
  }[]
}

export type BatchActionResult = {
  ok: boolean
  message: string
  entry?: BatchApplication | StockRow | { 回执编号: string; 分项: LedgerRow[] }
  duplicated?: boolean
}
