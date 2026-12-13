import { useEffect, useState, lazy, Suspense } from 'react'
import { api } from '../api'
import { tone } from '../deskTypes'
import './decision.css'
const Chart = lazy(()=>import('./DeskChart'))
type Trial = {key:string; total:number; drawdown:number; exposure:number; trades:number; cycles:number; fees:number; curve:number[]}
type Result = {cutoff:string; activation:string; windows:Record<string,{dates:string[]; start:string; rows:Trial[]; symbols:string[]}>}
const names:Record<string,string> = {A:'固定 · 90天',B:'固定 · 120天',C:'净值 · 90天',D:'净值 · 120天'}
const percent=(n:number)=>n.toFixed(2)+'%'
export default function TrialPanel(){
  const [result,setResult]=useState<Result>()
  const [period,setPeriod]=useState('2022')
  const [failed,setFailed]=useState(false)
  const [key,setKey]=useState('D')
  useEffect(()=>{
    let current=true
    api<Result>('/trials').then(r=>{
      if(!current) return
      if(!r.windows?.['2022']) {setFailed(true);return}
      if(r.windows.forward) setPeriod('forward')
      setResult(r)
    }).catch(()=>{if(current) setFailed(true)})
    return ()=>{current=false}
  },[])
  if(failed) return <p className="desk-alert">实验曲线暂不可用，主账户不受影响。</p>
  if(!result) return <p>正在读取独立实验…</p>
  const w=result.windows[period], forward=period==='forward'
  const selected=w.rows.filter(r=>r.key==='A'||r.key===key)
  return <section className="desk-panel trials">
    <div className="desk-section-heading"><h2>四组模拟 <small>独立起算</small></h2>
      <select aria-label="实验起点" value={period} onChange={e=>setPeriod(e.target.value)}>
        {result.windows.forward && <option value="forward">新观察期 · 9 只</option>}
        {['2022','2024','2026'].map(x=><option key={x} value={x}>{x} 年起 · 8 只</option>)}
      </select>
    </div>
    <p className="desk-footnote">{w.start} 至 {result.cutoff} · {w.dates.length} 个交易日 · 每组 $45,000 现金启动</p>
    <div className="trial-row legend-row"><span>点选对比</span><span>收益</span><span>最大回撤</span><span>平均仓位</span><span className="decision-profit">成交</span></div>
    {w.rows.map(r=><button key={r.key} className="trial-row" type="button" aria-pressed={r.key===key} onClick={()=>setKey(r.key)}>
      <b>{r.key}　{names[r.key]}</b><span className={tone(r.total)}>{percent(r.total)}</span><span>{percent(r.drawdown)}</span><span>{r.exposure.toFixed(1)}%</span><span className="decision-profit">{r.trades} 笔</span>
    </button>)}
    <p className="desk-footnote">{selected.map(r=>r.key+' · '+r.trades+' 笔成交，清仓 '+r.cycles+' 轮，费用 $'+r.fees.toFixed(2)).join('　 /　')}</p>
    <Suspense fallback={<p>正在加载净值…</p>}><Chart height={260} option={{
      animation:false, color:['#7689aa','#087d77'],tooltip:{trigger:'axis',confine:true},legend:{top:6},
      grid:{left:50,right:20,top:50,bottom:35},xAxis:{type:'category',data:w.dates,axisLabel:{hideOverlap:true}},
      yAxis:{type:'value',scale:true}, series:selected.map(r=>({name:r.key+' '+names[r.key],type:'line',showSymbol:w.dates.length===1,data:r.curve.map(x=>Number((x/450).toFixed(2)))}))
    }}/></Suspense>
    <p className="desk-footnote">净值起点 100。固定每笔 $2,250，动态每笔用前收盘净值的 5%。到期后逐笔退出。实验不会改变今日计划。</p>
    <details><summary>标的范围与计算口径</summary><p>{w.symbols.join(' · ')}</p>
    <p>{forward?'独立模拟按已归档行情重放，未逐日验证盘前发布。':'历史对照剔除有异常跳变的 DFEN。观察期从 '+result.activation+' 起，首个完整交易日收盘后显示。'}</p>
    <p>每档重新以现金开始，前收盘发信号、次日复权开盘成交，单边费用 0.1%。不含税、利息或额外滑点。历史已用于筛选，收益无法外推。</p></details>
  </section>
}
