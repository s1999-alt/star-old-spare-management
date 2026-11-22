import { useMemo, useState } from 'react'
import { Icon } from '../components/Icon'
import { btn, input } from '../components/styles'
import { Modal } from '../components/ui'
import type { Vehicle } from '../data/vehicles'
import {
  createBroker,
  deleteBroker,
  updateBroker,
  useBrokers,
  type Broker,
  type BrokerInput,
} from '../lib/brokers'

type Editing = { mode: 'create' } | { mode: 'edit'; broker: Broker }

export function BrokersPage({ vehicles }: { vehicles: Vehicle[] }) {
  const brokers = useBrokers()
  const [query, setQuery] = useState('')
  const [editing, setEditing] = useState<Editing | null>(null)
  const [deleting, setDeleting] = useState<Broker | null>(null)

  const counts = useMemo(() => {
    const m = new Map<string, number>()
    for (const v of vehicles) {
      if (v.brokerId) m.set(v.brokerId, (m.get(v.brokerId) ?? 0) + 1)
    }
    return m
  }, [vehicles])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = [...brokers].sort((a, b) => a.name.localeCompare(b.name))
    if (!q) return list
    return list.filter((b) =>
      [b.name, b.phone, b.location, b.notes ?? ''].some((s) => s.toLowerCase().includes(q)),
    )
  }, [brokers, query])

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6 sm:px-6">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">Brokers (C/O)</h1>
          <span className="text-sm text-slate-500 dark:text-slate-400">{brokers.length} total</span>
        </div>
        <button className={btn.primary} onClick={() => setEditing({ mode: 'create' })}>
          <Icon name="person_add" className="text-lg" />
          Add broker
        </button>
      </div>

      <div className="relative">
        <Icon name="search" className="pointer-events-none absolute left-3 top-2.5 text-xl text-slate-400 dark:text-slate-500" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search broker name, phone, location or notes"
          className={`${input} pl-10`}
        />
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900">
        {/* Mobile: cards */}
        <ul className="divide-y divide-slate-100 dark:divide-slate-800 md:hidden">
          {filtered.map((b) => (
            <li key={b.id} className="flex flex-col gap-3 px-4 py-4">
              <div className="flex items-start justify-between gap-3">
                <Title b={b} />
                <Actions onEdit={() => setEditing({ mode: 'edit', broker: b })} onDelete={() => setDeleting(b)} />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
                <Contact b={b} />
                <span className="inline-flex items-center rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 font-medium text-slate-700 dark:text-slate-300">
                  {counts.get(b.id) ?? 0} vehicle{(counts.get(b.id) ?? 0) === 1 ? '' : 's'}
                </span>
              </div>
              {b.notes && <div className="text-xs text-slate-500 dark:text-slate-400">{b.notes}</div>}
            </li>
          ))}
        </ul>

        {/* Tablet/desktop: table */}
        <div className="hidden overflow-x-auto md:block">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-100 dark:border-slate-800 text-xs font-medium text-slate-400 dark:text-slate-500">
                <th scope="col" className="px-5 py-3">Broker</th>
                <th scope="col" className="px-3 py-3">Phone</th>
                <th scope="col" className="px-3 py-3">Location</th>
                <th scope="col" className="px-3 py-3">Vehicles (C/O)</th>
                <th scope="col" className="px-3 py-3">Notes</th>
                <th scope="col" className="px-3 py-3"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filtered.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="px-5 py-4"><Title b={b} /></td>
                  <td className="whitespace-nowrap px-3 py-4"><Contact b={b} /></td>
                  <td className="whitespace-nowrap px-3 py-4 text-sm text-slate-600 dark:text-slate-400">{b.location || '—'}</td>
                  <td className="whitespace-nowrap px-3 py-4 text-sm">
                    <span className="inline-flex items-center rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs font-medium text-slate-700 dark:text-slate-300">
                      {counts.get(b.id) ?? 0} vehicle{(counts.get(b.id) ?? 0) === 1 ? '' : 's'}
                    </span>
                  </td>
                  <td className="max-w-xs truncate px-3 py-4 text-sm text-slate-600 dark:text-slate-400">{b.notes || '—'}</td>
                  <td className="w-24 pr-4 text-right">
                    <Actions onEdit={() => setEditing({ mode: 'edit', broker: b })} onDelete={() => setDeleting(b)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {filtered.length === 0 && (
          <div className="px-4 py-14 text-center text-sm text-slate-400 dark:text-slate-500">
            {brokers.length === 0 ? 'No brokers yet. Add your first one.' : 'No brokers match your search.'}
          </div>
        )}
      </div>

      {editing && (
        <BrokerForm
          broker={editing.mode === 'edit' ? editing.broker : undefined}
          existing={brokers}
          onClose={() => setEditing(null)}
          onSave={(data) => {
            if (editing.mode === 'edit') updateBroker(editing.broker.id, data)
            else createBroker(data)
            setEditing(null)
          }}
        />
      )}

      {deleting && (
        <DeleteBroker
          broker={deleting}
          vehicleCount={counts.get(deleting.id) ?? 0}
          onClose={() => setDeleting(null)}
          onConfirm={() => {
            deleteBroker(deleting.id)
            setDeleting(null)
          }}
        />
      )}
    </main>
  )
}

function Title({ b }: { b: Broker }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-50 dark:bg-emerald-500/10 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
        <Icon name="handshake" className="text-base" />
      </div>
      <div className="min-w-0">
        <div className="truncate font-medium text-slate-900 dark:text-slate-100">{b.name}</div>
        <div className="text-xs text-slate-500 dark:text-slate-400">{b.location || 'Agent / Broker'}</div>
      </div>
    </div>
  )
}

function Contact({ b }: { b: Broker }) {
  if (!b.phone) return <span className="text-sm text-slate-400 dark:text-slate-500">—</span>
  return (
    <a
      href={`tel:${b.phone.replace(/\s+/g, '')}`}
      className="text-sm text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-400"
    >
      {b.phone}
    </a>
  )
}

function Actions({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  return (
    <div className="flex shrink-0 justify-end gap-1">
      <button className={btn.ghost} onClick={onEdit} aria-label="Edit" title="Edit">
        <Icon name="edit" className="text-lg" />
      </button>
      <button
        className={`${btn.ghost} hover:!bg-red-50 dark:hover:!bg-red-500/10 hover:!text-red-600 dark:hover:!text-red-400`}
        onClick={onDelete}
        aria-label="Delete"
        title="Delete"
      >
        <Icon name="delete" className="text-lg" />
      </button>
    </div>
  )
}

function BrokerForm({
  broker,
  existing,
  onClose,
  onSave,
}: {
  broker?: Broker
  existing: Broker[]
  onClose: () => void
  onSave: (data: BrokerInput) => void
}) {
  const [form, setForm] = useState({
    name: broker?.name ?? '',
    phone: broker?.phone ?? '',
    location: broker?.location ?? '',
    notes: broker?.notes ?? '',
  })
  const [errors, setErrors] = useState<Partial<Record<keyof typeof form, string>>>({})
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = (e: { preventDefault(): void }) => {
    e.preventDefault()
    const name = form.name.trim()
    const next: typeof errors = {}
    if (!name) next.name = 'Broker name is required.'
    else if (existing.some((b) => b.id !== broker?.id && b.name.toLowerCase() === name.toLowerCase()))
      next.name = `Broker "${name}" already exists.`
    setErrors(next)
    if (Object.keys(next).length) return
    onSave({
      name,
      phone: form.phone.trim(),
      location: form.location.trim(),
      notes: form.notes.trim(),
    })
  }

  return (
    <Modal
      title={broker ? `Edit ${broker.name}` : 'Add broker'}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={btn.secondary} onClick={onClose}>Cancel</button>
          <button type="submit" form="broker-form" className={btn.primary}>
            {broker ? 'Save changes' : 'Add broker'}
          </button>
        </>
      }
    >
      <form id="broker-form" onSubmit={submit} noValidate className="grid grid-cols-2 gap-4">
        <Field label="Broker Name" error={errors.name} className="col-span-2">
          <input autoFocus value={form.name} onChange={set('name')} placeholder="e.g. Ramesh Patel" className={input} />
        </Field>
        <Field label="Phone" optional className="col-span-2 sm:col-span-1">
          <input type="tel" value={form.phone} onChange={set('phone')} placeholder="98201 33421" className={input} />
        </Field>
        <Field label="Location / City" optional className="col-span-2 sm:col-span-1">
          <input value={form.location} onChange={set('location')} placeholder="e.g. Delhi NCR" className={input} />
        </Field>
        <Field label="Notes" optional className="col-span-2">
          <input value={form.notes} onChange={set('notes')} placeholder="e.g. Commercial & heavy vehicles" className={input} />
        </Field>
      </form>
    </Modal>
  )
}

function Field({
  label,
  error,
  optional,
  className = '',
  children,
}: {
  label: string
  error?: string
  optional?: boolean
  className?: string
  children: React.ReactNode
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${className}`}>
      <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
        {label}
        {optional && <span className="ml-1 font-normal text-slate-400 dark:text-slate-500">(optional)</span>}
      </span>
      {children}
      {error && <span className="text-xs text-red-600 dark:text-red-400">{error}</span>}
    </label>
  )
}

function DeleteBroker({
  broker,
  vehicleCount,
  onClose,
  onConfirm,
}: {
  broker: Broker
  vehicleCount: number
  onClose: () => void
  onConfirm: () => void
}) {
  const blocked = vehicleCount > 0
  return (
    <Modal
      title={`Delete ${broker.name}?`}
      onClose={onClose}
      footer={
        blocked ? (
          <button className={btn.secondary} onClick={onClose}>OK</button>
        ) : (
          <>
            <button className={btn.secondary} onClick={onClose}>Cancel</button>
            <button
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-red-600 px-3.5 text-sm font-medium text-white transition hover:bg-red-700"
              onClick={onConfirm}
            >
              Delete
            </button>
          </>
        )
      }
    >
      {blocked ? (
        <p className="flex items-start gap-2 text-sm text-slate-600 dark:text-slate-400">
          <Icon name="warning" className="text-lg text-amber-500" />
          <span>
            This broker still has {vehicleCount} vehicle{vehicleCount === 1 ? '' : 's'} assigned (C/O). Reassign them to another
            broker before deleting.
          </span>
        </p>
      ) : (
        <p className="text-sm text-slate-600 dark:text-slate-400">This broker will be removed permanently. This can't be undone.</p>
      )}
    </Modal>
  )
}
