import { computed, onScopeDispose, provide, ref, watch, watchEffect, type ComputedRef, type InjectionKey } from 'vue'

export const palettes = [
  { name: 'Персик', highlight: '#f2c194', accent: '#87451f' },
  { name: 'Океан', highlight: '#9dcaff', accent: '#24589c' },
  { name: 'Мята', highlight: '#94dfcc', accent: '#126854' },
  { name: 'Сирень', highlight: '#cabbfa', accent: '#6643aa' },
  { name: 'Роза', highlight: '#f5b5c8', accent: '#963956' },
  { name: 'Графит', highlight: '#c4cfdf', accent: '#42536d' },
] as const

export interface Appearance {
  mode: 'light' | 'dark'
  highlight: string
  accent: string
  animations: boolean
}

export const defaults: Appearance = {
  mode: 'light', highlight: palettes[0].highlight, accent: palettes[0].accent, animations: true,
}

const isColor = (value: unknown): value is string => typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value)

function load(key: string): Appearance {
  try {
    const data = JSON.parse(localStorage.getItem(key) || '{}')
    return {
      mode: data.mode === 'dark' ? 'dark' : 'light',
      highlight: isColor(data.highlight) ? data.highlight.toLowerCase() : defaults.highlight,
      accent: isColor(data.accent) ? data.accent.toLowerCase() : defaults.accent,
      animations: data.animations !== false,
    }
  } catch {
    return { ...defaults }
  }
}

function channels(hex: string) {
  return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
}

function mix(base: string, tint: string, amount: number) {
  const other = channels(tint)
  return '#' + channels(base).map((v, i) =>
    Math.round(v + (other[i]! - v) * amount).toString(16).padStart(2, '0'),
  ).join('')
}

function luminance(hex: string) {
  const linear = channels(hex).map(v => {
    const c = v / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return linear[0]! * 0.2126 + linear[1]! * 0.7152 + linear[2]! * 0.0722
}

function contrast(a: string, b: string) {
  const x = luminance(a), y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

// Preserve the user's swatch. Adjust the ink independently on light and dark surfaces.
function readable(color: string, background: string, toward: string, minContrast = 4.5) {
  for (let i = 0; i < 20; i++) {
    const candidate = mix(color, toward, i / 20)
    if (contrast(candidate, background) >= minContrast) return candidate
  }
  return toward
}

function todayColors(highlight: string, accent: string) {
  // Keep the top lighter than the base, even for two identical or very dark swatches.
  const blend = readable(mix(accent, highlight, 0.48), '#000000', '#ffffff', 5)
  const start = readable(blend, '#ffffff', '#000000', 3.2)
  const end = readable(accent, '#ffffff', '#000000', 6.4)
  return { start, middle: mix(start, end, 0.35), end }
}

export function themeColors({ mode, highlight, accent }: Appearance) {
  const dark = mode === 'dark'
  const original = highlight === defaults.highlight && accent === defaults.accent
  const today = original
    ? { start: '#ca7a43', middle: '#b46d3c', end: '#84512d' }
    : todayColors(highlight, accent)
  const soft = dark ? mix('#20242b', highlight, 0.13) : original ? '#fff0e1' : mix('#ffffff', highlight, 0.16)
  const ink = readable(accent, soft, dark ? '#ffffff' : '#000000')
  const onHighlight = contrast(highlight, '#231e1a') >= 4.5 ? '#231e1a'
    : contrast(highlight, '#ffffff') >= 4.5 ? '#ffffff' : '#000000'
  const tint = onHighlight === '#ffffff' ? '#000000' : '#ffffff'
  const end = original ? '#e39d61' : mix(highlight, tint, 0.2)
  return {
    '--highlight': highlight,
    '--highlight-tint': tint,
    '--on-highlight': onHighlight,
    '--nav-active': 'linear-gradient(115deg, ' + highlight + ', ' + end + ')',
    '--accent': ink,
    '--accent-fill': accent,
    '--on-accent': contrast(accent, '#ffffff') >= 4.5 ? '#ffffff' : '#000000',
    '--accent-soft': soft,
    '--day-start': today.start,
    '--day-selected': today.middle,
    '--day-end': today.end,
    '--sidebar-bg': original && !dark ? '#231e1a' : mix(dark ? '#0c0e12' : '#19191b', accent, 0.10),
    '--sidebar-accent': readable(highlight, '#27292e', '#ffffff'),
    '--bg': dark ? '#14171c' : original ? '#f9f4f0' : mix('#f7f8fa', highlight, 0.07),
  }
}

export const appearanceKey: InjectionKey<ComputedRef<{ dark: boolean; animated: boolean; accent: string }>> = Symbol('appearance')

export function useAppearance(userId: () => number | undefined) {
  const preferences = ref<Appearance>({ ...defaults })
  const storageError = ref(false)
  const media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
  const reducedMotion = ref(media?.matches ?? false)
  const syncMotion = () => { reducedMotion.value = media.matches }
  media?.addEventListener?.('change', syncMotion)
  const key = computed(() => userId() == null ? '' : 'bookuchet:appearance:v1:' + userId())
  watch(key, value => {
    preferences.value = value ? load(value) : { ...defaults }
    storageError.value = false
  }, { immediate: true, flush: 'sync' })

  function update(next: Appearance) {
    preferences.value = { ...next }
    if (!key.value) return
    try {
      localStorage.setItem(key.value, JSON.stringify(next))
      storageError.value = false
    } catch {
      storageError.value = true
    }
  }

  const colors = computed(() => themeColors(preferences.value))
  const theme = computed(() => ({
    dark: preferences.value.mode === 'dark',
    animated: preferences.value.animations && !reducedMotion.value,
    accent: colors.value['--accent'],
  }))
  provide(appearanceKey, theme)
  // The dialog, toasts and form overlays can be teleported outside the shell.
  const root = document.documentElement
  watchEffect(() => {
    root.dataset.theme = preferences.value.mode
    root.dataset.motion = theme.value.animated ? 'on' : 'off'
    for (const [name, value] of Object.entries(colors.value)) root.style.setProperty(name, value)
  }, { flush: 'sync' })
  onScopeDispose(() => {
    media?.removeEventListener?.('change', syncMotion)
    delete root.dataset.theme
    delete root.dataset.motion
    for (const name of Object.keys(colors.value)) root.style.removeProperty(name)
  })

  return { preferences, reducedMotion, storageError, update }
}
