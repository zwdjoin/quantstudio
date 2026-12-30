import React, { useEffect, useRef, useState } from 'react';

export type WorkspaceModuleId =
  | 'dashboard' | 'market' | 'research' | 'strategy' | 'qc'
  | 'assets' | 'data' | 'knowledge' | 'system';

export type NavigationStatus = 'active' | 'planned' | 'disabled' | 'hidden';
export type WorkspaceOpenPolicy = 'singleton' | 'multi-instance' | 'reuse-by-context';

export type NavigationPage = {
  id: string;
  section: string;
  label: string;
  status: NavigationStatus;
  openPolicy: WorkspaceOpenPolicy;
};

export type NavigationModule = {
  id: WorkspaceModuleId;
  label: string;
  icon: string;
  testId: string;
  defaultSection: string;
  pages: NavigationPage[];
};

const page = (
  id: string,
  section: string,
  label: string,
  status: NavigationStatus = 'active',
  openPolicy: WorkspaceOpenPolicy = 'singleton',
): NavigationPage => ({ id, section, label, status, openPolicy });

export const navigationRegistry: NavigationModule[] = [
  {
    id: 'dashboard', label: '工作台', icon: '⌂', testId: 'dashboard', defaultSection: '工作台',
    pages: [
      page('market-overview', '工作台', '市场总览'),
      page('my-watchlist', '我的关注', '我的关注', 'planned'),
      page('research-activity', '研究动态', '研究动态', 'planned'),
      page('task-center', '任务中心', '任务中心', 'planned'),
    ],
  },
  {
    id: 'market', label: '行情', icon: '▥', testId: 'market', defaultSection: '行情',
    pages: [
      page('market-analysis', '行情', '行情分析', 'active', 'reuse-by-context'),
      page('sector-market', '板块行情', '板块行情', 'planned'),
      page('market-heatmap', '市场热力', '市场热力', 'planned'),
      page('capital-flow', '资金流向', '资金流向', 'planned'),
      page('market-monitor', '市场监控', '市场监控', 'planned'),
      page('historical-market', '历史行情', '历史行情', 'planned'),
    ],
  },
  {
    id: 'research', label: '研究中心', icon: '⌕', testId: 'research', defaultSection: '研究中心',
    pages: [
      page('research-home', '研究中心', '研究总览'),
      page('security-screening', '标的池/筛选', '标的筛选'),
      page('indicator-research', '指标', '指标研究'),
      page('fundamentals-research', '基本面', '基本面研究'),
      page('event-research', '事件研究', '事件研究', 'planned'),
      page('research-reports', '研究报告', '研究报告', 'planned'),
    ],
  },
  {
    id: 'strategy', label: '策略实验室', icon: '⌘', testId: 'strategy', defaultSection: '策略实验室',
    pages: [
      page('strategy-development', '策略实验室', '策略开发'),
      page('backtest-workbench', '量化研究', 'API 回测', 'active', 'multi-instance'),
      page('strategy-library', '策略库', '策略库', 'planned'),
      page('portfolio-research', '组合研究', '组合研究', 'planned'),
      page('parameter-optimization', '参数优化', '参数优化', 'planned'),
      page('experiment-comparison', '实验对比', '实验对比', 'planned'),
    ],
  },
  {
    id: 'qc', label: '验证中心', icon: '✓', testId: 'qc', defaultSection: '验证中心',
    pages: [
      page('validation-home', '验证中心', '验证总览'),
      page('data-quality', '数据质量', '数据质量', 'planned'),
      page('market-validation', '行情验证', '行情验证', 'planned'),
      page('factor-validation', '因子验证', '因子验证', 'planned'),
      page('strategy-validation', '策略验证', '策略验证', 'planned'),
      page('regression-tests', '回归测试', '回归测试', 'planned'),
      page('validation-reports', '验证报告', '验证报告', 'planned'),
    ],
  },
  {
    id: 'assets', label: '资产中心', icon: '▣', testId: 'other', defaultSection: '资产中心',
    pages: [
      page('asset-overview', '资产概览', '资产概览', 'planned'),
      page('portfolio', '投资组合', '投资组合', 'planned'),
      page('holdings', '持仓分析', '持仓分析', 'planned'),
      page('risk-exposure', '风险敞口', '风险敞口', 'planned'),
      page('performance-attribution', '绩效归因', '绩效归因', 'planned'),
    ],
  },
  {
    id: 'data', label: '数据中心', icon: '▤', testId: 'data', defaultSection: '数据中心',
    pages: [
      page('data-center-home', '数据中心', '数据运营'),
      page('data-sources', '数据源管理', '数据源管理', 'planned'),
      page('datasets', '数据集', '数据集', 'planned'),
      page('data-import', '数据导入', '数据导入', 'planned'),
      page('data-versions', '数据版本', '数据版本', 'planned'),
      page('data-quality-center', '数据质量', '数据质量', 'planned'),
      page('data-jobs', '数据任务', '数据任务', 'planned'),
    ],
  },
  {
    id: 'knowledge', label: '研究知识库', icon: '▧', testId: 'other', defaultSection: '研究知识库',
    pages: [
      page('research-materials', '研究资料', '研究资料', 'planned'),
      page('strategy-knowledge', '策略知识库', '策略知识库', 'planned'),
      page('indicator-formulas', '指标公式', '指标公式', 'planned'),
      page('research-library-reports', '研究报告', '研究报告', 'planned'),
      page('document-management', '文档管理', '文档管理', 'planned'),
    ],
  },
  {
    id: 'system', label: '系统管理', icon: '⚙', testId: 'other', defaultSection: '系统管理',
    pages: [
      page('service-status', '服务状态', '服务状态', 'planned'),
      page('provider-management', 'Provider 管理', 'Provider 管理', 'planned'),
      page('task-monitoring', '任务监控', '任务监控', 'planned'),
      page('permission-management', '权限管理', '权限管理', 'planned'),
      page('system-settings', '系统设置', '系统设置', 'planned'),
    ],
  },
];

export function moduleForSection(section: string): WorkspaceModuleId {
  for (const item of navigationRegistry) {
    if (item.pages.some(candidate => candidate.section === section) || item.defaultSection === section) return item.id;
  }
  return 'dashboard';
}

export function pageForSection(section: string): NavigationPage | undefined {
  for (const item of navigationRegistry) {
    const found = item.pages.find(candidate => candidate.section === section);
    if (found) return found;
  }
  return undefined;
}

export function defaultSectionForModule(moduleId: WorkspaceModuleId): string {
  return navigationRegistry.find(item => item.id === moduleId)?.defaultSection || '工作台';
}

export function pageTemplateForSection(section: string): 'overview' | 'data' | 'research' | 'strategy' | 'standard' {
  const moduleId = moduleForSection(section);
  if (moduleId === 'dashboard') return 'overview';
  if (moduleId === 'market') return 'data';
  if (moduleId === 'research') return 'research';
  if (moduleId === 'strategy') return 'strategy';
  return 'standard';
}

export function PrimaryNavigation({
  activeModule, collapsed, onSelectModule, onToggleCollapsed, dataMode, serviceStatus,
}: {
  activeModule: WorkspaceModuleId;
  collapsed: boolean;
  onSelectModule: (moduleId: WorkspaceModuleId) => void;
  onToggleCollapsed: () => void;
  dataMode: string;
  serviceStatus: string;
}) {
  return (
    <nav className="primary-nav" aria-label="业务导航" data-testid="primary-navigation">
      <div className="primary-nav-list">
        {navigationRegistry.map(item => (
          <button
            key={item.id}
            type="button"
            data-testid={item.testId === 'other' ? 'nav-other-' + item.id : 'nav-' + item.testId}
            aria-label={item.label}
            aria-current={activeModule === item.id ? 'page' : undefined}
            title={collapsed ? item.label : undefined}
            className={activeModule === item.id ? 'active' : ''}
            onClick={() => onSelectModule(item.id)}
          >
            <span className="primary-nav-icon" aria-hidden="true">{item.icon}</span>
            <span className="primary-nav-label">{item.label}</span>
          </button>
        ))}
      </div>
      <div className="primary-nav-footer">
        <small>数据：{dataMode}<br />服务：{serviceStatus}</small>
      </div>
      <button
        className="primary-nav-toggle"
        type="button"
        aria-label={collapsed ? '展开一级导航' : '收起一级导航'}
        title={collapsed ? '展开一级导航' : '收起一级导航'}
        data-testid="primary-nav-toggle"
        aria-expanded={!collapsed}
        onClick={onToggleCollapsed}
      >
        <span aria-hidden="true">{collapsed ? '›' : '‹'}</span>
        <span className="primary-nav-label">{collapsed ? '展开导航' : '收起导航'}</span>
      </button>
    </nav>
  );
}

export function SecondaryNavigation({
  moduleId, activeSection, onNavigate,
}: {
  moduleId: WorkspaceModuleId;
  activeSection: string;
  onNavigate: (section: string) => void;
}) {
  const module = navigationRegistry.find(item => item.id === moduleId);
  const pages = module?.pages.filter(item => item.status === 'active') || [];
  const viewportRef = useRef<HTMLDivElement>(null);
  const [overflow, setOverflow] = useState({ left: false, right: false });

  const syncOverflow = () => {
    const element = viewportRef.current;
    if (!element) return;
    setOverflow({
      left: element.scrollLeft > 1,
      right: element.scrollLeft + element.clientWidth < element.scrollWidth - 1,
    });
  };

  useEffect(() => {
    const element = viewportRef.current;
    if (!element) return;
    syncOverflow();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(syncOverflow);
    observer?.observe(element);
    if (element.firstElementChild) observer?.observe(element.firstElementChild);
    window.addEventListener('resize', syncOverflow);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', syncOverflow);
    };
  }, [moduleId]);

  useEffect(() => {
    const element = viewportRef.current;
    const active = element?.querySelector<HTMLButtonElement>('[aria-selected="true"]');
    if (!element || !active) return;
    const left = active.offsetLeft;
    const right = left + active.offsetWidth;
    if (left < element.scrollLeft) element.scrollTo({ left, behavior: 'smooth' });
    else if (right > element.scrollLeft + element.clientWidth) {
      element.scrollTo({ left: right - element.clientWidth, behavior: 'smooth' });
    }
    requestAnimationFrame(syncOverflow);
  }, [moduleId, activeSection]);

  const handleKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>) => {
    const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End'];
    if (!keys.includes(event.key)) return;
    const buttons = Array.from(event.currentTarget.closest('[role="tablist"]')?.querySelectorAll<HTMLButtonElement>('[role="tab"]') || []);
    if (!buttons.length) return;
    const current = buttons.indexOf(event.currentTarget);
    let next = current < 0 ? 0 : current;
    if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = buttons.length - 1;
    else if (event.key === 'ArrowLeft') next = (next - 1 + buttons.length) % buttons.length;
    else if (event.key === 'ArrowRight') next = (next + 1) % buttons.length;
    event.preventDefault();
    buttons[next].focus();
    buttons[next].click();
  };

  return (
    <nav className="secondary-navigation" aria-label="模块内页面导航" data-testid="secondary-navigation">
      {overflow.left && (
        <button className="secondary-scroll-control" type="button" aria-label="向左滚动二级导航" onClick={() => viewportRef.current?.scrollBy({ left: -220, behavior: 'smooth' })}>‹</button>
      )}
      <div className="secondary-navigation-viewport" ref={viewportRef} onScroll={syncOverflow}>
        {pages.length ? (
          <div className="secondary-navigation-list" role="tablist" aria-label={(module?.label || '当前模块') + '页面'}>
            {pages.map(item => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={activeSection === item.section}
                aria-current={activeSection === item.section ? 'page' : undefined}
                tabIndex={activeSection === item.section ? 0 : -1}
                data-testid={'subnav-' + item.id}
                className={activeSection === item.section ? 'active' : ''}
                onClick={() => onNavigate(item.section)}
                onKeyDown={handleKeyDown}
              >
                {item.label}
              </button>
            ))}
          </div>
        ) : (
          <p className="secondary-navigation-empty" role="status">此模块暂无已开放的二级页面</p>
        )}
      </div>
      {overflow.right && (
        <button className="secondary-scroll-control" type="button" aria-label="向右滚动二级导航" onClick={() => viewportRef.current?.scrollBy({ left: 220, behavior: 'smooth' })}>›</button>
      )}
    </nav>
  );
}
