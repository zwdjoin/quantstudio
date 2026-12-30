import React from 'react';

export type WorkspacePageTemplateId = 'overview' | 'data' | 'research' | 'strategy' | 'standard';

type LayoutProps = { children: React.ReactNode };

function TemplateFrame({ template, children }: LayoutProps & { template: WorkspacePageTemplateId }) {
  return (
    <div className={'workspace-page-template workspace-page-template--' + template} data-layout-template={template}>
      {children}
    </div>
  );
}

export function OverviewLayout({ children }: LayoutProps) {
  return <TemplateFrame template="overview">{children}</TemplateFrame>;
}

export function DataWorkspaceLayout({ children }: LayoutProps) {
  return <TemplateFrame template="data">{children}</TemplateFrame>;
}

export function ResearchWorkspaceLayout({ children }: LayoutProps) {
  return <TemplateFrame template="research">{children}</TemplateFrame>;
}

export function StrategyWorkspaceLayout({ children }: LayoutProps) {
  return <TemplateFrame template="strategy">{children}</TemplateFrame>;
}

export function StandardWorkspaceLayout({ children }: LayoutProps) {
  return <TemplateFrame template="standard">{children}</TemplateFrame>;
}

export function WorkspacePageLayout({ template, children }: LayoutProps & { template: WorkspacePageTemplateId }) {
  switch (template) {
    case 'overview': return <OverviewLayout>{children}</OverviewLayout>;
    case 'data': return <DataWorkspaceLayout>{children}</DataWorkspaceLayout>;
    case 'research': return <ResearchWorkspaceLayout>{children}</ResearchWorkspaceLayout>;
    case 'strategy': return <StrategyWorkspaceLayout>{children}</StrategyWorkspaceLayout>;
    default: return <StandardWorkspaceLayout>{children}</StandardWorkspaceLayout>;
  }
}
