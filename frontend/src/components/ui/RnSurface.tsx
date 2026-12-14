import React from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type PressableProps,
  type TextProps,
  type TextStyle,
  type ViewProps,
  type ViewStyle,
} from 'react-native';

/**
 * Shared React Native Web tokens mapped to CSS custom properties so
 * RNW components adapt seamlessly across all 4 Light/Dark themes.
 */
export const rnCssTokens = {
  bg: 'rgb(var(--bg))',
  surface: 'rgb(var(--surface))',
  surfaceAlt: 'rgb(var(--raised))',
  border: 'rgb(var(--border))',
  text: 'rgb(var(--text))',
  textMuted: 'rgb(var(--muted))',
  primary: 'rgb(var(--accent))',
  primarySoft: 'rgb(var(--raised))',
  primaryText: 'rgb(var(--text))',
  onPrimary: 'rgb(var(--on-accent))',
  fontSans: 'var(--font-sans)',
} as const;

export interface RnSurfaceProps extends ViewProps {
  variant?: 'default' | 'alt' | 'soft';
  padded?: boolean;
}

export const RnSurface: React.FC<RnSurfaceProps> = ({
  children,
  variant = 'default',
  padded = true,
  style,
  ...rest
}) => {
  const bgColor =
    variant === 'alt'
      ? rnCssTokens.surfaceAlt
      : variant === 'soft'
        ? rnCssTokens.primarySoft
        : rnCssTokens.surface;

  return (
    <View
      {...rest}
      style={[
        styles.surface,
        { backgroundColor: bgColor },
        padded ? styles.padded : undefined,
        style,
      ]}
    >
      {children}
    </View>
  );
};

export interface RnTextProps extends TextProps {
  tone?: 'default' | 'muted' | 'primary' | 'onPrimary';
  weight?: '400' | '600' | '700';
  size?: number;
}

export const RnText: React.FC<RnTextProps> = ({
  children,
  tone = 'default',
  weight = '400',
  size = 14,
  style,
  ...rest
}) => {
  const color =
    tone === 'muted'
      ? rnCssTokens.textMuted
      : tone === 'primary'
        ? rnCssTokens.primaryText
        : tone === 'onPrimary'
          ? rnCssTokens.onPrimary
          : rnCssTokens.text;

  const textStyle: TextStyle = {
    color,
    fontWeight: weight,
    fontSize: size,
    lineHeight: Math.round(size * 1.5),
    fontFamily: rnCssTokens.fontSans,
  };

  return (
    <Text {...rest} style={[textStyle, style]}>
      {children}
    </Text>
  );
};

export interface RnActionRowProps extends PressableProps {
  active?: boolean;
}

export const RnPressableRow: React.FC<RnActionRowProps> = ({
  children,
  active = false,
  disabled = false,
  style,
  ...rest
}) => {
  return (
    <Pressable
      {...rest}
      disabled={disabled}
      style={({ pressed }) => [
        styles.pressableRow,
        {
          backgroundColor: active ? rnCssTokens.primarySoft : rnCssTokens.surface,
          borderColor: active ? rnCssTokens.primary : rnCssTokens.border,
          opacity: disabled ? 0.6 : pressed ? 0.92 : 1,
        },
        Platform.OS === 'web'
          ? ({
              cursor: disabled ? 'not-allowed' : 'pointer',
              transition: 'background-color 120ms ease-out, opacity 100ms ease-in-out',
            } as ViewStyle)
          : undefined,
        typeof style === 'function' ? style({ pressed }) : style,
      ]}
    >
      {children}
    </Pressable>
  );
};

const styles = StyleSheet.create({
  surface: {
    borderRadius: 16,
    borderWidth: 1,
    borderColor: rnCssTokens.border,
  },
  padded: {
    padding: 16,
  },
  pressableRow: {
    minHeight: 44,
    borderRadius: 12,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
});
