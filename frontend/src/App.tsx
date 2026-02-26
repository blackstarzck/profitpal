import React from 'react';
import { ConfigProvider, Layout, Row, Col, Typography } from 'antd';
import { warRoomTheme } from './theme/warRoomTheme';
import { CoinCard } from './components/CoinCard';
import { DebateFeed } from './components/DebateFeed';
import { StrategyPopup } from './components/StrategyPopup';
import { useWebSocket } from './hooks/useWebSocket';
import { useCoinStore } from './stores/useCoinStore';

const { Text } = Typography;



const App: React.FC = () => {
  useWebSocket();

  const coins = useCoinStore((state) => state.coins);
  const symbols = coins.map((c) => c.symbol).slice(0, 5);

  return (
    <ConfigProvider theme={warRoomTheme}>
      <Layout
        style={{
          minHeight: '100vh',
          background: '#0a0a0f',
          padding: '16px 24px',
          minWidth: 1280,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginBottom: 16,
            borderBottom: '1px solid #16213e',
            paddingBottom: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <Text
              style={{
                color: '#00d4ff',
                fontSize: 18,
                fontWeight: 700,
                fontFamily: "'JetBrains Mono', monospace",
                letterSpacing: '2px',
                textTransform: 'uppercase',
              }}
            >
              ◆ ProfitPal
            </Text>
            <Text
              style={{
                color: '#888',
                fontSize: 11,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              THE WAR ROOM
            </Text>
          </div>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
            }}
          >
            <div
              style={{
                width: 6,
                height: 6,
                borderRadius: '50%',
                background: '#00ff88',
                boxShadow: '0 0 6px #00ff88',
              }}
            />
            <Text
              style={{
                color: '#00ff88',
                fontSize: 11,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              LIVE
            </Text>
          </div>
        </div>

        <StrategyPopup />

        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          {symbols.length > 0 ? (
            symbols.map((symbol) => (
              <Col span={4} key={symbol}>
                <CoinCard symbol={symbol} />
              </Col>
            ))
          ) : (
            <Col span={24}>
              <Text style={{ color: '#888', fontFamily: "'JetBrains Mono', monospace", fontSize: 13, display: 'block', textAlign: 'center', padding: '40px 0' }}>
                Waiting for ticker data...
              </Text>
            </Col>
          )}
        </Row>

        <DebateFeed />
      </Layout>
    </ConfigProvider>
  );
};

export default App;
