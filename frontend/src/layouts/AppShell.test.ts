import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it, vi } from 'vitest'
import AppShell from '@/layouts/AppShell.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const { attention } = vi.hoisted(() => ({
  attention: vi.fn(async (params: { categories?: string }) => ({
    total: params.categories ? 4 : 27, counts: { events: 4, contracts: 23 }, items: [
      { id: 1, category: 'events', severity: 'warning', title: 'Задача', event_id: 1 },
    ],
  })),
}))
vi.mock('@/api/client', () => ({ api: { attention } }))
describe('AppShell attention', () => {
  it('loads one unfiltered summary and keeps its count on category change', async () => {
    attention.mockClear()
    const pinia = createPinia()
    const auth = useAuthStore(pinia)
    auth.user = { id: 1, username: 'demo', full_name: 'Иван Иванов', role: 'admin' }
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', name: 'calendar', component: { template: '<div />' } }] })
    await router.push('/')
    const wrapper = mount(AppShell, { attachTo: document.body, global: { plugins: [pinia, router], stubs: { Sidebar: true, GlobalSearch: true, ToastViewport: true, EventDetailModal: true } } })
    await flushPromises()
    expect(attention).toHaveBeenCalledTimes(1)
    expect(wrapper.get('.bell-count').text()).toBe('27')
    await wrapper.get('.bell').trigger('click')
    expect(wrapper.get('.bell').attributes('aria-expanded')).toBe('true')
    await wrapper.findAll('.count-chip').find(chip => chip.text().includes('Мероприятия'))!.trigger('click')
    await flushPromises()
    expect(wrapper.get('.bell-count').text()).toBe('27')
    expect(attention).toHaveBeenLastCalledWith({ limit: 50, categories: 'events' })
    useUiStore(pinia).refreshAttention()
    await flushPromises()
    expect(attention).toHaveBeenCalledTimes(4)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(wrapper.get('.bell').attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(wrapper.get('.bell').element)
    wrapper.unmount()
  })
})
