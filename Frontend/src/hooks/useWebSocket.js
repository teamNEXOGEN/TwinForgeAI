import { useEffect, useState } from 'react';
import { createStateSocket } from '../ws.js';

export function useWebSocket(onMessage, version = '1') {
  const [status, setStatus] = useState('connecting');
  useEffect(() => {
    const sock = createStateSocket({ onMessage, onStatus: setStatus, version });
    return () => sock.close();
  }, [onMessage, version]);
  return status;
}
