import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Check, ChevronDown, Download, FileCode, Folder, Image, ListFilter, Lock, Monitor, Moon, PanelLeft, Search, Sun, X,
} from 'lucide-react'
import { filterGroups, searchText, type Plan, type Settings } from './plan'
import { Status } from './cards'
import { HistoryPicker, type Timeline } from './history'
import type { ExportFormat } from './export'

type Props = {
  plan: Plan
  settings: Settings
  change: (patch: Partial<Settings>) => void
  visible: Set<string>
  visit: (id: string) => void
  download?: (format: ExportFormat, includeStatus: boolean) => void
  timeline: Timeline
  toggleStatus: () => void
  statusOpen: boolean
  unavailable: boolean
  busy: boolean
}

const themes = { system: Monitor, light: Sun, dark: Moon }

export function Toolbar({
  plan, settings, change, visible, visit, download, busy, timeline, toggleStatus, statusOpen, unavailable,
}: Props) {
  const [menu, setMenu] = useState('')
  const [includeStatus, setIncludeStatus] = useState(false)
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState(0)
  const search = useRef<HTMLInputElement>(null)
  const header = useRef<HTMLElement>(null)
  const exportButton = useRef<HTMLButtonElement>(null)
  const { theme, filters, hide } = settings
  const ThemeIcon = themes[theme]
  const count = Object.values(filters).flat().length
  const results =
    menu === 'search'
      ? plan.cards.filter((c) => searchText(c, plan.config).includes(query.trim().toLowerCase()))
      : []
  const active = Math.min(results.length - 1, index)

  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (e.target instanceof Element && e.target.closest('dialog')) return
      if (!unavailable && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        search.current?.focus()
        search.current?.select()
        setMenu('search')
      }
      if (e.key === 'Escape' && menu) {
        e.stopImmediatePropagation()
        setMenu('')
        if (menu === 'history') header.current?.querySelector<HTMLButtonElement>('.revision')?.focus()
        if (menu === 'export') exportButton.current?.focus()
        search.current?.blur()
      }
    }
    function outside(e: PointerEvent) {
      if (!header.current?.contains(e.target as HTMLElement)) setMenu('')
    }
    window.addEventListener('keydown', keyboard, true)
    window.addEventListener('pointerdown', outside)
    return () => {
      window.removeEventListener('keydown', keyboard, true)
      window.removeEventListener('pointerdown', outside)
    }
  }, [menu, unavailable])

  useEffect(() => {
    header.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' })
  }, [active, query])

  function toggle(key: string, value: string) {
    const next = { ...filters }
    const group = next[key] ?? []
    next[key] = group.includes(value) ? group.filter((v) => v !== value) : [...group, value]
    if (!next[key].length) delete next[key]
    change({ filters: next })
  }

  function pick(id: string) {
    visit(id)
    setMenu('')
    setQuery('')
    setIndex(0)
    search.current?.blur()
  }

  function choose(format: ExportFormat) {
    setMenu('')
    download?.(format, includeStatus)
  }

  function option(label: string, name: string, icon: ReactNode) {
    return (
      <button
        disabled={unavailable}
        aria-expanded={menu === name}
        title={label}
        onClick={() => setMenu(menu === name ? '' : name)}
      >
        {icon}
      </button>
    )
  }

  return (
    <header ref={header}>
      <div className="brand flex items-center gap-2">
        <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden>
          <rect width="32" height="32" rx="9" fill="#345BE8" />
          <path stroke="white" strokeWidth="2" d="M8 16h4c5 0 2-8 8-8h3m-11 8c5 0 2 8 8 8h3" />
          <g fill="white">
            <rect x="5" y="12.5" width="7" height="7" rx="2" />
            <rect x="20" y="5" width="6" height="6" rx="1.5" />
            <rect x="20" y="21" width="6" height="6" rx="1.5" />
          </g>
        </svg>
        PlanJa
      </div>
      <div className="project flex items-center gap-2">
        <Folder />
        <span className="truncate" title={plan.name}>
          {plan.name}
        </span>
      </div>
      {(download || plan.statusMarkdown) && (
        <button
          title="Project status"
          aria-pressed={statusOpen}
          aria-controls={statusOpen ? 'project-status' : undefined}
          disabled={unavailable}
          onClick={() => {
            setMenu('')
            toggleStatus()
          }}
        >
          <PanelLeft />
          <span className="caption">Status</span>
        </button>
      )}
      <HistoryPicker
        timeline={timeline}
        open={menu === 'history'}
        toggle={(show) => setMenu(show ? 'history' : '')}
        disabled={busy}
      />
      <div className="search relative flex items-center gap-2">
        <Search />
        <input
          ref={search}
          disabled={unavailable}
          placeholder="Search deliverables"
          aria-label="Search deliverables"
          value={query}
          onFocus={() => setMenu('search')}
          onClick={() => setMenu('search')}
          onChange={(e) => {
            setMenu('search')
            setQuery(e.target.value)
            setIndex(0)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && results[active]) pick(results[active].id)
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
              e.preventDefault()
              setIndex(Math.max(0, Math.min(results.length - 1, active + (e.key === 'ArrowDown' ? 1 : -1))))
            }
          }}
        />
        {query ? (
          <button
            title="Clear search"
            onClick={() => {
              setQuery('')
              setIndex(0)
              search.current?.focus()
            }}
          >
            <X />
          </button>
        ) : (
          <kbd>Ctrl K</kbd>
        )}
        {!unavailable && menu === 'search' && (
          <div className="popover results" role="listbox">
            {!results.length && <p>No matching deliverables</p>}
            {results.map((card, i) => (
              <button key={card.id} role="option" aria-selected={i === active} onClick={() => pick(card.id)}>
                <span className="truncate">
                  <b>{card.id}</b> {card.title}
                  {!visible.has(card.id) && <small className="block">Clear filters and open</small>}
                </span>
                <Status card={card} config={plan.config} />
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="relative filter">
        {option(
          'Filters',
          'filters',
          <>
            <ListFilter />
            <span className="caption">Filters</span>
            {count > 0 && <b>{count}</b>}
          </>,
        )}
        {menu === 'filters' && (
          <div className="popover filters">
            <div className="flex items-center justify-between">
              <strong>Filters</strong>
              <button onClick={() => change({ filters: {} })}>Clear all</button>
            </div>
            <div className="segments flex">
              {['Dim others', 'Hide others'].map((label, i) => (
                <button key={label} aria-pressed={hide === !!i} onClick={() => change({ hide: !!i })}>
                  {label}
                </button>
              ))}
            </div>
            {filterGroups(plan).map(({ key, title, options }) => (
              <fieldset key={key}>
                <legend>{title}</legend>
                {options.map(({ value, label }) => (
                  <label key={value}>
                    <input
                      type="checkbox"
                      checked={filters[key]?.includes(value) ?? false}
                      onChange={() => toggle(key, value)}
                    />
                    {label}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
        )}
      </div>
      <div className="relative theme">
        {option('Theme', 'theme', <ThemeIcon />)}
        {menu === 'theme' && (
          <div className="popover">
            {(Object.keys(themes) as (keyof typeof themes)[]).map((t) => {
              const Icon = themes[t]
              return (
                <button
                  key={t}
                  className="capitalize"
                  onClick={() => {
                    change({ theme: t })
                    setMenu('')
                  }}
                >
                  <Icon />
                  {t}
                  {t === theme && <Check className="ml-auto" />}
                </button>
              )
            })}
          </div>
        )}
      </div>
      {download ? (
        <div
          className="relative"
          onBlur={(e) => {
            if (menu === 'export' && e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setMenu('')
          }}
        >
          <button
            ref={exportButton}
            className="primary"
            disabled={(!visible.size && !plan.annotations.length) || busy || unavailable}
            aria-expanded={menu === 'export'}
            title="Export map"
            onClick={() => {
              setIncludeStatus(false)
              setMenu(menu === 'export' ? '' : 'export')
            }}
          >
            <Download />
            <span className="caption">{busy ? 'Exporting…' : 'Export…'}</span>
            <ChevronDown size={14} />
          </button>
          {menu === 'export' && (
            <div className="popover export-options">
              <button onClick={() => choose('png')} aria-label="PNG">
                <Image />
                <span>PNG<small>Image of the map</small></span>
              </button>
              <button onClick={() => choose('html')} aria-label="Standalone HTML">
                <FileCode />
                <span>Standalone HTML<small>Interactive map with card details</small></span>
              </button>
              {plan.statusMarkdown?.trim() && (
                <label>
                  <input
                    type="checkbox"
                    checked={includeStatus}
                    onChange={(e) => setIncludeStatus(e.target.checked)}
                  />
                  Include project status in HTML
                </label>
              )}
            </div>
          )}
        </div>
      ) : (
        <span className="flex items-center gap-2" title="Read-only copy">
          <Lock /><span className="caption">Read-only</span>
        </span>
      )}
    </header>
  )
}
