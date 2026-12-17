import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PassportEditModal from '@/components/PassportEditModal.vue'
import type { PassportRow } from '@/types'

const { updatePassport } = vi.hoisted(() => ({ updatePassport: vi.fn() }))
vi.mock('@/api/client', () => ({ api: { updatePassport } }))

const row: PassportRow = {
  id: 8, person_uuid: 'person-1', employment_id: 1, full_name: 'Иванов Иван',
  valid_from: null, valid_until: '2027-09-01', manual_status: null, days_left: 100,
  status: 'ok', updated_at: '2026-12-07T10:00:00', validity_years: 5,
  preparation_months: 4, preparation_date: '2027-05-01',
}
const wrappers: ReturnType<typeof mount>[] = []
function render(overrides: Partial<PassportRow> = {}) {
  const wrapper = mount(PassportEditModal, { props: { row: { ...row, ...overrides } }, attachTo: document.body, global: { stubs: { teleport: true } } })
  wrappers.push(wrapper)
  return wrapper
}

describe('PassportEditModal', () => {
  beforeEach(() => { updatePassport.mockReset(); updatePassport.mockResolvedValue({}) })
  afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); document.body.innerHTML = '' })

  it('offers automatic mode and exactly two manual states', () => {
    const wrapper = render()
    expect(wrapper.findAll('option').map(o => o.text())).toEqual(['По сроку действия (авто)', 'Доп. статус 1', 'Доп. статус 2'])
    expect(wrapper.text()).toContain('Действующий')
    expect(wrapper.text()).toContain('Истек срок действия')
    expect(wrapper.find('input[type=date]').attributes('required')).toBeUndefined()
  })

  it('saves a manual state with optimistic version and leaves legacy dates intact', async () => {
    const wrapper = render()
    await wrapper.get('select').setValue('extra_1')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(updatePassport).toHaveBeenCalledWith(8, { manual_status: 'extra_1', expected_updated_at: row.updated_at })
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('requires a date when returning from manual mode even with a stored issue date', async () => {
    const wrapper = render({ manual_status: 'extra_2', valid_from: '2022-09-01' })
    await wrapper.get('select').setValue('')
    expect(wrapper.get('input').attributes('required')).toBeDefined()
    await wrapper.get('form').trigger('submit')
    expect(updatePassport).not.toHaveBeenCalled()
    expect(wrapper.get('[role=alert]').text()).toContain('Укажите дату начала')
  })

  it('previews leap-day expiry/preparation and sends the issue date on return', async () => {
    const wrapper = render({ manual_status: 'extra_1' })
    await wrapper.get('select').setValue('')
    await wrapper.get('input').setValue('2024-02-29')
    expect(wrapper.text()).toContain('28 февраля 2029')
    expect(wrapper.text()).toContain('28 октября 2028')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(updatePassport).toHaveBeenCalledWith(8, { manual_status: null, valid_from: '2024-02-29', expected_updated_at: row.updated_at })
  })

  it('keeps entered values and displays a server conflict', async () => {
    updatePassport.mockRejectedValue(new Error('Паспорт уже изменён. Обновите таблицу.'))
    const wrapper = render()
    await wrapper.get('select').setValue('extra_2')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Паспорт уже изменён')
    expect(wrapper.get('select').element.value).toBe('extra_2')
    expect(wrapper.emitted('saved')).toBeUndefined()
  })

  it('blocks duplicate saves and closing while saving', async () => {
    let resolve!: (value: object) => void
    updatePassport.mockImplementation(() => new Promise(r => { resolve = r }))
    const wrapper = render()
    await wrapper.get('form').trigger('submit')
    await wrapper.get('form').trigger('submit')
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(wrapper.emitted('close')).toBeUndefined()
    expect(updatePassport).toHaveBeenCalledTimes(1)
    resolve({})
    await flushPromises()
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('closes on Escape', () => {
    const wrapper = render()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(wrapper.emitted('close')).toHaveLength(1)
  })
})
