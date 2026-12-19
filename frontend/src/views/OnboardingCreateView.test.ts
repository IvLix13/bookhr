import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import View from './OnboardingCreateView.vue'
enableAutoUnmount(afterEach)
const mock = vi.hoisted(() => ({ employees: vi.fn(), columns: vi.fn(), create: vi.fn(), export: vi.fn(), push: vi.fn(), replace: vi.fn(), canEdit: true }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mock.push, replace: mock.replace }), onBeforeRouteLeave: vi.fn() }))
vi.mock('@/api/client', () => ({ api: { onboardingCandidates: mock.employees, onboardingColumns: mock.columns, createOnboardingWizard: mock.create, downloadOnboardingDraft: mock.export } }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ canEdit: () => mock.canEdit }) }))
const people = Array.from({ length: 120 }, (_, i) => ({ id: i + 1, person_uuid: String(i + 1), full_name: `Сотрудник ${i + 1}`, hire_date: '2026-01-01', status: 'active' }))
beforeEach(() => {
  vi.clearAllMocks()
  mock.canEdit = true
  mock.columns.mockResolvedValue(Array.from({ length: 50 }, (_, i) => ({ id: i + 1, title: `Этап ${i + 1}`, field_type: 'stage', version: 1, is_archived: false })))
  mock.employees.mockImplementation(async ({ page, per_page, q }) => {
    const matches = people.filter(p => p.full_name.includes(q))
    return { items: matches.slice((page - 1) * per_page, page * per_page), page, per_page,
      pages: Math.ceil(matches.length / per_page), total: matches.length }
  })
  mock.create.mockResolvedValue({ id: 99 })
})
async function setup() {
  const w = mount(View, { global: { stubs: { OnboardingDialog: { template: '<div><slot /></div>' } } } })
  await flushPromises()
  await w.findAll('input[type=radio]')[0]!.setValue()
  await w.findAll('nav button')[1]!.trigger('click'); await flushPromises()
  expect(mock.employees).toHaveBeenLastCalledWith(expect.objectContaining({ active_only: true }))
  expect(w.findAll('input[type=radio]')).toHaveLength(119)
  await w.findAll('input[type=radio]')[0]!.setValue()
  await w.findAll('nav button')[2]!.trigger('click'); await flushPromises()
  return w
}
it('uses display order consistently when creating and reviewing a plan', async () => {
  mock.columns.mockResolvedValueOnce([
    { id: 31, title: 'Третий', field_type: 'stage', sort_order: 30, version: 1, is_archived: false },
    { id: 11, title: 'Первый', field_type: 'stage', sort_order: 10, version: 1, is_archived: false },
    { id: 21, title: 'Второй', field_type: 'checkbox', sort_order: 20, version: 1, is_archived: false },
  ])
  const w = await setup()
  expect(w.findAll('.stage-name label').map(label => label.text())).toEqual(['Первый', 'Второй', 'Третий'])
  await w.get('#field-11').setValue('2026-11-01')
  await w.get('#field-31').setValue('2026-11-02')
  await w.findAll('nav button')[3]!.trigger('click'); await flushPromises()
  await w.findAll('button').find(button => button.text().includes('Открыть план'))!.trigger('click')
  expect(w.findAll('.stage-name label').map(label => label.text())).toEqual(['Первый', 'Второй', 'Третий'])
})
it('keeps all 50 dates when searching and navigating and saves a complete payload', async () => {
  const w = await setup()
  expect(w.findAll('.row')).toHaveLength(51)
  for (const input of w.findAll('input[type=date]')) await input.setValue('2026-11-01')
  await w.get('input[aria-label="Поиск мероприятий"]').setValue('Этап 49')
  expect(w.findAll('.row')).toHaveLength(2)
  await w.findAll('nav button')[1]!.trigger('click'); await flushPromises()
  await w.findAll('nav button')[2]!.trigger('click'); await flushPromises()
  expect((w.get('input[type=date]').element as HTMLInputElement).value).toBe('2026-11-01')
  await w.findAll('nav button')[3]!.trigger('click'); await flushPromises()
  await w.findAll('button').find(b => b.text().includes('Открыть план'))!.trigger('click')
  await w.get('[aria-label="Действия с планом"]').trigger('click')
  await w.findAll('button').find(b => b.text() === 'Выгрузить план')!.trigger('click'); await flushPromises()
  expect(mock.export.mock.calls[0]![0].cells).toHaveLength(50)
  expect(mock.create).not.toHaveBeenCalled()
  await w.get('[aria-label="Действия с планом"]').trigger('click')
  await w.findAll('button').find(b => b.text() === 'Завершить')!.trigger('click'); await flushPromises()
  expect(mock.create.mock.calls[0]![0].cells).toHaveLength(50)
  expect(mock.replace).toHaveBeenCalledWith({ name: 'onboarding', query: { plan: 99 } })
})
it('shows missing dates even when search hides them', async () => {
  const w = await setup()
  await w.get('input[type=date]').setValue('2026-11-01')
  await w.get('input[aria-label="Поиск мероприятий"]').setValue('Этап 1')
  await w.findAll('nav button')[3]!.trigger('click'); await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('незаполненных')
  expect(w.findAll('.row')).toHaveLength(51)
  expect(mock.create).not.toHaveBeenCalled()
})
it('lists 120 employees without page controls', async () => {
  const w = mount(View, { global: { stubs: { OnboardingDialog: { template: '<div><slot /></div>' } } } })
  await flushPromises()
  expect(w.find('.pagination').exists()).toBe(false)
  expect(w.findAll('input[type=radio]')).toHaveLength(120)
  expect(w.text()).toContain('Сотрудник 120')
})

it('lets a viewer save through the wizard without showing draft export', async () => {
  mock.canEdit = false
  mock.columns.mockResolvedValueOnce([])
  const w = await setup()
  await w.findAll('nav button')[3]!.trigger('click'); await flushPromises()
  await w.findAll('button').find(b => b.text().includes('Открыть план'))!.trigger('click')
  await w.get('[aria-label="Действия с планом"]').trigger('click')
  expect(w.text()).not.toContain('Выгрузить план')
  await w.findAll('button').find(b => b.text() === 'Завершить')!.trigger('click'); await flushPromises()
  expect(mock.create).toHaveBeenCalledWith({ employment_id: 1, mentor_id: 2, cells: [] })
  expect(mock.replace).toHaveBeenCalledWith({ name: 'onboarding', query: { plan: 99 } })
})

it('shows responsible departments and keeps exemptions through search, preview, export and save', async () => {
  mock.columns.mockResolvedValueOnce([
    { id: 1, title: 'Пропуск', field_type: 'stage', responsible_department: 'Охрана', version: 1, is_archived: false },
    { id: 2, title: 'Инструктаж', field_type: 'checkbox', responsible_department: 'HR', version: 1, is_archived: false },
  ])
  const w = await setup()
  expect(w.text()).not.toContain('Без даты')
  expect(w.text()).toContain('План работы ввода в должность')
  expect(w.findAll('em.responsible-department').map(e => e.text())).toEqual(['Ответственный отдел: Охрана', 'Ответственный отдел: HR'])
  await w.get('#field-1').setValue('2026-11-01')
  await w.get('input[aria-label="Не нужно: Пропуск"]').setValue(true)
  await w.get('input[aria-label="Не нужно: Инструктаж"]').setValue(true)
  expect(w.get('#field-1').attributes('disabled')).toBeDefined()
  expect((w.get('#field-1').element as HTMLInputElement).value).toBe('—')
  await w.get('input[aria-label="Поиск мероприятий"]').setValue('Инструктаж')
  await w.findAll('nav button')[1]!.trigger('click'); await flushPromises()
  await w.findAll('nav button')[2]!.trigger('click'); await flushPromises()
  await w.get('input[aria-label="Поиск мероприятий"]').setValue('')
  // Re-enabling the stage restores the entered date; disabling it removes the requirement.
  await w.get('input[aria-label="Не нужно: Пропуск"]').setValue(false)
  expect((w.get('#field-1').element as HTMLInputElement).value).toBe('2026-11-01')
  await w.get('input[aria-label="Не нужно: Пропуск"]').setValue(true)
  await w.findAll('nav button')[3]!.trigger('click'); await flushPromises()
  expect(w.find('[role=alert]').exists()).toBe(false)
  await w.findAll('button').find(b => b.text().includes('Открыть план'))!.trigger('click')
  expect(w.find('select').exists()).toBe(false)
  await w.get('[aria-label="Действия с планом"]').trigger('click')
  await w.findAll('button').find(b => b.text() === 'Выгрузить план')!.trigger('click'); await flushPromises()
  expect(mock.export.mock.calls[0]![0].cells.every((c: { values: { is_not_required: boolean } }) => c.values.is_not_required)).toBe(true)
  await w.get('[aria-label="Действия с планом"]').trigger('click')
  await w.findAll('button').find(b => b.text() === 'Завершить')!.trigger('click'); await flushPromises()
  expect(mock.create.mock.calls[0]![0]).toEqual(mock.export.mock.calls[0]![0])
  expect(mock.replace).toHaveBeenCalledWith({ name: 'onboarding', query: { plan: 99 } })
})
