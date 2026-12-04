import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import LoginView from './LoginView.vue'
import { api } from '@/api/client'

const mocks = vi.hoisted(() => ({ query: {} as Record<string, string>, replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: mocks.query }),
  useRouter: () => ({ replace: mocks.replace }),
}))
vi.mock('@/api/client', () => ({
  api: { authConfig: vi.fn(), login: vi.fn() },
  setCsrfToken: vi.fn(),
}))

beforeEach(() => {
  vi.resetAllMocks()
  setActivePinia(createPinia())
  mocks.query = {}
})

describe('LoginView', () => {
  it('shows SSO and reveals the local administrator form on request', async () => {
    vi.mocked(api.authConfig).mockResolvedValue({ sso_enabled: true })
    const wrapper = mount(LoginView)
    await flushPromises()
    expect(wrapper.text()).toContain('Войти через SSO')
    expect(wrapper.find('input').exists()).toBe(false)
    await wrapper.find('.local-toggle').trigger('click')
    expect(wrapper.find('input[autocomplete="username"]').exists()).toBe(true)
  })

  it('keeps the password login when SSO is disabled', async () => {
    vi.mocked(api.authConfig).mockResolvedValue({ sso_enabled: false })
    vi.mocked(api.login).mockResolvedValue({ id: 1, username: 'admin', full_name: 'Admin', role: 'admin' })
    const wrapper = mount(LoginView)
    await flushPromises()
    expect(wrapper.text()).not.toContain('Войти через SSO')
    await wrapper.find('input[autocomplete="username"]').setValue('admin')
    await wrapper.find('input[type="password"]').setValue('password')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(api.login).toHaveBeenCalledWith('admin', 'password')
    expect(mocks.replace).toHaveBeenCalledWith({ name: 'calendar' })
  })

  it('shows an access error after the callback', async () => {
    mocks.query = { sso_error: 'denied' }
    vi.mocked(api.authConfig).mockResolvedValue({ sso_enabled: true })
    const wrapper = mount(LoginView)
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Вход запрещён')
  })

  it('offers retry when configuration cannot be loaded', async () => {
    vi.mocked(api.authConfig).mockRejectedValueOnce(new Error('offline'))
    const wrapper = mount(LoginView)
    await flushPromises()
    expect(wrapper.find('input').exists()).toBe(false)
    vi.mocked(api.authConfig).mockResolvedValueOnce({ sso_enabled: true })
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Войти через SSO')
  })
})
