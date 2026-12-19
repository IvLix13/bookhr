import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import UpcomingPanel from '@/components/UpcomingPanel.vue'
import type { EventItem } from '@/types'

const events: EventItem[] = [
  {
    id: 11,
    title: 'Подготовить рапорт на продление Договора',
    event_type: 'report',
    description: null,
    event_date: '2026-08-20',
    status: 'planned',
    source: 'rule',
    employment_id: 4,
    employee_name: 'Иван Иванов',
    created_by: null,
    created_at: null,
    completed_at: null,
    completion_comment: null,
  },
]

const modalStub = {
  props: ['open', 'eventId'],
  emits: ['close', 'changed'],
  template: `
    <div v-if="open" class="event-modal-stub">
      <span class="modal-event-id">{{ eventId }}</span>
      <button type="button" class="modal-complete" @click="$emit('changed')">Выполнить</button>
    </div>
  `,
}

function mountPanel() {
  return mount(UpcomingPanel, {
    props: { events },
    global: { stubs: { EventDetailModal: modalStub } },
  })
}

describe('UpcomingPanel', () => {
  it('opens an event in a modal instead of navigating', async () => {
    const wrapper = mountPanel()

    expect(wrapper.find('a').exists()).toBe(false)
    await wrapper.find('button.item').trigger('click')
    await flushPromises()

    expect(wrapper.find('.modal-event-id').text()).toBe('11')
  })

  it('reports a change so the parent can refresh the list', async () => {
    const wrapper = mountPanel()

    await wrapper.find('button.item').trigger('click')
    await flushPromises()
    await wrapper.find('.modal-complete').trigger('click')

    expect(wrapper.emitted('changed')).toHaveLength(1)
  })

  it('shows a compact date, type and name while keeping full details accessible', async () => {
    const wrapper = mountPanel()
    const employee = 'Волков Иван Алексеевич'
    const title = 'Проведение аттестации: ' + employee
    await wrapper.setProps({ events: [{
      ...events[0]!, title, event_type: 'attestation', employee_name: employee, event_date: '2026-12-17',
    }] })
    const row = wrapper.get('.item')
    expect(row.get('time').text()).toBe('17 дек 2026')
    expect(row.get('time').attributes('datetime')).toBe('2026-12-17')
    expect(row.get('.event-title').text()).toBe('Аттестация')
    expect(row.get('.person').text()).toBe('Волков И. А.')
    expect(row.attributes('aria-label')).toContain(title)
    expect(row.attributes('aria-haspopup')).toBe('dialog')
  })

  it('preserves a custom title without an employee and opens the correct event for a shared date', async () => {
    const wrapper = mountPanel()
    const note = { ...events[0]!, id: 21, source: 'manual', title: 'Встреча отдела', employee_name: null }
    await wrapper.setProps({ events: [...events, note] })
    const second = wrapper.findAll('.item')[1]!
    expect(second.get('.event-title').text()).toBe(note.title)
    expect(second.find('.person').exists()).toBe(false)
    await second.trigger('click')
    expect(wrapper.get('.modal-event-id').text()).toBe('21')
  })

  it('shows loading and empty states instead of stale events', async () => {
    const wrapper = mountPanel()
    await wrapper.setProps({ loading: true })
    expect(wrapper.get('[role=status]').text()).toContain('Загрузка')
    expect(wrapper.find('.item').exists()).toBe(false)
    await wrapper.setProps({ loading: false, events: [] })
    expect(wrapper.get('[role=status]').text()).toBe('Нет ближайших событий')
  })
})
