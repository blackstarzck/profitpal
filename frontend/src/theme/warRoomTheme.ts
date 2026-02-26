import { ThemeConfig } from 'antd';

export const warRoomTheme: ThemeConfig = {
  token: {
    colorPrimary: '#00d4ff',
    colorBgBase: '#0a0a0f',
    colorBgContainer: '#1a1a2e',
    colorBorder: '#16213e',
    colorText: '#e0e0e0',
    colorTextSecondary: '#888',
    borderRadius: 8,
    fontFamily: "'JetBrains Mono', 'Pretendard', monospace",
  },
  components: {
    Card: {
      colorBgContainer: '#1a1a2e',
      colorBorderSecondary: '#16213e',
    },
  },
};
