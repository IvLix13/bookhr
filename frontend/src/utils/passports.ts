import { formatLocalDate, subtractMonthsFromIsoDate } from '@/utils/dates'

/** Use calendar years, clamping February 29 just like the backend. */
export function passportDates(validFrom: string, years: number, preparationMonths: number) {
  const [year, month, day] = validFrom.split('-').map(Number)
  if (!year || !month || !day || year + years > 9999) return null
  const lastDay = new Date(year + years, month, 0).getDate()
  const validUntil = formatLocalDate(new Date(year + years, month - 1, Math.min(day, lastDay)))
  return { validUntil, preparationDate: subtractMonthsFromIsoDate(validUntil, preparationMonths) }
}
