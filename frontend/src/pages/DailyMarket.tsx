import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { pct, type Brief } from '../marketBriefText'

export default function DailyMarket({revision,day,now}:{revision:number;day?:string;now:number}){
  const [brief,set]=useState<Brief>()
  const [failed,fail]=useState(false)
  useEffect(()=>{
    const c=new AbortController()
    fetch(import.meta.env.BASE_URL+'data/market-brief.json',{cache:'no-store',signal:c.signal})
      .then(r=>r.json()).then(b=>{if(!b.market_date)throw Error();set(b);fail(false)})
      .catch(()=>{if(!c.signal.aborted)fail(true)})
    return ()=>c.abort()
  },[revision])
  const valid=brief?.market_ready&&!failed&&brief.market_date===day&&now<Date.parse(brief.valid_until)
  const a=brief?.assessment
  return <section className="pd-market">
    <div className="pd-top"><h2>市场状态</h2><Link to="/market">完整晨报 →</Link></div>
    {valid&&a?<p><b>{a.trend} · {a.short_term}</b>　风险 {a.risk}</p>:
      <p role="status">{!brief&&!failed?'读取行情中…':'市场状态待更新，暂不判断风险。'}</p>}
    {brief&&<><div className="pd-quotes">{[['SPY','标普500'],['QQQ','纳指100'],['SOXX','半导体']].map(([s,n])=>{
      const q=brief.quotes?.find(x=>x.symbol===s&&x.fresh&&x.date===brief.market_date)
      return <div key={s}><small>{n}</small><b style={{color:!q?'#536177':q.return_1d_pct<0?'#b1304e':'#007355'}}>{q?pct(q.return_1d_pct):'—'}</b></div>
    })}<div><small>VIX</small><b>{brief.vix?.close?.toFixed(2)??'—'}</b></div></div>
    <small>{brief.market_date} 收盘 · ETF 单日涨跌与波动率指数{!valid?' · 历史快照':''}</small>
    {valid&&a?.risk_reasons?.length?<p>{a.risk_reasons.join('，')}</p>:null}</>}
  </section>
}
