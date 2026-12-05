declare module 'react-native' {
  import type * as React from 'react';

  export type StyleProp<T> = T | Array<StyleProp<T>> | false | null | undefined;

  export interface ViewStyle {
    [key: string]: any;
  }

  export interface TextStyle extends ViewStyle {
    fontSize?: number;
    lineHeight?: number;
    fontWeight?: '400' | '500' | '600' | '700' | 'normal' | 'bold' | string;
    fontFamily?: string;
    color?: string;
    textAlign?: 'left' | 'right' | 'center' | 'justify' | 'auto';
    fontVariant?: string[];
    letterSpacing?: number;
  }

  export interface ImageStyle extends ViewStyle {
    width?: number | string;
    height?: number | string;
    borderRadius?: number;
    opacity?: number;
  }

  export interface AccessibilityProps {
    accessible?: boolean;
    accessibilityRole?: string;
    accessibilityLabel?: string;
    accessibilityState?: {
      disabled?: boolean;
      selected?: boolean;
      checked?: boolean;
    };
  }

  export interface ViewProps extends AccessibilityProps {
    children?: React.ReactNode;
    style?: StyleProp<ViewStyle>;
    nativeID?: string;
    testID?: string;
  }

  export interface TextProps extends AccessibilityProps {
    children?: React.ReactNode;
    style?: StyleProp<TextStyle>;
    numberOfLines?: number;
    selectable?: boolean;
  }

  export interface PressableProps extends AccessibilityProps {
    children?: React.ReactNode | ((state: { pressed: boolean }) => React.ReactNode);
    onPress?: (e: any) => void;
    disabled?: boolean;
    style?: StyleProp<ViewStyle> | ((state: { pressed: boolean }) => StyleProp<ViewStyle>);
  }

  export interface TextInputProps extends AccessibilityProps {
    value?: string;
    onChangeText?: (text: string) => void;
    placeholder?: string;
    placeholderTextColor?: string;
    multiline?: boolean;
    style?: StyleProp<TextStyle>;
  }

  export interface ImageProps extends AccessibilityProps {
    source: { uri: string } | number;
    resizeMode?: 'cover' | 'contain' | 'stretch' | 'repeat' | 'center';
    style?: StyleProp<ImageStyle>;
  }

  export interface ScrollViewProps extends ViewProps {
    contentContainerStyle?: StyleProp<ViewStyle>;
    showsVerticalScrollIndicator?: boolean;
    showsHorizontalScrollIndicator?: boolean;
    horizontal?: boolean;
  }

  export interface SwitchProps extends AccessibilityProps {
    value?: boolean;
    onValueChange?: (val: boolean) => void;
    trackColor?: { false?: string; true?: string };
    thumbColor?: string;
  }

  export interface StatusBarProps {
    barStyle?: 'default' | 'light-content' | 'dark-content';
    backgroundColor?: string;
  }

  export const View: React.ComponentType<ViewProps>;
  export const SafeAreaView: React.ComponentType<ViewProps>;
  export const Text: React.ComponentType<TextProps>;
  export const Pressable: React.ComponentType<PressableProps>;
  export const TextInput: React.ComponentType<TextInputProps>;
  export const Image: React.ComponentType<ImageProps>;
  export const ScrollView: React.ComponentType<ScrollViewProps>;
  export const Switch: React.ComponentType<SwitchProps>;
  export const StatusBar: React.ComponentType<StatusBarProps>;

  export const Platform: {
    OS: 'web' | 'ios' | 'android' | 'windows' | 'macos';
    select: <T>(obj: { web?: T; ios?: T; android?: T; default?: T }) => T;
  };

  export const StyleSheet: {
    create: <T extends Record<string, ViewStyle | TextStyle | ImageStyle>>(styles: T) => T;
    absoluteFill: ViewStyle;
    absoluteFillObject: ViewStyle;
  };

  export const AppRegistry: {
    registerComponent: (appKey: string, componentProvider: () => React.ComponentType<any>) => void;
    runApplication: (appKey: string, appParameters: { rootTag: HTMLElement | null }) => void;
  };

  export function useColorScheme(): 'light' | 'dark' | null | undefined;
  export function useWindowDimensions(): { width: number; height: number; scale: number; fontScale: number };
}
