import { useSyncExternalStore } from 'react'

export interface Broker {
  id: string // referenced by Vehicle.brokerId
  name: string
  phone: string
  location: string
  notes?: string
}

export type BrokerInput = Omit<Broker, 'id'>

const SEED: Broker[] = [
  { id: 'b01', name: 'Ramesh Patel', phone: '98201 33421', location: 'Delhi NCR', notes: 'Commercial & heavy vehicles' },
  { id: 'b02', name: 'Manoj Sharma', phone: '98112 44510', location: 'Pune', notes: 'Private cars & SUVs' },
  { id: 'b03', name: 'Suresh Kumar', phone: '98450 77123', location: 'Haryana', notes: 'Insurance salvage & scrap pool' },
  { id: 'b04', name: 'Anil Yadav', phone: '98711 88902', location: 'Noida', notes: 'Fleet disposals' },
  { id: 'b05', name: 'Deepak Verma', phone: '98990 12345', location: 'Delhi', notes: 'Auction lots' },
]

// In-memory store until a backend exists; changes survive navigation but not a reload.
let brokers = SEED
const listeners = new Set<() => void>()

function commit(next: Broker[]) {
  brokers = next
  listeners.forEach((l) => l())
}

function subscribe(cb: () => void) {
  listeners.add(cb)
  return () => listeners.delete(cb)
}

export const useBrokers = () => useSyncExternalStore(subscribe, () => brokers)

export const createBroker = (input: BrokerInput) =>
  commit([...brokers, { ...input, id: `b-${crypto.randomUUID()}` }])

export const updateBroker = (id: string, input: BrokerInput) =>
  commit(brokers.map((b) => (b.id === id ? { ...input, id } : b)))

export const deleteBroker = (id: string) => commit(brokers.filter((b) => b.id !== id))

/** Look up a broker's name by id; falls back to raw id or empty string. */
export function useBrokerLabel() {
  const list = useBrokers()
  return (id?: string) => {
    if (!id) return ''
    const b = list.find((x) => x.id === id)
    return b ? b.name : id
  }
}

export function useBroker(id?: string) {
  const list = useBrokers()
  if (!id) return undefined
  return list.find((x) => x.id === id)
}
