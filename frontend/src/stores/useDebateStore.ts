import { create } from 'zustand';

export interface DebateMessage {
  id: string;
  agent: 'chart_analyst' | 'news_sentinel' | 'whale_watcher' | 'chairman';
  message: string;
  timestamp: number;
}

interface DebateState {
  messages: DebateMessage[];
  addMessage: (msg: DebateMessage) => void;
  clearOld: () => void;
}

const MAX_MESSAGES = 50;

export const useDebateStore = create<DebateState>((set) => ({
  messages: [],
  addMessage: (msg) =>
    set((state) => {
      const updated = [...state.messages, msg];
      return { messages: updated.slice(-MAX_MESSAGES) };
    }),
  clearOld: () =>
    set((state) => ({
      messages: state.messages.slice(-MAX_MESSAGES),
    })),
}));
