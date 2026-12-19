import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import GlobalSearch from './GlobalSearch.vue'

const search = vi.hoisted(() => vi.fn())
vi.mock('@/api/client', () => ({ api: { search } }))

enableAutoUnmount(afterEach)
beforeEach(() => {
  vi.useFakeTimers()
  search.mockReset().mockResolvedValue({ results: [
    { id: 1, title: 'Иванов', type: 'employee', route: '/employees?q=Иванов' },
    { id: 2, title: 'Аттестация', type: 'event', route: '/events?event=2' },
  ] })
})
afterEach(() => {
  vi.useRealTimers()
  document.body.replaceChildren()
})

async function setup() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/employees', '/events'].map(path => ({ path, component: { template: '<div />' } })),
  })
  await router.push('/')
  const wrapper = mount(GlobalSearch, { attachTo: document.body, global: { plugins: [router] } })
  return { wrapper, router }
}

describe('Header search', () => {
  it('expands in place, focuses the field and restores the trigger on Escape', async () => {
    const { wrapper } = await setup()
    await wrapper.get('.search-trigger').trigger('click')
    await nextTick()
    expect(wrapper.classes()).toContain('expanded')
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
    expect(document.activeElement).toBe(wrapper.get('input').element)
    await wrapper.get('input').trigger('keydown', { key: 'Escape' })
    await nextTick()
    expect(document.activeElement).toBe(wrapper.get('.search-trigger').element)
  })

  it('debounces valid searches and opens the keyboard selection', async () => {
    const { wrapper, router } = await setup()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'л', code: 'KeyK', ctrlKey: true }))
    await nextTick()
    const field = wrapper.get('input')
    await field.setValue(' И ')
    await vi.advanceTimersByTimeAsync(310)
    expect(search).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('два символа')
    await field.setValue('Ив')
    await field.setValue(' Иван ')
    await vi.advanceTimersByTimeAsync(300)
    expect(search).toHaveBeenCalledExactlyOnceWith('Иван')
    await field.trigger('keydown', { key: 'ArrowDown' })
    expect(field.attributes('aria-activedescendant')).toBe('search-result-1')
    await field.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/events?event=2')
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('ignores a late response after closing and reopening the search', async () => {
    const { wrapper } = await setup()
    let finish!: (value: unknown) => void
    search.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    await wrapper.get('button').trigger('click')
    await wrapper.get('input').setValue('Старое')
    await vi.advanceTimersByTimeAsync(300)
    document.body.dispatchEvent(new Event('pointerdown', { bubbles: true }))
    await nextTick()
    await wrapper.get('.search-trigger').trigger('click')
    await wrapper.get('input').setValue('Иван')
    await vi.advanceTimersByTimeAsync(300)
    finish({ results: [] })
    await flushPromises()
    expect(wrapper.findAll('[role="option"]')).toHaveLength(2)
    await wrapper.get('.close-btn').trigger('click')
    expect(wrapper.find('input').exists()).toBe(false)
  })

  it('closes on focus leaving and supports choosing a result by click', async () => {
    const { wrapper, router } = await setup()
    await wrapper.get('button').trigger('click')
    const outside = document.body.appendChild(document.createElement('button'))
    outside.focus()
    await nextTick()
    expect(document.activeElement).toBe(outside)
    await wrapper.get('.search-trigger').trigger('click')
    await wrapper.get('input').setValue('Иван')
    await vi.advanceTimersByTimeAsync(300)
    await wrapper.get('[role="option"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('Иванов')
    expect(wrapper.find('input').exists()).toBe(false)
  })
})
