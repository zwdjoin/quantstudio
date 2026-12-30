import styles from './data-display.module.css';

export interface SkeletonProps {
  variant?: 'text' | 'rect' | 'circle';
  width?: number | string;
  height?: number | string;
  count?: number;
  className?: string;
}

export function Skeleton({ variant = 'text', width, height, count = 1, className }: SkeletonProps) {
  const items = Array.from({ length: Math.max(1, Math.min(12, Math.floor(count))) }, (_, index) => index);
  return (
    <span className={[styles.skeletonGroup, className].filter(Boolean).join(' ')} aria-hidden="true">
      {items.map(index => (
        <span
          key={index}
          className={[styles.skeleton, styles[`skeleton_${variant}`]].join(' ')}
          style={{ width: width ?? (variant === 'text' ? '100%' : 48), height: height ?? (variant === 'text' ? 12 : width ?? 48) }}
        />
      ))}
    </span>
  );
}
