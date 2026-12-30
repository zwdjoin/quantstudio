import type { ReactNode } from 'react';
import { PageHeader } from '../design-system/layout';
import { Badge, Tag } from '../design-system/primitives';

export type WorkspacePageMode = 'API' | 'DEMO' | 'LOCAL';

export interface WorkspacePageHeaderProps {
  title: string;
  description?: string;
  mode: WorkspacePageMode;
  eyebrow?: string;
  source?: string;
  version?: string;
  asOf?: string;
  effectiveOn?: string;
  instrumentId?: string | null;
  actions?: ReactNode;
}

const modeTone = {
  API: 'info',
  DEMO: 'warning',
  LOCAL: 'neutral',
} as const;

export function WorkspacePageHeader({
  title,
  description,
  mode,
  eyebrow = '工作区',
  source,
  version,
  asOf,
  effectiveOn,
  instrumentId,
  actions,
}: WorkspacePageHeaderProps) {
  return (
    <div
      className="workspace-page-header-shell"
      data-testid="workspace-page-header"
      data-workspace-mode={mode.toLowerCase()}
      data-source={source || ''}
      data-version={version || ''}
      data-as-of={asOf || ''}
      data-effective-on={effectiveOn || ''}
      data-instrument-id={instrumentId || ''}
    >
      <PageHeader
        className="workspace-page-header"
        eyebrow={eyebrow}
        title={title}
        description={description}
        actions={<>
          <Badge tone={modeTone[mode]} dot>{mode}</Badge>
          {source && <Tag>{source}</Tag>}
          {version && <Tag>版本 {version}</Tag>}
          {asOf && <Tag>PIT {asOf}</Tag>}
          {effectiveOn && <Tag>有效日 {effectiveOn}</Tag>}
          {instrumentId && <Tag>标的 {instrumentId}</Tag>}
          {actions}
        </>}
      />
    </div>
  );
}
