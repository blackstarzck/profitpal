import React, { useEffect } from 'react';
import { Modal, Button, Typography } from 'antd';
import { useDecisionStore } from '../stores/useDecisionStore';

const { Text, Title } = Typography;

const AUTO_DISMISS_MS = 30_000;

const ACTION_STYLES = {
  buy: {
    color: '#00ff88',
    label: '매수 (BUY)',
    glow: '0 0 15px #00ff88, 0 0 30px #00ff8844',
    animation: 'neon-pulse-green 2s infinite',
  },
  sell: {
    color: '#ff0055',
    label: '매도 (SELL)',
    glow: '0 0 15px #ff0055, 0 0 30px #ff005544',
    animation: 'neon-pulse-red 2s infinite',
  },
  hold: {
    color: '#ffa500',
    label: '보유 (HOLD)',
    glow: '0 0 15px #ffa500, 0 0 30px #ffa50044',
    animation: 'none',
  },
} as const;

export const StrategyPopup: React.FC = () => {
  const { latestDecision, showPopup, dismissPopup } = useDecisionStore();

  useEffect(() => {
    if (!showPopup) return;

    const timer = setTimeout(() => {
      dismissPopup();
    }, AUTO_DISMISS_MS);

    return () => clearTimeout(timer);
  }, [showPopup, dismissPopup]);

  if (!latestDecision) return null;

  const actionStyle = ACTION_STYLES[latestDecision.finalAction as keyof typeof ACTION_STYLES] ?? ACTION_STYLES.hold;

  return (
    <Modal
      open={showPopup}
      onCancel={dismissPopup}
      footer={null}
      centered
      closable={false}
      width={520}
      styles={{
        content: {
          background: '#1a1a2e',
          border: `1px solid ${actionStyle.color}`,
          boxShadow: actionStyle.glow,
          animation: actionStyle.animation,
          borderRadius: 12,
          padding: '32px',
        },
        mask: {
          background: 'rgba(0, 0, 0, 0.85)',
        },
      }}
    >
      <div style={{ textAlign: 'center' }}>
        <Title
          level={1}
          style={{
            color: actionStyle.color,
            fontSize: 36,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 700,
            margin: '0 0 8px 0',
            textShadow: `0 0 10px ${actionStyle.color}`,
          }}
        >
          {actionStyle.label}
        </Title>

        <Text
          style={{
            color: '#e0e0e0',
            fontSize: 20,
            fontWeight: 600,
            display: 'block',
            marginBottom: 24,
          }}
        >
          {latestDecision.symbol}
        </Text>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gap: '16px 24px',
            textAlign: 'left',
            marginBottom: 24,
          }}
        >
          {latestDecision.entryPrice != null && (
            <InfoRow label="진입가" value={`₩${latestDecision.entryPrice.toLocaleString()}`} />
          )}
          {latestDecision.stopLoss != null && (
            <InfoRow label="손절가" value={`₩${latestDecision.stopLoss.toLocaleString()}`} color="#ff0055" />
          )}
          {latestDecision.takeProfit != null && (
            <InfoRow label="익절가" value={`₩${latestDecision.takeProfit.toLocaleString()}`} color="#00ff88" />
          )}
          <InfoRow label="신뢰도" value={`${((latestDecision.confidence ?? 0) * 100).toFixed(0)}%`} />
        </div>

        <div
          style={{
            background: '#0a0a0f',
            borderRadius: 8,
            padding: '12px 16px',
            marginBottom: 24,
            textAlign: 'left',
          }}
        >
          <Text style={{ color: '#888', fontSize: 11, display: 'block', marginBottom: 4 }}>
            근거
          </Text>
          <Text style={{ color: '#e0e0e0', fontSize: 12, lineHeight: '1.6' }}>
            {latestDecision.reasoning}
          </Text>
        </div>

        <Button
          type="primary"
          size="large"
          onClick={dismissPopup}
          style={{
            background: actionStyle.color,
            borderColor: actionStyle.color,
            color: '#0a0a0f',
            fontWeight: 700,
            fontFamily: "'JetBrains Mono', monospace",
            height: 44,
            paddingInline: 48,
          }}
        >
          확인
        </Button>
      </div>
    </Modal>
  );
};

interface InfoRowProps {
  label: string;
  value: string;
  color?: string;
}

const InfoRow: React.FC<InfoRowProps> = ({ label, value, color = '#e0e0e0' }) => (
  <div>
    <Text style={{ color: '#888', fontSize: 11, display: 'block' }}>{label}</Text>
    <Text
      style={{
        color,
        fontSize: 16,
        fontFamily: "'JetBrains Mono', monospace",
        fontWeight: 600,
      }}
    >
      {value}
    </Text>
  </div>
);
