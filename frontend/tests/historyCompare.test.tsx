import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import HistoryCompare from '../src/pages/HistoryCompare'

vi.mock('../src/components/DeskChart',()=>({default:()=>null}))
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it('uses prior December close for YTD, retains separate high and ending returns and shows the code key', async()=>{
  const dates=['2025-12-24','2025-12-31','2026-01-02','2026-12-24']
  const curves=Object.fromEntries(['X125','H2099','A5','legacy','classic'].map(k=>[k,[100,80,240,84]]))
  const windows=Object.fromEntries([1,2,3,4,5].map(i=>[i,{dates,curves}]))
  vi.stubGlobal('fetch',async()=>({json:async()=>({cutoff:dates[3],initial:100,windows})}))
  render(<HistoryCompare day={dates[3]} revision={0}/>)
  fireEvent.click(await screen.findByRole('button',{name:'今年'}))
  const row=()=>Array.from(screen.getAllByRole('table')[0].querySelectorAll('tbody tr')[4].children,c=>c.textContent)
  expect(row()).toEqual(['B3','+5.00%','+200.00%','-65.00%'])
  expect(screen.getByText(/QLD 40%/)).toBeTruthy()
  expect(screen.queryByText(/UDOW 25%/)).toBeNull()
  for(const name of ['X30','K35','H4982','B4']) expect(screen.queryByRole('button',{name})).toBeNull()
  fireEvent.click(screen.getByRole('button',{name:'近 1 年'}))
  expect(row().slice(0,3)).toEqual(['B3','-16.00%','+140.00%'])
  fireEvent.click(screen.getByRole('button',{name:'单看 L90'}))
  expect(screen.getByRole('button',{name:'B3'}).getAttribute('aria-pressed')).toBe('false')
})
