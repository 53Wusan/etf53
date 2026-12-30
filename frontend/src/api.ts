export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const staticDesk = import.meta.env.VITE_STATIC_DESK === 'true'
const snapshotTtlMs = 5 * 60 * 1000
const snapshots = new Map<string, { loadedAt: number; request: Promise<Record<string, unknown>> }>()
function staticSnapshot(file: string): Promise<Record<string, unknown>> {
  const saved = snapshots.get(file)
  if (!saved || Date.now() - saved.loadedAt >= snapshotTtlMs) {
    const request = fetch(`${import.meta.env.BASE_URL}data/${file}`, { cache: 'no-cache' }).then(async response => {
      if (!response.ok) throw new ApiError(response.status, '每日快照暂未就绪')
      return response.json() as Promise<Record<string, unknown>>
    }).catch(error => { snapshots.delete(file); throw error })
    snapshots.set(file, { loadedAt: Date.now(), request })
  }
  return snapshots.get(file)!.request
}

export function invalidateStaticSnapshots() { snapshots.clear() }

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (staticDesk) {
    if (path === '/auth/me') return {} as T
    if (init?.method && init.method !== 'GET') throw new ApiError(405, '每日数据由自动任务更新')
    const url = new URL(path, 'https://desk.invalid')
    let file: string | undefined
    if (url.pathname === '/trials') file = 'trials.json'
    if (url.pathname === '/account') file = 'account.json'
    if (url.pathname === '/market/brief') file = 'market-brief.json'
    if (url.pathname === '/account/observation') file = 'account-observation.json'
    if (url.pathname === '/execution/catalog') file = `catalog-${url.searchParams.get('profile') || 'rank2'}.json`
    else if (url.pathname.startsWith('/execution/history/')) file = `history-${url.pathname.split('/').pop()}.json`
    else if (url.pathname === '/desk/strategies') file = 'strategies.json'
    else if (url.pathname.startsWith('/desk/strategies/')) file = `strategy-${url.pathname.split('/').pop()}.json`
    else if (url.pathname.startsWith('/desk/observation/')) file = `observation-${url.pathname.split('/').pop()}.json`
    if (!file) throw new ApiError(404, '该账户功能未在公开页面提供')
    const value = structuredClone(await staticSnapshot(file))
    if (url.pathname === '/execution/catalog' && value.valid_until && Date.now() > Date.parse(String(value.valid_until))) {
      value.stale = true
      value.next_open_plan = null
      value.last_completed_session = '等待自动更新'
    }
    if (url.pathname === '/execution/catalog' && url.searchParams.get('profile') === 'rank2') {
      const account = await staticSnapshot('account.json') as { primary?:string; next_open_plan: { signal_date: string; next_open_date: string; actions: unknown[] } | null; buy_budget_usd: number; positions: Record<string, unknown>; cash_usd: number; data_date: string }
      const open = Date.parse(String(value.open_at))
      const plan = account.next_open_plan
      const review = account.primary==='X125' ? null : await staticSnapshot('account-observation.json').catch(() => null)
      if (review?.data_date === account.data_date && Array.isArray(review.curve)) {
        value.peak = Math.max(Number(review.initial_usd), ...review.curve.map(p => p.equity_usd))
        value.updated_at = (review.run as {captured_at_utc?: string})?.captured_at_utc
      }
      value.paper = account
      if (account.data_date !== value.cutoff || value.partial_update || !Number.isFinite(open)
          || Date.now() >= open || !plan || plan.signal_date !== value.cutoff
          || plan.next_open_date !== String(value.open_at).slice(0,10) || !Array.isArray(plan.actions)
          || (account.primary!=='X125' && !(account.buy_budget_usd > 0))) {
        value.pause = account.data_date !== value.cutoff ? '账户与行情日期不同'
          : Date.now() >= open ? '计划对应的开盘时间已过' : '计划或时间信息缺失'
        value.stale = true
        value.next_open_plan = null
      }
      if (url.searchParams.get('profile') === 'rank2') {
        if (!value.stale) value.next_open_plan = account.next_open_plan
        value.buy_budget_usd = account.buy_budget_usd
        value.simulation_account = { cash_hkd: account.cash_usd * 7.8, position_count: Object.keys(account.positions).length }
        value.items = (value.items as Array<Record<string, unknown>>).map(item => ({ ...item, position: account.positions[String(item.symbol)] || null }))
      }
    }
    if (url.pathname.startsWith('/execution/history/')) {
      const limit = Number(url.searchParams.get('limit') || 600)
      if (limit > 0) value.points = (value.points as unknown[]).slice(-limit)
    }
    return value as T
  }
  const headers = init?.body instanceof FormData
    ? init.headers
    : { 'Content-Type': 'application/json', ...(init?.headers || {}) }
  const response = await fetch(`/api${path}`, {
    credentials: 'include',
    headers,
    ...init,
  })
  if (!response.ok) {
    let message = `请求失败 (${response.status})`
    try {
      const body = await response.json()
      message = typeof body.detail === 'string' ? body.detail : body.detail?.message || message
    } catch {
      // Keep the HTTP fallback message.
    }
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

export function formatMoney(value: number, currency = 'CNY') {
  return new Intl.NumberFormat('zh-CN', {
    style: 'currency',
    currency,
    maximumFractionDigits: 2,
  }).format(value || 0)
}

export function formatPct(value?: number) {
  if (value === undefined || Number.isNaN(value)) return '—'
  return `${(value * 100).toFixed(1)}%`
}
