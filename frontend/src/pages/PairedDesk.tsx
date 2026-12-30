import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import HistoryCompare from './HistoryCompare'
import DailyMarket from './DailyMarket'
import './paired.css'

type Key = 'X125'
type Order = { symbol:string; side:string; reason:string; amount:number; date?:string; quantity?:number; limit?:number; weight:number; before:number; after:number }
type Position = {symbol:string;quantity:number;value:number;cost:number}
type View = {
  nav:number; cash:number; actions:Order[]; since:string; receivable:number; skipped:string[]; gap:boolean
  rows:Position[]; legacy:(Position & {lots:number;daysLeft:number;drop:number;armed:boolean})[]
  signal:{SOXL:number;TQQQ:number;UGL:number;average:number;last:number;above:number;draw:number;ramp:number;vol:number;score:number}
  allocation:{held:number;cash:number;buy:number;sell:number;available:number;invested:number;weights:Record<string,number>;projected:Record<string,number>}
}
type Desk = {day:string;next:string;opening:string;ok:boolean;views:Record<Key,View>;trades:Record<Key,Order[]>}
const usd = (n:number) => '$'+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
const pct = (n:number) => (n*100).toFixed(2)+'%'
function Orders({items}:{items:Order[]}){
  return items.map((a,i)=><div className="pd-line" key={i}>
    <div><b>{a.symbol} · {a.side==='buy'?'买入':'卖出'}{a.quantity?' '+Number(a.quantity.toFixed(4))+' 股':'最早一笔'}</b>
      {!a.date&&<small>仓位 {pct(a.before)} → {pct(a.after)}</small>}
      <small>{a.date} {a.reason}</small>
      {a.limit&&!a.date&&<small>开盘高于 ${a.limit.toFixed(4)} 跳过</small>}
    </div>
    <div><b>占净值 {pct(a.weight)}</b><small>{a.date?'':'约 '}{usd(a.amount)}</small></div>
  </div>)
}
function Versions(){
  return <section className="pd-versions"><h2>更新历史</h2>
    <div><b>5.2 · 仓位与每日操作</b><p>只显示承接旧仓的 X125。首页和日报展示买卖占比、总仓及现金变化。其他组合只保留历史回测。</p></div>
    <div><b>5.1 · X125 主模拟</b><small>首份信号来自 2026 年 12 月 24 日收盘</small><p>新增 A5 换仓账本、H2099 与 X30 对照。H4982 留作独立跟踪，旧计划停止用于换仓。</p></div>
    <div><b>5.0 · H4982 主模拟</b><small>2026 年 12 月 27 日</small><p>独立模拟从 45,000 美元现金起步，按整股交易 USD、TQQQ 和 UGL。A5 的现金、旧仓和成交留在原账本独立跟踪，切换不会产生旧仓卖单。</p></div>
    <div><b>4.0 · A5 主模拟</b><small>2026 年 12 月 24 日</small><p>网站、晨报和飞书同步采用 A5。原有五只持仓与现金原样继承，分批规则不变。趋势仓改看 SOXX 125 日均线，波动目标 70%，SOXL 超配触发线 45%。K35 保留对照。</p></div>
    <div><b>3.0 · K35 接手</b><small>2026 年 12 月 24 日</small><p>沿用旧仓成本与持有时间，现金逐步补到趋势仓。今日页集中展示市场和主计划，策略对比加入 A5 和两个买入持有组合，可回看近 1 至 5 年。</p></div>
    <div><b>2.0 · 并行验证</b><small>2026 年 12 月中旬</small><p>增加固定金额、净值比例和不同退出期限的对照实验，单独跟踪收益、回撤和成交次数。</p></div>
    <div><b>1.0 · L90</b><small>2026 年 10 月起</small><p>启用独立模拟账户，根据评分分批买入，满足回撤或到期条件后逐笔退出，收盘后生成下一开盘计划。</p></div>
    <small>版本号按项目历史阶段回顾整理。</small>
  </section>
}
function Rules(){
  return <section><h2>X125 · 每晚检查，次日开盘模拟</h2>
    <p>先看「今日计划」。只列出满足条件的整股调整。没有操作就维持原仓，开盘后计划失效，等下一次完整收盘核对模拟成交。</p>
    <h3>1　先算三只基金的目标</h3>
    <p><b>SOXL · 三倍半导体</b>　用 75% 乘以 SOXX 最近 20 日站上各自 125 日均线的天数比例。20 日年化波动超过 35% 时，再乘以 35% 除以实际波动。</p>
    <p><b>TQQQ · 三倍纳指</b>　项目评分从 −5 到 15 时，仓位从零线性增加至 45%，区间外取相应端点。两只股票基金合计目标不超过 85%。</p>
    <p><b>UGL · 两倍黄金</b>　取 25% 和「96% 减去股票仓位」中的较小值。剩余留现金。三项目标都取最近 5 日平均。</p>
    <h3>2　检查纳指回撤</h3>
    <p>QQQ 距近 252 个交易日收盘高点回撤达到 17.5%，两只股票目标归零。回撤严格小于 15% 后，从平滑目标的 10% 开始，每天恢复一成，10 天恢复完毕。黄金目标不变。</p>
    <h3>3　只调整足够大的偏差</h3>
    <p>首次目标达到 5% 可建仓，已有仓位偏离目标至少 7.5 个百分点才调整。目标归零则清仓。按前收盘净值和价格算股数，向下取整。持仓受涨跌和交易门槛影响，可以超过目标。</p>
    <p>买入按前收盘上浮 6% 及费用预留，现金不足按比例缩小。开盘超过上限跳过，当日不追单。卖出回款不能用于同一开盘买入。单边手续费和滑点各 0.1%，分红在除息后第 5 个交易日收盘转现金，忽略税和利息。</p>
    <h3>4　从 A5 换仓</h3>
    <p>换仓模拟继承 A5 切换日的持仓市值、成本与全部现金。已有 TQQQ、UGL 按收盘市值折算为模拟股数，有零股时清仓一并退出。只补目标差额，SOXL 按同一套信号建仓。</p>
    <p>其他旧仓保留买入批次与峰值。评分达到 20 或持仓市值达到成本的 1.5 倍后启动保护，从峰值回落至少 10% 时卖最早一笔，卖出后至少隔一个自然日再触发保护卖出。首次买入满 150 自然日后，每次开盘退出最早一笔。旧仓不再加买。</p>
    <p>旧仓市值占用股票和总仓额度，卖款下次计划才可用。旧仓清完仍按承接后的净值运行。买卖比例按计划金额除以 ETF 账户收盘净值。预计仓位按收盘价全部成交并扣费及适用滑点计算。总持仓包含旧仓，现金不含应收分红。</p>
    <p>仅模拟，不连接券商。杠杆按日重置，跳空可能扩大损失，防守阈值无法保证最大回撤。</p>
  </section>
}
function Plan({v,ready,next,fills}:{v:View;ready:boolean;next:string;fills:Order[]}){
  const p=v.allocation
  return <section className="pd-plan">
    <div className="pd-label">X125 · 美东 {next} 开盘　/　模拟计划</div>
    <h2 aria-live="polite">{ready?(v.actions.length?'买入 '+pct(p.buy)+'　卖出 '+pct(p.sell):'本次不买不卖'):'已暂停，等待下一份有效计划'}</h2>
    <div className="pd-balances">
      <div><small>总持仓 · 含旧仓</small><b>{pct(p.held)}{ready&&' → '+pct(p.invested)}</b></div>
      <div><small>现金</small><b>{pct(p.cash)}{ready&&' → '+pct(p.available)}</b></div>
    </div>
    <small>模拟净值 {usd(v.nav)}　可用 {usd(v.cash)}　应收 {usd(v.receivable)}</small>
    {ready&&<><Orders items={v.actions}/>
      <small>买卖金额占 ETF 账户净值。箭头表示当前 → 按收盘价全部成交后的估算，含费用。开盘价变化或跳过交易会影响结果。</small>
    </>}
    {fills.length>0&&<details><summary>本次收盘已确认的模拟成交 · {fills.length} 笔</summary>
      <small>成交额占信号日净值，与上方下一开盘计划分开计算。</small><Orders items={fills}/></details>}
    {v.gap&&<p role="alert">行情有缺口，未补造交易，请核对实际成交。</p>}
    {!!v.skipped.length&&<p>上次超限跳过 · {v.skipped.join('、')}</p>}
    <p>已承接 A5 旧仓。请核对券商持仓与挂单，系统不会自动下单。</p>
  </section>
}
function Holdings({v,ready}:{v:View;ready:boolean}){
  const p=v.allocation,s=v.signal
  return <section><h2>持仓明细</h2>
    <p>{s.ramp===0?'防守中 · 股票目标归零':s.ramp<10?'恢复中 · 第 '+s.ramp+' / 10 天':'正常持仓阶段'}　QQQ 回撤 {pct(s.draw)}</p>
    {(['SOXL','TQQQ','UGL'] as const).map(k=>{
      const r=v.rows.find(x=>x.symbol===k)
      return <div className="pd-line" key={k}><div><b>{k} · {pct(p.weights[k]??0)}</b>
        <small>{r?Number(r.quantity.toFixed(4))+' 模拟股 · '+usd(r.value):'未持有'}</small>
        {r&&<small>浮盈亏 {pct(r.value/r.cost-1)}</small>}</div>
        <div>{ready&&<b>预计 {pct(p.projected[k]??0)}</b>}<small>策略目标 {pct(s[k])}</small></div></div>
    })}
    <small>仓位受调仓门槛、旧仓占用额度和可用现金限制，可能与目标不同。</small>
    {!!v.legacy.length&&<><h3>剩余旧仓 · 只卖不买</h3>
      <p>保护触发或持有满 150 天后逐笔退出。卖款从下一份计划起可用。</p>
      {v.legacy.map(r=><div className="pd-line" key={r.symbol}>
        <div><b>{r.symbol} · {pct(p.weights[r.symbol])}</b><small>{r.lots} 笔 · {usd(r.value)}</small>
        <small>{r.armed?'已保护 · 回落 '+pct(r.drop)+' / 10%':'保护未启动'} · {r.daysLeft?'距到期 '+r.daysLeft+' 天':'已到期'}</small></div>
        <div><b>{ready?(v.actions.some(a=>a.symbol===r.symbol)?'卖最早一笔':'继续持有'):'待核对'}</b>
        {ready&&<small>预计 {pct(p.projected[r.symbol])}</small>}</div>
      </div>)}</>}
    <details><summary>查看收盘信号</summary><small>SOXX 收盘 {s.last.toFixed(2)}，125 日均线 {s.average.toFixed(2)}。近 20 日有 {s.above.toFixed(0)} 天站上均线，年化波动 {pct(s.vol)}。TQQQ 评分 {s.score.toFixed(2)}。</small></details>
  </section>
}
export default function PairedDesk(){
  const {pathname}=useLocation()
  const k:Key='X125'
  const [data,setData]=useState<Desk>()
  const [error,setError]=useState(false)
  const [now,tick]=useState(()=>Date.now())
  const [rev,reload]=useState(0)
  useEffect(()=>{
    const ctl=new AbortController()
    fetch(import.meta.env.BASE_URL+'data/paired.json',{cache:'no-store',signal:ctl.signal})
      .then(r=>{if(!r.ok) throw Error();return r.json()})
      .then(d=>{if(d?.primary!==k || !d?.views?.[k]?.allocation || !d.history?.length || !Date.parse(d.opening)) throw Error()
        setData(d);setError(false);tick(Date.now())})
      .catch(()=>{if(!ctl.signal.aborted)setError(true)})
    const timer=setInterval(()=>reload(x=>x+1),300000)
    const clock=(pathname==='/'||pathname==='/account')?setInterval(()=>tick(Date.now()),1000):undefined
    const wake=()=>{tick(Date.now());reload(x=>x+1)}
    window.addEventListener('focus',wake)
    return ()=>{ctl.abort();clearInterval(timer);clearInterval(clock);window.removeEventListener('focus',wake)}
  },[rev,pathname])
  const account=pathname==='/account', compare=pathname==='/research', method=pathname==='/method'
  const v=data?.views[k]
  const expired=data && now>=Date.parse(data.opening)
  const ready=!!data?.ok&&!expired&&!error
  return <div className="paired">
    <div className="pd-top"><div><h1>{compare?'策略对比':method?'计算说明':account?'X125 模拟持仓':'今日计划'}</h1>
      <small>{method?'版本记录与现行规则':compare?'历史回测 · 美元':data?'美东 '+data.day+' 收盘 · 美元':'仅模拟 · 美元'}</small></div>
      {!method&&<button onClick={()=>reload(x=>x+1)}>刷新数据</button>}</div>
    {method?<><Rules/><Versions/></>:compare?<HistoryCompare revision={rev} day={data?.ok&&!error?data.day:undefined}/>:<>
    {error&&<p className="pd-alert" role="alert">读取失败，计划暂停。请刷新后核对。</p>}
    {!data||!v?(!error&&<p role="status">正在核对持仓与行情…</p>):<>
      <Plan v={v} ready={ready} next={data.next} fills={data.trades[k].filter(t=>t.date===data.day)}/>
      <Holdings v={v} ready={ready}/>
      {account?<section><h2>模拟成交记录</h2>
        <small>自 {v.since} 起 · 成交金额含滑点，手续费另计。比例按信号日净值计算。</small>
        {data.trades[k].length?<Orders items={[...data.trades[k]].reverse()}/>:<p>暂无成交</p>}
      </section>:<><Link to="/account">查看模拟成交记录 →</Link><DailyMarket revision={rev} day={data.day} now={now}/></>}
      <div className="pd-top"><Link to="/research">比较收益与回撤 →</Link><Link to="/method">买卖规则 →</Link></div>
    </>}</>}
  </div>
}
