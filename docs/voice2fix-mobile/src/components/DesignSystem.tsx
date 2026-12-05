import React from 'react';
import { Platform, Pressable, StyleSheet, Text, View, type ViewStyle } from 'react-native';
import { AppIcon, type IconName } from './AppIcon';
import type { ColorTokens, FontScaleOption, LangCode } from '../theme/theme';
import { getTypeStyle, radius, space } from '../theme/theme';
import type { TicketStatus, UrgencyLevel } from '../data/demoData';

export interface VButtonProps {
  label: string;
  variant?: 'primary' | 'secondary' | 'tertiary' | 'disabled' | 'destructive';
  icon?: IconName;
  onPress?: () => void;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
  fullWidth?: boolean;
  accessibilityLabel?: string;
  style?: ViewStyle;
  disabledReason?: string;
}

export const VButton: React.FC<VButtonProps> = ({
  label,
  variant = 'primary',
  icon,
  onPress,
  c,
  lang,
  scale = 1,
  fullWidth = false,
  accessibilityLabel,
  style,
  disabledReason,
}) => {
  const isDisabled = variant === 'disabled';
  const typeStyle = getTypeStyle('button', lang, scale);

  const bg =
    variant === 'primary'
      ? c.primary
      : variant === 'destructive'
        ? c.dangerBg
        : variant === 'disabled'
          ? c.surface2
          : 'transparent';

  const borderColor =
    variant === 'secondary'
      ? c.borderStrong
      : variant === 'destructive'
        ? c.danger
        : 'transparent';

  const borderWidth = variant === 'secondary' ? 1.5 : variant === 'destructive' ? 1 : 0;

  const textColor =
    variant === 'primary'
      ? c.onPrimary
      : variant === 'tertiary'
        ? c.primary
        : variant === 'destructive'
          ? c.danger
          : variant === 'disabled'
            ? c.textDisabled
            : c.text;

  return (
    <View style={[fullWidth ? { width: '100%' } : undefined, style]}>
      <Pressable
        onPress={isDisabled ? undefined : onPress}
        disabled={isDisabled}
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel || label}
        accessibilityState={{ disabled: isDisabled }}
        style={({ pressed }) => [
          styles.buttonBase,
          {
            backgroundColor: bg,
            borderColor,
            borderWidth,
            minHeight: 48,
            minWidth: 88,
            paddingHorizontal: space.lg,
            paddingVertical: 10,
            borderRadius: radius.button,
            opacity: pressed && !isDisabled ? 0.86 : 1,
          },
          Platform.OS === 'web'
            ? ({ cursor: isDisabled ? 'not-allowed' : 'pointer', transition: 'opacity 120ms ease' } as any)
            : undefined,
        ]}
      >
        {icon ? <AppIcon name={icon} size={19} color={textColor} /> : null}
        <Text
          style={[
            typeStyle,
            {
              color: textColor,
              textAlign: 'center',
              flexShrink: 1,
            },
          ]}
        >
          {label}
        </Text>
      </Pressable>
      {isDisabled && disabledReason ? (
        <Text style={[getTypeStyle('caption', lang, scale), { color: c.textTertiary, marginTop: 4 }]}>
          {disabledReason}
        </Text>
      ) : null}
    </View>
  );
};

export const AIHintChip: React.FC<{
  label: string;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
  style?: ViewStyle;
}> = ({ label, c, lang, scale = 1, style }) => {
  const captionStyle = getTypeStyle('caption', lang, scale);
  return (
    <View
      accessible
      accessibilityLabel={label}
      style={[
        {
          flexDirection: 'row',
          alignItems: 'center',
          alignSelf: 'flex-start',
          gap: 6,
          backgroundColor: c.aiBg,
          borderRadius: radius.badge,
          paddingHorizontal: 10,
          paddingVertical: 4,
          minHeight: 26,
        },
        style,
      ]}
    >
      <AppIcon name="sparkle" size={15} color={c.aiText} />
      <Text style={[captionStyle, { color: c.aiText, fontWeight: '600', flexShrink: 1 }]}>{label}</Text>
    </View>
  );
};

export const StatusBadge: React.FC<{
  status: TicketStatus;
  label: string;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
}> = ({ status, label, c, lang, scale = 1 }) => {
  const meta: Record<TicketStatus, { icon: IconName; bg: string; fg: string }> = {
    resolved: { icon: 'check', bg: c.successBg, fg: c.success },
    in_progress: { icon: 'clock', bg: c.warningBg, fg: c.warning },
    received: { icon: 'inbox', bg: c.infoBg, fg: c.info },
    with_officer: { icon: 'lock', bg: c.infoBg, fg: c.info },
    reopened: { icon: 'reopen', bg: c.warningBg, fg: c.warning },
  };
  const m = meta[status];
  const captionStyle = getTypeStyle('caption', lang, scale);

  return (
    <View
      accessible
      accessibilityLabel={label}
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        alignSelf: 'flex-start',
        gap: 5,
        backgroundColor: m.bg,
        borderRadius: radius.badge,
        minHeight: 24,
        paddingHorizontal: 8,
        paddingVertical: 3,
      }}
    >
      <AppIcon name={m.icon} size={15} color={m.fg} />
      <Text style={[captionStyle, { color: m.fg, fontWeight: '600' }]}>{label}</Text>
    </View>
  );
};

export const UrgencyBadge: React.FC<{
  urgency: UrgencyLevel;
  label: string;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
}> = ({ urgency, label, c, lang, scale = 1 }) => {
  const meta: Record<UrgencyLevel, { icon: IconName; bg: string; fg: string }> = {
    high: { icon: 'warning', bg: c.dangerBg, fg: c.danger },
    medium: { icon: 'clock', bg: c.warningBg, fg: c.warning },
    low: { icon: 'check', bg: c.successBg, fg: c.success },
  };
  const m = meta[urgency];
  const labelStyle = getTypeStyle('caption', lang, scale);
  return (
    <View
      accessible
      accessibilityLabel={label}
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        alignSelf: 'flex-start',
        gap: 5,
        backgroundColor: m.bg,
        borderRadius: radius.badge,
        minHeight: 24,
        paddingHorizontal: 8,
        paddingVertical: 3,
      }}
    >
      <AppIcon name={m.icon} size={15} color={m.fg} />
      <Text style={[labelStyle, { color: m.fg, fontWeight: '600' }]}>{label}</Text>
    </View>
  );
};

export const FilterChip: React.FC<{
  label: string;
  selected?: boolean;
  icon?: IconName;
  onPress?: () => void;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
}> = ({ label, selected = false, icon, onPress, c, lang, scale = 1 }) => {
  const labelStyle = getTypeStyle('label', lang, scale);
  const fg = selected ? c.onPrimaryContainer : c.text;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      accessibilityLabel={label}
      style={({ pressed }) => [
        {
          minHeight: 48,
          justifyContent: 'center',
          opacity: pressed ? 0.85 : 1,
        },
      ]}
    >
      <View
        style={{
          minHeight: 34,
          flexDirection: 'row',
          alignItems: 'center',
          gap: 6,
          paddingHorizontal: 12,
          paddingVertical: 6,
          borderRadius: radius.pill,
          backgroundColor: selected ? c.primaryContainer : c.surface2,
          borderWidth: selected ? 2 : 1.5,
          borderColor: selected ? c.primary : c.borderStrong,
        }}
      >
        {selected ? <AppIcon name="check" size={16} color={fg} /> : icon ? <AppIcon name={icon} size={16} color={fg} /> : null}
        <Text style={[labelStyle, { color: fg }]}>{label}</Text>
      </View>
    </Pressable>
  );
};

export const RestrictedNotice: React.FC<{
  text: string;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
  style?: ViewStyle;
}> = ({ text, c, lang, scale = 1, style }) => {
  const bodyS = getTypeStyle('bodyS', lang, scale);
  return (
    <View
      style={[
        {
          flexDirection: 'row',
          alignItems: 'flex-start',
          gap: 10,
          backgroundColor: c.infoBg,
          borderRadius: radius.input,
          padding: space.md,
          borderWidth: 1,
          borderColor: c.borderSubtle,
        },
        style,
      ]}
    >
      <View style={{ marginTop: 2 }}>
        <AppIcon name="lock" size={18} color={c.info} />
      </View>
      <Text style={[bodyS, { color: c.info, fontWeight: '500', flex: 1 }]}>{text}</Text>
    </View>
  );
};

export const TabularId: React.FC<{
  id: string;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
  color?: string;
}> = ({ id, c, lang, scale = 1, color }) => {
  const style = getTypeStyle('label', lang, scale);
  return (
    <Text
      selectable
      style={[
        style,
        {
          color: color || c.text,
          fontVariant: ['tabular-nums'],
          fontWeight: '600',
          letterSpacing: 0.2,
        },
      ]}
    >
      {id}
    </Text>
  );
};

export const Snackbar: React.FC<{
  message: string;
  actionLabel?: string;
  onAction?: () => void;
  c: ColorTokens;
  lang: LangCode;
  scale?: FontScaleOption;
}> = ({ message, actionLabel, onAction, c, lang, scale = 1 }) => {
  const captionStyle = getTypeStyle('caption', lang, scale);
  const labelStyle = getTypeStyle('label', lang, scale);
  return (
    <View
      accessibilityRole="alert"
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        gap: 8,
        backgroundColor: c.successBg,
        borderColor: c.success,
        borderWidth: 1,
        borderRadius: radius.input,
        paddingHorizontal: 10,
        paddingVertical: 7,
        marginHorizontal: space.lg,
        marginBottom: 6,
      }}
    >
      <AppIcon name="check" size={16} color={c.success} />
      <Text style={[captionStyle, { color: c.success, fontWeight: '600', flex: 1 }]}>{message}</Text>
      {actionLabel && onAction ? (
        <Pressable
          onPress={onAction}
          accessibilityRole="button"
          style={{ minHeight: 36, justifyContent: 'center', paddingHorizontal: 6 }}
        >
          <Text style={[labelStyle, { color: c.primary }]}>{actionLabel}</Text>
        </Pressable>
      ) : null}
    </View>
  );
};

const styles = StyleSheet.create({
  buttonBase: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
});
