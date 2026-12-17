export type PassportStatus = 'ok' | 'requires_preparation' | 'expired' | 'extra_1' | 'extra_2'
export type ManualPassportStatus = 'extra_1' | 'extra_2'
export const MANUAL_PASSPORT_STATUSES: ManualPassportStatus[] = ['extra_1', 'extra_2']
export type EventStatus = 'planned' | 'completed' | 'cancelled' | 'overdue'
export type RewardStatus =
  | 'not_delivered'
  | 'in_hr'
  | 'delivered'
  | 'extra_1'
  | 'extra_2'
  | 'extra_3'
export type BadgeVariant = '' | 'success' | 'warning' | 'danger'

export interface StatusMeta {
  label: string
  variant: BadgeVariant
}

const PASSPORT_STATUS_MAP: Record<PassportStatus, StatusMeta> = {
  ok: { label: 'Действующий', variant: 'success' },
  requires_preparation: { label: 'Подготовить документы', variant: 'warning' },
  expired: { label: 'Истек срок действия', variant: 'danger' },
  extra_1: { label: 'Доп. статус 1', variant: '' },
  extra_2: { label: 'Доп. статус 2', variant: 'warning' },
}

const EVENT_STATUS_MAP: Record<EventStatus, StatusMeta> = {
  planned: { label: 'Запланировано', variant: '' },
  completed: { label: 'Выполнено', variant: 'success' },
  cancelled: { label: 'Отменено', variant: 'warning' },
  overdue: { label: 'Просрочено', variant: 'danger' },
}

const REWARD_STATUS_MAP: Record<RewardStatus, StatusMeta> = {
  not_delivered: { label: 'Не вручено', variant: '' },
  in_hr: { label: 'Н(ОК)', variant: 'warning' },
  delivered: { label: 'Вручено', variant: 'success' },
  extra_1: { label: 'в УУВ', variant: '' },
  extra_2: { label: 'в 3 управлении', variant: '' },
  extra_3: { label: 'В проекте приказа', variant: '' },
}

const PASSPORT_STATUS_UNKNOWN: StatusMeta = {
  label: 'Не указан',
  variant: '',
}

export function getPassportStatusMeta(status: string | null | undefined): StatusMeta {
  if (!status) return PASSPORT_STATUS_UNKNOWN
  if (status in PASSPORT_STATUS_MAP) {
    return PASSPORT_STATUS_MAP[status as PassportStatus]
  }
  return { label: status, variant: '' }
}

export function getEventStatusMeta(status: string | null | undefined): StatusMeta {
  if (!status) return { label: '—', variant: '' }
  if (status in EVENT_STATUS_MAP) {
    return EVENT_STATUS_MAP[status as EventStatus]
  }
  return { label: status, variant: '' }
}

/** Prefer effective_status (virtual overdue) when present. */
export function resolveEventStatus(
  status: string | null | undefined,
  effectiveStatus?: string | null,
): string {
  return effectiveStatus || status || ''
}

export function isShownOnCalendar(status: string | null | undefined): boolean {
  return status !== 'cancelled'
}

export function getRewardStatusMeta(status: string | null | undefined): StatusMeta {
  if (!status) return { label: '—', variant: '' }
  switch (status) {
    case 'not_delivered':
      return REWARD_STATUS_MAP.not_delivered
    case 'in_hr':
      return REWARD_STATUS_MAP.in_hr
    case 'delivered':
      return REWARD_STATUS_MAP.delivered
    case 'extra_1':
      return REWARD_STATUS_MAP.extra_1
    case 'extra_2':
      return REWARD_STATUS_MAP.extra_2
    case 'extra_3':
      return REWARD_STATUS_MAP.extra_3
    default: {
      return { label: status, variant: '' }
    }
  }
}

export function getContractReportDisplayMeta(
  eventDate: string | null | undefined,
  eventStatus: string | null | undefined,
  todayIso: string,
  effectiveStatus?: string | null,
): StatusMeta {
  if (!eventDate || !eventStatus) {
    return { label: '—', variant: '' }
  }

  const status = resolveEventStatus(eventStatus, effectiveStatus)

  if (status === 'completed') {
    return { label: 'Выполнено', variant: 'success' }
  }
  if (status === 'overdue') {
    return { label: 'Просрочено', variant: 'danger' }
  }
  if (status === 'planned' && eventDate > todayIso) {
    return { label: 'Срок не наступил', variant: '' }
  }
  if (status === 'planned') {
    return { label: 'Запланировано', variant: 'warning' }
  }

  return getEventStatusMeta(status)
}
