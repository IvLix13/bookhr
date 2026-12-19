import type { Component } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import {
  IconAward,
  IconCalendar,
  IconContract,
  IconEmployees,
  IconEvent,
  IconGrade,
  IconImport,
  IconPassport,
  IconSettings,
  IconStats,
  IconOnboarding,
  IconErrorsld,
  IconAttest
} from '@/components/icons'
import IconCake from '@/components/icons/IconCake.vue'
import type { useAuthStore } from '@/stores/auth'
import { MODULE_LABELS } from '@/utils/labels'



export type AuthStore = ReturnType<typeof useAuthStore>

export interface SidebarNavItemConfig {
  name: string | ((auth: AuthStore) => string)
  labelKey: keyof typeof MODULE_LABELS
  icon: Component
  isVisible?: (auth: AuthStore) => boolean
  isActive?: (route: RouteLocationNormalizedLoaded) => boolean
}


export const sidebarNavItems: SidebarNavItemConfig[] = [
  {
    name: 'calendar',
    labelKey: 'calendar',
    icon: IconCalendar,
    isVisible: () => true,
  },
  {
    name: 'events',
    labelKey: 'events',
    icon: IconEvent,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'employees',
    labelKey: 'employees',
    icon: IconEmployees,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'onboarding',
    labelKey: 'onboarding',
    icon: IconOnboarding,
  },
  {
    name: 'contracts',
    labelKey: 'contracts',
    icon: IconContract,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'grades',
    labelKey: 'grades',
    icon: IconGrade,
    isVisible: (auth) => auth.canEdit(),
    isActive: (route) => route.name === 'grades' || route.name === 'grade-catalog',
  },
  {
    name: 'attestations',
    labelKey: 'attestation',
    icon: IconAttest,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'rewards',
    labelKey: 'rewards',
    icon: IconAward,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'awards',
    labelKey: 'awards',
    icon: IconCake,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'passports',
    labelKey: 'passports',
    icon: IconPassport,
    isVisible: (auth) => auth.canEdit(),
  },
  {
    name: 'import-employees',
    labelKey: 'import',
    icon: IconImport,
    isVisible: (auth) => auth.isAdmin(),
    isActive: (route) =>
      route.name === 'import-employees' || route.name === 'import-rewards',
  },
  {
    name: 'statistics',
    labelKey: 'statistics',
    icon: IconStats,
    isVisible: (auth) => auth.isAdmin(),
  },
  {
    name: (auth) => (auth.isAdmin() ? 'settings-users' : 'settings-notifications'),
    labelKey: 'settings',
    icon: IconSettings,
    isVisible: (auth) => auth.isAdmin(),
    isActive: (route) => typeof route.name === 'string' && route.name.startsWith('settings'),
  },
  {
    name: 'personal-document-errors',
    labelKey: 'personalDocumentErrors',
    icon: IconErrorsld,
    isVisible: (auth) => auth.canEdit(),
  },
]

export function resolveSidebarNavName(
  item: SidebarNavItemConfig,
  auth: AuthStore,
): string {
  return typeof item.name === 'function' ? item.name(auth) : item.name
}

export function isSidebarNavItemVisible(
  item: SidebarNavItemConfig,
  auth: AuthStore,
): boolean {
  return item.isVisible?.(auth) ?? true
}

export function isSidebarNavItemActive(
  item: SidebarNavItemConfig,
  route: RouteLocationNormalizedLoaded,
): boolean {
  if (item.isActive) return item.isActive(route)
  const name = typeof item.name === 'string' ? item.name : null
  return name != null && route.name === name
}

