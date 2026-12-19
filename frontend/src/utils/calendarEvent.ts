import type { EventItem } from '@/types'
import { humanizeDatesInText } from '@/utils/dates'

// Colours follow the event type even when the title has been edited manually.
const calendarTypes: Record<string, { label: string; tone: 'cream' | 'gray' | 'rose' }> = {
  grade: { label: 'Грейд', tone: 'cream' },
  award: { label: 'Поощрение', tone: 'cream' },
  contract: { label: 'Договор', tone: 'gray' },
  contract_signing: { label: 'Договор', tone: 'gray' },
  passport: { label: 'Паспорт', tone: 'gray' },
  report: { label: 'Рапорт', tone: 'rose' },
  attestation: { label: 'Аттестация', tone: 'rose' },
  attestation_preparation: { label: 'Док. аттест.', tone: 'cream' },
}

function compactName(name: string) {
  const [surname, ...names] = name.split(/\s+/)
  if (names.length === 0 || names.length > 2 || names.some(part => part.includes('.'))) return name
  return [surname, ...names.map(part => part.charAt(0).toUpperCase() + '.')].join(' ')
}

export function calendarEventSummary(event: EventItem) {
  const name = event.employee_name?.trim() || ''
  const title = humanizeDatesInText(event.title)
  const automatic = event.source === 'rule' || event.source === 'rule_engine'
  const type = calendarTypes[event.event_type]
  const label = event.grade_event_kind === 'preparation' ? 'Подг. грейда' : type?.label
  return {
    id: event.id,
    tone: type?.tone,
    title: automatic && name && label ? label : title,
    person: compactName(name),
    detail: name && !title.includes(name) ? [title, name].filter(Boolean).join(' · ') : title,
  }
}
