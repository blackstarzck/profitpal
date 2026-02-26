import { create } from 'zustand';

export interface CoinData {
  symbol: string;
  price: number;
  change24h: number;
  signal: 'buy' | 'sell' | 'hold';
  volume: number;
}

interface CoinState {
  coins: CoinData[];
  selectedCoin: string | null;
  updateCoin: (symbol: string, data: Partial<CoinData>) => void;
  setCoins: (coins: CoinData[]) => void;
}

export const useCoinStore = create<CoinState>((set) => ({
  coins: [],
  selectedCoin: null,
  updateCoin: (symbol, data) =>
    set((state) => {
      const idx = state.coins.findIndex((c) => c.symbol === symbol);
      if (idx >= 0) {
        const updated = [...state.coins];
        updated[idx] = { ...updated[idx], ...data };
        return { coins: updated };
      }
      // Upsert: coin not yet in store — add it with defaults
      const newCoin: CoinData = {
        symbol,
        price: 0,
        change24h: 0,
        signal: 'hold',
        volume: 0,
        ...data,
      };
      return { coins: [...state.coins, newCoin] };
    }),
  setCoins: (coins) => set({ coins }),
}));
