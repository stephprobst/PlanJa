import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Check, ChevronDown, ChevronLeft, ChevronRight, History, Lock, Radio } from 'lucide-react'
import { api } from './session'
import { place, type Plan } from './plan'

type Commit = { hash: string; date: string; subject: string }
type Version = { plan: Plan; positions: Plan['layout'] }
type Result = { hash: string; version?: Version; error?: string }

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

function label(commit: Commit) {
  return dateFormat.format(new Date(commit.date)) + ' · …' + commit.hash.slice(-7)
}

async function load(project: string, hash: string): Promise<Version> {
  const response = await api('history/' + hash).catch(() => {
    throw new Error('Cannot reach PlanJa. Check that the server is running.')
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail)
  if (data.project !== project) throw new Error('The project changed. Go back to live to open it.')
  return { plan: data, positions: place(data) }
}

export function useHistory(project?: string) {
  const [commits, setCommits] = useState<Commit[]>([])
  const [current, setCurrent] = useState<Commit>()
  const [result, setResult] = useState<Result>()
  const recent = useMemo(() => new Map<string, Promise<Version>>(), [project])
  const request = useRef(0)
  const refresh = useCallback(async () => {
    const id = ++request.current
    try {
      const response = await api('history')
      if (!response.ok) return
      const entries = await response.json()
      if (id === request.current) setCommits(entries)
    } catch {
      // Git history is optional. The live connection reports server outages.
    }
  }, [])

  useEffect(() => {
    if (!project) return
    setResult(undefined)
    setCommits([])
    void refresh()
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [project, refresh])

  const index = current ? commits.findIndex((c) => c.hash === current.hash) : -1
  const older = current && index < 0 ? undefined : commits[index + 1]
  const newer = commits[index - 1]
  useEffect(() => {
    if (!current || !project) return
    // Share requests with adjacent views, but keep only a few plans in memory.
    const key = project
    function read(hash: string) {
      const entry = recent.get(hash) ?? load(key, hash).catch((error) => {
        recent.delete(hash)
        throw error
      })
      recent.delete(hash)
      recent.set(hash, entry)
      if (recent.size > 8) recent.delete(recent.keys().next().value!)
      return entry
    }
    let active = true
    const { hash } = current
    read(hash).then(
      (version) => {
        if (active) setResult({ hash, version })
      },
      (error) => {
        if (active) setResult({ hash, error: error.message || 'Could not open this commit.' })
      },
    )
    const timer = setTimeout(() => {
      for (const neighbor of [older, newer]) {
        if (neighbor) void read(neighbor.hash).catch(() => {})
      }
    }, 150)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [current, older?.hash, newer?.hash, recent, project])

  const chosen = result?.hash === current?.hash ? result : undefined
  return {
    current, commits, older, newer, refresh, setCurrent,
    // Keep the map mounted while the next plan loads to preserve the viewport.
    version: current && result?.version?.plan.project === project ? result?.version : undefined,
    loading: !!current && !chosen,
    error: chosen?.error,
  }
}

export type Timeline = ReturnType<typeof useHistory>

type Props = {
  timeline: Timeline
  open: boolean
  toggle: (show: boolean) => void
  disabled: boolean
}

export function HistoryPicker({ timeline, open, toggle, disabled }: Props) {
  const { current, commits, older, newer, setCurrent, refresh } = timeline
  const button = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open) list.current?.querySelector<HTMLElement>('[aria-current=true]')?.focus()
  }, [open])
  if (!commits.length && !current) return null

  function go(commit?: Commit) {
    if (open) button.current?.focus()
    toggle(false)
    setCurrent(commit)
  }

  return (
    <div
      className="history flex items-center relative"
      onBlur={(e) => {
        if (open && !e.currentTarget.contains(e.relatedTarget)) toggle(false)
      }}
    >
      <div className="steps flex items-center">
        <button title="Older commit" disabled={!older || disabled} onClick={() => go(older)}>
          <ChevronLeft />
        </button>
        <button
          ref={button}
          className="revision"
          title={current ? current.subject + ' · Read-only' : 'Git history'}
          aria-label="Git history"
          aria-expanded={open}
          disabled={disabled}
          onClick={() => {
            if (!open) void refresh()
            toggle(!open)
          }}
        >
          {current ? <Lock /> : <History />}
          <span className="truncate" aria-live="polite">
            {current ? label(current) : 'Live · Working files'}
          </span>
          <ChevronDown />
        </button>
        <button
          title={newer ? 'Newer commit' : 'Live files'}
          disabled={!current || disabled}
          onClick={() => go(newer)}
        >
          <ChevronRight />
        </button>
      </div>
      {current && (
        <button className="return-live" title="Back to live" disabled={disabled} onClick={() => go()}>
          <Radio /><span>Back to live</span>
        </button>
      )}
      {open && (
        <div
          ref={list}
          className="popover versions"
          onKeyDown={(e) => {
            const target = e.target as HTMLElement
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
              e.preventDefault()
              const next = e.key === 'ArrowDown' ? target.nextElementSibling : target.previousElementSibling
              if (next instanceof HTMLElement) next.focus()
            }
          }}
        >
          <button aria-current={!current} onClick={() => go()}>
            <span>Live · Working files</span>
            {!current && <Check />}
          </button>
          {commits.map((commit) => (
            <button key={commit.hash} aria-current={commit.hash === current?.hash} onClick={() => go(commit)}>
              <span className="truncate">
                {label(commit)}
                <small className="block truncate" title={commit.subject}>{commit.subject}</small>
              </span>
              {commit.hash === current?.hash && <Check />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
