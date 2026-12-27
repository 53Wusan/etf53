import { lazy, Suspense, useEffect, useState } from 'react'

const Chart = lazy(()=>import('../components/DeskChart'))
const series = [
  ['X125','#00816b'],['H2099','#126eae'],['X30','#c54b32'],['H4982','#667011'],['A5','#aa3875'],['K35','#304dc5'],['L90','#9851ac'],['B3','#b05e07'],['B4','#576575'],
]
const pool='TQQQ、FAS、GDXU、CURE、TECL、UPRO、EDC、UGL ＋ SOXL'
const descriptions = [
  ['主模拟 · 半导体趋势','SOXL、TQQQ、UGL','SOXX 125 日均线，近 20 日趋势，波动目标 35%。股票合计目标最高 85%。'],
  ['双半导体配置','USD、SOXL、TQQQ、UGL','半导体各半，SOXX 125 日均线，近 15 日趋势，波动目标 30%。纳指上限 30%，黄金上限 45%。'],
  ['波动控制','SOXL、TQQQ、UGL','沿用 X125 规则，将半导体波动目标降至 30%。'],
  ['三只基金动态配置','USD（两倍半导体）、TQQQ（三倍纳指）、UGL（两倍黄金）','股票合计目标最高 85%。SOXX 与 QQQ 用作信号，剩余资金留现金。'],
  ['分批买入与半导体趋势',pool,'八只分批候选与 SOXL 趋势仓初始各占一半。趋势仓看 SOXX 125 日均线，波动目标 70%，超配触发线 45%。'],
  ['分批买入与半导体趋势',pool,'八只分批候选与 SOXL 趋势仓初始各占一半。趋势仓看 SOXX 100 日均线，波动目标 60%，超配触发线 35%。'],
  ['九只基金分批交易','TQQQ、FAS、GDXU、CURE、DFEN、TECL、UPRO、EDC、UGL','每笔 2,250 美元，最多同时持有五只，首次买入满 90 天后逐笔退出。'],
  ['纳指与半导体长持','QLD 40% · TQQQ 30% · SOXL 30%','起点开盘买入，之后不再平衡。'],
  ['四只杠杆基金长持','TQQQ 25% · UPRO 25% · SOXL 25% · UDOW 25%','起点开盘买入，之后不再平衡。'],
]
const ids = ['X125','H2099','X30','H4982','A5','K35','legacy','classic','equal']
type WindowData = {dates:string[],curves:Record<string,number[]>}
type History = {cutoff:string,initial:number,windows:Record<string,WindowData>}
const pc=(n:number)=>(n>0?'+':'')+n.toFixed(2)+'%'
const round=(n:number)=>Number(n.toFixed(3))
function stats(values:number[],initial:number,years:number){
  let peak=initial
  const ret=values.map(v=>round(100*(v/initial-1)))
  const dd=values.map(v=>{peak=Math.max(v,peak);return round(100*(v/peak-1))})
  return {ret,dd,high:Math.max(...ret),total:ret[ret.length-1],risk:Math.min(...dd),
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
        if(!ids.every(k=>d?.windows?.['5']?.curves?.[k])) throw Error()
        update(d);failed(false)
      }).catch(()=>{if(!c.signal.aborted)failed(true)})
    return ()=>c.abort()
  },[revision])
  if(!data) return <p role="status">{fail?'九组行情尚未齐备，暂时无法绘制历史曲线。':'正在读取历史曲线…'}</p>
  const trailing=data.windows[1]
  const yearStart=trailing.dates.findIndex(d=>d.slice(0,4)===data.cutoff.slice(0,4))
  const ytd=years===0 && yearStart>0
  const {dates,curves}:WindowData=ytd
    ? {dates:trailing.dates.slice(yearStart),curves:Object.fromEntries(ids.map(k=>[k,trailing.curves[k].slice(yearStart)]))}
    : data.windows[years||1]
  const initial=data.initial
  const basis=(k:string)=>ytd?trailing.curves[k][yearStart-1]:initial
  const duration=(Date.parse(data.cutoff)-Date.parse(dates[0]))/86400000/365.2425
  const solo=hidden.length===ids.length-1&&!hidden.includes(ids.indexOf('legacy'))
  const rows=ids.map(k=>stats(curves[k],basis(k),duration||1))
  const periods=dates.map((d,i)=>({y:d.slice(0,4),i})).filter(({y,i})=>dates[i+1]?.slice(0,4)!==y)
  function download(){
    const lines=[['日期',...series.map(s=>s[0]+'净值(美元)')].join(','),
      ...dates.map((d,i)=>[d,...ids.map(k=>curves[k][i])].join(','))]
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob(['\ufeff'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}))
    a.download='ETF-'+(ytd?'YTD':years+'Y')+'-'+data!.cutoff+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <>
    {(fail||!day||data.cutoff!==day)&&<p className="pd-alert">最新行情待核对。下方只展示截至 {data.cutoff} 的已验证历史。</p>}
    <section className="hc">
      <div className="pd-top"><h2>九组历史表现</h2><small>回测 · 非实盘</small></div>
      <p>{dates[0]} 至 {data.cutoff} · {dates.length.toLocaleString()} 个交易日</p>
      <div className="hc-range"><button disabled={yearStart<=0} aria-pressed={ytd} onClick={()=>select(0)}>今年</button>{[1,2,3,4,5].map(n=><button key={n} aria-pressed={years===n} onClick={()=>select(n)}>{n===1?'近 1 年':n+' 年'}</button>)}</div>
      <small>{ytd?'沿用近 1 年组合，以 '+trailing.dates[yearStart-1]+' 收盘净值为基准。年初不重新建仓。':'所选区间首日以 45,000 美元起步。不同起点的持仓不同，逐年收益也会变化。'}</small>
      <div className="hc-mode">{['累计收益','回撤'].map((label,i)=><button key={label} aria-pressed={risk===!!i} onClick={()=>toggle(!!i)}>{label}</button>)}<button style={{marginLeft:'auto'}} aria-pressed={solo} onClick={()=>hide(solo?[]:ids.map((_,i)=>i).filter(i=>ids[i]!=='legacy'))}>{solo?'显示全部':'单看 L90'}</button></div>
      <div className="hc-key">{series.map(([name,color],i)=><button key={name} aria-pressed={!hidden.includes(i)}
        onClick={()=>hide(old=>old.includes(i)?old.filter(x=>x!==i):old.length===ids.length-1?[]:[...old,i])}>
        <i style={{background:color}}/>{name}</button>)}</div>
      <Suspense fallback={<p>绘制中…</p>}><Chart height={318} option={{
        animation:false, grid:{top:16,left:6,right:18,bottom:55,containLabel:true},
        tooltip:{trigger:'axis',confine:true,order:'valueDesc',valueFormatter:(v:unknown)=>pc(Number(v))},
        xAxis:{type:'category',data:dates,boundaryGap:false,axisLabel:{hideOverlap:true,formatter:(s:string)=>s.slice(2,7)}},
        yAxis:{type:'value',scale:solo,axisLabel:{formatter:'{value}%'},splitLine:{lineStyle:{color:'#e5eaf2'}}},
        dataZoom:[{type:'slider',height:21,bottom:10,showDetail:false,brushSelect:false}],
        series:series.map(([name,color],i)=>({name,type:'line' as const,showSymbol:false,
          lineStyle:{color,width:i===0||name==='L90'?2.5:1.7,type:name==='B4'?'dashed' as const:'solid' as const},itemStyle:{color},data:hidden.includes(i)?[]:risk?rows[i].dd:rows[i].ret}))
      }}/></Suspense>
      {solo&&<p>L90 每笔固定 2,250 美元。净值上涨后，相同金额占比变小。只显示这一条曲线时纵轴随区间调整，表格仍列出全部组合。</p>}
      <small>点图例显示或隐藏曲线，拖动下方滑块放大区间。表格按完整所选年限统计。</small>
      <table><thead><tr><th>组合</th><th>{ytd?'今年收益':'累计收益'}</th><th>最高收益</th>{!ytd&&<th>年化</th>}<th>最大回撤</th></tr></thead>
        <tbody>{rows.map((r,i)=><tr key={i}><th style={{color:series[i][1]}}>{series[i][0]}</th><td>{pc(r.total)}</td><td>{pc(r.high)}</td>{!ytd&&<td>{pc(r.cagr)}</td>}<td>{pc(r.risk)}</td></tr>)}</tbody>
      </table>
      <small>最高收益取区间内收盘净值的最高点，相对同一起点计算。累计或今年收益取最后一天。最大回撤按此前高点计算。</small>
      {dates[0]<='2024-06-04'&&data.cutoff>='2024-06-03'&&<p className="hc-note">L90 沿用原九只标的。DFEN 在 2024 年 6 月 3 日及次日的复权价格异常，可能影响该组卖点和回撤。K35、A5 不含 DFEN。</p>}
    </section>
    <section className="hc"><div className="pd-top"><h2>逐年收益</h2><button onClick={download}>下载逐日净值</button></div>
      <div className="hc-scroll" tabIndex={0} role="region" aria-label="逐年收益，可左右滚动"><table><thead><tr><th>年份</th>{series.map(([label])=><th key={label}>{label}</th>)}</tr></thead>
        <tbody>{periods.map(({y,i},j)=><tr key={y}><th>{y}</th>{ids.map(k=><td key={k}>{pc(100*(curves[k][i]/(j?curves[k][periods[j-1].i]:basis(k))-1))}</td>)}</tr>).reverse()}</tbody></table></div>
      <small>首尾年份只计区间内的交易日。每个自然年承接上年末持仓，收盘净值已扣模拟费用。</small>
    </section>
    <section className="hc-guide"><h2>组合代号与投资标的</h2>
      {series.map(([code,color],i)=><article key={code}>
        <div><b style={{color}}>{code}</b><strong>{descriptions[i][0]}</strong></div>
        <p>{descriptions[i][1]}</p><small>{descriptions[i][2]}</small>
      </article>)}
    </section>
    <section><h2>B3 与 B4 · 不同起点的年化收益</h2>
      <p>下表每行从对应日期各自建仓，统一截至 {data.cutoff}。两组都不再平衡，涨得快的标的会逐渐占据更大仓位。</p>
      <div className="hc"><table><thead><tr><th>起买日</th><th>B3</th><th>B4</th></tr></thead>
      <tbody>{[1,2,3,4,5].map(n=>{
        const w=data.windows[n], span=(Date.parse(data.cutoff)-Date.parse(w.dates[0]))/86400000/365.2425
        return <tr key={n}><th>{w.dates[0]}</th>{['classic','equal'].map(id=><td key={id}>{pc(stats(w.curves[id],data.initial,span).cagr)}</td>)}</tr>
      })}</tbody></table></div>
      <small>动态策略使用前收盘信号和次日开盘价。按每日收盘净值计算回撤，年化按实际跨度折算。X125、H2099、X30、H4982 使用整股、原始开盘价和额外单边 0.1% 滑点，分红在除息后第 5 个交易日收盘转入现金。其余对照用复权价。均未计税及现金利息。历史筛选结果不代表未来收益。</small>
    </section>
  </>
}
