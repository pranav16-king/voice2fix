import React from 'react';
import { Text, View } from 'react-native';

export type IconName =
  | 'mic'
  | 'send'
  | 'attach'
  | 'bell'
  | 'chat'
  | 'list'
  | 'settings'
  | 'check'
  | 'edit'
  | 'close'
  | 'sparkle'
  | 'clock'
  | 'lock'
  | 'camera'
  | 'gallery'
  | 'doc'
  | 'pin'
  | 'crop'
  | 'sliders'
  | 'rotate'
  | 'compress'
  | 'trash'
  | 'back'
  | 'chevronDown'
  | 'chevronRight'
  | 'play'
  | 'bot'
  | 'user'
  | 'citizen'
  | 'reopen'
  | 'plus'
  | 'inbox'
  | 'whatsapp'
  | 'sun'
  | 'moon'
  | 'phone'
  | 'warning'
  | 'info';

export interface AppIconProps {
  name: IconName;
  size?: number;
  color: string;
}

const GLYPHS: Record<IconName, string> = {
  mic: '🎤',
  send: '➤',
  attach: '📎',
  bell: '🔔',
  chat: '💬',
  list: '📋',
  settings: '⚙',
  check: '✔',
  edit: '✎',
  close: '✕',
  sparkle: '✦',
  clock: '⏳',
  lock: '🔒',
  camera: '📷',
  gallery: '🖼',
  doc: '📄',
  pin: '📍',
  crop: '✂',
  sliders: '☷',
  rotate: '↻',
  compress: '⤢',
  trash: '🗑',
  back: '←',
  chevronDown: '▾',
  chevronRight: '›',
  play: '▶',
  bot: '🤖',
  user: '👤',
  citizen: '🙋',
  reopen: '↺',
  plus: '+',
  inbox: '📨',
  whatsapp: '💬',
  sun: '☀',
  moon: '☾',
  phone: '📱',
  warning: '⚠',
  info: 'ℹ',
};

export const AppIcon: React.FC<AppIconProps> = ({ name, size = 24, color }) => (
  <View style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
    <Text style={{ fontSize: Math.round(size * 0.72), color, includeFontPadding: false }}>
      {GLYPHS[name]}
    </Text>
  </View>
);
