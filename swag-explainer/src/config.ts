export type DevicePreset = "iphone-16-pro" | "iphone-15" | "ipad-pro-13" | "pixel-9";
export type BrowserPreset = "chrome-desktop" | "chrome-dark";
export type FramePreset = DevicePreset | BrowserPreset;

export interface BrandColors {
  primary: string;
  primaryLight: string;
  background: string;
  backgroundPure?: string;
  surface: string;
  surfaceAlt?: string;
  border?: string;
  textPrimary: string;
  textSecondary: string;
  success: string;
  danger: string;
  accent?: string;
  // Civic-tech semantic design tokens
  teal?: string;
  tealLight?: string;
  violet?: string;
  violetLight?: string;
  amber?: string;
  amberLight?: string;
  green?: string;
  greenLight?: string;
  red?: string;
  redLight?: string;
}

export interface TypographyTokens {
  headingFont: string;
  bodyFont: string;
  monoFont: string;
}

export interface AppConfig {
  app: {
    name: string;
    tagline: string;
    icon: string;
    platform: "ios" | "android" | "both" | "web";
    url?: string;
  };
  brand: BrandColors;
  typography?: TypographyTokens;
  video: {
    fps: number;
    width: number;
    height: number;
    device?: DevicePreset;
    browser?: BrowserPreset;
    backgroundMusic?: string;
    backgroundMusicVolume?: number;
  };
}

export const DEVICE_DIMENSIONS: Record<
  DevicePreset,
  {
    screenWidth: number;
    screenHeight: number;
    bezelRadius: number;
    bezelWidth: number;
    notchType: "dynamic-island" | "notch" | "punch-hole" | "none";
  }
> = {
  "iphone-16-pro": {
    screenWidth: 393,
    screenHeight: 852,
    bezelRadius: 55,
    bezelWidth: 8,
    notchType: "dynamic-island",
  },
  "iphone-15": {
    screenWidth: 375,
    screenHeight: 812,
    bezelRadius: 52,
    bezelWidth: 8,
    notchType: "dynamic-island",
  },
  "ipad-pro-13": {
    screenWidth: 1024,
    screenHeight: 1366,
    bezelRadius: 20,
    bezelWidth: 12,
    notchType: "none",
  },
  "pixel-9": {
    screenWidth: 412,
    screenHeight: 915,
    bezelRadius: 40,
    bezelWidth: 6,
    notchType: "punch-hole",
  },
};

export const BROWSER_DIMENSIONS: Record<
  BrowserPreset,
  { viewportWidth: number; viewportHeight: number; chromeVariant: "light" | "dark" }
> = {
  "chrome-desktop": {
    viewportWidth: 1440,
    viewportHeight: 900,
    chromeVariant: "light",
  },
  "chrome-dark": {
    viewportWidth: 1440,
    viewportHeight: 900,
    chromeVariant: "dark",
  },
};

export const DEFAULT_BRAND: BrandColors = {
  primary: "#2563EB",
  primaryLight: "#DBEAFE",
  background: "#F8FAFC",
  backgroundPure: "#FFFFFF",
  surface: "#FFFFFF",
  surfaceAlt: "#F1F5F9",
  border: "#E2E8F0",
  textPrimary: "#0F172A",
  textSecondary: "#475569",
  success: "#16A34A",
  danger: "#DC2626",
  accent: "#2563EB",
  teal: "#0D9488",
  tealLight: "#CCFBF1",
  violet: "#7C3AED",
  violetLight: "#EDE9FE",
  amber: "#D97706",
  amberLight: "#FEF3C7",
  green: "#16A34A",
  greenLight: "#DCFCE7",
  red: "#DC2626",
  redLight: "#FEE2E2",
};
