import { create } from "zustand";
import { persist } from "zustand/middleware";

interface MarketState {
  selectedMarketId: number | null;
  selectMarket: (marketId: number) => void;
}

export const useMarketStore = create<MarketState>()(
  persist(
    (set) => ({
      selectedMarketId: null,
      selectMarket: (selectedMarketId) => set({ selectedMarketId }),
    }),
    { name: "pangea-market-v1" },
  ),
);
