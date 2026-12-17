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
