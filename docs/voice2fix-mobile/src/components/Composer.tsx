import React, { useEffect, useState } from 'react';
import { Platform, Pressable, Text, TextInput, View } from 'react-native';
import { AppIcon } from './AppIcon';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';

export interface ComposerProps {
  value: string;
  onChangeText: (t: string) => void;
  onSendText: () => void;
  onAttachPress: () => void;
  isRecording: boolean;
  onStartRecording: () => void;
  onStopRecording: () => void;
  onCancelRecording: () => void;
  hasActivePrimaryDraftButton?: boolean;
  quickVoiceSuggestion?: string;
  onUseQuickVoice?: () => void;
  placeholder: string;
  recordingLabel: string;
  c: ColorTokens;
  lang: LangCode;
  scale: FontScaleOption;
}

export const Composer: React.FC<ComposerProps> = ({
  value,
  onChangeText,
  onSendText,
  onAttachPress,
  isRecording,
  onStartRecording,
  onStopRecording,
  onCancelRecording,
  hasActivePrimaryDraftButton = false,
  quickVoiceSuggestion,
  onUseQuickVoice,
  placeholder,
  recordingLabel,
  c,
  lang,
  scale,
}) => {
  const [seconds, setSeconds] = useState(4);
  const bodyStyle = getTypeStyle('body', lang, scale);
  const captionStyle = getTypeStyle('caption', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);

  useEffect(() => {
    if (!isRecording) {
      setSeconds(0);
      return;
    }
    setSeconds(1);
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [isRecording]);

  const hasText = value.trim().length > 0;
  const formattedTime = `0:${String(seconds).padStart(2, '0')}`;

  if (isRecording) {
    return (
      <View
        accessible
        accessibilityLabel={`Recording voice message, ${seconds} seconds`}
        style={{
          backgroundColor: c.surface,
          borderTopWidth: 1,
          borderTopColor: c.borderSubtle,
          paddingHorizontal: space.lg,
          paddingVertical: space.md,
          flexDirection: 'row',
          alignItems: 'center',
          gap: space.md,
        }}
      >
        <Pressable
          onPress={onCancelRecording}
          accessibilityRole="button"
          accessibilityLabel="Cancel voice recording"
          style={({ pressed }) => [
            {
              width: 48,
              height: 48,
              borderRadius: radius.pill,
              backgroundColor: c.surface2,
              borderWidth: 1.5,
              borderColor: c.borderStrong,
              alignItems: 'center',
              justifyContent: 'center',
              opacity: pressed ? 0.8 : 1,
            },
            Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
          ]}
        >
          <AppIcon name="close" size={20} color={c.text} />
        </Pressable>

        <View style={{ flex: 1, gap: 6 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <View
              style={{
                width: 10,
                height: 10,
                borderRadius: 5,
                backgroundColor: c.accent,
              }}
            />
            <Text style={[labelStyle, { color: c.text, fontVariant: ['tabular-nums'] }]}>
              {formattedTime}
            </Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 2, flex: 1, height: 24 }}>
              {[8, 16, 22, 12, 24, 18, 10, 20, 14, 22, 10, 16].map((h, i) => (
                <View
                  key={i}
                  style={{
                    width: 3,
                    height: Math.max(6, (h + seconds * 3) % 22 + 4),
                    borderRadius: 2,
                    backgroundColor: c.primary,
                  }}
                />
              ))}
            </View>
          </View>
          <Text style={[captionStyle, { color: c.textSecondary }]}>{recordingLabel}</Text>
        </View>

        {/* 72 dp recording mic trigger with accent ring per §6.3 */}
        <Pressable
          onPress={onStopRecording}
          accessibilityRole="button"
          accessibilityLabel="Stop and send voice message"
          style={({ pressed }) => [
            {
              width: 72,
              height: 72,
              borderRadius: 36,
              backgroundColor: c.primary,
              borderWidth: 4,
              borderColor: c.accent,
              alignItems: 'center',
              justifyContent: 'center',
              opacity: pressed ? 0.85 : 1,
            },
            Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
          ]}
        >
          <AppIcon name="send" size={26} color={c.onPrimary} />
        </Pressable>
      </View>
    );
  }

  return (
    <View
      style={{
        backgroundColor: c.surface,
        borderTopWidth: 1,
        borderTopColor: c.borderSubtle,
        paddingHorizontal: space.lg,
        paddingVertical: 6,
        gap: 6,
      }}
    >
      {quickVoiceSuggestion && onUseQuickVoice ? (
        <Pressable
          onPress={onUseQuickVoice}
          accessibilityRole="button"
          style={({ pressed }) => [
            {
              alignSelf: 'flex-start',
              flexDirection: 'row',
              alignItems: 'center',
              gap: 6,
              backgroundColor: c.primaryContainer,
              borderWidth: 1,
              borderColor: c.primary,
              borderRadius: radius.pill,
              paddingHorizontal: 12,
              paddingVertical: 6,
              minHeight: 36,
              opacity: pressed ? 0.82 : 1,
            },
            Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
          ]}
        >
          <AppIcon name="mic" size={16} color={c.onPrimaryContainer} />
          <Text style={[labelStyle, { color: c.onPrimaryContainer }]}>{quickVoiceSuggestion}</Text>
        </Pressable>
      ) : null}

      <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: space.sm }}>
        <View
          style={{
            flex: 1,
            minHeight: 56,
            maxHeight: 120,
            borderRadius: radius.composer,
            backgroundColor: c.surface2,
            borderWidth: 1.5,
            borderColor: c.borderStrong,
            flexDirection: 'row',
            alignItems: 'center',
            paddingLeft: 4,
            paddingRight: 12,
          }}
        >
          <Pressable
            onPress={onAttachPress}
            accessibilityRole="button"
            accessibilityLabel="Attach photo or document"
            style={({ pressed }) => [
              {
                width: 48,
                height: 48,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
                opacity: pressed ? 0.75 : 1,
              },
              Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
            ]}
          >
            <AppIcon name="attach" size={22} color={c.textSecondary} />
          </Pressable>

          <TextInput
            value={value}
            onChangeText={onChangeText}
            placeholder={placeholder}
            placeholderTextColor={c.textTertiary}
            multiline
            accessibilityLabel={placeholder}
            style={[
              bodyStyle,
              {
                flex: 1,
                color: c.text,
                paddingVertical: 10,
                maxHeight: 104,
                ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as any) : {}),
              },
            ]}
          />
        </View>

        <Pressable
          onPress={hasText ? onSendText : onStartRecording}
          accessibilityRole="button"
          accessibilityLabel={hasText ? 'Send message' : 'Record voice message'}
          style={({ pressed }) => [
            {
              width: 56,
              height: 56,
              borderRadius: 28,
              // Keep strict 1 filled primary CTA per screen when Confirm Draft is visible
              backgroundColor: hasActivePrimaryDraftButton && !hasText ? c.primaryContainer : c.primary,
              borderWidth: hasActivePrimaryDraftButton && !hasText ? 1.5 : 0,
              borderColor: c.primary,
              alignItems: 'center',
              justifyContent: 'center',
              opacity: pressed ? 0.85 : 1,
            },
            Platform.OS === 'web' ? ({ cursor: 'pointer' } as any) : undefined,
          ]}
        >
          <AppIcon
            name={hasText ? 'send' : 'mic'}
            size={24}
            color={hasActivePrimaryDraftButton && !hasText ? c.onPrimaryContainer : c.onPrimary}
          />
        </Pressable>
      </View>
    </View>
  );
};
