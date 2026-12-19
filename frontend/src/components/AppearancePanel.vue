<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { defaults, palettes, type Appearance } from '@/composables/useAppearance'
import { useBodyScrollLock } from '@/composables/useBodyScrollLock'
import { useFocusTrap } from '@/composables/useFocusTrap'

const props = defineProps<{ settings: Appearance; reducedMotion: boolean; storageError: boolean }>()
const emit = defineEmits<{ change: [settings: Appearance]; close: [] }>()
const panel = ref<HTMLElement | null>(null)
const modes = [{ id: 'light', name: 'Светлая' }, { id: 'dark', name: 'Тёмная' }] as const
const fields = [{ key: 'highlight', name: 'Выделение' }, { key: 'accent', name: 'Кнопки' }] as const
useBodyScrollLock()
const { activate } = useFocusTrap(panel, () => true)
onMounted(activate)

function change(patch: Partial<Appearance>) {
  emit('change', { ...props.settings, ...patch })
}
</script>

<template>
  <div class="appearance-overlay" @click.self="emit('close')" @keydown.esc.stop.prevent="emit('close')">
    <aside ref="panel" id="appearance-panel" role="dialog" aria-modal="true" aria-labelledby="appearance-title" tabindex="-1">
      <header>
        <h2 id="appearance-title">Внешний вид</h2>
        <button type="button" class="dismiss" aria-label="Закрыть настройки оформления" title="Закрыть (Esc)" @click="emit('close')">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M6 18L18 6"/></svg>
        </button>
      </header>
      <div class="panel-body">
        <section>
          <h3>Тема</h3>
          <div class="modes">
            <button v-for="mode in modes" :key="mode.id" type="button" class="choice mode"
              :aria-pressed="settings.mode === mode.id" @click="change({ mode: mode.id })">
              <span class="preview" :class="mode.id" aria-hidden="true">
                <span class="preview-nav"></span><span class="preview-page"></span>
              </span>
              <span class="mode-name">{{ mode.name }}<span class="radio" aria-hidden="true"></span></span>
            </button>
          </div>
        </section>

        <section>
          <h3>Палитра</h3>
          <div class="palettes">
            <button v-for="item in palettes" :key="item.name" type="button" class="choice preset"
              :aria-pressed="settings.highlight === item.highlight && settings.accent === item.accent"
              @click="change({ highlight: item.highlight, accent: item.accent })">
              <span class="pair" aria-hidden="true">
                <i :style="{ background: item.highlight }"></i><i :style="{ background: item.accent }"></i>
              </span>
              {{ item.name }}
            </button>
          </div>
          <div class="colors">
            <label v-for="field in fields" :key="field.key">
              <span>{{ field.name }}</span>
              <span class="picker">
                <i :style="{ background: settings[field.key] }"></i>
                {{ settings[field.key].toUpperCase() }}
                <input type="color" :aria-label="field.name" :value="settings[field.key]"
                  @input="change({ [field.key]: ($event.target as HTMLInputElement).value })" />
              </span>
            </label>
          </div>
          <p>Нажмите на цвет, чтобы выбрать свой оттенок.</p>
        </section>

        <section class="motion">
          <div>
            <h3 id="motion-title">Анимации</h3>
            <p id="motion-note">{{ reducedMotion ? 'В системе включено уменьшение движения.' : 'Плавное открытие меню, окон и поиска' }}</p>
          </div>
          <button type="button" role="switch" aria-labelledby="motion-title" aria-describedby="motion-note"
            :disabled="reducedMotion" :aria-checked="settings.animations && !reducedMotion"
            @click="change({ animations: !settings.animations })"><span></span></button>
        </section>
      </div>
      <footer>
        <p role="status">{{ storageError ? 'Браузер не сохранил настройки. Изменения действуют до выхода.' : 'Настройки сохраняются в этом браузере.' }}</p>
        <div class="actions">
          <button type="button" class="btn ghost" @click="change(defaults)">Сбросить</button>
          <button type="button" class="btn" @click="emit('close')">Готово</button>
        </div>
      </footer>
    </aside>
  </div>
</template>

<style scoped>
.appearance-overlay {
  position: fixed; inset: 0; z-index: 3100;
  display: flex; justify-content: flex-end; background: rgb(12 16 24 / 22%);
}
aside {
  background: var(--surface); color: var(--text); box-shadow: -8px 0 40px rgb(0 0 0 / 14%);
  width: min(394px, 100%); display: flex; flex-direction: column;
}
header, .motion, .mode-name, .actions, .picker { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
header { padding: 16px 22px; border-bottom: 1px solid var(--border); }
h2, h3, p { margin: 0; }
h2 { font-size: 21px; letter-spacing: -.4px; }
h3 { font-size: 16px; }
p { font-size: 13px; color: var(--muted); line-height: 1.4; margin-top: 8px; }
.dismiss { display: grid; place-items: center; border: 0; background: transparent; color: var(--muted); width: 36px; height: 36px; border-radius: 10px; }
.dismiss:hover { background: var(--accent-soft); color: var(--accent); }
.panel-body { flex: 1; overflow: auto; overscroll-behavior: contain; padding: 0 22px; }
section { padding: 19px 0; }
section + section, footer { border-top: 1px solid var(--border); }
.modes, .colors, .palettes { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 10px; margin-top: 12px; }
.choice, .picker {
  border-radius: 10px; border: 1px solid var(--border); color: var(--text);
  background: var(--surface); cursor: pointer; transition: background var(--transition), border-color var(--transition);
}
.choice:hover, .picker:hover { border-color: var(--accent); }
.choice[aria-pressed=true] { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); background: var(--accent-soft); }
.mode { padding: 8px; font-weight: 600; }
.mode-name { padding: 8px 3px 1px; }
.radio { width: 15px; height: 15px; border-radius: 50%; border: 1px solid var(--control-border); }
[aria-pressed=true] .radio { border: 4px solid var(--accent); }
.preview {
  display: grid; grid-template-columns: 23% 1fr; height: 62px; overflow: hidden;
  border-radius: 6px; background: #f0efed; --sheet: white; --line: #dedede;
}
.preview.dark { background: #14171c; --sheet: #282e37; --line: #4a5260; }
.preview-nav { background: var(--sidebar-bg); padding: 12px 4px; }
.preview-nav::before, .preview-page::before, .preview-page::after { content: ''; display: block; border-radius: 3px; }
.preview-nav::before { height: 7px; background: var(--highlight); box-shadow: 0 12px #ffffff45, 0 24px #ffffff45; }
.preview-page { margin: 8px; padding: 8px; border-radius: 5px; background: var(--sheet); }
.preview-page::before { width: 42%; height: 7px; background: var(--accent-fill); }
.preview-page::after { height: 4px; margin-top: 7px; background: var(--line); box-shadow: 0 9px var(--line); }
.palettes { grid-template-columns: repeat(3, minmax(0,1fr)); gap: 8px; }
.preset { display: grid; justify-items: center; gap: 5px; padding: 9px 2px; font-size: 13px; font-weight: 500; }
.pair { display: flex; }
.pair i, .picker i { width: 22px; height: 22px; border-radius: 50%; box-shadow: inset 0 0 0 1px rgb(0 0 0 / 12%); }
.pair i + i { margin-left: -5px; }
.colors { margin-top: 16px; }
.colors label { font-size: 13px; font-weight: 600; }
.picker { position: relative; margin-top: 6px; padding: 9px 10px; justify-content: flex-start; font: 13px ui-monospace, monospace; }
.picker:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.picker input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.motion p { margin-top: 3px; }
[role=switch] { flex: none; border: 0; border-radius: 18px; width: 44px; height: 26px; padding: 3px; background: var(--control-border); transition: background var(--transition); }
[role=switch] span { display: block; border-radius: 50%; width: 20px; height: 20px; background: white; box-shadow: 0 1px 3px #0003; transition: transform var(--transition); }
[role=switch][aria-checked=true] { background: var(--accent); }
[role=switch][aria-checked=true] span { transform: translateX(18px); background: var(--surface); }
[role=switch]:disabled { opacity: .6; cursor: default; }
footer { padding: 16px 22px max(16px, env(safe-area-inset-bottom)); }
footer p { margin: 0 0 12px; text-align: center; }
.actions button { flex: 1; }
.appearance-enter-active, .appearance-leave-active { transition: background 220ms ease; }
.appearance-enter-active aside, .appearance-leave-active aside { transition: transform 220ms var(--ease-out); }
.appearance-enter-from, .appearance-leave-to { background: transparent; }
.appearance-enter-from aside, .appearance-leave-to aside { transform: translateX(100%); }
@media (max-height: 760px) {
  header, footer { padding-block: 10px; }
  section { padding-block: 13px; }
  .preview { height: 54px; }
}
</style>
