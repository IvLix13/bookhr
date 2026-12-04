import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PassportsView from './PassportsView.vue'
import { useAuthStore } from '@/stores/auth'

enableAutoUnmount(afterEach)
const mock = vi.hoisted(() => ({ list: vi.fn(), update: vi.fn() }))
vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return { ...actual, api: { ...actual.api, passports: mock.list, updatePassportStatus: mock.update } }
})
const row = { passport_id: 7, person_uuid: 'uuid', employment_id: 1, full_name: 'Иванов', valid_until: '2035-01-01', days_left: 100, status: 'ok', manual_status: null }

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.resetAllMocks()
  mock.list.mockResolvedValue({ items: [{ ...row }], total: 1, page: 1, per_page: 25, pages: 1 })
  mock.update.mockResolvedValue({})
})

async function view(role: 'admin' | 'hr' | 'viewer') {
  useAuthStore().user = { id: 1, username: role, full_name: role, role }
  const w = mount(PassportsView)
  await flushPromises()
  return w
}

describe('Manual passport states', () => {
  it.each(['admin', 'hr'] as const)('allows %s to select and reload a persisted state', async role => {
    const w = await view(role)
    const select = w.get('select[aria-label="Состояние паспорта: Иванов"]')
    expect(select.findAll('option').map(o => o.text())).toEqual(['По сроку действия (авто)', 'Доп. статус 1', 'Доп. статус 2'])
    mock.list.mockResolvedValue({ items: [{ ...row, status: 'extra_2', manual_status: 'extra_2' }], total: 1 })
    await select.setValue('extra_2')
    await flushPromises()
    expect(mock.update).toHaveBeenCalledWith(7, { manual_status: 'extra_2', expected_manual_status: null })
    expect(w.text()).toContain('Доп. статус 2')
    await select.setValue('')
    await flushPromises()
    expect(mock.update).toHaveBeenLastCalledWith(7, { manual_status: null, expected_manual_status: 'extra_2' })
  })

  it('hides editing for viewer and rows without a passport', async () => {
    const w = await view('viewer')
    expect(w.find('select[aria-label^="Состояние паспорта"]').exists()).toBe(false)
    w.unmount()
    mock.list.mockResolvedValue({ items: [{ ...row, passport_id: null }], total: 1 })
    const hr = await view('hr')
    expect(hr.find('select[aria-label^="Состояние паспорта"]').exists()).toBe(false)
  })

  it('keeps the previous value and reports a failed save', async () => {
    const w = await view('hr')
    mock.update.mockRejectedValue(new Error('Ошибка сохранения'))
    await w.get('select[aria-label^="Состояние паспорта"]').setValue('extra_1')
    await flushPromises()
    expect(w.get('[role="alert"]').text()).toContain('Ошибка сохранения')
    expect((w.get('select[aria-label^="Состояние паспорта"]').element as HTMLSelectElement).value).toBe('')
  })
})
