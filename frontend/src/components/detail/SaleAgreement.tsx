import { useState, type ReactNode } from 'react'
import type { IdType, Vehicle } from '../../data/vehicles'
import {
  REQUIRED,
  downloadDocx,
  fmtIndian,
  printAgreement,
  rupeesInWords,
  type AgreementData,
} from '../../lib/agreement'
import { ID_LABEL, groupAadhaar, idError } from '../../lib/ids'
import { Icon } from '../Icon'
import { btn, input } from '../styles'
import { Modal } from '../ui'

const BUYER_KEY = 'star.agreement.buyer'
type Buyer = Pick<AgreementData, 'buyerName' | 'buyerAddress' | 'buyerPhone'>

/** The buyer is usually the same party every time, so remember the last one used. */
function loadBuyer(): Buyer {
  try {
    return { buyerName: '', buyerAddress: '', buyerPhone: '', ...JSON.parse(localStorage.getItem(BUYER_KEY) ?? '{}') }
  } catch {
    return { buyerName: '', buyerAddress: '', buyerPhone: '' }
  }
}

const today = () => {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 10)
}

export function SaleAgreementButton({ vehicle }: { vehicle: Vehicle }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button className={btn.secondary} onClick={() => setOpen(true)}>
        <Icon name="contract" className="text-lg" />
        Sale agreement
      </button>
      {open && <AgreementForm vehicle={vehicle} onClose={() => setOpen(false)} />}
    </>
  )
}

function AgreementForm({ vehicle: v, onClose }: { vehicle: Vehicle; onClose: () => void }) {
  const [d, setD] = useState<AgreementData>(() => ({
    date: today(),
    ownerName: '',
    ownerAddress: '',
    idType: v.owner.idType,
    idNumber: v.owner.idNumber,
    ownerPhone: '',
    ...loadBuyer(),
    carName: v.name,
    regNumber: v.plate,
    amount: '',
    amountWords: '',
  }))
  // Words follow the number until the user types their own wording.
  const [wordsEdited, setWordsEdited] = useState(false)
  const [tried, setTried] = useState(false)
  const [busy, setBusy] = useState<'docx' | 'pdf' | null>(null)
  const [error, setError] = useState('')

  const set = (patch: Partial<AgreementData>) => setD((cur) => ({ ...cur, ...patch }))
  const setAmount = (digits: string) =>
    set({ amount: digits, ...(wordsEdited ? {} : { amountWords: rupeesInWords(Number(digits)) }) })

  const missing = REQUIRED.filter((k) => !String(d[k]).trim() || (k === 'amount' && Number(d.amount) <= 0))
  const idErr = idError(d.idType, d.idNumber)
  const bad = (k: keyof AgreementData) => tried && missing.includes(k)

  const run = async (kind: 'docx' | 'pdf') => {
    setTried(true)
    setError('')
    if (missing.length || idErr) return
    try {
      localStorage.setItem(
        BUYER_KEY,
        JSON.stringify({ buyerName: d.buyerName, buyerAddress: d.buyerAddress, buyerPhone: d.buyerPhone }),
      )
    } catch {
      /* storage unavailable — not critical */
    }
    setBusy(kind)
    try {
      await (kind === 'docx' ? downloadDocx(d) : printAgreement(d))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <Modal
      title="Vehicle sale agreement"
      onClose={onClose}
      wide
      footer={
        <>
          <button className={btn.ghost} onClick={onClose}>Cancel</button>
          <button className={btn.secondary} disabled={!!busy} onClick={() => run('docx')}>
            <Icon name="description" className="text-lg" />
            {busy === 'docx' ? 'Preparing…' : 'Word (.docx)'}
          </button>
          <button className={btn.primary} disabled={!!busy} onClick={() => run('pdf')}>
            <Icon name="picture_as_pdf" className="text-lg" />
            {busy === 'pdf' ? 'Preparing…' : 'PDF'}
          </button>
        </>
      }
    >
      <form className="flex flex-col gap-6" onSubmit={(e) => e.preventDefault()}>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Fill in the details below. They are placed into the agreement. For PDF, choose “Save as PDF” in the print dialog.
        </p>

        <Group title="Seller (vehicle owner)">
          <Field label="Owner name" required invalid={bad('ownerName')}>
            <input className={input} value={d.ownerName} onChange={(e) => set({ ownerName: e.target.value })} autoFocus />
          </Field>
          <Field label="Owner phone">
            <input className={input} inputMode="tel" value={d.ownerPhone} onChange={(e) => set({ ownerPhone: e.target.value })} />
          </Field>
          <Field label="Owner address" required invalid={bad('ownerAddress')} wide>
            <input className={input} value={d.ownerAddress} onChange={(e) => set({ ownerAddress: e.target.value })} />
          </Field>
          <Field label="ID type">
            <div className="inline-flex self-start rounded-lg bg-slate-100 dark:bg-slate-800 p-0.5 text-xs font-medium">
              {(['aadhaar', 'pan'] as IdType[]).map((t) => (
                <button
                  type="button"
                  key={t}
                  onClick={() => t !== d.idType && set({ idType: t, idNumber: '' })}
                  className={`rounded-md px-3 py-2 transition ${
                    d.idType === t ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm' : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  {ID_LABEL[t]}
                </button>
              ))}
            </div>
          </Field>
          <Field label={`${ID_LABEL[d.idType]} number`} error={idErr}>
            {d.idType === 'aadhaar' ? (
              <input
                className={`${input} font-mono`}
                inputMode="numeric"
                autoComplete="off"
                placeholder="1234 5678 9012"
                value={groupAadhaar(d.idNumber)}
                onChange={(e) => set({ idNumber: e.target.value.replace(/\D/g, '').slice(0, 12) })}
              />
            ) : (
              <input
                className={`${input} font-mono uppercase`}
                autoComplete="off"
                placeholder="ABCDE1234F"
                maxLength={10}
                value={d.idNumber}
                onChange={(e) => set({ idNumber: e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '') })}
              />
            )}
          </Field>
        </Group>

        <Group title="Buyer">
          <Field label="Buyer name" required invalid={bad('buyerName')}>
            <input className={input} value={d.buyerName} onChange={(e) => set({ buyerName: e.target.value })} />
          </Field>
          <Field label="Buyer phone">
            <input className={input} inputMode="tel" value={d.buyerPhone} onChange={(e) => set({ buyerPhone: e.target.value })} />
          </Field>
          <Field label="Buyer address" required invalid={bad('buyerAddress')} wide>
            <input className={input} value={d.buyerAddress} onChange={(e) => set({ buyerAddress: e.target.value })} />
          </Field>
        </Group>

        <Group title="Vehicle and price">
          <Field label="Vehicle" required invalid={bad('carName')}>
            <input className={input} value={d.carName} onChange={(e) => set({ carName: e.target.value })} />
          </Field>
          <Field label="Registration number" required invalid={bad('regNumber')}>
            <input className={`${input} font-mono uppercase`} value={d.regNumber} onChange={(e) => set({ regNumber: e.target.value.toUpperCase() })} />
          </Field>
          <Field label="Agreed price (₹)" required invalid={bad('amount')} hint={d.amount ? `₹ ${fmtIndian(Number(d.amount))} /-` : undefined}>
            <input
              className={input}
              inputMode="numeric"
              value={d.amount}
              onChange={(e) => setAmount(e.target.value.replace(/\D/g, '').slice(0, 10))}
            />
          </Field>
          <Field label="Price in words">
            <input
              className={input}
              value={d.amountWords}
              onChange={(e) => {
                setWordsEdited(true)
                set({ amountWords: e.target.value })
              }}
            />
          </Field>
          <Field label="Agreement date" required invalid={bad('date')}>
            <input type="date" className={input} value={d.date} onChange={(e) => set({ date: e.target.value })} />
          </Field>
        </Group>

        {tried && missing.length > 0 && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">Fill in the fields marked in red to continue.</p>
        )}
        {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
      </form>
    </Modal>
  )
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="grid gap-3 sm:grid-cols-2">
      <legend className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</legend>
      {children}
    </fieldset>
  )
}

function Field({
  label,
  required,
  invalid,
  error,
  hint,
  wide,
  children,
}: {
  label: string
  required?: boolean
  invalid?: boolean
  error?: string | null
  hint?: string
  wide?: boolean
  children: ReactNode
}) {
  return (
    <label className={`flex flex-col gap-1.5 ${wide ? 'sm:col-span-2' : ''}`}>
      <span className={`text-xs font-medium ${invalid ? 'text-red-600 dark:text-red-400' : 'text-slate-600 dark:text-slate-400'}`}>
        {label}
        {required && ' *'}
        {hint && <span className="ml-2 font-mono text-slate-400 dark:text-slate-500">{hint}</span>}
      </span>
      <div className={invalid ? '[&_input]:border-red-400 dark:[&_input]:border-red-500' : ''}>{children}</div>
      {error && <span className="text-xs text-red-600 dark:text-red-400">{error}</span>}
    </label>
  )
}
