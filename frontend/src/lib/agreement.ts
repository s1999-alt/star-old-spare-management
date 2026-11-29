import JSZip from 'jszip'
import templateUrl from '../assets/sale-agreement-template.docx?url'
import logoUrl from '../assets/star-logo.png?url'
import type { IdType } from '../data/vehicles'
import { ID_LABEL, groupAadhaar } from './ids'

export interface AgreementData {
  date: string // yyyy-mm-dd
  ownerName: string
  ownerAddress: string
  idType: IdType
  idNumber: string
  ownerPhone: string
  buyerName: string
  buyerAddress: string
  buyerPhone: string
  carName: string
  regNumber: string
  amount: string // digits only
  amountWords: string
}

/** Fields the agreement cannot be generated without. */
export const REQUIRED: (keyof AgreementData)[] = [
  'date',
  'ownerName',
  'ownerAddress',
  'buyerName',
  'buyerAddress',
  'carName',
  'regNumber',
  'amount',
]

const BLANK = '__________'

// ---------------------------------------------------------------- amount in words (Indian system)

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen']
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']

function below1000(n: number): string {
  const parts: string[] = []
  if (n >= 100) {
    parts.push(`${ONES[Math.floor(n / 100)]} Hundred`)
    n %= 100
  }
  if (n >= 20) parts.push(TENS[Math.floor(n / 10)], ONES[n % 10])
  else if (n > 0) parts.push(ONES[n])
  return parts.filter(Boolean).join(' ')
}

/** 25000 → "Twenty Five Thousand Rupees Only" (lakh/crore grouping). */
export function rupeesInWords(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return ''
  const units: [number, string][] = [
    [10_000_000, 'Crore'],
    [100_000, 'Lakh'],
    [1_000, 'Thousand'],
  ]
  const parts: string[] = []
  for (const [size, label] of units) {
    const q = Math.floor(n / size)
    if (q) parts.push(`${below1000(q)} ${label}`)
    n %= size
  }
  if (n) parts.push(below1000(n))
  return `${parts.join(' ')} Rupees Only`
}

export const fmtIndian = (n: number) => n.toLocaleString('en-IN')

// ---------------------------------------------------------------- placeholder filling

const fmtDate = (iso: string) => iso.split('-').reverse().join('/')

/** Template placeholder → value. Names match the {…} markers in the .docx exactly. */
function tokens(d: AgreementData): Record<string, string> {
  const amount = Number(d.amount)
  const id = d.idType === 'aadhaar' ? groupAadhaar(d.idNumber) : d.idNumber
  return {
    Date: fmtDate(d.date),
    'Vehicle Owner Name': d.ownerName,
    'Address of Vehicle Owner': d.ownerAddress,
    'Pan/Aadhar ID': ID_LABEL[d.idType],
    'Unique Number': id,
    'Vehicle Owner Phone': d.ownerPhone,
    'Buyer Name': d.buyerName,
    'Buyer Address': d.buyerAddress,
    'Buyer Phone': d.buyerPhone,
    'Car Name': d.carName,
    'Vehicle Reg Number': d.regNumber,
    'Amount in number': fmtIndian(amount),
    'Amount in name': d.amountWords || rupeesInWords(amount),
  }
}

const escXml = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const escHtml = (s: string) => escXml(s).replace(/"/g, '&quot;')

function fill(text: string, map: Record<string, string>, esc: (s: string) => string) {
  return text.replace(/\{([^{}]+)\}/g, (whole, key: string) =>
    key in map ? esc(map[key].trim() || BLANK) : whole,
  )
}

const fileBase = (d: AgreementData) => `Vehicle Sale Agreement - ${d.regNumber || 'draft'}`

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

// ---------------------------------------------------------------- Word

/** Fills the original agreement .docx so fonts, logo and layout are preserved exactly. */
export async function downloadDocx(d: AgreementData) {
  const res = await fetch(templateUrl)
  if (!res.ok) throw new Error('Could not load the agreement template')
  const zip = await JSZip.loadAsync(await res.arrayBuffer())
  const file = zip.file('word/document.xml')
  if (!file) throw new Error('Agreement template is corrupt')
  zip.file('word/document.xml', fill(await file.async('string'), tokens(d), escXml))
  const blob = await zip.generateAsync({
    type: 'blob',
    mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  })
  download(blob, `${fileBase(d)}.docx`)
}

// ---------------------------------------------------------------- PDF (browser print → "Save as PDF")

const PAGE_CSS = `
  @page { size: A4; margin: 15mm 25.4mm 20mm; }
  * { box-sizing: border-box; }
  html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { margin: 0; color: #2c3e50; font: 9.5pt/1.65 'Noto Sans Malayalam','Malayalam Sangam MN','Kartika','Nirmala UI',Inter,system-ui,sans-serif; }
  .head { display: flex; justify-content: space-between; align-items: center; padding-bottom: 2mm; border-bottom: 1.5pt solid #0f294a; }
  .head img { height: 16.5mm; }
  .head .addr { text-align: right; font-size: 8.5pt; line-height: 1.3; color: #334155; }
  h1 { margin: 5mm 0 1mm; text-align: center; font-size: 11.5pt; color: #0f294a; }
  .date { text-align: right; font-size: 9pt; color: #334155; margin: 0 0 6mm; }
  table { width: 100%; border-collapse: collapse; font-size: 8.5pt; line-height: 1.35; color: #1e293b; }
  td { border: 0.5pt solid #cbd5e1; padding: 1.8mm 2mm; vertical-align: top; }
  td.k { width: 32%; background: #f1f5f9; font-weight: 700; color: #0f294a; }
  p { margin: 2.8mm 0 0; }
  .sign { margin-top: 12mm; display: flex; gap: 10mm; break-inside: avoid; }
  .sign > div { flex: 1; font-size: 8.5pt; line-height: 1.35; }
  .sign .who { font-weight: 700; color: #0f294a; margin-bottom: 11mm; }
  .sign .name { font-weight: 700; color: #1e293b; }
  .foot { margin-top: 8mm; text-align: center; font-size: 8pt; color: #64748b; }
`

function printHtml(d: AgreementData) {
  const t = tokens(d)
  const v = (key: string) => escHtml(t[key].trim() || BLANK)
  const f = (s: string) => fill(s, t, escHtml)
  const logo = new URL(logoUrl, location.href).href

  return `<!DOCTYPE html><html lang="ml"><head><meta charset="utf-8"><title>${escHtml(fileBase(d))}</title><style>${PAGE_CSS}</style></head><body>
<div class="head"><img src="${logo}" alt="Star Old Spare Parts"><div class="addr">Panayil, Pappaly, Mannancherry P.O.,<br>Alappuzha, Kerala, 688538<br>Ph: 9567904312, 9995604794, 9074814081<br>Email: staroldspare@gmail.com</div></div>
<h1>വാഹന വില്പന കരാർ | VEHICLE SALE &amp; SCRAPPING AGREEMENT</h1>
<div class="date"><b>Date:</b> ${v('Date')}</div>
<table>
<tr><td class="k">ഒന്നാം കക്ഷികൾ<br>(First Parties / Sellers)</td><td>1. <b>${v('Vehicle Owner Name')}</b>, ${v('Address of Vehicle Owner')} (<i>${v('Pan/Aadhar ID')}: ${v('Unique Number')}</i>, Mob: ${v('Vehicle Owner Phone')})</td></tr>
<tr><td class="k">രണ്ടാം കക്ഷി<br>(Second Party / Buyer)</td><td><b>${v('Buyer Name')}</b>, ${v('Buyer Address')}</td></tr>
<tr><td class="k">വാഹന വിവരങ്ങൾ<br>(Vehicle Details)</td><td><b>${v('Car Name')}</b> | Reg. No.: <b>${v('Vehicle Reg Number')} (Mob: ${v('Buyer Phone')})</b></td></tr>
<tr><td class="k">വില (Agreed Price)</td><td><b>₹ ${v('Amount in number')} /-</b> (${v('Amount in name')})</td></tr>
</table>
<p>${f('{Date} തീയതിയിൽ, {Address of Vehicle Owner} {Vehicle Owner Name} ({Pan/Aadhar ID}: {Unique Number}, മൊബൈൽ: {Vehicle Owner Phone}) ഒന്നാം കക്ഷിയായും, {Buyer Address} {Buyer Name} രണ്ടാം കക്ഷിയായും എഴുതി പിടിച്ച വാഹന വില്പന കരാർ.')}</p>
<p>${f('{Vehicle Reg Number} എന്ന് രജിസ്ട്രേഷൻ നമ്പരുള്ള {Car Name} വാഹനം നമ്മളിൽ ഒന്നാം കക്ഷിക്ക് അവകാശപ്പെട്ടതും കൈവശത്തിലും സ്വന്തം രജിസ്ട്രേഷനുള്ളതുമാകുന്നു. ടി വാഹനം ഉപയോഗശൂന്യമായതിനാൽ രണ്ടാം കക്ഷിക്ക് പൊളിച്ചെടുക്കുന്നതിനായി സമ്മതിച്ചു വിലയായ {Amount in number}/- രൂപ നിശ്ചയിച്ചു ഒന്നാം കക്ഷി വിൽക്കുന്നതിനും രണ്ടാം കക്ഷി വാങ്ങുന്നതിനും സമ്മതിച്ചിരിക്കുന്നു.')}</p>
<p>${f('ടി {Amount in number}/- രൂപയും ഒന്നാം കക്ഷി രണ്ടാം കക്ഷിയിൽ നിന്നും നാളിതുരൊകം പറ്റി ബോധ്യപ്പെട്ടു താക്കോലും ടി വാഹനം പൊളിച്ചെടുക്കുന്നതിന് ആവശ്യമായ പേപ്പറുകളും സഹിതം കൈവശപ്പെടുത്തി കൊടുത്തിരിക്കുകയാൽ രണ്ടാം കക്ഷിക്ക് പ്രസ്തുത വാഹനം പൊളിച്ചെടുക്കുന്നതിന് ഒന്നാം കക്ഷി ഇതിനാൽ പൂർണ്ണമായി സമ്മതിച്ചിരിക്കുന്നു.')}</p>
<p>ടി വാഹനത്തെ സംബന്ധിച്ച് നാളിതുവരെയുള്ള സകല ചാർജുകൾക്കും RTO സംബന്ധമായ പേപ്പറുകൾക്കും ഫൈനാൻസ് വല്ലതുമുണ്ടെങ്കിൽ അടച്ച് തീർക്കുന്നതിനും ഒന്നാം കക്ഷി ഉത്തരവാദിയായിരിക്കുന്നതും ആകുന്നു. ഇപ്രകാരം പരസ്പരം സമ്മതിച്ചു ഈ വാഹന കരാർ എഴുതി ഒപ്പിടുന്നു.</p>
<div class="sign">
<div><div class="who">ഒന്നാം കക്ഷി (Owner of Car / First Party)</div><div class="name">${v('Vehicle Owner Name')}</div>Sign: ___________________________</div>
<div><div class="who">രണ്ടാം കക്ഷി (Scrap Car Buyer / Second Party)</div><div class="name">${v('Buyer Name')}</div>Sign: ___________________________</div>
</div>
<div class="foot">ഇത് കമ്പ്യൂട്ടർ പ്രിന്റ് ആകുന്നു. ഇതിൽ വെട്ടിത്തിരുത്തില്ല. (Computer-generated print — no alterations or erasures.)</div>
</body></html>`
}

/** Opens the print dialog on a clean copy of the agreement; choose "Save as PDF". */
export async function printAgreement(d: AgreementData) {
  const frame = document.createElement('iframe')
  frame.setAttribute('aria-hidden', 'true')
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0'
  document.body.appendChild(frame)

  await new Promise<void>((resolve) => {
    frame.onload = () => resolve()
    frame.srcdoc = printHtml(d)
  })
  const win = frame.contentWindow!
  // Malayalam shaping and the logo must be ready before the print preview is captured.
  await Promise.all([
    win.document.fonts.ready,
    ...Array.from(win.document.images).map((img) => img.decode().catch(() => {})),
  ])

  // Browsers take the default PDF file name from the top-level page title.
  const title = document.title
  document.title = fileBase(d)
  const cleanup = () => {
    document.title = title
    frame.remove()
  }
  win.addEventListener('afterprint', cleanup, { once: true })
  win.focus()
  win.print()
}
