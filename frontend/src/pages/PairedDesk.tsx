import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import HistoryCompare from './HistoryCompare'
import DailyMarket from './DailyMarket'
import './paired.css'

type Key = 'H4982'|'K35'|'A5'|'legacy'
type Order = { symbol:string; side:string; reason:string; amount?:number; date?:string; quantity?:number; limit?:number }
type View = { nav:number; cash:number; actions:Order[]; since:string; receivable:number; skipped:string[]; gap:boolean; unavailable?:boolean
  rows:{symbol:string; quantity:number; value:number; cost:number; lots?:number}[]
  closes:Record<string,number>
  signal:{USD:number;TQQQ:number;UGL:number;average:number;last:number;above:number;draw:number;ramp:number;vol:number;score:number} }
type Desk = { day:string; next:string; slot:number; opening:string; ok:boolean
  views:Record<Key,View>; trades:Record<Key,Order[]>
  history:({day:string;gap:boolean}&Record<Key|'benchmark',number>)[] }
const usd = (n:number) => '$'+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
const pct = (n:number) => (n*100).toFixed(2)+'%'
function Orders({items}:{items:Order[]}){
  return items.map((a,i)=><div className="pd-line" key={i}>
    <div><b>{a.symbol} · {a.side==='buy'?'买入':'卖出'}{a.quantity?' '+a.quantity+' 股':''}</b><small>{a.date} {a.reason}</small>{a.limit&&!a.date&&<small>开盘高于 ${a.limit.toFixed(4)} 跳过</small>}</div>
    <strong>{a.amount!=null?(a.date?'':'约 ')+usd(a.amount):'一笔'}</strong>
  </div>)
}
function Versions(){
  return <section className="pd-versions"><h2>更新历史</h2>
    <div><b>5.0 · H4982 主模拟</b><small>2026 年 12 月 27 日</small><p>独立模拟从 45,000 美元现金起步，按整股交易 USD、TQQQ 和 UGL。A5 的现金、旧仓和成交留在原账本独立跟踪，切换不会产生旧仓卖单。</p></div>
    <div><b>4.0 · A5 主模拟</b><small>2026 年 12 月 24 日</small><p>网站、晨报和飞书同步采用 A5。原有五只持仓与现金原样继承，分批规则不变。趋势仓改看 SOXX 125 日均线，波动目标 70%，SOXL 超配触发线 45%。K35 保留对照。</p></div>
    <div><b>3.0 · K35 接手</b><small>2026 年 12 月 24 日</small><p>沿用旧仓成本与持有时间，现金逐步补到趋势仓。今日页集中展示市场和主计划，策略对比加入 A5 和两个买入持有组合，可回看近 1 至 5 年。</p></div>
    <div><b>2.0 · 并行验证</b><small>2026 年 12 月中旬</small><p>增加固定金额、净值比例和不同退出期限的对照实验，单独跟踪收益、回撤和成交次数。</p></div>
    <div><b>1.0 · L90</b><small>2026 年 10 月起</small><p>启用独立模拟账户，根据评分分批买入，满足回撤或到期条件后逐笔退出，收盘后生成下一开盘计划。</p></div>
    <small>版本号按项目历史阶段回顾整理。</small>
  </section>
}
function Rules(){
  return <section><h2>H4982 · 每晚检查，次日开盘模拟</h2>
    <p>先看「今日计划」。只列出满足条件的整股调整。没有操作就维持原仓，开盘后计划失效，等下一次完整收盘核对模拟成交。</p>
    <h3>1　先算三只基金的目标</h3>
    <p><b>USD · 两倍半导体</b>　这是基金代码。用 75% 乘以 SOXX 最近 20 日站上各自 150 日均线的天数比例。20 日年化波动超过 35% 时，再乘以 35% 除以实际波动。SOXL 不参与。</p>
    <p><b>TQQQ · 三倍纳指</b>　项目评分从 −5 到 15 时，仓位从零线性增加至 45%，区间外取相应端点。两只股票基金合计目标不超过 85%。</p>
    <p><b>UGL · 两倍黄金</b>　取 25% 和「96% 减去股票仓位」中的较小值。剩余留现金。三项目标都取最近 5 日平均。</p>
    <h3>2　检查纳指回撤</h3>
    <p>QQQ 距近 252 个交易日收盘高点回撤达到 17.5%，两只股票目标归零。回撤严格小于 15% 后，从平滑目标的 10% 开始，每天恢复一成，10 天恢复完毕。黄金目标不变。</p>
    <h3>3　只调整足够大的偏差</h3>
    <p>首次目标达到 5% 可建仓，已有仓位偏离目标至少 7.5 个百分点才调整。目标归零则清仓。按前收盘净值和价格算股数，向下取整。持仓受涨跌和交易门槛影响，可以超过目标。</p>
    <p>买入按前收盘上浮 6% 及费用预留，现金不足按比例缩小。开盘超过上限跳过，当日不追单。卖出回款不能用于同一开盘买入。单边手续费和滑点各 0.1%，分红在除息后第 5 个交易日收盘转现金，忽略税和利息。</p>
    <p>仅模拟，不连接券商。杠杆按日重置，跳空可能扩大损失，防守阈值无法保证最大回撤。</p>
  </section>
}
function Targets({view:v}:{view:View}){
  const s=v.signal
  return <section><h2>收盘目标与实际仓位</h2>
    <p>{s.ramp===0?'防守中 · 股票目标归零':s.ramp<10?'恢复中 · 第 '+s.ramp+' / 10 天':'正常持仓阶段'}　QQQ 回撤 {pct(s.draw)}</p>
    {(['USD','TQQQ','UGL'] as const).map((ticker,i)=><div className="pd-line" key={ticker}>
      <div><b>{ticker} · {['两倍半导体','三倍纳指','两倍黄金'][i]}</b><small>收盘 {usd(v.closes[ticker])}</small></div>
      <div><b>目标 {pct(s[ticker])}</b><small>实际 {pct((v.rows.find(r=>r.symbol===ticker)?.value??0)/v.nav)}</small></div>
    </div>)}
    <div className="pd-line"><b>现金及应收</b><div><b>目标 {pct(1-s.USD-s.TQQQ-s.UGL)}</b><small>实际 {pct((v.cash+v.receivable)/v.nav)}</small></div></div>
    <small>SOXX 收盘 {s.last.toFixed(2)}，150 日均线 {s.average.toFixed(2)}。近 20 日有 {s.above.toFixed(0)} 天站上均线，年化波动 {pct(s.vol)}。TQQQ 评分 {s.score.toFixed(2)}。</small>
    <p>目标已做 5 日平均和回撤调整。仓位有差距也可能不交易，请以有效期内的模拟计划为准。</p>
  </section>
}
export default function PairedDesk(){
  const {pathname}=useLocation()
  const k:Key='H4982'
  const [data,setData]=useState<Desk>()
  const [error,setError]=useState(false)
  const [now,tick]=useState(()=>Date.now())
  const [rev,reload]=useState(0)
  useEffect(()=>{
    const ctl=new AbortController()
    fetch(import.meta.env.BASE_URL+'data/paired.json',{cache:'no-store',signal:ctl.signal})
      .then(r=>{if(!r.ok) throw Error();return r.json()})
      .then(d=>{if(d?.primary!==k || !d?.views?.[k] || !d.history?.length || !Date.parse(d.opening)) throw Error()
        setData(d);setError(false);tick(Date.now())})
      .catch(()=>{if(!ctl.signal.aborted)setError(true)})
    const timer=setInterval(()=>reload(x=>x+1),300000)
    const clock=pathname==='/'?setInterval(()=>tick(Date.now()),1000):undefined
    const wake=()=>{tick(Date.now());reload(x=>x+1)}
    window.addEventListener('focus',wake)
    return ()=>{ctl.abort();clearInterval(timer);clearInterval(clock);window.removeEventListener('focus',wake)}
  },[rev,pathname])
  const account=pathname==='/account', compare=pathname==='/research', method=pathname==='/method'
  const v=data?.views[k]
  const expired=data && now>=Date.parse(data.opening)
  const ready=data?.ok&&!expired&&!error
  const old=data?.views.A5
  return <div className="paired">
    <div className="pd-top"><div><h1>{compare?'策略对比':method?'计算说明':account?'H4982 模拟持仓':'今日计划'}</h1>
      <small>{method?'版本记录与现行规则':compare?'历史回测 · 美元':data?'美东 '+data.day+' 收盘 · 美元':'仅模拟 · 美元'}</small></div>
      {!method&&<button onClick={()=>reload(x=>x+1)}>刷新数据</button>}</div>
    {method?<><Rules/><Versions/></>:compare?<HistoryCompare revision={rev} day={data?.ok&&!error?data.day:undefined}/>:<>
    {!account&&<DailyMarket revision={rev} day={data?.day} now={now}/>}
    {error&&<p className="pd-alert" role="alert">读取失败，计划暂停。请刷新后核对。</p>}
    {!data||!v?(!error&&<p role="status">正在核对持仓与行情…</p>):<>
      {v.unavailable?<p>行情未齐，H4982 暂未生成首份计划。</p>:!account?<><section className="pd-plan">
        <div className="pd-label">H4982 · 主模拟　/　美东 {data.next} 开盘</div>
        <h2 aria-live="polite">{!ready?(!data.ok||error?'暂停显示计划':'已过开盘，等待新收盘'):v.actions.length?v.actions.length+' 笔模拟操作':'本次不买不卖'}</h2>
        {ready?<><Orders items={v.actions}/>{!v.actions.length&&<p>本次没有符合条件且有资金可执行的调整。</p>}</>:<p>下一份计划通过行情校验后显示。</p>}
        <p>独立模拟 · 初始现金 45,000 美元。买入按开盘价检查，另计滑点和费用。A5 旧仓在原账户跟踪。</p>
        <div className="pd-top"><small>仅供核对 · 未连接券商</small><Link to="/account">查看持仓 →</Link></div>
      </section><Targets view={v}/></>:<>
      <section>
        <div className="pd-stat"><div><small>模拟总资产</small><strong>{usd(v.nav)}</strong></div><div><small>可用现金 · {pct(v.cash/v.nav)}</small><strong>{usd(v.cash)}</strong></div></div>
        <p>自 {v.since} 收盘起独立模拟 · 本金 $45,000 · 应收分红 {usd(v.receivable)}</p>
        <div className="pd-top"><h2>持仓 · {v.rows.length} 只</h2><Link to="/">查看计划 →</Link></div>
        {!v.rows.length&&<p>当前空仓，计划中的买入尚未成交。</p>}
        {v.rows.map(p=><div className="pd-line" key={p.symbol}><b>{p.symbol} · {p.quantity} 股</b>
          <div><b>{usd(p.value)}</b><small>浮盈亏 {pct(p.value/p.cost-1)}</small></div></div>)}
      </section>
      <Targets view={v}/>
      <section><h2>模拟成交记录</h2><p>按含滑点成交额展示，手续费另计。</p>
        {v.gap&&<p>缺失期间只结算已生成的开盘计划，不补造中间交易。</p>}
        {v.skipped.length>0&&<p>开盘超限跳过 · {v.skipped.join('、')}</p>}
        {data.trades[k].length?<Orders items={[...data.trades[k]].reverse()}/>:<small>尚无模拟成交</small>}</section>
      {old&&<section><details><summary>查看 A5 旧账户 · {usd(old.nav)}</summary>
        <p>独立对照，未计入 H4982。可用及预留现金 {usd(old.cash)}。</p>
        {old.rows.map(p=><div className="pd-line" key={p.symbol}><b>{p.symbol} · {p.lots} 笔</b><b>{usd(p.value)}</b></div>)}
        <h3>A5 成交记录</h3><Orders items={[...data.trades.A5].reverse()}/>
      </details></section>}</>}
      <div className="pd-top"><Link to="/research">比较收益与回撤 →</Link><Link to="/method">买卖规则 →</Link></div>
    </>}</>}
  </div>
}
