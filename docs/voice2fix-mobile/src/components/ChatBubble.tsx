import React, { useEffect, useState } from 'react';
import { Platform, Pressable, Text, View } from 'react-native';
import { AppIcon } from './AppIcon';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';
import type { ChatMessage } from '../data/demoData';

export interface ChatBubbleProps {
  message: ChatMessage;
  lang: LangCode;
  scale: FontScaleOption;
  c: ColorTokens;
  showAvatar?: boolean;
  fixTranscriptLabel: string;
  onFixTranscript?: (message: ChatMessage) => void;
}

export const ChatBubble: React.FC<ChatBubbleProps> = ({
  message,
  lang,
  scale,
  c,
  showAvatar = true,
  fixTranscriptLabel,
  onFixTranscript,
}) => {
  const [playing, setPlaying] = useState(false);
  const isUser = message.sender === 'user';
  const bodyStyle = getTypeStyle('body', lang, scale);
  const bodyS = getTypeStyle('bodyS', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);

  useEffect(() => {
    if (!playing) return;
    const t = setTimeout(() => setPlaying(false), 3200);
    return () => clearTimeout(t);
  }, [playing]);

  if (message.kind === 'draft') {
    return null;
  }

  const contentText = message.text ? message.text[lang] : message.transcript || '';

  return (
    <View
      style={{
        flexDirection: 'row',
        justifyContent: isUser ? 'flex-end' : 'flex-start',
        alignItems: 'flex-start',
        gap: space.sm,
        marginBottom: space.md,
      }}
    >
      {!isUser ? (
        showAvatar ? (
          <View
            accessible={false}
            style={{
              width: 28,
              height: 28,
              borderRadius: 14,
              backgroundColor: c.aiBg,
              borderWidth: 1,
              borderColor: c.borderSubtle,
              alignItems: 'center',
              justifyContent: 'center',
              marginTop: 2,
              flexShrink: 0,
            }}
          >
            <AppIcon name="bot" size={16} color={c.aiText} />
          </View>
        ) : (
          <View style={{ width: 28, flexShrink: 0 }} />
        )
      ) : null}

      <View
        style={{
          maxWidth: isUser ? '84%' : '80%',
          backgroundColor: isUser ? c.primary : c.surface2,
          borderRadius: radius.bubble,
          borderTopLeftRadius: !isUser && showAvatar ? 4 : radius.bubble,
          borderTopRightRadius: isUser ? 4 : radius.bubble,
          paddingHorizontal: space.lg,
          paddingVertical: space.md,
          borderWidth: isUser ? 0 : 1,
          borderColor: c.borderSubtle,
        }}
      >
        {message.kind === 'voice' ? (
          <View style={{ gap: space.sm }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
              <Pressable
                onPress={() => setPlaying((p) => !p)}
                accessibilityRole="button"
                accessibilityLabel={playing ? 'Pause voice message' : `Play voice message, ${message.voiceDuration}`}
                style={({ pressed }) => [
                  {
                    width: 40,
                    height: 40,
                    borderRadius: 20,
                    backgroundColor: c.onPrimary,
                    alignItems: 'center',
                    justifyContent: 'center',
                    opacity: pressed ? 0.85 : 1,
                  },
                  Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                ]}
              >
                <AppIcon name={playing ? 'clock' : 'play'} size={18} color={c.primary} />
              </Pressable>

              <View
                style={{
                  flexDirection: 'row',
                  alignItems: 'center',
                  gap: 2,
                  height: 30,
                  flex: 1,
                }}
              >
                {(message.voiceBars || [10, 18, 24, 14, 26, 20, 12, 22, 16, 12]).map((h, idx) => (
                  <View
                    key={idx}
                    style={{
                      width: 3,
                      height: Math.max(6, playing ? Math.min(28, h + ((idx % 3) * 4 - 4)) : h),
                      borderRadius: 2,
                      backgroundColor: c.onPrimary,
                      opacity: playing && idx % 2 === 0 ? 1 : 0.78,
                    }}
                  />
                ))}
              </View>

              <Text
                style={[
                  captionStyle,
                  {
                    color: c.onPrimary,
                    fontVariant: ['tabular-nums'],
                    fontWeight: '600',
                    marginLeft: 4,
                  },
                ]}
              >
                {message.voiceDuration || '0:05'}
              </Text>
            </View>

            <Text style={[bodyS, { color: c.onPrimary, lineHeight: bodyS.lineHeight }]}>
              {message.transcript}
            </Text>

            <View
              style={{
                flexDirection: 'row',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: space.sm,
                marginTop: 2,
              }}
            >
              {onFixTranscript ? (
                <Pressable
                  onPress={() => onFixTranscript(message)}
                  accessibilityRole="button"
                  accessibilityLabel={fixTranscriptLabel}
                  style={({ pressed }) => [
                    {
                      flexDirection: 'row',
                      alignItems: 'center',
                      gap: 4,
                      paddingHorizontal: 10,
                      paddingVertical: 5,
                      borderRadius: radius.pill,
                      borderWidth: 1,
                      borderColor: c.onPrimary,
                      opacity: pressed ? 0.75 : 0.92,
                      minHeight: 32,
                    },
                    Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
                  ]}
                >
                  <AppIcon name="edit" size={14} color={c.onPrimary} />
                  <Text style={[captionStyle, { color: c.onPrimary, fontWeight: '600' }]}>
                    {fixTranscriptLabel}
                  </Text>
                </Pressable>
              ) : (
                <View />
              )}
              <Text style={[captionStyle, { color: c.onPrimary, opacity: 0.8 }]}>{message.timestamp}</Text>
            </View>
          </View>
        ) : (
          <View style={{ gap: 4 }}>
            <Text style={[bodyStyle, { color: isUser ? c.onPrimary : c.text }]}>{contentText}</Text>
            <Text
              style={[
                captionStyle,
                {
                  color: isUser ? c.onPrimary : c.textTertiary,
                  opacity: isUser ? 0.82 : 1,
                  alignSelf: 'flex-end',
                },
              ]}
            >
              {message.timestamp}
            </Text>
          </View>
        )}
      </View>
    </View>
  );
};

export const BotTypingBubble: React.FC<{ c: ColorTokens }> = ({ c }) => (
  <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.sm, marginBottom: space.md }}>
    <View
      style={{
        width: 28,
        height: 28,
        borderRadius: 14,
        backgroundColor: c.aiBg,
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <AppIcon name="bot" size={16} color={c.aiText} />
    </View>
    <View
      style={{
        backgroundColor: c.surface2,
        borderRadius: radius.bubble,
        borderTopLeftRadius: 4,
        paddingHorizontal: space.lg,
        paddingVertical: 14,
        flexDirection: 'row',
        gap: 6,
        borderWidth: 1,
        borderColor: c.borderSubtle,
      }}
    >
      {[0.45, 0.75, 1].map((op, i) => (
        <View
          key={i}
          style={{
            width: 8,
            height: 8,
            borderRadius: 4,
            backgroundColor: c.textTertiary,
            opacity: op,
          }}
        />
      ))}
    </View>
  </View>
);
