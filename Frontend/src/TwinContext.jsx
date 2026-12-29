import { createContext, useContext, useState } from 'react';
import { useTwinState } from './hooks/useTwinState.js';

export const TwinContext = createContext(null);

/** One shared live connection + shared component selection across all views. */
export function TwinProvider({ children }) {
  const twin = useTwinState();
  const [selectedComponent, setSelectedComponent] = useState('bearing');
  return (
    <TwinContext.Provider value={{ ...twin, selectedComponent, setSelectedComponent }}>
      {children}
    </TwinContext.Provider>
  );
}

export function useTwin() {
  const ctx = useContext(TwinContext);
  if (!ctx) throw new Error('useTwin must be used inside <TwinProvider>');
  return ctx;
}
