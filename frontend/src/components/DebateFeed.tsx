import React, { useEffect, useRef } from 'react';
import { Card, Tag, Typography } from 'antd';
import { useDebateStore, DebateMessage } from '../stores/useDebateStore';

const { Text } = Typography;

const AGENT_TAG_CONFIG: Record<
  DebateMessage['agent'],
  { label: string; color: string }
> = {
  chart_analyst: { label: '차트🔵', color: '#00d4ff' },
  news_sentinel: { label: '뉴스🟣', color: '#bf00ff' },
  whale_watcher: { label: '고래🟢', color: '#00ff88' },
  chairman: { label: '의장🟡', color: '#ffd700' },
};

function formatTime(timestamp: number): string {
  const d = new Date(timestamp);
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  const ss = String(d.getSeconds()).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

export const DebateFeed: React.FC = () => {
  const messages = useDebateStore((state) => state.messages);
  const feedRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [messages]);

  return (
    <Card
      title={
        <Text style={{ color: '#00d4ff', fontFamily: "'JetBrains Mono', monospace", fontSize: 13 }}>
          ▶ DEBATE FEED — LIVE
        </Text>
      }
      style={{
        marginTop: 12,
        background: '#1a1a2e',
        borderColor: '#16213e',
      }}
      styles={{
        header: {
          background: '#12121a',
          borderBottom: '1px solid #16213e',
          minHeight: 40,
          padding: '0 16px',
        },
        body: { padding: 0 },
      }}
    >
      <div
        ref={feedRef}
        style={{
          height: 320,
          overflowY: 'auto',
          background: '#0a0a0f',
          padding: '12px 16px',
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 12,
          lineHeight: '1.8',
        }}
      >
        {messages.length === 0 ? (
          <div style={{ color: '#555', textAlign: 'center', marginTop: 120 }}>
            Waiting for agent transmissions...
          </div>
        ) : (
          messages.map((msg) => {
            const tagCfg = AGENT_TAG_CONFIG[msg.agent as keyof typeof AGENT_TAG_CONFIG] ?? { label: msg.agent, color: '#888' };
            return (
              <div key={msg.id} style={{ marginBottom: 6, animation: 'fade-in-up 0.3s ease' }}>
                <Text style={{ color: '#555', fontSize: 11, marginRight: 8 }}>
                  [{formatTime(msg.timestamp)}]
                </Text>
                <Tag
                  color={tagCfg.color}
                  style={{
                    fontSize: 11,
                    lineHeight: '18px',
                    padding: '0 6px',
                    marginRight: 8,
                    borderRadius: 4,
                  }}
                >
                  {tagCfg.label}
                </Tag>
                <Text style={{ color: '#e0e0e0', fontSize: 12 }}>
                  {msg.message}
                </Text>
              </div>
            );
          })
        )}
      </div>
    </Card>
  );
};
