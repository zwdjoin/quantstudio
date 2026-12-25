export type WorkspaceLayoutId = 'dashboard' | 'market' | 'strategy' | 'standard';

/** Page-level geometry preferences; shared workspace controls remain available on every page. */
export const workspaceLayouts: Record<WorkspaceLayoutId, {
  navStyle: 'dashboard' | 'compact' | 'ide' | 'standard';
  navWidth: string;
  contentGrid: string;
  propertyMode: 'inline';
  propertyWidth: number;
  propertyVisibleByDefault: boolean;
  dockDefaultOpen: boolean;
  dockVisible: boolean;
  responsiveAt: number;
}> = {
  dashboard: { navStyle: 'dashboard', navWidth: 'clamp(166px, 11.6vw, 220px)', contentGrid: 'dashboard-reference-grid', propertyMode: 'inline', propertyWidth: 210, propertyVisibleByDefault: false, dockDefaultOpen: false, dockVisible: true, responsiveAt: 1500 },
  market: { navStyle: 'compact', navWidth: '100%', contentGrid: 'market-three-column', propertyMode: 'inline', propertyWidth: 210, propertyVisibleByDefault: false, dockDefaultOpen: false, dockVisible: true, responsiveAt: 1500 },
  strategy: { navStyle: 'ide', navWidth: '100%', contentGrid: 'strategy-ide-grid', propertyMode: 'inline', propertyWidth: 210, propertyVisibleByDefault: false, dockDefaultOpen: false, dockVisible: true, responsiveAt: 1500 },
  standard: { navStyle: 'standard', navWidth: 'clamp(166px, 11.6vw, 220px)', contentGrid: 'standard-grid', propertyMode: 'inline', propertyWidth: 210, propertyVisibleByDefault: false, dockDefaultOpen: false, dockVisible: true, responsiveAt: 1500 },
};

export function layoutForSection(section: string): WorkspaceLayoutId {
  if (section === '行情') return 'market';
  if (section === '策略实验室') return 'strategy';
  if (section === '工作台') return 'dashboard';
  return 'standard';
}
