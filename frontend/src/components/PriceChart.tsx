import React, { useEffect, useRef } from 'react';
import {
  createChart,
  IChartApi,
  ISeriesApi,
  CandlestickData,
  LineData,
  HistogramData,
  ColorType,
  Time,
} from 'lightweight-charts';

export interface CandleDataItem {
  time: Time;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

interface PriceChartProps {
  symbol: string;
  data: CandleDataItem[];
}

function computeEMA(closes: number[], period: number): (number | null)[] {
  const ema: (number | null)[] = [];
  const multiplier = 2 / (period + 1);

  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      ema.push(null);
    } else if (i === period - 1) {
      const sum = closes.slice(0, period).reduce((a, b) => a + b, 0);
      ema.push(sum / period);
    } else {
      const prev = ema[i - 1];
      if (prev !== null) {
        ema.push((closes[i] - prev) * multiplier + prev);
      } else {
        ema.push(null);
      }
    }
  }
  return ema;
}

export const PriceChart: React.FC<PriceChartProps> = ({ symbol, data }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const emaShortSeriesRef = useRef<ISeriesApi<'Line'> | null>(null);
  const emaLongSeriesRef = useRef<ISeriesApi<'Line'> | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: '#0a0a0f' },
        textColor: '#888',
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: '#16213e' },
        horzLines: { color: '#16213e' },
      },
      crosshair: {
        vertLine: { color: '#00d4ff44', labelBackgroundColor: '#1a1a2e' },
        horzLine: { color: '#00d4ff44', labelBackgroundColor: '#1a1a2e' },
      },
      rightPriceScale: {
        borderColor: '#16213e',
      },
      timeScale: {
        borderColor: '#16213e',
        timeVisible: true,
      },
    });

    chartRef.current = chart;

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#00ff88',
      downColor: '#ff0055',
      borderDownColor: '#ff0055',
      borderUpColor: '#00ff88',
      wickDownColor: '#ff005588',
      wickUpColor: '#00ff8888',
    });
    candleSeriesRef.current = candleSeries;

    const emaShort = chart.addLineSeries({
      color: '#00d4ff',
      lineWidth: 1,
      title: 'EMA 9',
    });
    emaShortSeriesRef.current = emaShort;

    const emaLong = chart.addLineSeries({
      color: '#ffa500',
      lineWidth: 1,
      title: 'EMA 21',
    });
    emaLongSeriesRef.current = emaLong;

    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    });
    volumeSeriesRef.current = volumeSeries;

    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        chart.applyOptions({ width, height });
      }
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!data.length) return;
    if (!candleSeriesRef.current || !volumeSeriesRef.current) return;
    if (!emaShortSeriesRef.current || !emaLongSeriesRef.current) return;

    const candleData: CandlestickData[] = data.map((d) => ({
      time: d.time,
      open: d.open,
      high: d.high,
      low: d.low,
      close: d.close,
    }));
    candleSeriesRef.current.setData(candleData);

    const volumeData: HistogramData[] = data.map((d) => ({
      time: d.time,
      value: d.volume ?? 0,
      color: d.close >= d.open ? '#00ff8844' : '#ff005544',
    }));
    volumeSeriesRef.current.setData(volumeData);

    const closes = data.map((d) => d.close);

    const ema9 = computeEMA(closes, 9);
    const ema9Data: LineData[] = data
      .map((d, i) => {
        const val = ema9[i];
        if (val === null) return null;
        return { time: d.time, value: val } as LineData;
      })
      .filter((d): d is LineData => d !== null);
    emaShortSeriesRef.current.setData(ema9Data);

    const ema21 = computeEMA(closes, 21);
    const ema21Data: LineData[] = data
      .map((d, i) => {
        const val = ema21[i];
        if (val === null) return null;
        return { time: d.time, value: val } as LineData;
      })
      .filter((d): d is LineData => d !== null);
    emaLongSeriesRef.current.setData(ema21Data);
  }, [data]);

  return (
    <div
      ref={containerRef}
      style={{
        width: '100%',
        height: 400,
        background: '#0a0a0f',
        borderRadius: 8,
        border: '1px solid #16213e',
      }}
      title={`${symbol} — 5min candles`}
    />
  );
};
