import type { TableQueryParams } from '@/api/client'
import type { Paginated } from '@/types'

// Maximum batch size accepted by parse_pagination_args on the server.
export const TABLE_BATCH_SIZE = 200

export async function fetchAllPages<T>(
  fetcher: (params: TableQueryParams) => Promise<Paginated<T>>,
  params: TableQueryParams,
  isCurrent: () => boolean,
): Promise<Paginated<T> | null> {
  const request = (page: number) => fetcher({ ...params, page, per_page: TABLE_BATCH_SIZE })
  const first = await request(1)
  if (!isCurrent()) return null

  // Keep the previous list visible until the entire new result is ready.
  const items = [...first.items]
  const changed = 'Список изменился во время загрузки. Обновите данные.'
  for (let page = 2; page <= first.pages; page++) {
    const batch = await request(page)
    if (!isCurrent()) return null
    if (batch.page !== page || batch.total !== first.total) throw new Error(changed)
    items.push(...batch.items)
  }
  if (items.length !== first.total) throw new Error(changed)
  return { items, total: items.length, page: 1, pages: items.length ? 1 : 0, per_page: items.length }
}
