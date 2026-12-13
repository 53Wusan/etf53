import { Link } from 'react-router-dom'
import { names, pct, tone, type Rule } from '../deskTypes'
import './decision.css'

export type Position = {
  lots: number; last_buy_price: number; last_buy_date: string; selling: boolean
  market_value_hkd: number; profit_pct: number; holding_days: number; peak_price: number; exit_armed: boolean
}
export type Paper = {
  cash_usd: number; equity_usd: number; initial_usd: number; buy_budget_usd: number; data_date: string
  positions: Record<string, Position>; trades: {date: string; symbol: string; side: string}[]
}
type Row = {symbol: string; score: number | null; adjusted_close: number; date: string}
type Order = {symbol: string; side: string; reason: string}
const usd = (n: number) => '$' + n.toLocaleString('en-US', {maximumFractionDigits: 2, minimumFractionDigits: 2})
const days = (d: string, from: string) => (Date.parse(d) - Date.parse(from)) / 86400000

export function explain(item: Row, a: Paper, rule: Rule, orders: Order[], active: boolean) {
  const s = item.symbol, pos = a.positions[s], score = item.score
  if (!active || item.date !== a.data_date || score == null) return '暂停判断'
  const order = orders.find(o => o.symbol === s)
  if (order) return order.side === 'sell' ? '计划减仓' : pos ? '计划加仓' : '计划首笔'
  if (pos) {
    if (pos.holding_days >= rule.max_hold_days) return '到期 · 待核对'
    if (pos.selling) return '分批退出中'
    if (pos.exit_armed || score >= rule.sell_score || pos.profit_pct >= 100 * rule.profit_target)
      return '保护线 ' + usd(pos.peak_price * (1-rule.trailing_drop))
    if (pos.lots >= 4) return '单只已满'
    if (score > rule.buy_score) return '等待指数 ≤ ' + rule.buy_score
    if (days(item.date, pos.last_buy_date) < rule.buy_gap_days) return '加仓间隔未满'
    const threshold = pos.last_buy_price * (1-rule.add_drop)
    if (item.adjusted_close > threshold) return '未到 ' + usd(threshold)
  } else {
    if (score > rule.buy_score) return '等待指数 ≤ ' + rule.buy_score
    const last = a.trades.slice().reverse().find(t => t.symbol === s && t.side === 'sell')
    if (last && days(item.date, last.date) < rule.reentry_days) return '清仓冷却中'
    if (Object.keys(a.positions).length >= 5 && !orders.some(o => o.side === 'sell' && a.positions[o.symbol]?.lots === 1)) return '名额已满'
  }
  if (a.cash_usd < a.buy_budget_usd && !orders.some(o => o.side === 'sell')) return '现金不足'
  return '本轮未入选'
}

export default function DecisionDesk({account:a, items, orders, rule, active, peak}: {
  account: Paper; items: Row[]; orders: Order[]; rule: Rule; active: boolean; peak?: number
}) {
  const p = a.positions, nav = a.equity_usd
  const rank = (s: string) => orders.some(x => x.symbol === s) ? 0 : p[s] ? 1 : 2
  const rows = items.slice().sort((x,y) => rank(x.symbol)-rank(y.symbol) || (x.score ?? 100)-(y.score ?? 100))
  const share = (...symbols: string[]) => 100 * symbols.reduce((sum,s) => sum+(p[s]?.market_value_hkd || 0)/7.8,0)/nav
  const renderRow = (row: Row) => {
    const s = row.symbol, pos = p[s]
    return <Link key={s} className="decision-row" to={'/market?symbol='+s}>
      <span><b>{s}</b><small>{names[s]}</small></span>
      <span>{row.score?.toFixed(1) ?? '—'}</span>
      <span>{pos ? pos.lots+'/4' : '—'}</span>
      <span className={'decision-profit '+tone(pos?.profit_pct ?? 0)}>{pos ? pct(pos.profit_pct) : '—'}</span>
      <span>{explain(row,a,rule,orders,active)} ›</span>
    </Link>
  }
  return <>
    <section className="net-strip">
      <div><small>模拟净值 · USD</small><b>{usd(nav)}</b><small>累计 {pct((nav/a.initial_usd-1)*100)}</small></div>
      <div><small>可用现金</small><b>{usd(a.cash_usd)}</b><small>持仓 {Object.keys(p).length} / 5 只</small></div>
      <div><small>市值仓位</small><b>{((1-a.cash_usd/nav)*100).toFixed(1)}%</b><small>按收盘计价</small></div>
      <div><small>距净值高点</small><b>{peak ? ((nav/peak-1)*100).toFixed(2)+'%' : '—'}</b><Link to="/account">账户与对账 →</Link></div>
    </section>
    <section className="desk-panel holdings">
      <div className="desk-section-heading"><h2>持仓与候选</h2><small>账户 {a.data_date} · 复权美元</small></div>
      <div className="mix">{[['黄金与金矿',share('GDXU','UGL')],['纳指与科技',share('TQQQ','TECL')]].map(([label,value])=><div key={label}><span>{label} <b>{Number(value).toFixed(1)}%</b></span><meter min="0" max="100" value={Number(value)} aria-label={String(label)}/></div>)}</div>
      <div className="decision-row legend-row"><span>品种</span><span>指数</span><span>笔数</span><span className="decision-profit">浮盈亏</span><span>主要状态</span></div>
      {rows.filter(x=>rank(x.symbol)<2).map(renderRow)}
      <details open={!Object.keys(p).length}><summary>其他候选 · {rows.filter(x=>rank(x.symbol)===2).length} 只</summary>{rows.filter(x=>rank(x.symbol)===2).map(renderRow)}</details>
      <p className="desk-footnote">{active ? '价格线为复权收盘条件，仍需同时满足其他规则。' : '仅回看账户日持仓，行情未对齐时不显示触发条件。'} 主题占比仅作提示。</p>
    </section>
  </>
}
