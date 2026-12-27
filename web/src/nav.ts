/** Every page in the menu, grouped as the sidebar shows them. The phone's tab bar has
 *  Today, Drafts, People (Contacts) and Calendar; the rest are under More. */
export type CountKey = 'drafts' | 'reach_out'
export interface NavItem { to: string; label: string; count?: CountKey }
export interface NavGroup { title: string | null; items: NavItem[] }

export const NAV: NavGroup[] = [
  { title: null, items: [
    { to: '/today', label: 'Today' },
    { to: '/drafts', label: 'Drafts', count: 'drafts' },
    { to: '/reach-out', label: 'Reach out', count: 'reach_out' },
  ] },
  { title: 'People', items: [
    { to: '/contacts', label: 'Contacts' },
    { to: '/connections', label: 'Connections' },
    { to: '/tags', label: 'Tags' },
  ] },
  { title: 'Dates', items: [
    { to: '/calendar', label: 'Calendar' },
    { to: '/events', label: 'Events' },
    { to: '/holidays', label: 'Holidays' },
  ] },
  { title: 'Insight', items: [{ to: '/report', label: 'Report' }, { to: '/ask', label: 'Ask' }] },
]

export const OTHER_PAGES: NavItem[] = [
  { to: '/settings', label: 'Settings' },
  { to: '/help', label: 'Help' },
]

/** Pages with a tab of their own on a phone; anything else lights up More. */
export const TAB_PAGES = ['/today', '/drafts', '/contacts', '/calendar']

export type Counts = Partial<Record<CountKey, number>>
