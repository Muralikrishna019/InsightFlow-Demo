import { useState } from 'react'
import {
  ArrowUpRight,
  ArrowRight,
  Search,
  Download,
  RefreshCw,
  BookOpen,
  BarChart3,
} from 'lucide-react'
import {
  type Aggregate,
  type Group,
  type Policy,
  fmt,
  label,
  pct,
  useRead,
} from './api'

export function Notice({
  error,
  retry,
}: {
  error?: string
  retry: () => void
}) {
  return error ? (
    <div role="alert" className="warn">
      {error}{' '}
      <button onClick={retry}>
        <RefreshCw />
        Retry
      </button>
    </div>
  ) : (
    <p role="status">Loading…</p>
  )
}

export function DataTable({ rows }: { rows: Group[] }) {
  return (
    <div className="scroll" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {[
              'Group',
              'Purchases',
              'Eligible',
              'Late',
              'On time',
              'Late rate',
            ].map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <td>{label(r.label)}</td>
              <td>{fmt(r.purchases)}</td>
              <td>{fmt(r.eligible)}</td>
              <td>{fmt(r.late)}</td>
              <td>{fmt(r.on_time)}</td>
              <td>
                <strong>{pct(r.rate)}</strong>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Snapshot({ open }: { open: () => void }) {
  const { data, error, retry } = useRead<Aggregate>('analytics/summary')
  const p = data?.late_pct
  return (
    <section className="card snapshot">
      <h2>
        <BarChart3 />
        Delivery snapshot
      </h2>
      <p className="muted">All destinations · Full archive</p>
      {data ? (
        <>
          <div className="row stats">
            <div
              className="donut"
              style={{
                background:
                  'conic-gradient(#ef9553 ' + (p ?? 0) + '%,#128878 0)',
              }}
            >
              <div>
                <strong>{pct(p ?? null)}</strong>
                <small>Late rate</small>
              </div>
            </div>
            <div className="legend">
              <span>
                <i />
                {fmt(data.eligible - data.late)} <small>on time</small>
              </span>
              <span>
                <i />
                {fmt(data.late)} <small>late</small>
              </span>
            </div>
          </div>
          <p className="muted">
            {fmt(data.eligible)} eligible orders out of {fmt(data.purchases)}{' '}
            purchases
          </p>
        </>
      ) : (
        <Notice error={error} retry={retry} />
      )}
      <button className="textbtn" onClick={open}>
        Explore analytics <ArrowRight />
      </button>
    </section>
  )
}

function exportRows(rows: Group[]) {
  const csv = [
    'Group,Purchases,Eligible,Late,On time,Late rate (%)',
    ...rows.map((r) =>
      [r.label, r.purchases, r.eligible, r.late, r.on_time, r.rate ?? ''].join(
        ',',
      ),
    ),
  ].join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob([csv], { type: 'text/csv;charset=utf-8' }),
  )
  link.download = 'delivery-breakdown.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}

export function Analytics() {
  const months = useRead<Aggregate[]>('analytics/monthly')
  const states = useRead<Aggregate[]>('analytics/states')
  const [monthly, group] = useState(true)
  const [filter, setFilter] = useState('')
  const [sort, setSort] = useState('group')
  const [min, setMin] = useState(false)
  const path =
    'analytics/' +
    (monthly ? 'monthly' : 'states') +
    (filter
      ? '?' + (monthly ? 'state=' : 'month=') + encodeURIComponent(filter)
      : '')
  const filtered = useRead<Aggregate[]>(filter ? path : '')
  const { data, error, retry } = filter ? filtered : monthly ? months : states
  const options = monthly ? states : months
  const rows: Group[] = (data ?? [])
    .filter((r) => !min || r.eligible >= 30)
    .map((r) => ({
      label: (monthly ? r.month : r.state)!,
      purchases: r.purchases,
      eligible: r.eligible,
      late: r.late,
      on_time: r.eligible - r.late,
      rate: r.late_pct,
    }))
  if (sort === 'rate') rows.sort((a, b) => (b.rate ?? -1) - (a.rate ?? -1))
  if (sort === 'late') rows.sort((a, b) => b.late - a.late)
  const worst = rows
    .filter((r) => r.rate !== null)
    .sort((a, b) => b.rate! - a.rate!)
    .slice(0, 5)
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Delivery analytics</h1>
          <p>
            Explore historical Olist orders by purchase month or destination
            state.
          </p>
        </div>
        <button
          className="outline"
          disabled={!rows.length}
          onClick={() => exportRows(rows)}
        >
          <Download />
          Export CSV
        </button>
      </div>
      <section className="card">
        <div className="filters">
          <label>
            Group by
            <select
              value={monthly ? 'month' : 'state'}
              onChange={(e) => {
                group(e.target.value === 'month')
                setFilter('')
              }}
            >
              <option value="month">Purchase month</option>
              <option value="state">Destination state</option>
            </select>
          </label>
          <label>
            {monthly ? 'Destination' : 'Purchase month'}
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="">All {monthly ? 'states' : 'months'}</option>
              {options.data?.map((d) => {
                const v = (monthly ? d.state : d.month)!
                return (
                  <option key={v} value={v}>
                    {label(v)}
                  </option>
                )
              })}
            </select>
          </label>
          <label>
            Sort by
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="group">{monthly ? 'Month' : 'State'}</option>
              <option value="rate">Highest late rate</option>
              <option value="late">Most late orders</option>
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={min}
              onChange={(e) => setMin(e.target.checked)}
            />
            30+ eligible orders
          </label>
        </div>
        {options.error && (
          <Notice error={options.error} retry={options.retry} />
        )}
        {!data ? (
          <Notice error={error} retry={retry} />
        ) : !rows.length ? (
          <p className="warn">No groups match these filters.</p>
        ) : (
          <>
            {worst.length > 0 && (
              <div className="ranking">
                <h2>Highest late rates</h2>
                {worst.map((row) => (
                  <div className="bar" key={row.label}>
                    <span>{label(row.label)}</span>
                    <div>
                      <i
                        style={{
                          width: (100 * row.rate!) / (worst[0].rate || 1) + '%',
                        }}
                      />
                    </div>
                    <b>{pct(row.rate)}</b>
                    <small>{fmt(row.eligible)} eligible</small>
                  </div>
                ))}
              </div>
            )}
            {rows.some((r) => r.eligible < 30) && (
              <p className="warn">
                Some groups have fewer than 30 eligible orders. A single late
                order can shift the rate substantially.
              </p>
            )}
            <DataTable rows={rows} />
            <div className="sources">
              <span>{rows.length} groups · Dates refer to purchases</span>
              <a
                href={'/api/' + path}
                target="_blank"
                rel="noreferrer"
              >
                Snapshot data <ArrowUpRight />
              </a>
            </div>
          </>
        )}
      </section>
    </>
  )
}

export function Handbook() {
  const { data, error, retry } = useRead<Policy[]>('policies')
  const [term, set] = useState('')
  const list = data?.filter((d) =>
    [d.title, d.text, d.heading, d.code]
      .join(' ')
      .toLowerCase()
      .includes(term.toLowerCase().trim()),
  )
  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Policy handbook</h1>
          <p>
            Fictional training policies for this demo. No orders are changed.
          </p>
        </div>
      </div>
      <section className="card">
        <label className="search">
          <Search />
          <input
            type="search"
            value={term}
            onChange={(e) => set(e.target.value)}
            placeholder="Search policies by keyword or section ID"
            aria-label="Search policies"
          />
        </label>
        {!list ? (
          <Notice error={error} retry={retry} />
        ) : (
          <>
            <p className="muted">
              {list.length} {list.length === 1 ? 'section' : 'sections'}
            </p>
            {list.map((d) => (
              <details className="doc" key={d.code}>
                <summary>
                  <BookOpen />
                  {d.heading} <span>{d.code}</span>
                </summary>
                <p>{d.text}</p>
                <div className="sources">
                  {d.title} · {d.version}
                  <a
                    href={'/api/policies/' + d.code}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open source <ArrowUpRight />
                  </a>
                </div>
              </details>
            ))}
          </>
        )}
      </section>
    </>
  )
}
