import { useEffect, useRef } from 'react';
import { useCoinStore } from '../stores/useCoinStore';
import { useDebateStore } from '../stores/useDebateStore';
import { useDecisionStore } from '../stores/useDecisionStore';

const INITIAL_DELAY = 2000;
const MAX_DELAY = 30000;

interface TickerPayload {
  symbol: string;
  price: number;
  change24h: number;
  signal: 'buy' | 'sell' | 'hold';
  volume: number;
}

interface TickerBatchPayload {
  coins: TickerPayload[];
}

interface DebatePayload {
  id: string;
  agent: 'chart_analyst' | 'news_sentinel' | 'whale_watcher' | 'chairman';
  message: string;
  timestamp: number;
}

interface DecisionPayload {
  finalAction: 'buy' | 'sell' | 'hold';
  confidence: number;
  symbol: string;
  entryPrice?: number;
  stopLoss?: number;
  takeProfit?: number;
  reasoning: string;
}

function isTickerPayload(data: unknown): data is TickerPayload {
  return (
    typeof data === 'object' &&
    data !== null &&
    'symbol' in data &&
    'price' in data &&
    'change24h' in data &&
    'signal' in data &&
    'volume' in data
  );
}

function isTickerBatchPayload(data: unknown): data is TickerBatchPayload {
  return (
    typeof data === 'object' &&
    data !== null &&
    'coins' in data &&
    Array.isArray((data as TickerBatchPayload).coins)
  );
}

function isDebatePayload(data: unknown): data is DebatePayload {
  return (
    typeof data === 'object' &&
    data !== null &&
    'agent' in data &&
    'message' in data &&
    'id' in data &&
    'timestamp' in data
  );
}

function isDecisionPayload(data: unknown): data is DecisionPayload {
  return (
    typeof data === 'object' &&
    data !== null &&
    'finalAction' in data &&
    'symbol' in data &&
    'confidence' in data &&
    'reasoning' in data
  );
}

function createReconnectingSocket(
  url: string,
  onMessage: (data: unknown) => void,
  cleanupRef: { current: boolean },
  attempt = 0
): WebSocket {
  const ws = new WebSocket(url);

  ws.onopen = () => {
    attempt = 0;
  };

  ws.onmessage = (event) => {
    try {
      const data: unknown = JSON.parse(event.data);
      onMessage(data);
    } catch {
      // ignore malformed messages
    }
  };

  ws.onclose = () => {
    if (!cleanupRef.current) {
      const delay = Math.min(INITIAL_DELAY * 2 ** attempt, MAX_DELAY);
      setTimeout(() => {
        if (!cleanupRef.current) {
          createReconnectingSocket(url, onMessage, cleanupRef, attempt + 1);
        }
      }, delay);
    }
  };

  ws.onerror = () => {
    ws.close();
  };

  return ws;
}

export function useWebSocket(): void {
  const cleanupRef = useRef(false);
  const socketsRef = useRef<WebSocket[]>([]);

  // Grab store actions (stable refs from Zustand, but wrapped in ref to
  // decouple from useEffect deps entirely — prevents reconnect churn).
  const { updateCoin, setCoins } = useCoinStore();
  const { addMessage } = useDebateStore();
  const { setDecision } = useDecisionStore();

  const handlersRef = useRef({ updateCoin, setCoins, addMessage, setDecision });
  handlersRef.current = { updateCoin, setCoins, addMessage, setDecision };

  useEffect(() => {
    cleanupRef.current = false;

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;

    const tickerWs = createReconnectingSocket(
      `${protocol}//${host}/ws/ticker`,
      (data) => {
        if (isTickerBatchPayload(data)) {
          handlersRef.current.setCoins(data.coins);
        } else if (isTickerPayload(data)) {
          handlersRef.current.updateCoin(data.symbol, data);
        }
      },
      cleanupRef
    );

    const debateWs = createReconnectingSocket(
      `${protocol}//${host}/ws/debate`,
      (data) => {
        if (isDebatePayload(data)) {
          handlersRef.current.addMessage(data);
        }
      },
      cleanupRef
    );

    const decisionWs = createReconnectingSocket(
      `${protocol}//${host}/ws/decisions`,
      (data) => {
        if (isDecisionPayload(data)) {
          handlersRef.current.setDecision(data);
        }
      },
      cleanupRef
    );

    socketsRef.current = [tickerWs, debateWs, decisionWs];

    return () => {
      cleanupRef.current = true;
      socketsRef.current.forEach((ws) => ws.close());
      socketsRef.current = [];
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
