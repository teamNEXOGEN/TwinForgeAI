import { useEffect, useState } from 'react';
import { createStateSocket } from '../ws.js';

export function useWebSocket(onMessage) {
  const [status, setStatus] = useState('connecting');
  useEffect(() => {
    const sock = createStateSocket({ onMessage, onStatus: setStatus });
    return () => sock.close();
  }, [onMessage]);
  return status;
}
