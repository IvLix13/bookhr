import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AppShell from '@/layouts/AppShell.vue'
import { useAuthStore } from '@/stores/auth'
import { defaults, palettes } from '@/composables/useAppearance'

const root = document.documentElement
const color = (name: string) => root.style.getPropertyValue(name)

async function setup() {
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  auth.user = { id: 1, username: 'demo', role: 'hr', full_name: 'Тест' }
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/', name: 'calendar', component: { template: '<div />' } },
  ] })
  await router.push('/')
  const wrapper = mount(AppShell, {
    attachTo: document.body,
    global: {
      plugins: [pinia, router],
      stubs: { Sidebar: true, GlobalSearch: true, AttentionPanel: true, ToastViewport: true, teleport: true },
    },
  })
  return { wrapper, auth }
}

enableAutoUnmount(afterEach)
afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.clear()
})

describe('Appearance panel', () => {
  it('applies a preset immediately, returns focus on Escape and restores settings on remount', async () => {
    const { wrapper } = await setup()
    const trigger = wrapper.get<HTMLButtonElement>('.palette')
    trigger.element.focus()
    await trigger.trigger('click')
    await wrapper.findAll('.mode')[1]!.trigger('click')
    await wrapper.findAll('.preset')[1]!.trigger('click')
    await wrapper.get('[role=switch]').trigger('click')
    expect(root.dataset.theme).toBe('dark')
    expect(color('--highlight')).toBe(palettes[1].highlight)
    await wrapper.get('#appearance-panel').trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('#appearance-panel').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
    wrapper.unmount()
    expect(root.dataset.theme).toBeUndefined()
    expect(color('--highlight')).toBe('')
    await setup()
    expect(root.dataset.theme).toBe('dark')
    expect(root.dataset.motion).toBe('off')
    expect(color('--accent-fill')).toBe(palettes[1].accent)
  })

  it('keeps custom swatches separate per account and resets the current account', async () => {
    const { wrapper, auth } = await setup()
    await wrapper.get('.palette').trigger('click')
    const fields = wrapper.findAll('input[type=color]')
    await fields[0]!.setValue('#000000')
    await fields[1]!.setValue('#ffffff')
    expect(color('--on-highlight')).toBe('#ffffff')
    expect(color('--on-accent')).toBe('#000000')
    auth.user!.id = 2
    await nextTick()
    expect(wrapper.find('#appearance-panel').exists()).toBe(false)
    expect(color('--highlight')).toBe(defaults.highlight)
    auth.user!.id = 1
    await nextTick()
    expect(color('--highlight')).toBe('#000000')
    expect(color('--accent-fill')).toBe('#ffffff')
    await wrapper.get('.palette').trigger('click')
    await wrapper.get('.actions .ghost').trigger('click')
    expect(color('--highlight')).toBe(defaults.highlight)
    expect(color('--accent-fill')).toBe(defaults.accent)
  })

  it('honors system motion changes without overwriting the user preference', async () => {
    const media = Object.assign(new EventTarget(), { matches: true })
    vi.stubGlobal('matchMedia', () => media)
    const { wrapper } = await setup()
    await wrapper.get('.palette').trigger('click')
    expect(root.dataset.motion).toBe('off')
    expect(wrapper.get('[role=switch]').attributes('disabled')).toBeDefined()
    media.matches = false
    media.dispatchEvent(new Event('change'))
    expect(root.dataset.motion).toBe('on')
  })

  it('discards invalid colors and keeps the controls working when saving is blocked', async () => {
    localStorage.setItem('bookuchet:appearance:v1:1', JSON.stringify({ accent: 'invalid' }))
    const { wrapper } = await setup()
    expect(color('--accent-fill')).toBe(defaults.accent)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    await wrapper.get('.palette').trigger('click')
    await wrapper.findAll('.mode')[1]!.trigger('click')
    expect(root.dataset.theme).toBe('dark')
    expect(wrapper.get('#appearance-panel [role=status]').text()).toContain('не сохранил')
  })
})
