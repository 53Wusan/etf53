import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import TrialPanel from '../components/TrialPanel'
import './paired.css'

type Key = 'K35'|'A5'|'legacy'
type Order = { symbol:string; side:string; reason:string; amount?:number; date?:string }
type View = { nav:number; cash:number; allocation:number; moving:boolean; actions:Order[]
  rows:{symbol:string; lots:number; value:number; cost:number; first?:string; inherited?:boolean; daysLeft?:number; drop?:number; armed?:boolean; selling?:boolean}[]
  signal?:{avg:number; last:number; on:boolean} }
type Desk = { day:string; next:string; slot:number; opening:string; ok:boolean
  views:Record<Key,View>; trades:Record<Key,Order[]>
  history:({day:string;gap:boolean}&Record<Key|'benchmark',number>)[] }
const keys:Key[] = ['K35','A5','legacy']
const names = {K35:'K35',A5:'A5',legacy:'方案②',benchmark:'基准组合'}
const roles = {K35:'主模拟',A5:'并行模拟',legacy:'原版对照'}
const usd = (n:number) => '$'+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
const pct = (n:number) => (n*100).toFixed(2)+'%'
function metrics(d:Desk,k:Key|'benchmark'){
  let peak=d.history[0][k], dd=0
  for(const v of d.history){ peak=Math.max(peak,v[k]); dd=Math.min(dd,v[k]/peak-1) }
  return {ret:pct(d.history[d.history.length-1][k]/d.history[0][k]-1),dd:pct(dd)}
}
function Orders({items}:{items:Order[]}){
  return items.map((a,i)=><div className="pd-line" key={i}>
    <div><b>{a.symbol} · {a.side==='buy'?'买入':'卖出'}</b><small>{a.date} {a.reason}</small></div>
    <strong>{a.amount!=null?(a.date?'':'约 ')+usd(a.amount):'一笔'}</strong>
  </div>)
}
function Compare({d}:{d:Desk}){
  return <>
    <section><h2>从同一收盘日开始</h2><p>2026-12-23 起 · 已记录 {d.history.length-1} 次更新 · 按收盘净值计算</p>
      <div className="pd-grid"><span>模拟组合</span><span>累计收益</span><span>最大回撤</span></div>
      {([...keys,'benchmark'] as const).map(k=><div className="pd-grid" key={k}><b>{names[k]}</b><span>{metrics(d,k).ret}</span><span>{metrics(d,k).dd}</span></div>)}
      <p>基准为原账户的 QLD 40%、TQQQ 30%、SOXL 30% 组合，按切换日重新计算收益。{d.history.some(x=>x.gap)&&'存在缺失交易日，仅统计已记录的收盘，回撤可能被低估。'}</p>
      <details><summary>逐日净值 · 美元</summary>{[...d.history].reverse().map(v=><div className="pd-line" key={v.day}><span>{v.day}</span><div>K35 {usd(v.K35)}<small>A5 {usd(v.A5)} · ② {usd(v.legacy)}</small></div></div>)}</details>
    </section>
    <section><h2>历史回测 · 从现金起步</h2><p>截至 2026-12-18。每格为年化收益 / 最大回撤幅度。</p>
      <div className="pd-grid"><span>起点</span><b>K35</b><b>A5</b></div>
      <div className="pd-grid"><b>2015</b><span>26.45% / 35.39%</span><span>30.77% / 39.00%</span></div>
      <div className="pd-grid"><b>2022</b><span>33.03% / 31.16%</span><span>38.67% / 32.84%</span></div>
      <p>2015 年起分批池为七只，2022 年起增加 GDXU。两套均为回看历史后筛选，含单边 0.1% 成本。现有仓位过渡和开盘跳空会改变结果。</p>
    </section>
    <details className="pd-extra"><summary>历史对照实验 · A / B / C / D</summary><TrialPanel/></details>
  </>
}
function Rules(){
  return <section><h2>先接手旧仓，再分两路</h2>
    <p>两套都继承 2026 年 12 月 23 日收盘的五只持仓、成本、买入时间和保护状态。现金和后续卖出回款先补趋势仓，达到当时净值一半后停止划转。不会为切换强卖。</p>
    <h3>分批仓 · 跌下来分次买</h3>
    <p>TQQQ、FAS、GDXU、CURE、TECL、UPRO、EDC、UGL 里先看评分最低的。首次 ≤ 10，补仓需 ≤ 0、比上笔买价至少跌 5% 且间隔满 3 天。最多五只，每只四笔。每笔用分批仓净值的 9%，20 日年化波动超过 40% 时按比例缩小。</p>
    <p>评分 ≥ 20 或浮盈达到 50% 启动保护。从高点回落 10% 先卖最早一笔，后续仍满足条件且上次卖出已满一天再卖。首次买入满 150 天逐笔退出。卖出期间不补仓，清仓满 7 天才能重买。</p>
    <h3>趋势仓 · 看 SOXX，交易 SOXL</h3>
    <p>分成四份，每月第 1、6、11、16 个美股交易日各检查一份。SOXX 前收盘高于均线才持有，否则退出该份。目标比例为波动目标除以 SOXL 的 20 日年化波动，最高 100%。有仓且目标非零时，相差不足 5 个百分点不调整。</p>
    <p>K35 看 100 日均线，波动目标 60%，SOXL 超过总资产 35% 时次日优先减至约 31.5%。A5 对应 125 日、70%、45% 和 40.5%。触发线无法保证盘中仓位或最大亏损。</p>
    <h3>执行与复核</h3><p>收盘后生成下次开盘模拟计划。按复权价、可分份额和单边千分之一计算，现金不计息。趋势调仓按开盘价重算，方向反转时跳过。缺失日不补造信号。仅 K35 进入日常提醒。方案②沿用原有固定金额和 90 天规则。</p>
    <p>每日更新模拟结果，不自动改参数。杠杆 ETF 追求单日倍数，长期收益受波动及路径影响。本站不读取券商账户，也不会下单。</p>
  </section>
}
export default function PairedDesk(){
  const {pathname}=useLocation()
  const [params,setParams]=useSearchParams()
  const k=pathname==='/research' ? keys.find(x=>x===params.get('book'))??'K35' : 'K35'
  const [data,setData]=useState<Desk>()
  const [error,setError]=useState(false)
  const [now,tick]=useState(()=>Date.now())
  const [rev,reload]=useState(0)
  useEffect(()=>{
    const ctl=new AbortController()
    fetch(import.meta.env.BASE_URL+'data/paired.json',{cache:'no-store',signal:ctl.signal})
      .then(r=>{if(!r.ok) throw Error();return r.json()})
      .then(d=>{if(!d?.views?.K35 || !d.history?.length || !Date.parse(d.opening)) throw Error()
        setData(d);setError(false);tick(Date.now())})
      .catch(()=>{if(!ctl.signal.aborted)setError(true)})
    const timer=setInterval(()=>reload(x=>x+1),300000)
    const clock=setInterval(()=>tick(Date.now()),1000)
    const wake=()=>{tick(Date.now());reload(x=>x+1)}
    window.addEventListener('focus',wake)
    return ()=>{ctl.abort();clearInterval(timer);clearInterval(clock);window.removeEventListener('focus',wake)}
  },[rev])
  const account=pathname==='/account', compare=pathname==='/research', method=pathname==='/method'
  const v=data?.views[k]
  const expired=data && now>=Date.parse(data.opening)
  const ready=data?.ok&&!expired&&!error
  const inherited=v?.rows.filter(p=>p.inherited)??[]
  return <div className="paired">
    <div className="pd-top"><div><h1>{compare?'策略对比':method?'计算说明':account?'K35 模拟持仓':'今日计划'}</h1>
      <small>{data?'美东 '+data.day+' 收盘 · 美元':'仅模拟 · 美元'}</small></div>
      <button onClick={()=>reload(x=>x+1)}>刷新数据</button></div>
    {error&&<p className="pd-alert" role="alert">读取失败，计划暂停。请刷新后核对。</p>}
    {method?<Rules/>:!data||!v?(!error&&<p role="status">正在核对持仓与行情…</p>):<>
      {compare&&<><Compare d={data}/><h2>查看各组模拟持仓</h2>
      <div className="pd-tabs">{keys.map(x=><button key={x} aria-pressed={x===k} onClick={()=>setParams({book:x})}><b>{names[x]}</b><small>{roles[x]}</small></button>)}</div></>}
      {!account&&!compare&&<section className="pd-plan">
        <div className="pd-label">{names[k]} · {roles[k]}　/　美东 {data.next} 开盘</div>
        <h2 aria-live="polite">{!ready?(!data.ok||error?'暂停显示计划':'已过开盘，等待新收盘'):v.actions.length?v.actions.length+' 笔模拟操作':'本次不买不卖'}</h2>
        {ready?<><Orders items={v.actions}/>{!v.actions.length&&<p>{data.history.length===1?'沿用切换前的空计划。新规则从下一次完整收盘开始判断。':'本次没有符合条件且有资金可执行的调整。'}</p>}</>:<p>以下为最近一次记录。下一份计划通过行情校验后显示。</p>}
        <small>{k==='K35'?'仅供核对 · 未连接券商':'仅作对照 · 不进入主计划'}</small>
      </section>}
      <section>
        {compare&&<><h2>{names[k]} · {roles[k]}</h2><p>对比数据仅供研究，首页和提醒始终采用当前主策略。</p></>}
        <div className="pd-stat"><div><small>模拟总资产</small><strong>{usd(v.nav)}</strong></div><div><small>现金 · {pct(v.cash/v.nav)}</small><strong>{usd(v.cash)}</strong></div></div>
        {k!=='legacy'&&<><div className="pd-track"><i style={{width:pct(v.allocation)}}/></div>
          <div className="pd-top"><b>趋势仓 {pct(v.allocation)}</b><span>分批仓 {pct(1-v.allocation)}</span></div>
          <p>{v.moving?'过渡中 · 趋势仓含预留现金。旧仓按新卖点逐笔退出，回款优先补趋势仓到 50%。':'已完成划转，两仓独立运行。'}</p>
          {v.moving&&<small>还需划转约 {usd(Math.max(0,v.nav*(.5-v.allocation)))} · 随净值变化</small>}
          {v.signal&&<p>SOXX {v.signal.last.toFixed(2)}，{v.signal.on?'高于':'不高于'} {k==='K35'?100:125} 日均线 {v.signal.avg.toFixed(2)}。下一开盘为当月第 {data.slot} 个交易日。</p>}</>}
        <div className="pd-top"><h2>持仓 · {v.rows.length} 只</h2>{!compare&&<Link to={account?'/':'/account'}>{account?'查看计划':'查看成交'} →</Link>}</div>
        {v.rows.map(p=><div className="pd-line" key={p.symbol}><div><Link to={'/market?symbol='+p.symbol}>{p.symbol}</Link> · {p.lots} {p.first?'笔':'份'}<small>{p.inherited?'接手 · ':''}{p.first??'趋势仓'} {p.selling?'退出中':p.armed?'保护中':''}</small></div>
          <div><b>{usd(p.value)}</b><small>浮盈亏 {pct(p.value/p.cost-1)}</small></div></div>)}
      </section>
      {!compare&&inherited.length>0&&<section>
        <h2>旧仓怎么处理</h2>
        <p>保留原买入日、成本和高点。满足 K35 卖点时，先卖最早买的那一笔。满 150 天后逐笔退出，不从切换日重新计时。</p>
        {inherited.map(p=><div className="pd-line" key={p.symbol}>
          <div><b>{p.symbol}</b><small>{p.armed?'已启动保护':'等待保护条件'}{p.drop!=null?' · 从高点回落 '+pct(p.drop):''}</small></div>
          <b>{p.daysLeft===0?'已满 150 天':'距到期 '+p.daysLeft+' 天'}</b>
        </div>)}
        <p>按收盘日计算，天数为自然日。评分达到 20 或浮盈达到 50% 才启动保护，启动后从高点回落达到 10% 可提前卖出。趋势仓收到回款后仍要等检查日和买入信号。</p>
      </section>}
      {(account||compare)&&<section><h2>模拟成交记录</h2><p>2026-12-23 及以前沿用原账户。金额按成交额列示，未扣费用。</p><Orders items={[...data.trades[k]].reverse()}/></section>}
      <div className="pd-top">{compare?<Link to="/">返回主计划 →</Link>:<Link to="/research">比较收益与回撤 →</Link>}<Link to="/method">买卖规则 →</Link></div>
    </>}
  </div>
}
