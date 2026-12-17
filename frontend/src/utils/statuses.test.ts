import { describe, expect, it } from 'vitest'
import {
  getContractReportDisplayMeta,
  getEventStatusMeta,
  getPassportStatusMeta,
  getRewardStatusMeta,
  isShownOnCalendar,
  resolveEventStatus,
} from '@/utils/statuses'

describe('status dictionaries', () => {
  it('maps passport statuses to Russian labels', () => {
    expect(getPassportStatusMeta('ok')).toEqual({ label: 'Действующий', variant: 'success' })
    expect(getPassportStatusMeta('requires_preparation')).toEqual({
      label: 'Подготовить документы',
      variant: 'warning',
    })
    expect(getPassportStatusMeta('expired')).toEqual({ label: 'Истек срок действия', variant: 'danger' })
    expect(getPassportStatusMeta('extra_1')).toEqual({ label: 'Доп. статус 1', variant: '' })
    expect(getPassportStatusMeta('extra_2')).toEqual({ label: 'Доп. статус 2', variant: 'warning' })
    expect(getPassportStatusMeta(null)).toEqual({ label: 'Не указан', variant: '' })
  })

  it('maps event statuses to Russian labels', () => {
    expect(getEventStatusMeta('planned')).toEqual({ label: 'Запланировано', variant: '' })
    expect(getEventStatusMeta('completed')).toEqual({ label: 'Выполнено', variant: 'success' })
    expect(getEventStatusMeta('cancelled')).toEqual({ label: 'Отменено', variant: 'warning' })
    expect(getEventStatusMeta('overdue')).toEqual({ label: 'Просрочено', variant: 'danger' })
  })

  it('hides cancelled events from the calendar', () => {
    expect(isShownOnCalendar('planned')).toBe(true)
    expect(isShownOnCalendar('overdue')).toBe(true)
    expect(isShownOnCalendar('completed')).toBe(true)
    expect(isShownOnCalendar('cancelled')).toBe(false)
  })

  it('prefers effective_status when resolving event status', () => {
    expect(resolveEventStatus('planned', 'overdue')).toBe('overdue')
    expect(resolveEventStatus('planned', null)).toBe('planned')
  })

  it('maps reward statuses to Russian labels', () => {
    expect(getRewardStatusMeta('not_delivered')).toEqual({ label: 'Не вручено', variant: '' })
    expect(getRewardStatusMeta('in_hr')).toEqual({ label: 'Н(ОК)', variant: 'warning' })
    expect(getRewardStatusMeta('delivered')).toEqual({ label: 'Вручено', variant: 'success' })
    expect(getRewardStatusMeta('extra_1')).toEqual({ label: 'в УУВ', variant: '' })
  })

  it('maps contract report display statuses', () => {
    expect(getContractReportDisplayMeta('2026-08-01', 'completed', '2026-07-28')).toEqual({
      label: 'Выполнено',
      variant: 'success',
    })
    expect(getContractReportDisplayMeta('2026-08-01', 'planned', '2026-07-28')).toEqual({
      label: 'Срок не наступил',
      variant: '',
    })
    expect(getContractReportDisplayMeta('2026-07-01', 'planned', '2026-07-28')).toEqual({
      label: 'Запланировано',
      variant: 'warning',
    })
    expect(
      getContractReportDisplayMeta('2026-07-01', 'planned', '2026-07-28', 'overdue'),
    ).toEqual({
      label: 'Просрочено',
      variant: 'danger',
    })
  })
})
