import {
  ArrowUpRight,
  BookOpen,
  ChartColumn,
  ListChecks,
  ShieldCheck,
  CornerDownRight,
  ChevronDown,
} from 'lucide-react'
import { type Comparison, type Turn, type Part, fmt, label, pct } from './api'
import { DataTable } from './data'

const status = {
  ok: 'Answer',
  partial: 'Partial answer',
  clarify: 'More detail needed',
  abstain: 'No supported answer',
  unavailable: 'Source unavailable',
}
const names = {
  history: 'Historical result',
  policy: 'Fictional policy',
  queue: 'Sample review queue',
}

function Difference({ c }: { c: Comparison }) {
  const signed = (n: number, s: string) => (n > 0 ? '+' : '') + s
  const peak = Math.max(c.baseline.rate!, c.target.rate!, 0.001)
  return (
    <section className="difference">
      <div className="kicker">Requested month minus baseline</div>
      <strong>
        {signed(c.change_late, fmt(c.change_late))} late orders ·{' '}
        {signed(c.change_pp, c.change_pp.toFixed(3))} percentage points
      </strong>
      {[c.baseline, c.target].map((r, i) => (
        <div className="bar" key={r.label}>
          <span>{label(r.label.split(' · ').at(-1)!)}</span>
          <div>
            <i
              style={{
                width: (100 * r.rate!) / peak + '%',
                background: i ? '#087769' : '#76b8a9',
              }}
            />
          </div>
          <b>{pct(r.rate)}</b>
          <small>{fmt(r.late)} late</small>
        </div>
      ))}
      {c.warnings.map((w) => (
        <p className="warn" key={w}>
          {w}
        </p>
      ))}
      <a href={c.baseline_source} target="_blank" rel="noreferrer">
        Baseline data <ArrowUpRight />
      </a>
    </section>
  )
}

function Evidence({ p, c }: { p: Part; c?: Comparison }) {
  const Icon = { history: ChartColumn, policy: BookOpen, queue: ListChecks }[
    p.kind
  ]
  const badge =
    p.status !== 'ok'
      ? p.status
      : p.kind === 'policy'
        ? p.mode === 'hybrid'
          ? 'Hybrid search'
          : 'Keyword search'
        : p.kind === 'history'
          ? 'Rules v2'
          : 'Saved ranking'
  return (
    <div className="evidence">
      <div className="row">
        <h3>
          <Icon />
          {names[p.kind]}
        </h3>
        <small className="badge">{badge}</small>
      </div>
      <p className="answer">{p.text}</p>
      {p.scope && <p className="muted">{label(p.scope)}</p>}
      {p.draft && (
        <div className="draft">
          <b>Phi-3 draft · Review before use</b>
          <p>{p.draft}</p>
        </div>
      )}
      {p.warnings?.map((w) => (
        <p className="warn" key={w}>
          {w}
        </p>
      ))}
      {c && <Difference c={c} />}
      {p.rows?.length ? (
        <details>
          <summary>
            <ChevronDown />
            View underlying counts
          </summary>
          <DataTable rows={c ? [c.baseline, c.target] : p.rows} />
        </details>
      ) : null}
      {p.source && (
        <div className="sources">
          <a href={p.source} target="_blank" rel="noreferrer">
            {p.label}
            <ArrowUpRight />
          </a>
          <span>
            <ShieldCheck />
            {p.check}
          </span>
        </div>
      )}
    </div>
  )
}

export function TurnCard({ t }: { t: Turn }) {
  const c = t.comparison
  return (
    <article className="card turn">
      <div className="kicker">
        Turn {t.revision} · {status[t.status]}
      </div>
      <h2>{t.question}</h2>
      {t.follow_up && (
        <p className="resolved">
          <CornerDownRight />
          {t.resolved}
        </p>
      )}
      {!t.parts.length && <p className="warn">{t.answer}</p>}
      {t.parts.map((p) => (
        <Evidence p={p} key={p.kind} c={p.kind === 'history' ? c : undefined} />
      ))}
      {!!t.parts.length && (
        <details className="trace">
          <summary>
            <ChevronDown />
            Routing and source checks
          </summary>
          {c && (
            <p>
              <b>Baseline · {c.baseline_ms} ms</b>
              <br />
              {c.baseline_query}
              <br />
              {c.baseline_check}
            </p>
          )}
          {t.parts.map((p) => (
            <p key={p.kind}>
              <b>
                {names[p.kind]} · {p.ms} ms
              </b>
              <br />
              {p.query}
              <br />
              {p.check || p.status}
            </p>
          ))}
        </details>
      )}
    </article>
  )
}
