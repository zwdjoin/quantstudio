import type { ReactNode } from 'react';
import { PageHeader } from '../design-system/layout';
import { Tag } from '../design-system/primitives';

type ResearchMode = 'API' | 'DEMO' | 'LOCAL';

export interface ResearchPageHeaderProps {
  title: string;
  description: string;
  mode: ResearchMode;
  version?: string;
  asOf?: string;
  effectiveOn?: string;
  instrumentId?: string | null;
  source?: string;
  actions?: ReactNode;
}

export function ResearchPageHeader({ title, description, mode, version, asOf, effectiveOn, instrumentId, source, actions }: ResearchPageHeaderProps) {
  return (
    <div className="research-page-header-shell" data-testid="research-page-header"
      data-research-mode={mode.toLowerCase()} data-version={version || ''} data-as-of={asOf || ''}
      data-effective-on={effectiveOn || ''} data-instrument-id={instrumentId || ''}>
      <PageHeader className="research-page-header" eyebrow="研究工作区" title={title} description={description}
        actions={<>
          <Tag className="research-mode-tag" data-research-mode={mode.toLowerCase()}>{mode}</Tag>
          {version && <Tag className="research-context-tag">版本 {version}</Tag>}
          {asOf && <Tag className="research-context-tag">PIT {asOf}</Tag>}
          {effectiveOn && <Tag className="research-context-tag">有效日 {effectiveOn}</Tag>}
          {instrumentId && <Tag className="research-context-tag">标的 {instrumentId}</Tag>}
          {source && <Tag className="research-context-tag">{source}</Tag>}
          {actions}
        </>} />
    </div>
  );
}
