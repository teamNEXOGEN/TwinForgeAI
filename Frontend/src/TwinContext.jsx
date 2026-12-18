import { createContext, useContext } from 'react';
import { useTwinState } from './hooks/useTwinState.js';

const TwinContext = createContext(null);

/** One shared live connection for all pages (single WebSocket). */
export function TwinProvider({ children }) {
  const twin = useTwinState();
  return <TwinContext.Provider value={twin}>{children}</TwinContext.Provider>;
}

export function useTwin() {
  const ctx = useContext(TwinContext);
  if (!ctx) throw new Error('useTwin must be used inside <TwinProvider>');
  return ctx;
}
