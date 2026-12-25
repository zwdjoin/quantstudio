import React from 'react';
import { createRoot } from 'react-dom/client';
import { DataStatus, type DataState } from './DataStatus';
import '../style.css';

const states: DataState[] = ['available', 'empty', 'unavailable', 'loading', 'error', 'stale', 'unknown'];
createRoot(document.getElementById('status-test-root')!).render(<div>{states.map(state => <DataStatus key={state} state={state} title={`${state} title`} description={`${state} description`} source="DEMO Adapter" updatedAt="not applicable" version="DEMO-01" quality="synthetic" actionLabel={state === 'error' ? '重试' : undefined} onAction={state === 'error' ? () => { document.body.dataset.retried = 'true'; } : undefined}/>)}</div>);
