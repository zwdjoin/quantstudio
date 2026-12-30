import type { HTMLAttributes, ReactNode } from 'react';
import styles from './layout.module.css';

export interface PageHeaderProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  title: string;
  description?: ReactNode;
  eyebrow?: string;
  actions?: ReactNode;
  toolbar?: ReactNode;
}

export function PageHeader({
  title,
  description,
  eyebrow,
  actions,
  toolbar,
  className,
  ...props
}: PageHeaderProps) {
  return (
    <header {...props} className={[styles.pageHeader, className].filter(Boolean).join(' ')} data-testid={props['data-testid'] || 'page-header'}>
      <div className={styles.headingRow}>
        <div className={styles.headingCopy}>
          {eyebrow && <span className={styles.eyebrow}>{eyebrow}</span>}
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
        {actions && <div className={styles.actions}>{actions}</div>}
      </div>
      {toolbar && <div className={styles.toolbar}>{toolbar}</div>}
    </header>
  );
}
