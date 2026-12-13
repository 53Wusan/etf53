import { expect, it } from 'vitest'
import { explain, type Paper, type Position } from '../src/components/DecisionDesk'
import type { Rule } from '../src/deskTypes'

const rule = {buy_score:0, sell_score:20, profit_target:.5, max_hold_days:90, add_drop:.05, buy_gap_days:3, reentry_days:7} as Rule
const pos = {lots:4,last_buy_price:100,last_buy_date:'2026-12-01',holding_days:8,profit_pct:-8} as Position
const paper = {positions:{TECL:pos,A:pos,B:pos,C:pos,D:pos},data_date:'2026-12-09',trades:[],cash_usd:4000,buy_budget_usd:2250} as unknown as Paper
const row = {date:paper.data_date,symbol:'TECL',score:-25,adjusted_close:97}
it('distinguishes limits, cooling, price and disabled plans',()=>{
  expect(explain(row,paper,rule,[],true)).toBe('单只已满')
  expect(explain({...row,symbol:'UPRO'},paper,rule,[],true)).toBe('名额已满')
  expect(explain(row,paper,rule,[],false)).toBe('暂停判断')
  expect(explain({...row,date:'2026-12-10'},paper,rule,[],true)).toBe('暂停判断')
  const half = {...paper,positions:{TECL:{...pos,lots:2}}}
  expect(explain(row,half,rule,[],true)).toBe('未到 $95.00')
  expect(explain(row,{...half,positions:{TECL:{...pos,lots:2,last_buy_date:'2026-12-08'}}},rule,[],true)).toBe('加仓间隔未满')
})
