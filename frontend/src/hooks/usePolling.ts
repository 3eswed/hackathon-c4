import { useEffect, useRef } from 'react';

/**
 * Repeatedly calls `fn` every `intervalMs` while `active` is true.
 * Stops immediately when `active` becomes false.
 */
export function usePolling(fn: () => void, intervalMs: number, active: boolean) {
  const fnRef = useRef(fn);
  fnRef.current = fn;

  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => fnRef.current(), intervalMs);
    return () => clearInterval(id);
  }, [active, intervalMs]);
}
