import React from 'react';
import type { WorkspaceLayoutId } from './layouts';
import { WorkspacePageLayout, type WorkspacePageTemplateId } from './PageLayoutTemplates';

export type WorkspaceContextState = {
  instrument_id: string | null; market: string | null; data_version: string | null;
  as_of: string | null; date_range: {start: string; end: string} | null;
  data_mode: 'demo'|'api'|'local'; research_run_id: string|null;
  strategy_version: string|null; backtest_run_id: string|null; task_id: string|null;
};
type WorkspaceContextApi = {value:WorkspaceContextState; update:(patch:Partial<WorkspaceContextState>)=>void};
const WorkspaceContext = React.createContext<WorkspaceContextApi|null>(null);
export function useWorkspaceContext(){const value=React.useContext(WorkspaceContext);if(!value)throw new Error('WorkspaceContext is unavailable outside WorkspaceShell');return value}

export type WorkspaceShellTab = { id: string; section: string; title: string; fixed: boolean; contextKey?: string; pageId?: string };
export type WorkspaceDockEntry = { id: string; kind: string; text: string; at: string };
export function WorkspaceShell({ tabs, activeTab, onActivate, onClose, onPin, closedCount, onRestore, onOpenApiSection, rightOpen, onToggleRight, rightWidth, onResizeRight, rightContent, bottomOpen, onToggleBottom, bottomHeight, onResizeBottom, dockTab, onDockTab, dockEntries, context, onContextUpdate, layout = 'standard', contentGrid = 'standard-grid', propertyMode = 'inline', dockVisible = true, pageTemplate = 'standard', children }: {
  tabs: WorkspaceShellTab[]; activeTab: string; onActivate: (tab: WorkspaceShellTab) => void; onClose: (tab: WorkspaceShellTab) => void; onPin: (tab: WorkspaceShellTab) => void; closedCount: number; onRestore: () => void;
  onOpenApiSection: (section: string) => void;
  rightOpen: boolean; onToggleRight: () => void; rightWidth: number; onResizeRight: (width: number) => void; rightContent: React.ReactNode;
  bottomOpen: boolean; onToggleBottom: () => void; bottomHeight: number; onResizeBottom: (height: number) => void; dockTab: string; onDockTab: (tab: string) => void; dockEntries: WorkspaceDockEntry[]; context:WorkspaceContextState; onContextUpdate:(patch:Partial<WorkspaceContextState>)=>void; layout?: WorkspaceLayoutId; contentGrid?: string; propertyMode?: 'inline'; dockVisible?: boolean; pageTemplate?: WorkspacePageTemplateId; children: React.ReactNode;
}) {
  const dockEntriesForTab = dockEntries.filter(item => dockTab === '日志' || (dockTab === '任务' && item.kind === 'task') || (dockTab === '结果' && item.kind === 'result') || (dockTab === '消息' && item.kind === 'message'));
  return <section className="workspace-shell" data-testid="workspace-shell" data-layout-template={pageTemplate} data-layout={layout} data-content-grid={contentGrid} data-property-mode={propertyMode} data-dock-visible={dockVisible} data-data-mode={context.data_mode} data-instrument-id={context.instrument_id||''} data-market={context.market||''} data-data-version={context.data_version||''} data-as-of={context.as_of||''} data-date-start={context.date_range?.start||''} data-date-end={context.date_range?.end||''} data-research-run-id={context.research_run_id||''} data-strategy-version={context.strategy_version||''} data-backtest-run-id={context.backtest_run_id||''} data-task-id={context.task_id||''}>
    <div className="workspace-tabbar" role="tablist" aria-label="工作区标签">
      {tabs.map(tab => <div className={`workspace-tab ${activeTab === tab.id ? 'active' : ''}`} key={tab.id}>
        <button role="tab" aria-selected={activeTab === tab.id} onClick={() => onActivate(tab)}>{tab.title}</button>
        <button className="workspace-pin" aria-label={tab.fixed ? `取消固定${tab.title}` : `固定${tab.title}`} onClick={() => onPin(tab)}>{tab.fixed ? '●' : '○'}</button>
        {!tab.fixed && <button className="workspace-close" aria-label={`关闭${tab.title}`} onClick={() => onClose(tab)}>×</button>}
      </div>)}
      <button className="restore-tab" disabled={!closedCount} onClick={onRestore}>恢复关闭标签{closedCount ? ` (${closedCount})` : ''}</button>
      <select aria-label="API 集成工作区" value="" onChange={event => { if (event.target.value) onOpenApiSection(event.target.value); }}><option value="">API 集成工作区…</option><option value="标的池/筛选">筛选 API</option><option value="行情">行情 API</option><option value="指标">指标 API</option><option value="基本面">基本面 API</option><option value="量化研究">回测 API</option><option value="数据中心">数据中心与导入 API</option></select>
      <span className="workspace-spacer" />
      <button aria-label="切换属性栏" onClick={onToggleRight}>{rightOpen ? '收起属性' : '显示属性'}</button>
      <button aria-label="切换底部面板" onClick={onToggleBottom}>{bottomOpen ? '收起 Dock' : '打开 Dock'}</button>
    </div>
    <div className="workspace-view-row"><main className="workspace-view"><WorkspaceContext.Provider value={{value:context,update:onContextUpdate}}><WorkspacePageLayout template={pageTemplate}>{children}</WorkspacePageLayout></WorkspaceContext.Provider></main>{rightOpen && <aside className="workspace-properties" style={{ width: rightWidth }}>{rightContent}<label>面板宽度<input aria-label="属性栏宽度" type="range" min="180" max="420" value={rightWidth} onChange={event => onResizeRight(Number(event.target.value))}/></label></aside>}</div>
    {bottomOpen ? <section className="workspace-dock" style={{ height: bottomHeight }}><header><div>{['任务', '日志', '结果', '消息'].map(tab => <button className={dockTab === tab ? 'active' : ''} key={tab} onClick={() => onDockTab(tab)}>{tab}</button>)}</div><label>Dock 高度<input aria-label="Dock 高度" type="range" min="100" max="360" value={bottomHeight} onChange={event => onResizeBottom(Number(event.target.value))}/></label><button aria-label="关闭底部面板" onClick={onToggleBottom}>收起</button></header><div className="dock-content">{dockEntriesForTab.map(item => <p key={item.id}><time>{item.at}</time><b>{item.kind}</b> {item.text}</p>)}{!dockEntriesForTab.length && <p className="dock-empty">暂无{dockTab} · DEMO 工作区</p>}</div></section> : <button className="dock-reopen" onClick={onToggleBottom}>展开任务 / 日志 / 结果</button>}
  </section>;
}
