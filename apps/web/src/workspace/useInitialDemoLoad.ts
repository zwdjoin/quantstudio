import { useEffect, useRef, useState } from 'react';
/** Single in-flight initial read; retries never initiate business operations. */
export function useInitialDemoLoad<T>(load: () => Promise<T>, apply: (value: T) => void) {
  const [state, setState] = useState<'loading' | 'error' | 'available'>('loading');
  const active = useRef(false); const pending = useRef(false);
  const callbacks = useRef({ load, apply }); callbacks.current = { load, apply };
  async function retry() {
    if (pending.current) return;
    pending.current = true; setState('loading');
    try { const value = await callbacks.current.load(); if (active.current) { callbacks.current.apply(value); setState('available'); } }
    catch { if (active.current) setState('error'); }
    finally { pending.current = false; }
  }
  useEffect(() => { active.current = true; void retry(); return () => { active.current = false; }; }, []);
  return { state, retry };
}
