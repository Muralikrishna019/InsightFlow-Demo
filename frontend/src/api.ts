import { useEffect, useState } from 'react'

export type Metric = 'late' | 'rate' | 'eligible' | 'purchases' | 'on_time'
export interface Memory {
  scope: { label: string; metric: Metric; period: string; state: string } | null
  citation: string
}
export interface Counts {
  purchases: number
  eligible: number
  late: number
}
export interface Group extends Counts {
  label: string
  on_time: number
  rate: number | null
}
export interface Aggregate extends Counts {
  month?: string
  state?: string
  late_pct: number | null
}
export interface Policy {
  code: string
  title: string
  heading: string
  text: string
  version: string
}
export interface Part {
  kind: 'history' | 'policy' | 'queue'
  status: string
  text: string
  query: string
  ms: number
  check?: string
  source?: string
  label?: string
  warnings?: string[]
  scope?: string
  code?: string
  draft?: string
  mode?: string
  rows?: Group[]
}
export interface Comparison {
  baseline: Group
  target: Group
  change_pp: number
  change_late: number
  baseline_source: string
  baseline_query: string
  baseline_check: string
  baseline_ms: number
  warnings: string[]
}
export interface Turn {
  question: string
  status: 'ok' | 'partial' | 'clarify' | 'abstain' | 'unavailable'
  parts: Part[]
  revision: number
  follow_up: boolean
  resolved: string | null
  answer: string
  memory: Memory
  comparison?: Comparison
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}
export async function request<T>(
  path: string,
  method = 'GET',
  key = '',
  body?: object,
  signal?: AbortSignal,
): Promise<T> {
  const headers: Record<string, string> = {}
  if (key) headers['X-Conversation'] = key
  if (body) headers['Content-Type'] = 'application/json'
  const res = await fetch('/api/' + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal,
  })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok || data === null)
    throw new ApiError(
      res.status,
      typeof data?.detail === 'string'
        ? data.detail
        : res.status === 422
          ? 'Enter a question of 2 to 700 characters.'
          : 'Service unavailable. Please try again.',
    )
  return data as T
}
export function useRead<T>(path: string) {
  const [count, refresh] = useState(0)
  const [read, set] = useState<{ url: string; data?: T; error?: string }>({
    url: '',
  })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    set({ url: path })
    request<T>(path, 'GET', '', undefined, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) set({ url: path, data })
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ url: path, error: e.message })
      })
    return () => controller.abort()
  }, [path, count])
  return {
    ...(read.url === path ? read : {}),
    retry: () => refresh((v) => v + 1),
  }
}
export const fmt = (n: number) => n.toLocaleString('en-US')
export const pct = (n: number | null) =>
  n == null ? 'N/A' : n.toFixed(3) + '%'
export const period = (s: string) =>
  /^\d{4}-\d{2}$/.test(s)
    ? new Date(s + '-01T12:00:00Z').toLocaleDateString('en-US', {
        month: 'long',
        year: 'numeric',
        timeZone: 'UTC',
      })
    : s
export const label = (s: string) => s.replace(/\b\d{4}-\d{2}\b/g, period)
export const measure = {
  late: 'Late orders',
  rate: 'Late rate',
  on_time: 'On time',
  eligible: 'Eligible orders',
  purchases: 'Purchases',
}
