import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import AppShell from '@/layouts/AppShell.vue'
import { api, setCsrfToken } from '@/api/client'
import { ApiError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/client', () => ({ api: { logout: vi.fn() }, setCsrfToken: vi.fn() }))

async function openDialog(url = 'https://portal.example.test/home') {
  vi.stubEnv('VITE_RETURN_APP_URL', url)
  const pinia = createPinia()
  const auth = useAuthStore(pinia)
  auth.user = { id: 1, username: 'demo', full_name: 'Иван Иванов', role: 'hr' }
  const component = { template: '<div />' }
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/', name: 'calendar', component },
    { path: '/login', name: 'login', component },
  ] })
  await router.push('/')
  const wrapper = mount(AppShell, { attachTo: document.body, global: {
    plugins: [pinia, router],
    stubs: { Sidebar: true, GlobalSearch: true, ToastViewport: true, AttentionPanel: true, teleport: true },
  } })
  await wrapper.get('summary').trigger('click')
  await wrapper.get('.profile-menu button').trigger('click')
  return { wrapper, auth, router }
}

enableAutoUnmount(afterEach)
afterEach(() => {
  vi.unstubAllEnvs()
  vi.resetAllMocks()
})

describe('BookHR exit choices', () => {
  it('offers the configured return link without logging out and restores focus on Escape', async () => {
    const { wrapper, auth } = await openDialog()
    expect(wrapper.get('details').attributes('open')).toBeUndefined()
    const dialog = wrapper.get('[role=dialog]')
    expect(dialog.get('a').attributes('href')).toBe('https://portal.example.test/home')
    expect(dialog.get('a').text()).toBe('Вернуться в приложение')
    expect(dialog.get('button').text()).toBe('Выйти из учётной записи')
    await dialog.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role=dialog]').exists()).toBe(false)
    expect(document.activeElement).toBe(wrapper.get('summary').element)
    expect(api.logout).not.toHaveBeenCalled()
    expect(auth.user?.id).toBe(1)
  })

  it('submits only once, then clears the session and opens the login page', async () => {
    let finish!: () => void
    vi.mocked(api.logout).mockReturnValueOnce(new Promise<void>(resolve => { finish = resolve }))
    const { wrapper, auth, router } = await openDialog()
    const button = wrapper.get('[role=dialog] button')
    await button.trigger('click')
    await button.trigger('click')
    await wrapper.get('.logout-overlay').trigger('click')
    expect(wrapper.find('[role=dialog] a').exists()).toBe(false)
    expect(button.attributes('disabled')).toBeDefined()
    expect(api.logout).toHaveBeenCalledTimes(1)
    finish()
    await flushPromises()
    expect(auth.user).toBeNull()
    expect(setCsrfToken).toHaveBeenCalledWith(null)
    expect(router.currentRoute.value.path).toBe('/login')
  })

  it.each(['', 'not a URL', 'javascript:alert(1)'])('prevents an unusable destination (%s) and supports dismissal', async url => {
    const { wrapper } = await openDialog(url)
    expect(wrapper.find('[role=dialog] a').exists()).toBe(false)
    expect(wrapper.get('[role=dialog] .ghost').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[role=dialog] button').attributes('disabled')).toBeUndefined()
    await wrapper.get('.logout-overlay').trigger('click')
    expect(wrapper.find('[role=dialog]').exists()).toBe(false)
    expect(api.logout).not.toHaveBeenCalled()
  })

  it('allows retry after a network error and treats an expired session as signed out', async () => {
    vi.mocked(api.logout).mockRejectedValueOnce(new Error('offline')).mockRejectedValueOnce(new ApiError('expired', 401))
    const { wrapper, auth, router } = await openDialog()
    await wrapper.get('[role=dialog] button').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Попробуйте ещё раз')
    expect(auth.user?.id).toBe(1)
    await wrapper.get('[role=dialog] button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(auth.user).toBeNull()
  })
})
