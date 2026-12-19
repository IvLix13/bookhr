import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import PassportsView from '@/views/PassportsView.vue'
import { useAuthStore } from '@/stores/auth'

const { passports } = vi.hoisted(() => ({ passports: vi.fn() }))
vi.mock('@/api/client', async (original) => ({ ...await original<object>(), api: { passports } }))

describe('PassportsView editor permissions', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    passports.mockReset()
    passports.mockResolvedValue({ items: [{ id: 5, person_uuid: 'person', full_name: 'Иванов', status: 'extra_1', valid_from: '2024-01-01', valid_until: '2029-01-01' }], total: 1, pages: 1, page: 1 })
  })

  async function render(role: 'hr' | 'admin' | 'viewer') {
    useAuthStore().user = { id: 1, username: role, full_name: role, role }
    const wrapper = mount(PassportsView, { global: { stubs: { PassportEditModal: { props: ['row'], emits: ['saved', 'close'], template: '<div class="editor"><button @click="$emit(\'saved\')">Сохранить</button></div>' } } } })
    await flushPromises()
    return wrapper
  }

  it('shows all 401 matching passports despite a saved page and page size', async () => {
    localStorage.setItem('bookuchet:table:passports:v1', JSON.stringify({
      page: 3, per_page: 25, q: 'Иванов', sort: 'valid_from', direction: 'desc',
    }))
    const rows = Array.from({ length: 401 }, (_, i) => ({
      id: i + 1, person_uuid: String(i + 1), full_name: 'Иванов ' + (i + 1), status: 'ok',
    }))
    passports.mockImplementation(async ({ page, per_page }) => ({
      items: rows.slice((page - 1) * per_page, page * per_page), total: rows.length,
      pages: Math.ceil(rows.length / per_page), page, per_page,
    }))
    const wrapper = await render('viewer')
    expect(passports.mock.calls.map(([params]) => params)).toEqual([1, 2, 3].map(page => ({
      page, per_page: 200, q: 'Иванов', sort: 'valid_from', direction: 'desc',
    })))
    expect(wrapper.findAll('.data-table-row')).toHaveLength(401)
    expect(wrapper.get('.data-table-row:last-child').text()).toContain('Иванов 401')
    expect(wrapper.get('.data-table-range').text()).toBe('Всего: 401')
    expect(wrapper.find('.data-table-pagination, .per-page').exists()).toBe(false)
    wrapper.unmount()
  })

  it.each(['hr', 'admin'] as const)('opens an editor for %s and reloads after save', async role => {
    const wrapper = await render(role)
    expect(wrapper.text()).toContain('Доп. статус 1')
    await wrapper.findAll('button').find(b => b.text() === 'Изменить')!.trigger('click')
    expect(wrapper.find('.editor').exists()).toBe(true)
    await wrapper.get('.editor button').trigger('click')
    await flushPromises()
    expect(passports).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.editor').exists()).toBe(false)
    wrapper.unmount()
  })

  it('sorts by the issue date and shows the active column after refreshing', async () => {
    const wrapper = await render('hr')
    const issueDate = wrapper.findAll('th').find(cell => cell.text().includes('Дата выдачи'))!
    await issueDate.get('button').trigger('click')
    await flushPromises()
    expect(passports).toHaveBeenLastCalledWith(expect.objectContaining({ sort: 'valid_from', direction: 'asc' }))
    await wrapper.findAll('button').find(button => button.text() === 'Обновить')!.trigger('click')
    await flushPromises()
    expect(passports).toHaveBeenCalledTimes(3)
    expect(issueDate.attributes('aria-sort')).toBe('ascending')
    wrapper.unmount()
  })

  it('hides edit controls for viewers', async () => {
    const wrapper = await render('viewer')
    expect(wrapper.text()).not.toContain('Изменить')
    expect(wrapper.text()).toContain('Доп. статус 1')
    wrapper.unmount()
  })
})
