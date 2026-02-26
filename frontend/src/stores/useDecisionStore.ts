import { create } from 'zustand';

export interface ChairmanDecision {
  finalAction: 'buy' | 'sell' | 'hold';
  confidence: number;
  symbol: string;
  entryPrice?: number;
  stopLoss?: number;
  takeProfit?: number;
  reasoning: string;
}

interface DecisionState {
  latestDecision: ChairmanDecision | null;
  showPopup: boolean;
  setDecision: (d: ChairmanDecision) => void;
  dismissPopup: () => void;
}

export const useDecisionStore = create<DecisionState>((set) => ({
  latestDecision: null,
  showPopup: false,
  setDecision: (d) => set({ latestDecision: d, showPopup: true }),
  dismissPopup: () => set({ showPopup: false }),
}));
