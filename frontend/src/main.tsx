import { useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUpRight,
  MessageSquareText,
  BookOpen,
  ChartNoAxesColumn,
  Plus,
  MapPin,
  CalendarDays,
  SlidersHorizontal,
  ListChecks,
  PackageCheck,
  Route,
  Clock3,
  Send,
  LoaderCircle,
  CornerDownRight,
  type LucideIcon,
} from 'lucide-react'
import {
  type Turn,
  type Memory,
  ApiError,
  request,
  measure,
  period,
  useRead,
} from './api'
import { Snapshot, Analytics, Handbook } from './data'
import { TurnCard } from './TurnCard'
import './style.css'

const august = 'How many orders were late in August 2018?'
const refund = 'Does a late delivery trigger an automatic refund?'
const state = 'Which state had the highest late rate?'
const starter: [LucideIcon, string, string][] = [
  [CalendarDays, 'Late deliveries', august],
  [Route, 'State ranking', state],
  [
    PackageCheck,
    'Delays and refunds',
    august + ' Should those customers automatically receive a refund?',
  ],
  [ListChecks, 'Review queue', 'Rank the sample orders for review.'],
]
function suggestions(mem: Memory) {
  const s = mem.scope
  if (!s) return [august, state, refund]
  const opts: string[] = []
  if (s.metric === 'late' || s.metric === 'rate') {
    if (s.period.length === 7) opts.push('Compare with the previous month')
    opts.push('Do those customers get an automatic refund?')
  } else opts.push('How many were late?')
  if (s.state !== 'SP') opts.push('And in São Paulo?')
  if (s.state) opts.push('All destinations')
  if (s.metric !== 'on_time') opts.push('How many were on time?')
  if (s.metric !== 'rate') opts.push('What was the late rate?')
  return opts
}
function Context({ mem }: { mem: Memory }) {
  const s = mem.scope
  return (
    <section className="card context">
      <h2>
        <SlidersHorizontal />
        Active context
      </h2>
      <dl>
        <div>
          <dt>
            <ChartNoAxesColumn />
            Measure
          </dt>
          <dd>{s ? measure[s.metric] : 'None selected'}</dd>
        </div>
        <div>
          <dt>
            <CalendarDays />
            Period
          </dt>
          <dd>{s ? period(s.period) || 'Full archive' : '—'}</dd>
        </div>
        <div>
          <dt>
            <MapPin />
            Destination
          </dt>
          <dd>{s?.label.split(' · ')[0] || '—'}</dd>
        </div>
        {mem.citation && (
          <div>
            <dt>
              <BookOpen />
              Policy
            </dt>
            <dd>{mem.citation}</dd>
          </div>
        )}
      </dl>
      <p className="muted">
        {s
          ? 'Short follow-ups keep these filters. Ask a complete question to change the scope.'
          : 'Ask a delivery question to set filters for follow-ups.'}
      </p>
    </section>
  )
}
function Assistant({ open }: { open: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [question, setQuestion] = useState(august)
  const [blocked, setBlocked] = useState(false)
  const text = useRef<HTMLTextAreaElement>(null)
  const session = useRef('')
  const latest = turns[0]
  const mem = latest?.memory || { citation: '', scope: null }
  const reminder =
    latest?.status === 'clarify' &&
    mem.scope?.metric === 'on_time' &&
    /refund/i.test(latest.question)
  async function ask(q: string) {
    if (pending || blocked || q.trim().length < 2) return
    setPending(true)
    setQuestion(q)
    setMessage('')
    try {
      if (!session.current)
        session.current = (
          await request<{ session: string }>('session', 'POST')
        ).session
      const t = await request<Turn>('ask', 'POST', session.current, {
        question: q.trim(),
        revision: latest?.revision ?? 0,
        draft: false,
      })
      setTurns((prev) => [t, ...prev].slice(0, 12))
      setQuestion('')
      if (window.innerWidth < 800)
        requestAnimationFrame(() =>
          document.getElementById('latest')?.scrollIntoView({ block: 'start' }),
        )
    } catch (e) {
      const expired = e instanceof ApiError && e.status === 410
      if (expired) {
        session.current = ''
        setTurns([])
      }
      if (e instanceof ApiError && e.status === 409) setBlocked(true)
      setMessage(
        e instanceof ApiError
          ? e.message
          : 'Could not reach the frontend server. Please try again.',
      )
    } finally {
      setPending(false)
    }
  }
  async function reset() {
    if (pending) return
    setPending(true)
    try {
      if (session.current) await request('session', 'DELETE', session.current)
      setMessage('')
      setTurns([])
      setQuestion('')
      session.current = ''
      setBlocked(false)
      requestAnimationFrame(() => text.current?.focus())
    } catch {
      setMessage('Could not clear this chat. Reload the page to begin a fresh chat.')
    } finally {
      setPending(false)
    }
  }
  return (
    <>
      <div className="hero">
        <div>
          <div className="kicker">Olist · Portfolio demo</div>
          <h1>Delivery assistant</h1>
          <p>
            Explore order history, compare deliveries and check support
            policies.
          </p>
        </div>
        <img src="/route.svg" alt="" />
      </div>
      <div className="workspace">
        <div className="maincol">
          <form
            className="card composer"
            onSubmit={(e) => {
              e.preventDefault()
              ask(question)
            }}
          >
            <div className="row">
              <label htmlFor="q">
                {latest ? 'Ask a follow-up' : 'Ask about deliveries'}
              </label>
              <button
                type="button"
                className="new"
                disabled={pending}
                onClick={reset}
              >
                <Plus />
                New chat
              </button>
            </div>
            <div className="inputbox">
              <textarea
                id="q"
                ref={text}
                maxLength={700}
                rows={2}
                value={question}
                readOnly={pending}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === 'Enter' &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault()
                    ask(question)
                  }
                }}
                placeholder={
                  latest ? 'Ask a follow-up or a new question…' : august
                }
              />
              <div className="row">
                <span className="muted">Read-only demo · Handbook citations</span>
                <button
                  type="submit"
                  className="primary"
                  disabled={pending || blocked || question.trim().length < 2}
                >
                  {pending ? (
                    <>
                      <LoaderCircle className="spin" />
                      Checking
                    </>
                  ) : (
                    <>
                      Ask <Send />
                    </>
                  )}
                </button>
              </div>
            </div>
            {message && (
              <p className="warn" role="alert">
                {message}
              </p>
            )}
            {latest && (
              <div className="pills">
                {suggestions(mem).map((q) => (
                  <button
                    type="button"
                    key={q}
                    disabled={pending || blocked}
                    onClick={() => ask(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </form>
          {!latest && (
            <section className="ideas">
              <h2>Try a question</h2>
              <div className="starters">
                {starter.map(([Icon, title, q]) => (
                  <button
                    key={title}
                    className="card starter"
                    disabled={pending || blocked}
                    onClick={() => ask(q)}
                  >
                    <span className="row">
                      <span className="box">
                        <Icon />
                      </span>
                      <ArrowUpRight />
                    </span>
                    <strong>{title}</strong>
                    <span>{q}</span>
                  </button>
                ))}
              </div>
            </section>
          )}
          <div id="latest" aria-live="polite">
            {reminder && (
              <div className="card helper">
                <p>
                  Your last question was about on-time orders. For late orders,
                  ask the policy question directly.
                </p>
                <button
                  disabled={pending || blocked}
                  onClick={() => ask(refund)}
                >
                  <CornerDownRight />
                  {refund}
                </button>
              </div>
            )}
            {turns.map((t) => (
              <TurnCard key={t.revision} t={t} />
            ))}
          </div>
        </div>
        <aside>
          <Context mem={mem} />
          <Snapshot open={open} />
          <div className="row session">
            <Clock3 />
            Chats reset on restart or after 30 idle minutes.
          </div>
        </aside>
      </div>
    </>
  )
}

const pages: [LucideIcon, string][] = [
  [MessageSquareText, 'Assistant'],
  [ChartNoAxesColumn, 'Analytics'],
  [BookOpen, 'Handbook'],
]
function App() {
  const [page, navigate] = useState(0)
  const health = useRead<{ stage: number; status: string }>('health')
  const online = health.data?.status === 'ok' && health.data.stage === 19
  const go = (i: number) => {
    navigate(i)
    window.scrollTo(0, 0)
    health.retry()
  }
  return (
    <>
      <header>
        <nav>
          <button className="brand" onClick={() => go(0)}>
            <ChartNoAxesColumn />
            <span>
              InsightFlow <b>AI</b>
            </span>
          </button>
          <div className="tabs">
            {pages.map(([Icon, title], i) => (
              <button
                key={title}
                onClick={() => go(i)}
                aria-current={i === page ? 'page' : undefined}
              >
                <Icon />
                {title}
              </button>
            ))}
          </div>
          <a href="/api/openapi.json" target="_blank" rel="noreferrer">
            API schema <ArrowUpRight />
          </a>
        </nav>
      </header>
      <main>
        {health.error || (health.data && !online) ? (
          <div role="alert" className="warn">
            Conversation API unavailable. The server may be waking up.{' '}
            <button onClick={health.retry}>Check again</button>
          </div>
        ) : null}
        <div hidden={page !== 0}>
          <Assistant open={() => go(1)} />
        </div>
        {page === 1 && <Analytics />}
        {page === 2 && <Handbook />}
        <footer>
          <span className="row">
            <span className={'dot' + (online ? ' on' : '')} />
            {online ? 'Conversation API connected' : 'Checking connection'} ·
            Read only
          </span>
          <span>
            <a href="https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce" target="_blank" rel="noreferrer">Olist data</a> · Aggregated under <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" target="_blank" rel="noreferrer">CC BY-NC-SA 4.0</a> · Fictional policies
          </span>
        </footer>
      </main>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
