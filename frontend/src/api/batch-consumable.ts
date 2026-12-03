import { request } from './client'
import type {
  ApplicationPayload,
  BatchActionResult,
  BatchApplication,
  LedgerRow,
  ProjectView,
  StockRow,
} from '@/data/batch-types'

const BASE = '/api/consumable-batch'

async function asJson<T>(response: Response): Promise<T> {
  if (!response.ok) throw new Error('接口请求失败')
  return (await response.json()) as T
}

export async function listStock(耗材名称 = ''): Promise<StockRow[]> {
  const query = new URLSearchParams()
  if (耗材名称) query.set('耗材名称', 耗材名称)
  const response = await request(`${BASE}/stock?${query}`)
  const body = await asJson<{ items: StockRow[] }>(response)
  return body.items
}

export async function restock(values: {
  耗材名称: string
  增加数量: number
  单位?: string
  耗材编码?: string
}): Promise<BatchActionResult> {
  const response = await request(`${BASE}/stock`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await asJson<BatchActionResult>(response)
}

export async function listApplications(filters: {
  申请编号?: string
  耗材名称?: string
  项目名称?: string
  status?: string
} = {}): Promise<BatchApplication[]> {
  const query = new URLSearchParams()
  Object.entries(filters).forEach(([key, value]) => {
    if (value) query.set(key, value)
  })
  const response = await request(`${BASE}/applications?${query}`)
  const body = await asJson<{ items: BatchApplication[] }>(response)
  return body.items
}

export async function getApplication(id: number): Promise<BatchApplication> {
  const response = await request(`${BASE}/applications/${id}`)
  const body = await asJson<{ ok: boolean; entry: BatchApplication; message?: string }>(response)
  if (!body.ok) throw new Error(body.message ?? '申请不存在')
  return body.entry
}

export async function submitApplication(payload: ApplicationPayload): Promise<BatchActionResult> {
  const response = await request(`${BASE}/applications`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await asJson<BatchActionResult>(response)
}

export async function reissue(id: number): Promise<BatchActionResult> {
  const response = await request(`${BASE}/applications/${id}/reissue`, { method: 'POST' })
  return await asJson<BatchActionResult>(response)
}

export async function fetchProjectView(项目名称: string): Promise<ProjectView> {
  const query = new URLSearchParams({ 项目名称 })
  const response = await request(`${BASE}/projects?${query}`)
  const body = await asJson<ProjectView & { ok: boolean; message?: string }>(response)
  if (body.ok === false) throw new Error(body.message ?? '项目查询失败')
  return body
}

export async function listLedger(filters: {
  项目名称?: string
  回执编号?: string
  耗材名称?: string
  签收状态?: string
} = {}): Promise<LedgerRow[]> {
  const query = new URLSearchParams()
  Object.entries(filters).forEach(([key, value]) => {
    if (value) query.set(key, value)
  })
  const response = await request(`${BASE}/project-ledger?${query}`)
  const body = await asJson<{ items: LedgerRow[] }>(response)
  return body.items
}

export async function signReceipt(回执编号: string, 签收人: string): Promise<BatchActionResult> {
  const response = await request(`${BASE}/project-ledger/sign`, {
    method: 'POST',
    body: JSON.stringify({ 回执编号, 签收人 }),
  })
  return await asJson<BatchActionResult>(response)
}
