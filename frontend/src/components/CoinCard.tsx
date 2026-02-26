import React from 'react';
import { Card, Badge, Typography } from 'antd';
import { ArrowUpOutlined, ArrowDownOutlined, MinusOutlined } from '@ant-design/icons';
import { useCoinStore } from '../stores/useCoinStore';

const { Text } = Typography;

const SIGNAL_CONFIG = {
  buy: { color: '#00ff88', label: 'Buy' },
  sell: { color: '#ff0055', label: 'Sell' },
  hold: { color: '#ffa500', label: 'Hold' },
} as const;

interface CoinCardProps {
  symbol: string;
}

export const CoinCard: React.FC<CoinCardProps> = ({ symbol }) => {
  const coin = useCoinStore((state) =>
    state.coins.find((c) => c.symbol === symbol)
  );

  if (!coin) {
    return (
      <Card
        style={{
          width: 240,
          height: 180,
          background: '#1a1a2e',
          borderColor: '#16213e',
        }}
      >
        <Text style={{ color: '#888' }}>Loading {symbol}...</Text>
      </Card>
    );
  }

  const signalCfg = SIGNAL_CONFIG[coin.signal as keyof typeof SIGNAL_CONFIG] ?? SIGNAL_CONFIG.hold;
  const isPositive = (coin.change24h ?? 0) >= 0;
  const changeColor = isPositive ? '#00ff88' : '#ff0055';
  const ChangeIcon = isPositive ? ArrowUpOutlined : ArrowDownOutlined;

  return (
    <Card
      size="small"
      style={{
        width: 240,
        height: 180,
        background: '#1a1a2e',
        borderColor: '#16213e',
        position: 'relative',
      }}
      styles={{
        body: {
          padding: '16px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          height: '100%',
        },
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text strong style={{ color: '#e0e0e0', fontSize: 14 }}>
          {coin.symbol}
        </Text>
        <Badge
          count={signalCfg.label}
          style={{
            backgroundColor: signalCfg.color,
            color: '#0a0a0f',
            fontWeight: 700,
            fontSize: 11,
            fontFamily: "'JetBrains Mono', monospace",
          }}
        />
      </div>

      <div>
        <div
          style={{
            fontSize: 24,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 700,
            color: '#e0e0e0',
            letterSpacing: '-0.5px',
          }}
        >
          {formatPrice(coin.price)}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginTop: 4 }}>
          {coin.change24h !== 0 ? (
            <ChangeIcon style={{ color: changeColor, fontSize: 12 }} />
          ) : (
            <MinusOutlined style={{ color: '#888', fontSize: 12 }} />
          )}
          <Text
            style={{
              color: changeColor,
              fontSize: 13,
              fontFamily: "'JetBrains Mono', monospace",
              fontWeight: 500,
            }}
          >
            {isPositive ? '+' : ''}{(coin.change24h ?? 0).toFixed(2)}%
          </Text>
        </div>
      </div>

      <div>
        <Text style={{ color: '#888', fontSize: 11 }}>
          Vol: {formatVolume(coin.volume ?? 0)}
        </Text>
      </div>
    </Card>
  );
};

function formatPrice(price: number): string {
  if (price >= 1_000_000) {
    return `₩${(price / 1_000_000).toFixed(2)}M`;
  }
  if (price >= 1_000) {
    return `₩${price.toLocaleString('ko-KR', { maximumFractionDigits: 0 })}`;
  }
  return `₩${price.toFixed(4)}`;
}

function formatVolume(volume: number): string {
  if (volume >= 1_000_000_000) {
    return `${(volume / 1_000_000_000).toFixed(1)}B`;
  }
  if (volume >= 1_000_000) {
    return `${(volume / 1_000_000).toFixed(1)}M`;
  }
  if (volume >= 1_000) {
    return `${(volume / 1_000).toFixed(1)}K`;
  }
  return volume.toFixed(0);
}
