import React from 'react';
import type { IconName } from './AppIcon';

export interface AppIconProps {
  name: IconName;
  size?: number;
  color: string;
}

/**
 * Clean 24x24 vector stroke icons (1.85px stroke per voice2fix-mobile-design §6.3)
 */
export const AppIcon: React.FC<AppIconProps> = ({ name, size = 24, color }) => {
  const s = 1.85;
  const renderPath = () => {
    switch (name) {
      case 'mic':
        return (
          <>
            <rect x="9" y="2" width="6" height="11" rx="3" stroke={color} strokeWidth={s} fill="none" />
            <path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'send':
        return <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'attach':
        return <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'bell':
        return (
          <>
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'chat':
        return <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'list':
        return (
          <>
            <rect x="8" y="2" width="8" height="4" rx="1" stroke={color} strokeWidth={s} fill="none" />
            <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" stroke={color} strokeWidth={s} fill="none" />
            <path d="M9 12h6M9 16h4" stroke={color} strokeWidth={s} strokeLinecap="round" />
          </>
        );
      case 'settings':
        return (
          <>
            <circle cx="12" cy="12" r="3" stroke={color} strokeWidth={s} fill="none" />
            <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" stroke={color} strokeWidth={s} fill="none" />
          </>
        );
      case 'check':
        return <path d="M20 6L9 17l-5-5" stroke={color} strokeWidth={s + 0.2} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'edit':
        return <path d="M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'close':
        return <path d="M18 6L6 18M6 6l12 12" stroke={color} strokeWidth={s} strokeLinecap="round" />;
      case 'sparkle':
        return <path d="M12 2l2.2 6.8L21 11l-6.8 2.2L12 20l-2.2-6.8L3 11l6.8-2.2L12 2z" stroke={color} strokeWidth={1.6} strokeLinejoin="round" fill="none" />;
      case 'clock':
        return (
          <>
            <circle cx="12" cy="12" r="9" stroke={color} strokeWidth={s} fill="none" />
            <path d="M12 7v5l3 2" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'lock':
        return (
          <>
            <rect x="4" y="11" width="16" height="10" rx="2" stroke={color} strokeWidth={s} fill="none" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'camera':
        return (
          <>
            <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" stroke={color} strokeWidth={s} strokeLinejoin="round" fill="none" />
            <circle cx="12" cy="13" r="4" stroke={color} strokeWidth={s} fill="none" />
          </>
        );
      case 'gallery':
        return (
          <>
            <rect x="3" y="3" width="18" height="18" rx="2" stroke={color} strokeWidth={s} fill="none" />
            <circle cx="8.5" cy="8.5" r="1.5" fill={color} />
            <path d="M21 15l-5-5L5 21" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />
          </>
        );
      case 'doc':
        return (
          <>
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke={color} strokeWidth={s} fill="none" />
            <path d="M14 2v6h6M8 13h8M8 17h5" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'pin':
        return (
          <>
            <path d="M21 10c0 7-9 13-9 13S3 17 3 10a9 9 0 0 1 18 0z" stroke={color} strokeWidth={s} fill="none" />
            <circle cx="12" cy="10" r="3" stroke={color} strokeWidth={s} fill="none" />
          </>
        );
      case 'crop':
        return <path d="M6.13 1L6 16a2 2 0 0 0 2 2h15M1 6.13L16 6a2 2 0 0 1 2 2v15" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'sliders':
        return <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />;
      case 'rotate':
        return <path d="M23 4v6h-6M20.49 15a9 9 0 1 1-2.12-9.36L23 10" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'compress':
        return <path d="M4 14h6v6M20 10h-6V4M14 10l7-7M10 14l-7 7" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'trash':
        return <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6h14z" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'back':
        return <path d="M19 12H5M12 19l-7-7 7-7" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'chevronDown':
        return <path d="M6 9l6 6 6-6" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'chevronRight':
        return <path d="M9 18l6-6-6-6" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'play':
        return <path d="M6 4l14 8-14 8V4z" fill={color} />;
      case 'bot':
        return (
          <>
            <rect x="4" y="7" width="16" height="13" rx="3" stroke={color} strokeWidth={s} fill="none" />
            <path d="M12 3v4M9 13h.01M15 13h.01M9 17h6" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'user':
        return (
          <>
            <circle cx="12" cy="8" r="4" stroke={color} strokeWidth={s} fill="none" />
            <path d="M4 21a8 8 0 0 1 16 0" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'citizen':
        return (
          <>
            <circle cx="12" cy="7" r="3.5" stroke={color} strokeWidth={s} fill="none" />
            <path d="M5 20a7 7 0 0 1 14 0" stroke={color} strokeWidth={s} strokeLinecap="round" fill="none" />
          </>
        );
      case 'reopen':
        return <path d="M1 4v6h6M3.51 15a9 9 0 1 0 2.13-9.36L1 10" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'plus':
        return <path d="M12 5v14M5 12h14" stroke={color} strokeWidth={s} strokeLinecap="round" />;
      case 'inbox':
        return (
          <>
            <path d="M22 12h-6l-2 3h-4l-2-3H2" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />
            <path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" stroke={color} strokeWidth={s} strokeLinejoin="round" fill="none" />
          </>
        );
      case 'whatsapp':
        return <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" stroke={color} strokeWidth={s} strokeLinejoin="round" fill="none" />;
      case 'sun':
        return (
          <>
            <circle cx="12" cy="12" r="4" stroke={color} strokeWidth={s} fill="none" />
            <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" stroke={color} strokeWidth={s} strokeLinecap="round" />
          </>
        );
      case 'moon':
        return <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" stroke={color} strokeWidth={s} strokeLinecap="round" strokeLinejoin="round" fill="none" />;
      case 'phone':
        return <rect x="6" y="2" width="12" height="20" rx="2.5" stroke={color} strokeWidth={s} fill="none" />;
      case 'warning':
        return (
          <>
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" stroke={color} strokeWidth={s} strokeLinejoin="round" fill="none" />
            <path d="M12 9v4M12 17h.01" stroke={color} strokeWidth={s} strokeLinecap="round" />
          </>
        );
      case 'info':
      default:
        return (
          <>
            <circle cx="12" cy="12" r="9" stroke={color} strokeWidth={s} fill="none" />
            <path d="M12 16v-4M12 8h.01" stroke={color} strokeWidth={s} strokeLinecap="round" />
          </>
        );
    }
  };

  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={{ flexShrink: 0, display: 'block' }}>
      {renderPath()}
    </svg>
  );
};
