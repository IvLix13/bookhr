import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RewardsView from '@/views/RewardsView.vue'
import { ApiError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import type { RewardRow } from '@/types'

const sampleReward: RewardRow = {
  id: 1,
  employment_id: 10,
  full_name: 'Иванов Иван',
  reward_type: 'Благодарность',
  status: 'not_delivered',
  status_changed_date: '2026-01-01',
  directive_text: null,
  delivered_date: null,
  notes: null,
  updated_at: '2026-01-01T00:00:00',
}

const statisticsPayload = {
  items: [
    { status: 'not_delivered', label: 'Не вручено', count: 2 },
    { status: 'in_hr', label: 'В кадрах', count: 0 },
    { status: 'delivered', label: 'Вручено', count: 1 },
    { status: 'extra_1', label: 'Доп. статус 1', count: 0 },
    { status: 'extra_2', label: 'Доп. статус 2', count: 0 },
    { status: 'extra_3', label: 'Доп. статус 3', count: 0 },
  ],
  total: 3,
}

const {
  rewards,
  createReward,
  updateReward,
  deleteReward,
  employees,
  rewardStatistics,
  downloadRewardStatistics,
  downloadRewardsPersonalized,
} = vi.hoisted(() => ({
  rewards: vi.fn(async () => ({
    items: [sampleReward],
    total: 1,
    page: 1,
    per_page: 25,
    pages: 1,
  })),
  createReward: vi.fn(async () => ({})),
  updateReward: vi.fn(async () => ({})),
  deleteReward: vi.fn(async () => ({})),
  employees: vi.fn(async () => ({
    items: [{ id: 10, full_name: 'Иванов Иван' }],
    total: 1,
    page: 1,
    per_page: 200,
    pages: 1,
  })),
  rewardStatistics: vi.fn(async () => statisticsPayload),
  downloadRewardStatistics: vi.fn(async () => undefined),
  downloadRewardsPersonalized: vi.fn(async () => undefined),
}))

vi.mock('@/api/client', () => ({
  api: {
    rewards,
    createReward,
    updateReward,
    deleteReward,
    employees,
    rewardStatistics,
    downloadRewardStatistics,
    downloadRewardsPersonalized,
  },
}))

describe('RewardsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    rewards.mockClear()
    createReward.mockClear()
    updateReward.mockClear()
    deleteReward.mockReset()
    deleteReward.mockResolvedValue({})
    employees.mockClear()
    rewardStatistics.mockClear()
    downloadRewardStatistics.mockClear()
    downloadRewardsPersonalized.mockClear()
    rewardStatistics.mockResolvedValue(statisticsPayload)
    downloadRewardStatistics.mockResolvedValue(undefined)
    downloadRewardsPersonalized.mockResolvedValue(undefined)
    document.body.innerHTML = ''
  })

  async function mountView(role: 'admin' | 'hr' | 'viewer' = 'hr') {
    const auth = useAuthStore()
    auth.user = {
      id: 1,
      username: role,
      full_name: role,
      role,
    }
    const wrapper = mount(RewardsView, {
      attachTo: document.body,
      global: {
        stubs: {
          teleport: true,
        },
      },
    })
    await flushPromises()
    return wrapper
  }

  async function openStatisticsAndPersonalized(wrapper: Awaited<ReturnType<typeof mountView>>) {
    await wrapper.findAll('button').find(button => button.text() === 'Статистика')!.trigger('click')
    await flushPromises()
    await wrapper.findAll('button').find(button => button.text() === 'Выгрузить пофамильно')!.trigger('click')
    await flushPromises()
  }

  it('shows add button for hr and hides form until clicked', async () => {
    const wrapper = await mountView('hr')
    expect(wrapper.get('.data-table-toolbar').text()).toContain('Добавить новое поощрение')
    expect(wrapper.find('form').exists()).toBe(false)
  })

  it('shows statistics for viewer and hides adding', async () => {
    const wrapper = await mountView('viewer')
    expect(wrapper.get('.data-table-toolbar').text()).toContain('Статистика')
    expect(wrapper.get('.data-table-toolbar').text()).not.toContain('Добавить новое поощрение')
  })

  it('opens create modal on add button click', async () => {
    const wrapper = await mountView('hr')
    await wrapper.findAll('.data-table-toolbar button').find(button => button.text().includes('Добавить новое поощрение'))!.trigger('click')
    await flushPromises()
    expect(document.body.textContent).toContain('Новое поощрение')
    expect(document.body.textContent).toContain('Вид поощрения')
  })

  it('opens edit modal from row action', async () => {
    const wrapper = await mountView('hr')
    await wrapper.findAll('.btn.secondary').find(button => button.text() === 'Изменить')!.trigger('click')
    await flushPromises()
    expect(document.body.textContent).toContain('Редактирование поощрения')
  })

  it('shows delete action only for admin and hr', async () => {
    const viewer = await mountView('viewer')
    expect(viewer.findAll('button').some(button => button.text() === 'Удалить')).toBe(false)
    viewer.unmount()

    const admin = await mountView('admin')
    expect(admin.findAll('button').some(button => button.text() === 'Удалить')).toBe(true)
    admin.unmount()
  })

  it('opens delete confirmation and cancels without request', async () => {
    const wrapper = await mountView('hr')
    await wrapper.findAll('button').find(button => button.text() === 'Удалить')!.trigger('click')
    expect(wrapper.get('#reward-delete-title').text()).toBe('Удалить поощрение?')
    expect(wrapper.get('.delete-modal').text()).toContain('Иванов Иван')
    expect(wrapper.get('.delete-modal').text()).toContain('Благодарность')

    await wrapper.get('.delete-modal .btn.secondary').trigger('click')
    expect(wrapper.find('.delete-modal').exists()).toBe(false)
    expect(deleteReward).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('deletes selected reward and refreshes the list after confirmation', async () => {
    const wrapper = await mountView('hr')
    await wrapper.findAll('button').find(button => button.text() === 'Удалить')!.trigger('click')
    await wrapper.findAll('.delete-modal button').find(button => button.text() === 'Удалить поощрение')!.trigger('click')
    await flushPromises()

    expect(deleteReward).toHaveBeenCalledWith(sampleReward.id)
    expect(rewards).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.delete-modal').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows an API failure and leaves confirmation open', async () => {
    deleteReward.mockRejectedValueOnce(new ApiError('Ошибка удаления', 500))
    const wrapper = await mountView('hr')
    await wrapper.findAll('button').find(button => button.text() === 'Удалить')!.trigger('click')
    await wrapper.findAll('.delete-modal button').find(button => button.text() === 'Удалить поощрение')!.trigger('click')
    await flushPromises()

    expect(wrapper.get('.delete-modal [role="alert"]').text()).toContain('Ошибка удаления')
    expect(wrapper.find('.delete-modal').exists()).toBe(true)
    wrapper.unmount()
  })

  it('opens status counts and downloads them', async () => {
    const wrapper = await mountView('viewer')
    await wrapper.findAll('button').find(button => button.text() === 'Статистика')!.trigger('click')
    await flushPromises()
    expect(rewardStatistics).toHaveBeenCalledOnce()
    expect(document.body.textContent).toContain('Статистика поощрений')
    expect(document.body.textContent).toContain('Не вручено')
    expect(document.body.textContent).toContain('Всего')
    const download = wrapper.findAll('button').find(button => button.text() === 'Скачать Excel')!
    await download.trigger('click')
    await flushPromises()
    expect(downloadRewardStatistics).toHaveBeenCalledOnce()

    downloadRewardStatistics.mockRejectedValueOnce(new ApiError('Ошибка выгрузки', 500))
    await download.trigger('click')
    await flushPromises()
    expect(document.body.textContent).toContain('Ошибка выгрузки')
    wrapper.unmount()
  })

  it('opens personalized export with all statuses selected by default', async () => {
    const wrapper = await mountView('hr')
    await openStatisticsAndPersonalized(wrapper)

    expect(document.body.textContent).toContain('Пофамильная выгрузка')
    const select = wrapper.get('.export-modal select')
    expect((select.element as HTMLSelectElement).value).toBe('')
    expect(select.text()).toContain('Все состояния')
    expect(select.text()).toContain('Вручено')
  })

  it('downloads personalized export without filter for all statuses', async () => {
    const wrapper = await mountView('hr')
    await openStatisticsAndPersonalized(wrapper)

    const download = wrapper.findAll('.export-modal button').find(button => button.text() === 'Скачать Excel')!
    await download.trigger('click')
    await flushPromises()

    expect(downloadRewardsPersonalized).toHaveBeenCalledOnce()
    expect(downloadRewardsPersonalized).toHaveBeenCalledWith(undefined)
  })

  it('passes selected status to personalized export', async () => {
    const wrapper = await mountView('hr')
    await openStatisticsAndPersonalized(wrapper)

    await wrapper.get('.export-modal select').setValue('delivered')
    const download = wrapper.findAll('.export-modal button').find(button => button.text() === 'Скачать Excel')!
    await download.trigger('click')
    await flushPromises()

    expect(downloadRewardsPersonalized).toHaveBeenCalledWith('delivered')
  })

  it('shows personalized export error and keeps statistics open after cancel', async () => {
    const wrapper = await mountView('hr')
    await openStatisticsAndPersonalized(wrapper)
    downloadRewardsPersonalized.mockRejectedValueOnce(new ApiError('Ошибка пофамильной выгрузки', 500))

    const download = wrapper.findAll('.export-modal button').find(button => button.text() === 'Скачать Excel')!
    await download.trigger('click')
    await flushPromises()
    expect(document.body.textContent).toContain('Ошибка пофамильной выгрузки')

    await wrapper.findAll('.export-modal button').find(button => button.text() === 'Отмена')!.trigger('click')
    await flushPromises()
    expect(document.body.textContent).not.toContain('Пофамильная выгрузка')
    expect(document.body.textContent).toContain('Статистика поощрений')
  })

  it('resets personalized status every time the modal opens', async () => {
    const wrapper = await mountView('hr')
    await openStatisticsAndPersonalized(wrapper)
    await wrapper.get('.export-modal select').setValue('delivered')
    await wrapper.findAll('.export-modal button').find(button => button.text() === 'Отмена')!.trigger('click')
    await flushPromises()

    await wrapper.findAll('button').find(button => button.text() === 'Выгрузить пофамильно')!.trigger('click')
    await flushPromises()
    expect((wrapper.get('.export-modal select').element as HTMLSelectElement).value).toBe('')
  })
})

