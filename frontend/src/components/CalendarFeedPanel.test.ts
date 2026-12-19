import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { api } from '@/api/client'
import CalendarFeedPanel from '@/components/CalendarFeedPanel.vue'
import type { EventItem } from '@/types'

vi.mock('@/api/client', () => ({
  api: {
    attention: vi.fn(async () => ({
      total: 0,
      counts: {},
      items: [],
    })),
  },
}))

const sampleEvents: EventItem[] = [
  {
    id: 1,
    title: 'Test event',
    event_type: 'manual',
    description: null,
    event_date: '2026-07-24',
    status: 'planned',
    source: 'manual',
    employment_id: null,
    employee_name: 'Alice',
    created_by: null,
    created_at: null,
    completed_at: null,
    completion_comment: null,
  },
]

describe('CalendarFeedPanel', () => {
  it('shows current date and upcoming events without requesting attention', async () => {
    const wrapper = mount(CalendarFeedPanel, {
      props: { events: sampleEvents },
      global: { stubs: { EventDetailModal: true } },
    })
    expect(wrapper.find('.date-number').text()).toBe(String(new Date().getDate()))
    expect(wrapper.text()).toContain('Ближайшие события')
    expect(wrapper.text()).toContain('Test event')
    expect(wrapper.text()).not.toContain('Требует внимания')
    expect(wrapper.findAll('[role="tab"]')).toHaveLength(0)
    expect(api.attention).not.toHaveBeenCalled()
  })
})
