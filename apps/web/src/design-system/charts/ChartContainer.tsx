import { useEffect, useRef, type HTMLAttributes } from 'react';
import { ColorType, createChart, type IChartApi } from 'lightweight-charts';
import { DataStatus, dataStateLabels, type DataState } from '../data-display';
import styles from './charts.module.css';

export interface ChartContainerProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  ariaLabel: string;
  state?: DataState;
  statusTitle?: string;
  statusDescription?: string;
  source?: string;
  updatedAt?: string;
  version?: string;
  quality?: string;
  height?: number | string;
  onReady?: (chart: IChartApi) => void;
  onDispose?: (chart: IChartApi) => void;
  onRetry?: () => void;
  testId?: string;
  hostClassName?: string;
  onHostReady?: (host: HTMLDivElement) => void;
}

function readToken(name: string, fallback: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function chartThemeOptions() {
  const grid = readToken('--qs-chart-grid', '#1b2a3a');
  const border = readToken('--qs-border-default', grid);
  return {
    layout: {
      background: { type: ColorType.Solid, color: readToken('--qs-chart-bg', '#0c1420') },
      textColor: readToken('--qs-chart-axis', '#8b9fb3'),
      fontFamily: readToken('--qs-font-ui', 'Arial, sans-serif'),
      fontSize: 11,
    },
    grid: {
      vertLines: { color: grid },
      horzLines: { color: grid },
    },
    rightPriceScale: { borderColor: border },
    timeScale: { borderColor: border },
  };
}

export function ChartContainer({
  ariaLabel,
  state = 'available',
  statusTitle,
  statusDescription,
  source,
  updatedAt,
  version,
  quality,
  height = 300,
  onReady,
  onDispose,
  onRetry,
  testId,
  hostClassName,
  onHostReady,
  className,
  style,
  ...props
}: ChartContainerProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const onReadyRef = useRef(onReady);
  const onDisposeRef = useRef(onDispose);
  const onHostReadyRef = useRef(onHostReady);

  useEffect(() => { onReadyRef.current = onReady; }, [onReady]);
  useEffect(() => { onDisposeRef.current = onDispose; }, [onDispose]);
  useEffect(() => { onHostReadyRef.current = onHostReady; }, [onHostReady]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    onHostReadyRef.current?.(host);
    const initialWidth = Math.max(1, Math.floor(host.clientWidth));
    const initialHeight = Math.max(1, Math.floor(host.clientHeight));
    const chart = createChart(host, {
      width: initialWidth,
      height: initialHeight,
      ...chartThemeOptions(),
    });
    host.dataset.chartMounted = 'true';
    host.dataset.chartWidth = String(initialWidth);
    host.dataset.chartHeight = String(initialHeight);
    host.dataset.chartTheme = document.documentElement.dataset.theme || 'dark';
    onReadyRef.current?.(chart);

    const resizeTo = (width: number, nextHeight: number) => {
      const nextWidth = Math.floor(width);
      const nextChartHeight = Math.floor(nextHeight);
      if (nextWidth <= 0 || nextChartHeight <= 0) return;
      chart.resize(nextWidth, nextChartHeight);
      host.dataset.chartWidth = String(nextWidth);
      host.dataset.chartHeight = String(nextChartHeight);
    };

    const resizeObserver = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(entries => {
      const entry = entries[0];
      if (entry) resizeTo(entry.contentRect.width, entry.contentRect.height);
    });
    resizeObserver?.observe(host);

    const themeObserver = typeof MutationObserver === 'undefined' ? null : new MutationObserver(() => {
      chart.applyOptions(chartThemeOptions());
      host.dataset.chartTheme = document.documentElement.dataset.theme || 'dark';
    });
    themeObserver?.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

    const handleWindowResize = () => resizeTo(host.clientWidth, host.clientHeight);
    if (!resizeObserver) window.addEventListener('resize', handleWindowResize);

    return () => {
      resizeObserver?.disconnect();
      themeObserver?.disconnect();
      if (!resizeObserver) window.removeEventListener('resize', handleWindowResize);
      onDisposeRef.current?.(chart);
      chart.remove();
      delete host.dataset.chartMounted;
    };
  }, []);

  const heightStyle = typeof height === 'number' ? `${height}px` : height;
  return (
    <section
      {...props}
      className={[styles.chartFrame, className].filter(Boolean).join(' ')}
      data-chart-state={state}
      style={{ height: heightStyle, ...style }}
      data-testid={testId}
    >
      <div ref={hostRef} className={[styles.chartCanvas, hostClassName].filter(Boolean).join(' ')} role="img" aria-label={ariaLabel} data-testid={testId ? `${testId}-canvas` : undefined} />
      {state !== 'available' && (
        <div className={styles.chartStatus}>
          <DataStatus
            state={state}
            title={statusTitle || dataStateLabels[state]}
            description={statusDescription}
            source={source}
            updatedAt={updatedAt}
            version={version}
            quality={quality}
            actionLabel={state === 'error' && onRetry ? '重试' : undefined}
            onAction={onRetry}
            className={styles.statusContent}
          />
        </div>
      )}
    </section>
  );
}
