import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it } from 'vitest'
import NavItem from '@/components/NavItem.vue'

describe('NavItem', () => {
  it('keeps the icon, active state and accessible label when collapsed', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', name: 'calendar', component: { template: '<div />' } }] })
    await router.push('/')
    const wrapper = mount(NavItem, {
      props: { name: 'calendar', label: 'Календарь', active: true, expanded: true },
      slots: { default: '<svg class="icon" />' },
      global: { plugins: [router] },
    })
    expect(wrapper.classes()).toContain('active')
    expect(wrapper.text()).toContain('Календарь')
    expect(wrapper.find('.nav-icon .icon').exists()).toBe(true)
    await wrapper.setProps({ expanded: false })
    expect(wrapper.attributes('title')).toBe('Календарь')
    expect(wrapper.attributes('aria-current')).toBe('page')
    expect(wrapper.find('.nav-icon .icon').exists()).toBe(true)
    expect(wrapper.find('.nav-label').exists()).toBe(false)
    await wrapper.setProps({ active: false })
    expect(wrapper.classes()).not.toContain('active')
  })
})
