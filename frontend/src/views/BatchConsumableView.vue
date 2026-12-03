<template>
  <section class="page" data-module="consumable-batch">
    <header class="page-head">
      <div>
        <h2>耗材批量领用（按项目分配）</h2>
        <p class="page-desc">
          一个申请同时处理多个项目各自的领用数量；同一份可用量不会被重复领走，
          发放结果自动同步到各项目领用台账，未发分项可凭原申请继续补发。
        </p>
      </div>
    </header>

    <nav class="tabs">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        type="button"
        class="tab"
        :class="{ active: activeTab === tab.key }"
        :data-testid="`tab-${tab.key}`"
        @click="activeTab = tab.key"
      >
        {{ tab.label }}
      </button>
    </nav>

    <p v-if="message.text" :class="['notice', message.kind]" data-testid="notice" role="status">
      {{ message.text }}
    </p>

    <!-- 一、库存与补货 -->
    <div v-if="activeTab === 'stock'" class="panel">
      <h3>耗材库存</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>耗材名称</th><th>耗材编码</th><th>单位</th><th>库存数量</th><th>已发数量</th><th>可用数量</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in stockRows" :key="row.id" data-testid="stock-row">
            <td>{{ row.耗材名称 }}</td>
            <td>{{ row.耗材编码 || '—' }}</td>
            <td>{{ row.单位 }}</td>
            <td>{{ row.库存数量 }}</td>
            <td>{{ row.已发数量 }}</td>
            <td :class="{ warn: row.可用数量 === 0 }">{{ row.可用数量 }}</td>
          </tr>
          <tr v-if="!stockRows.length"><td colspan="6" class="empty-state">暂无库存记录</td></tr>
        </tbody>
      </table></div>

      <form class="inline-form" @submit.prevent="doRestock">
        <h3>耗材补货 / 登记新耗材</h3>
        <label class="create-field"><span>耗材名称</span>
          <input v-model="restockForm.耗材名称" data-testid="restock-name" required />
        </label>
        <label class="create-field"><span>增加数量</span>
          <input v-model.number="restockForm.增加数量" data-testid="restock-qty" type="number" min="1" required />
        </label>
        <label class="create-field"><span>单位</span>
          <input v-model="restockForm.单位" data-testid="restock-unit" />
        </label>
        <button class="btn primary" type="submit" data-testid="restock-submit">确认补货</button>
      </form>
    </div>

    <!-- 二、批量申请 -->
    <div v-if="activeTab === 'apply'" class="panel">
      <form class="apply-form" @submit.prevent="doSubmit">
        <h3>新建批量领用申请</h3>
        <div class="form-grid">
          <label class="create-field"><span>申请编号</span>
            <input v-model="applyForm.申请编号" data-testid="apply-no" required />
          </label>
          <label class="create-field"><span>耗材名称</span>
            <select v-model="applyForm.耗材名称" data-testid="apply-material" required>
              <option v-for="row in stockRows" :key="row.id" :value="row.耗材名称">
                {{ row.耗材名称 }}（可用 {{ row.可用数量 }}{{ row.单位 }}）
              </option>
            </select>
          </label>
          <label class="create-field"><span>领用日期</span>
            <input v-model="applyForm.领用日期" data-testid="apply-date" type="date" required />
          </label>
          <label class="create-field"><span>领用员</span>
            <input v-model="applyForm.领用员" data-testid="apply-user" required />
          </label>
        </div>

        <div class="lines-head">
          <h4>按项目分配分项</h4>
          <button class="btn" type="button" data-testid="add-line" @click="addLine">增加项目分项</button>
        </div>
        <div class="table-scroll"><table class="data-table">
          <thead><tr><th>项目名称</th><th>申请数量</th><th>项目负责人（选填）</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="(line, index) in applyForm.分项" :key="index" data-testid="apply-line">
              <td><input v-model="line.项目名称" data-testid="line-project" required /></td>
              <td><input v-model.number="line.申请数量" data-testid="line-qty" type="number" min="1" required /></td>
              <td><input v-model="line.负责人" data-testid="line-owner" /></td>
              <td>
                <button class="link" type="button" :disabled="applyForm.分项.length <= 1" @click="removeLine(index)">
                  移除
                </button>
              </td>
            </tr>
          </tbody>
        </table></div>
        <p class="hint">申请合计 {{ applyTotal }} 份；提交后立即按分项顺序占用库存，部分可办理时未发数量保留在原申请上。</p>
        <button class="btn primary" type="submit" data-testid="apply-submit">提交批量申请</button>
      </form>

      <form class="filter-bar" @submit.prevent="reloadApplications">
        <label class="filter-item"><span>按项目过滤</span>
          <input v-model="appFilter.项目名称" data-testid="filter-project" placeholder="如：项目乙" />
        </label>
        <label class="filter-item"><span>状态</span>
          <select v-model="appFilter.status" data-testid="filter-status">
            <option value="">全部</option>
            <option>待办理</option>
            <option>部分发放</option>
            <option>已全部发放</option>
            <option>已关闭</option>
          </select>
        </label>
        <button class="btn" type="submit" data-testid="app-query">查询</button>
      </form>

      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>申请编号</th><th>耗材</th><th>分项（申请/已发/未发）</th><th>状态</th><th>回执</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="app in applications" :key="app.id" data-testid="app-row">
            <td>{{ app.申请编号 }}</td>
            <td>{{ app.耗材名称 }}</td>
            <td>
              <div v-for="line in app.分项" :key="line.项目名称" class="line-cell">
                {{ line.项目名称 }}：{{ line.申请数量 }} /
                <strong>{{ line.已发数量 }}</strong> /
                <span :class="{ warn: line.未发数量 > 0 }">{{ line.未发数量 }}</span>
                <em v-if="line.未发原因" class="reason">（{{ line.未发原因 }}）</em>
              </div>
            </td>
            <td>{{ app.status }}</td>
            <td>
              <button class="link" type="button" @click="toggleReceipt(app.id)">
                {{ expanded.has(app.id) ? '收起回执' : `查看回执(${app.回执.length})` }}
              </button>
            </td>
            <td>
              <button
                v-if="app.pending"
                class="btn"
                type="button"
                :data-testid="`reissue-${app.id}`"
                @click="doReissue(app.id)"
              >
                补发未发分项
              </button>
              <span v-else class="hint">已办结</span>
            </td>
          </tr>
          <tr v-if="!applications.length"><td colspan="6" class="empty-state">暂无批量申请</td></tr>
        </tbody>
      </table></div>

      <div v-for="app in expandedApplications" :key="`receipt-${app.id}`" class="receipt-box" data-testid="receipt-box">
        <h4>{{ app.申请编号 }} 的逐轮回执（共 {{ app.回执.length }} 轮，原回执始终保留）</h4>
        <article v-for="receipt in app.回执" :key="receipt.回执编号" class="receipt-card">
          <header>
            <strong>{{ receipt.回执编号 }}</strong>
            <span>{{ receipt.办理类型 }} · {{ receipt.办理时间 }}</span>
          </header>
          <p class="hint">
            本轮发放 {{ receipt.本轮发放 }} / 累计发放 {{ receipt.累计发放 }} /
            累计未发 {{ receipt.累计未发 }}；办理前可用 {{ receipt.办理前可用库存 }}，
            办理后可用 {{ receipt.办理后可用库存 }}
          </p>
          <table class="data-table">
            <thead><tr><th>项目</th><th>申请</th><th>本轮发放</th><th>累计已发</th><th>未发</th><th>办理结果</th></tr></thead>
            <tbody>
              <tr v-for="line in receipt.分项回执" :key="line.项目名称">
                <td>{{ line.项目名称 }}</td>
                <td>{{ line.申请数量 }}</td>
                <td>{{ line.本轮发放 }}</td>
                <td>{{ line.累计已发 }}</td>
                <td :class="{ warn: line.未发数量 > 0 }">{{ line.未发数量 }}</td>
                <td>{{ line.办理结果 }}</td>
              </tr>
            </tbody>
          </table>
        </article>
      </div>
    </div>

    <!-- 三、按项目查询 -->
    <div v-if="activeTab === 'project'" class="panel">
      <form class="filter-bar" @submit.prevent="doProjectQuery">
        <label class="filter-item"><span>项目名称</span>
          <input v-model="projectQuery" data-testid="project-query-input" placeholder="如：项目乙" required />
        </label>
        <button class="btn primary" type="submit" data-testid="project-query">查询项目领用情况</button>
      </form>

      <template v-if="projectView">
        <div class="stat-row">
          <article class="stat-card">
            <span class="stat-label">累计收到数量</span>
            <strong class="stat-value">{{ projectView.累计收到数量 }}</strong>
          </article>
          <article class="stat-card">
            <span class="stat-label">待补发数量</span>
            <strong class="stat-value" :class="{ warn: projectView.待补发数量 > 0 }">
              {{ projectView.待补发数量 }}
            </strong>
          </article>
        </div>

        <h3>成功项（已同步领用台账）</h3>
        <div class="table-scroll"><table class="data-table">
          <thead><tr><th>回执编号</th><th>申请编号</th><th>耗材</th><th>发放数量</th><th>轮次</th><th>签收状态</th><th>签收人</th></tr></thead>
          <tbody>
            <tr v-for="row in projectView.成功项" :key="row.id" data-testid="project-success-row">
              <td>{{ row.回执编号 }}</td>
              <td>{{ row.申请编号 }}</td>
              <td>{{ row.耗材名称 }}</td>
              <td>{{ row.发放数量 }}</td>
              <td>第{{ row.轮次 }}轮</td>
              <td>{{ row.签收状态 }}</td>
              <td>{{ row.签收人 || '—' }}</td>
            </tr>
            <tr v-if="!projectView.成功项.length"><td colspan="7" class="empty-state">该项目暂无成功发放记录</td></tr>
          </tbody>
        </table></div>

        <h3>未发项与原因</h3>
        <div class="table-scroll"><table class="data-table">
          <thead><tr><th>申请编号</th><th>耗材</th><th>申请数量</th><th>已发数量</th><th>未发数量</th><th>未发原因</th></tr></thead>
          <tbody>
            <tr v-for="row in projectView.未发项" :key="row.申请编号" data-testid="project-unissued-row">
              <td>{{ row.申请编号 }}</td>
              <td>{{ row.耗材名称 }}</td>
              <td>{{ row.申请数量 }}</td>
              <td>{{ row.已发数量 }}</td>
              <td class="warn">{{ row.未发数量 }}</td>
              <td>{{ row.未发原因 }}</td>
            </tr>
            <tr v-if="!projectView.未发项.length"><td colspan="6" class="empty-state">该项目没有待补发分项</td></tr>
          </tbody>
        </table></div>
      </template>
    </div>

    <!-- 四、项目领用台账与签收 -->
    <div v-if="activeTab === 'ledger'" class="panel">
      <form class="filter-bar" @submit.prevent="reloadLedger">
        <label class="filter-item"><span>项目名称</span>
          <input v-model="ledgerFilter.项目名称" data-testid="ledger-filter-project" />
        </label>
        <label class="filter-item"><span>回执编号</span>
          <input v-model="ledgerFilter.回执编号" data-testid="ledger-filter-receipt" />
        </label>
        <label class="filter-item"><span>签收状态</span>
          <select v-model="ledgerFilter.签收状态" data-testid="ledger-filter-status">
            <option value="">全部</option>
            <option>待签收</option>
            <option>已签收</option>
          </select>
        </label>
        <button class="btn" type="submit" data-testid="ledger-query">查询</button>
      </form>

      <form class="inline-form" @submit.prevent="doSign">
        <h3>按领用回执签收</h3>
        <p class="hint">同一回执编号下的所有项目分项一次性签收；重复签收需为同一负责人。</p>
        <label class="create-field"><span>回执编号</span>
          <input v-model="signForm.回执编号" data-testid="sign-receipt" required />
        </label>
        <label class="create-field"><span>签收人（项目负责人）</span>
          <input v-model="signForm.签收人" data-testid="sign-user" required />
        </label>
        <button class="btn primary" type="submit" data-testid="sign-submit">确认签收</button>
      </form>

      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>回执编号</th><th>申请编号</th><th>耗材</th><th>项目</th><th>发放数量</th><th>轮次</th><th>签收状态</th><th>签收人</th><th>签收时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in ledgerRows" :key="row.id" data-testid="ledger-row">
            <td>{{ row.回执编号 }}</td>
            <td>{{ row.申请编号 }}</td>
            <td>{{ row.耗材名称 }}</td>
            <td>{{ row.项目名称 }}</td>
            <td>{{ row.发放数量 }}</td>
            <td>第{{ row.轮次 }}轮</td>
            <td>{{ row.签收状态 }}</td>
            <td>{{ row.签收人 || '—' }}</td>
            <td>{{ row.签收时间 || '—' }}</td>
          </tr>
          <tr v-if="!ledgerRows.length"><td colspan="9" class="empty-state">暂无台账记录</td></tr>
        </tbody>
      </table></div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  fetchProjectView,
  getApplication,
  listApplications,
  listLedger,
  listStock,
  reissue,
  restock,
  signReceipt,
  submitApplication,
} from '@/api/batch-consumable'
import type {
  AllocationInput,
  ApplicationPayload,
  BatchApplication,
  LedgerRow,
  ProjectView,
  StockRow,
} from '@/data/batch-types'

const tabs = [
  { key: 'stock', label: '库存与补货' },
  { key: 'apply', label: '批量申请' },
  { key: 'project', label: '项目查询' },
  { key: 'ledger', label: '领用台账/签收' },
] as const
const activeTab = ref<(typeof tabs)[number]['key']>('apply')

const message = reactive({ text: '', kind: 'ok' })
function flash(text: string, kind: 'ok' | 'error' = 'ok') {
  message.text = text
  message.kind = kind
}

function today(): string {
  return new Date().toISOString().slice(0, 10)
}

function suggestedNo(): string {
  const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '')
  return `BAT-${stamp}-${Math.floor(Math.random() * 900 + 100)}`
}

// ------------------------------------------------------------- 库存
const stockRows = ref<StockRow[]>([])
const restockForm = reactive({ 耗材名称: '', 增加数量: 1, 单位: '份' })

async function reloadStock() {
  stockRows.value = await listStock()
}

async function doRestock() {
  try {
    const result = await restock({ ...restockForm })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    restockForm.耗材名称 = ''
    restockForm.增加数量 = 1
    await reloadStock()
  } catch (error) {
    flash(error instanceof Error ? error.message : '补货失败', 'error')
  }
}

// ------------------------------------------------------------- 批量申请
const applyForm = reactive<ApplicationPayload>({
  申请编号: suggestedNo(),
  耗材名称: '',
  领用日期: today(),
  领用员: '',
  分项: [{ 项目名称: '', 申请数量: 1 }],
  附注: '',
})

const applications = ref<BatchApplication[]>([])
const appFilter = reactive({ 项目名称: '', status: '' })
const expanded = ref<Set<number>>(new Set())

const applyTotal = computed(() =>
  applyForm.分项.reduce((sum, line) => sum + (Number(line.申请数量) || 0), 0),
)

const expandedApplications = computed(() =>
  applications.value.filter((app) => expanded.value.has(app.id)),
)

function addLine() {
  applyForm.分项.push({ 项目名称: '', 申请数量: 1 })
}

function removeLine(index: number) {
  applyForm.分项.splice(index, 1)
}

function resetApplyForm() {
  applyForm.申请编号 = suggestedNo()
  applyForm.领用日期 = today()
  applyForm.领用员 = ''
  applyForm.分项 = [{ 项目名称: '', 申请数量: 1 }]
}

async function doSubmit() {
  try {
    const lines: AllocationInput[] = applyForm.分项.map((line) => ({
      项目名称: line.项目名称.trim(),
      申请数量: Number(line.申请数量),
      负责人: line.负责人?.trim() || '',
    }))
    const result = await submitApplication({
      申请编号: applyForm.申请编号.trim(),
      耗材名称: applyForm.耗材名称,
      领用日期: applyForm.领用日期,
      领用员: applyForm.领用员.trim(),
      分项: lines,
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.duplicated ? `${result.message}（幂等重放，未二次扣减）` : result.message)
    resetApplyForm()
    await Promise.all([reloadApplications(), reloadStock()])
  } catch (error) {
    flash(error instanceof Error ? error.message : '提交失败', 'error')
  }
}

async function reloadApplications() {
  applications.value = await listApplications({
    项目名称: appFilter.项目名称 || undefined,
    status: appFilter.status || undefined,
  })
}

async function toggleReceipt(id: number) {
  const next = new Set(expanded.value)
  if (next.has(id)) {
    next.delete(id)
  } else {
    next.add(id)
    // 展开时拉一次最新详情，确保补发后的新轮次回执可见。
    const fresh = await getApplication(id)
    const index = applications.value.findIndex((app) => app.id === id)
    if (index >= 0) applications.value[index] = fresh
  }
  expanded.value = next
}

async function doReissue(id: number) {
  try {
    const result = await reissue(id)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await Promise.all([reloadApplications(), reloadStock()])
    expanded.value = new Set([...expanded.value, id])
  } catch (error) {
    flash(error instanceof Error ? error.message : '补发失败', 'error')
  }
}

// ------------------------------------------------------------- 项目查询
const projectQuery = ref('')
const projectView = ref<ProjectView | null>(null)

async function doProjectQuery() {
  try {
    projectView.value = await fetchProjectView(projectQuery.value.trim())
  } catch (error) {
    projectView.value = null
    flash(error instanceof Error ? error.message : '项目查询失败', 'error')
  }
}

// ------------------------------------------------------------- 台账与签收
const ledgerRows = ref<LedgerRow[]>([])
const ledgerFilter = reactive({ 项目名称: '', 回执编号: '', 签收状态: '' })
const signForm = reactive({ 回执编号: '', 签收人: '' })

async function reloadLedger() {
  ledgerRows.value = await listLedger({
    项目名称: ledgerFilter.项目名称 || undefined,
    回执编号: ledgerFilter.回执编号 || undefined,
    签收状态: ledgerFilter.签收状态 || undefined,
  })
}

async function doSign() {
  try {
    const result = await signReceipt(signForm.回执编号.trim(), signForm.签收人.trim())
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    signForm.回执编号 = ''
    signForm.签收人 = ''
    await reloadLedger()
  } catch (error) {
    flash(error instanceof Error ? error.message : '签收失败', 'error')
  }
}

onMounted(async () => {
  try {
    await reloadStock()
    applyForm.耗材名称 = stockRows.value[0]?.耗材名称 ?? ''
    await Promise.all([reloadApplications(), reloadLedger()])
  } catch (error) {
    flash(error instanceof Error ? error.message : '数据加载失败', 'error')
  }
})
</script>

<style scoped>
.tabs { display: flex; gap: 8px; margin: 12px 0; }
.tab { border: 1px solid var(--border); background: #fff; border-radius: 6px 6px 0 0; padding: 8px 16px; cursor: pointer; font-size: 13px; }
.tab.active { background: var(--brand); color: #fff; border-color: var(--brand); }
.panel { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-bottom: 16px; }
.panel h3 { margin: 16px 0 8px; font-size: 15px; }
.panel h3:first-child { margin-top: 0; }
.inline-form, .apply-form { border-top: 1px dashed var(--border); margin-top: 16px; padding-top: 12px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 16px; }
.lines-head { display: flex; justify-content: space-between; align-items: center; margin: 12px 0 6px; }
.line-cell { font-size: 12px; line-height: 1.7; }
.reason { color: var(--muted); font-style: normal; }
.notice { padding: 8px 12px; border-radius: 6px; font-size: 13px; }
.notice.ok { background: #ecfdf3; color: #027a48; border: 1px solid #abefc6; }
.notice.error { background: #fef3f2; color: #b42318; border: 1px solid #fda29b; }
.hint { color: var(--muted); font-size: 12px; }
.warn { color: #b42318; font-weight: 600; }
.receipt-box { margin-top: 12px; display: grid; gap: 10px; }
.receipt-card { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: #fafbfc; }
.receipt-card header { display: flex; justify-content: space-between; margin-bottom: 6px; font-size: 13px; }
select, .apply-form input, .inline-form input { border: 1px solid var(--border); border-radius: 6px; padding: 8px; min-width: 160px; }
</style>
