import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MonthCalendar from '@/components/MonthCalendar.vue'
import type { EventItem } from '@/types'
import { formatLocalDate } from '@/utils/dates'

function makeEvent(overrides: Partial<EventItem>): EventItem {
  return {
    id: 1,
    title: 'Test event',
    event_type: 'manual',
    description: null,
    event_date: '2026-07-24',
    status: 'planned',
    effective_status: 'planned',
    source: 'manual',
    employment_id: null,
    employee_name: null,
    created_by: null,
    created_at: null,
    completed_at: null,
    completion_comment: null,
    ...overrides,
  }
}

const sampleEvents: EventItem[] = [makeEvent({})]

describe('MonthCalendar', () => {
  it('renders month label with lowercase г.', () => {
    const wrapper = mount(MonthCalendar, {
      props: {
        events: [],
        month: new Date(2026, 6, 1),
      },
    })

    expect(wrapper.find('header h2').text()).toBe('Июль 2026 г.')
    expect(wrapper.find('header h2').text()).not.toContain('Г.')
    expect(wrapper.get('.year-abbr').text()).toBe('г.')
  })

  it('emits selected day on click', async () => {
    const wrapper = mount(MonthCalendar, {
      props: {
        events: sampleEvents,
        month: new Date(2026, 6, 1),
      },
    })

    const dayButton = wrapper.find('button.day-button')
    await dayButton.trigger('click')

    expect(wrapper.emitted('selectDay')).toBeTruthy()
    const emittedDate = wrapper.emitted('selectDay')?.[0]?.[0] as Date
    expect(emittedDate.getDate()).toBe(1)
  })

  it('mutes events that are already in the past', () => {
    const wrapper = mount(MonthCalendar, {
      props: {
        events: [
          makeEvent({
            id: 2,
            event_date: '2000-01-10',
            status: 'completed',
            effective_status: 'completed',
          }),
        ],
        month: new Date(2000, 0, 1),
      },
    })

    const chip = wrapper.get('.event-chip')
    expect(chip.classes()).toContain('event-chip--past')
    expect(chip.classes()).not.toContain('event-chip--overdue')
  })

  it('keeps overdue events highlighted instead of muting them', () => {
    const wrapper = mount(MonthCalendar, {
      props: {
        events: [
          makeEvent({
            id: 3,
            event_date: '2000-01-11',
            status: 'planned',
            effective_status: 'overdue',
          }),
        ],
        month: new Date(2000, 0, 1),
      },
    })

    const chip = wrapper.get('.event-chip')
    expect(chip.classes()).toContain('event-chip--overdue')
    expect(chip.classes()).not.toContain('event-chip--past')
  })

  it.each([
    [2027, 1, 28, 28, '2027-02-01', '2027-02-28'],
    [2026, 11, 35, 31, '2026-11-30', '2027-01-03'],
    [2027, 4, 42, 31, '2027-04-26', '2027-06-06'],
    [2028, 1, 35, 29, '2028-01-31', '2028-03-05'],
  ] as const)('renders complete weeks for %i, month index %i', (year, month, size, active, first, last) => {
    const wrapper = mount(MonthCalendar, { props: { events: [], month: new Date(year, month, 1) } })
    const cells = wrapper.findAll('.day-number')
    expect(cells).toHaveLength(size)
    expect(cells[0]!.attributes('datetime')).toBe(first)
    expect(cells.at(-1)!.attributes('datetime')).toBe(last)
    expect(wrapper.findAll('.day-button')).toHaveLength(active)
    expect(wrapper.find('.muted button').exists()).toBe(false)
  })

  it('navigates across the year boundary without changing the selected day', async () => {
    const wrapper = mount(MonthCalendar, {
      props: { events: [], month: new Date(2026, 11, 31), selectedDate: '2026-12-04' },
    })
    await wrapper.get('[aria-label="Следующий месяц"]').trigger('click')
    expect(wrapper.emitted('changeMonth')).toEqual([[new Date(2027, 0, 1)]])
    expect(wrapper.get('.selected time').attributes('datetime')).toBe('2026-12-04')
    expect(wrapper.emitted('selectDay')).toBeUndefined()
  })

  it('shortens automatic previews but keeps the full title, name and overdue status accessible', () => {
    const name = 'Волков Иван Алексеевич'
    const title = 'Подготовка документов для паспорта: ' + name
    const event = makeEvent({
      title, employee_name: name, source: 'rule', event_type: 'passport', effective_status: 'overdue',
    })
    const wrapper = mount(MonthCalendar, { props: { events: [event], month: new Date(2026, 6, 1) } })
    expect(wrapper.get('.chip-title').text()).toBe('Паспорт')
    expect(wrapper.get('.chip-person').text()).toBe('Волков И. А.')
    expect(wrapper.get('.event-chip').attributes('title')).toContain(title)
    expect(wrapper.get('.day-button:has(.event-chip)').attributes('aria-label')).toContain('Просрочено')
  })

  it('preserves custom titles, shows three previews and opens the day from the remaining count', async () => {
    const events = Array.from({ length: 8 }, (_, id) => makeEvent({ id, title: 'Встреча ' + id }))
    const wrapper = mount(MonthCalendar, { props: { events, month: new Date(2026, 6, 1) } })
    expect(wrapper.findAll('.chip-title').map(chip => chip.text())).toEqual(['Встреча 0', 'Встреча 1', 'Встреча 2'])
    expect(wrapper.find('.chip-person').exists()).toBe(false)
    expect(wrapper.get('.more').text()).toBe('+5')
    await wrapper.get('.more').trigger('click')
    expect(wrapper.emitted('selectDay')).toEqual([[new Date(2026, 6, 24)]])
  })

  it.each([
    ['grade', 'cream'], ['award', 'cream'], ['attestation_preparation', 'cream'],
    ['contract', 'gray'], ['contract_signing', 'gray'], ['passport', 'gray'],
    ['report', 'rose'], ['attestation', 'rose'], ['manual', undefined],
  ] as const)('uses the type rather than the title to tint %s events', (event_type, tone) => {
    const event = makeEvent({ event_type, event_date: '2099-01-08', title: 'Встреча' })
    const wrapper = mount(MonthCalendar, { props: { events: [event], month: new Date(2099, 0, 1) } })
    const chip = wrapper.get('.event-chip')
    expect(chip.attributes('data-tone')).toBe(tone)
    expect(chip.get('.marker').text()).toBe('')
    expect(chip.get('.chip-title').text()).toBe('Встреча')
  })

  it('highlights contracts due today and keeps their overdue state distinct', () => {
    const month = new Date()
    const event_date = formatLocalDate(month)
    const events = [
      makeEvent({ id: 1, event_date, event_type: 'contract' }),
      makeEvent({ id: 2, event_date, event_type: 'contract_signing' }),
      makeEvent({ id: 3, event_date, event_type: 'contract', effective_status: 'overdue' }),
    ]
    const wrapper = mount(MonthCalendar, { props: { events, month } })
    expect(wrapper.findAll('.today .event-chip').map(chip => chip.attributes('data-tone')))
      .toEqual(['cream', 'cream', 'rose'])
  })

  it('keeps past grades recognizable and gives effective overdue status priority', () => {
    const events = [
      makeEvent({ id: 1, event_type: 'grade', event_date: '2000-01-08', effective_status: 'completed' }),
      makeEvent({ id: 2, event_type: 'grade', event_date: '2000-01-08', effective_status: 'overdue' }),
    ]
    const wrapper = mount(MonthCalendar, { props: { events, month: new Date(2000, 0, 1) } })
    expect(wrapper.get('.event-chip--past').attributes('data-tone')).toBe('cream')
    expect(wrapper.get('.event-chip--overdue').attributes('data-tone')).toBe('rose')
    expect(wrapper.get('.event-chip--overdue .marker').text()).toBe('!')
  })
})
