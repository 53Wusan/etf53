import { lazy, Suspense, useEffect, useState } from 'react'

const Chart = lazy(()=>import('../components/DeskChart'))
const series = [
  ['H4982','#00816b'],['A5','#aa3875'],['K35','#304dc5'],['方案②','#9851ac'],['三只组合','#b05e07'],['四只等权','#576575'],
]
const ids = ['H4982','A5','K35','legacy','classic','equal']
type WindowData = {dates:string[],curves:Record<string,number[]>}
type History = {cutoff:string,initial:number,windows:Record<string,WindowData>}
const pc=(n:number)=>(n>0?'+':'')+n.toFixed(2)+'%'
const round=(n:number)=>Number(n.toFixed(3))
function stats(values:number[],initial:number,years:number){
  let peak=initial
  const ret=values.map(v=>round(100*(v/initial-1)))
  const dd=values.map(v=>{peak=Math.max(v,peak);return round(100*(v/peak-1))})
  return {ret,dd,total:ret[ret.length-1],risk:Math.min(...dd),
    cagr:100*((values[values.length-1]/initial)**(1/years)-1)}
}

export default function HistoryCompare({revision,day}:{revision:number;day?:string}){
  const [data,update]=useState<History>()
  const [fail,failed]=useState(false)
  const [years,select]=useState(5)
  const [risk,toggle]=useState(false)
  const [hidden,hide]=useState<number[]>([])
  useEffect(()=>{
    const c=new AbortController()
    fetch(import.meta.env.BASE_URL+'data/history-compare.json',{signal:c.signal,cache:'no-store'})
      .then(r=>r.json()).then(d=>{
        if(!d?.windows?.['5']?.curves?.H4982) throw Error()
        update(d);failed(false)
      }).catch(()=>{if(!c.signal.aborted)failed(true)})
    return ()=>c.abort()
  },[revision])
  if(!data) return <p role="status">{fail?'六组行情尚未齐备，暂时无法绘制历史曲线。':'正在读取历史曲线…'}</p>
  const {dates,curves}=data.windows[years]
  const duration=(Date.parse(data.cutoff)-Date.parse(dates[0]))/86400000/365.2425
  const solo=hidden.length===5&&!hidden.includes(3)
  const rows=ids.map(k=>stats(curves[k],data.initial,duration))
  const periods=dates.map((d,i)=>({y:d.slice(0,4),i})).filter(({y,i})=>dates[i+1]?.slice(0,4)!==y)
  function download(){
    const lines=[['日期',...series.map(s=>s[0]+'净值(美元)')].join(','),
      ...dates.map((d,i)=>[d,...ids.map(k=>curves[k][i])].join(','))]
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob(['\ufeff'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}))
    a.download='ETF-'+years+'Y-'+data!.cutoff+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <>
    {(fail||!day||data.cutoff!==day)&&<p className="pd-alert">最新行情待核对。下方只展示截至 {data.cutoff} 的已验证历史。</p>}
    <section className="hc">
      <div className="pd-top"><h2>六组历史表现</h2><small>回测 · 非实盘</small></div>
      <p>{dates[0]} 至 {data.cutoff} · {dates.length.toLocaleString()} 个交易日</p>
      <div className="hc-range">{[1,2,3,4,5].map(n=><button key={n} aria-pressed={years===n} onClick={()=>select(n)}>{n}年</button>)}</div>
      <div className="hc-mode">{['累计收益','回撤'].map((label,i)=><button key={label} aria-pressed={risk===!!i} onClick={()=>toggle(!!i)}>{label}</button>)}<button style={{marginLeft:'auto'}} aria-pressed={solo} onClick={()=>hide(solo?[]:[0,1,2,4,5])}>{solo?'显示全部':'单看方案②'}</button></div>
      <div className="hc-key">{series.map(([name,color],i)=><button key={name} aria-pressed={!hidden.includes(i)}
        onClick={()=>hide(old=>old.includes(i)?old.filter(x=>x!==i):old.length===5?[]:[...old,i])}>
        <i style={{background:color}}/>{name}</button>)}</div>
      <Suspense fallback={<p>绘制中…</p>}><Chart height={318} option={{
        animation:false, grid:{top:16,left:6,right:18,bottom:55,containLabel:true},
        tooltip:{trigger:'axis',confine:true,order:'valueDesc',valueFormatter:(v:unknown)=>pc(Number(v))},
        xAxis:{type:'category',data:dates,boundaryGap:false,axisLabel:{hideOverlap:true,formatter:(s:string)=>s.slice(2,7)}},
        yAxis:{type:'value',scale:solo,axisLabel:{formatter:'{value}%'},splitLine:{lineStyle:{color:'#e5eaf2'}}},
        dataZoom:[{type:'slider',height:21,bottom:10,showDetail:false,brushSelect:false}],
        series:series.map(([name,color],i)=>({name,type:'line' as const,showSymbol:false,
          lineStyle:{color,width:i===0||i===3?2.5:1.7,type:i===5?'dashed' as const:'solid' as const},itemStyle:{color},data:hidden.includes(i)?[]:risk?rows[i].dd:rows[i].ret}))
      }}/></Suspense>
      {solo&&<p>方案②每笔固定 2,250 美元。净值上涨后，相同金额占比变小。只显示这一条曲线时纵轴随区间调整，表格仍列出全部组合。</p>}
      <small>点图例显示或隐藏曲线，拖动下方滑块放大区间。表格按完整所选年限统计。</small>
      <table><thead><tr><th>组合</th><th>累计收益</th><th>年化</th><th>最大回撤</th></tr></thead>
        <tbody>{rows.map((r,i)=><tr key={i}><th style={{color:series[i][1]}}>{series[i][0]}</th><td>{pc(r.total)}</td><td>{pc(r.cagr)}</td><td>{pc(r.risk)}</td></tr>)}</tbody>
      </table>
      {dates[0]<='2024-06-04'&&data.cutoff>='2024-06-03'&&<p className="hc-note">方案②沿用原九只标的。DFEN 在 2024 年 6 月 3 日及次日的复权价格异常，可能影响该组卖点和回撤。K35、A5 不含 DFEN。</p>}
    </section>
    <section className="hc"><div className="pd-top"><h2>逐年收益</h2><button onClick={download}>下载逐日净值</button></div>
      <div className="hc-scroll" tabIndex={0} role="region" aria-label="逐年收益，可左右滚动"><table><thead><tr><th>年份</th>{series.map(([label])=><th key={label}>{label}</th>)}</tr></thead>
        <tbody>{periods.map(({y,i},j)=><tr key={y}><th>{y}</th>{ids.map(k=><td key={k}>{pc(100*(curves[k][i]/(j?curves[k][periods[j-1].i]:data.initial)-1))}</td>)}</tr>).reverse()}</tbody></table></div>
      <small>首尾年份只计区间内的交易日。每个年限单独从 45,000 美元起步，含单边 0.1% 费用。</small>
    </section>
    <section><h2>两组买入持有对照</h2>
      <p><b>三只组合</b>　QLD 40% · TQQQ 30% · SOXL 30%</p>
      <p><b>四只等权</b>　TQQQ、UPRO、SOXL、UDOW 各 25%</p>
      <p>每次切换年限都会重新买入。不同起点即使只差一年，也可能跨过一段大跌。下表按相同截止日对比两个组合的年化收益。</p>
      <div className="hc"><table><thead><tr><th>起买日</th><th>三只组合</th><th>四只等权</th></tr></thead>
      <tbody>{[1,2,3,4,5].map(n=>{
        const w=data.windows[n], span=(Date.parse(data.cutoff)-Date.parse(w.dates[0]))/86400000/365.2425
        return <tr key={n}><th>{w.dates[0]}</th>{['classic','equal'].map(id=><td key={id}>{pc(stats(w.curves[id],data.initial,span).cagr)}</td>)}</tr>
      })}</tbody></table></div>
      <p>两组都在区间首日开盘买入，之后不再平衡。K35、A5 各用一半初始资金分批交易，另一半做趋势。方案②按原九只标的、每笔 2,250 美元、90 天退出规则回放。</p>
      <small>动态策略使用前收盘信号和次日开盘价。按每日收盘净值计算回撤，年化按实际跨度折算。H4982 使用整股、原始开盘价和额外单边 0.1% 滑点，分红在除息后第 5 个交易日收盘转入现金。其余对照用复权价。均未计税及现金利息。历史筛选结果不代表未来收益。</small>
    </section>
  </>
}
