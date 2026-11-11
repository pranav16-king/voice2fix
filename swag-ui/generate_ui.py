import os

html_content = '''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>SWAG Grievance Redressal Ecosystem - Figma UI & Interactive Prototype</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    :root {
      --primary: #7C3AED;
      --primary-dark: #6D28D9;
      --primary-light: #8B5CF6;
      --primary-50: #F5F3FF;
      --primary-100: #EDE9FE;
      --primary-200: #DDD6FE;
      --accent: #6366F1;
      --dark-bg: #0F172A;
      --dark-card: #1E293B;
      --dark-border: #334155;
      --canvas-bg: #F1F4F9;
      --card-bg: #FFFFFF;
      --text-main: #0F172A;
      --text-muted: #64748B;
      --text-light: #94A3B8;
      --border: #E2E8F0;
      --success: #10B981;
      --success-bg: #ECFDF5;
      --warning: #F59E0B;
      --warning-bg: #FFFBEB;
      --danger: #EF4444;
      --danger-bg: #FEF2F2;
      --radius-sm: 8px;
      --radius-md: 12px;
      --radius-lg: 16px;
      --radius-xl: 24px;
      --shadow-sm: 0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
      --shadow-md: 0 4px 6px -1px rgba(0,0,0,0.08), 0 2px 4px -1px rgba(0,0,0,0.04);
      --shadow-lg: 0 10px 15px -3px rgba(0,0,0,0.08), 0 4px 6px -2px rgba(0,0,0,0.03);
      --shadow-xl: 0 20px 25px -5px rgba(0,0,0,0.1), 0 10px 10px -5px rgba(0,0,0,0.04);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background: var(--canvas-bg);
      color: var(--text-main);
      overflow-x: hidden;
      -webkit-font-smoothing: antialiased;
    }

    /* Top Figma Bar */
    .figma-navbar {
      background: #18181B;
      color: #FAFAFA;
      height: 52px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 20px;
      position: sticky;
      top: 0;
      z-index: 1000;
      border-bottom: 1px solid #27272A;
    }
    .figma-logo-group {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .figma-badge {
      display: flex;
      align-items: center;
      gap: 6px;
      font-weight: 700;
      font-size: 14px;
      letter-spacing: -0.2px;
    }
    .figma-badge svg {
      fill: none;
    }
    .project-title {
      font-size: 13px;
      color: #A1A1AA;
      border-left: 1px solid #3F3F46;
      padding-left: 12px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .project-title span.tag {
      background: rgba(124, 58, 237, 0.2);
      color: #A78BFA;
      font-size: 11px;
      padding: 2px 8px;
      border-radius: 4px;
      font-weight: 600;
    }
    .view-mode-tabs {
      display: flex;
      background: #27272A;
      border-radius: 8px;
      padding: 3px;
      gap: 2px;
    }
    .view-tab {
      background: transparent;
      border: none;
      color: #A1A1AA;
      padding: 6px 14px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
    }
    .view-tab.active {
      background: var(--primary);
      color: #FFF;
      box-shadow: 0 2px 4px rgba(0,0,0,0.2);
    }
    .figma-actions {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .canvas-tool-btn {
      background: #27272A;
      color: #E4E4E7;
      border: 1px solid #3F3F46;
      border-radius: 6px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 500;
      display: flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
    }
    .canvas-tool-btn:hover {
      background: #3F3F46;
    }
    .share-btn {
      background: var(--primary);
      color: white;
      border: none;
      border-radius: 6px;
      padding: 6px 14px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 6px;
    }

    /* Sub-header / Status banner */
    .hero-banner {
      background: linear-gradient(135deg, #4C1D95 0%, #6D28D9 50%, #7C3AED 100%);
      color: white;
      padding: 24px 32px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid rgba(255,255,255,0.1);
    }
    .hero-banner h1 {
      font-size: 22px;
      font-weight: 800;
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .hero-banner p {
      font-size: 13px;
      opacity: 0.9;
      margin-top: 4px;
      max-width: 800px;
    }
    .agent-pill-row {
      display: flex;
      gap: 8px;
      margin-top: 12px;
      flex-wrap: wrap;
    }
    .agent-badge {
      background: rgba(255, 255, 255, 0.15);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(255, 255, 255, 0.2);
      color: white;
      font-size: 11px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: 20px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .agent-badge span.dot {
      width: 6px;
      height: 6px;
      background: #34D399;
      border-radius: 50%;
      box-shadow: 0 0 8px #34D399;
    }

    /* Main Container Views */
    .view-container {
      display: none;
      padding: 24px 32px 64px 32px;
    }
    .view-container.active {
      display: block;
    }

    /* Section Headers on Canvas */
    .artboard-section-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 20px;
      padding-bottom: 12px;
      border-bottom: 2px solid #E2E8F0;
    }
    .artboard-title {
      font-size: 18px;
      font-weight: 800;
      color: #1E293B;
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .artboard-title span.count-badge {
      background: var(--primary-100);
      color: var(--primary);
      font-size: 12px;
      padding: 2px 10px;
      border-radius: 12px;
      font-weight: 700;
    }
    .artboard-hint {
      font-size: 13px;
      color: var(--text-muted);
    }

    /* Mobile Screen Horizontal Scroll Grid (Figma Flow) */
    .mobile-flow-grid {
      display: flex;
      gap: 24px;
      overflow-x: auto;
      padding-bottom: 24px;
      scroll-snap-type: x mandatory;
      scrollbar-width: thin;
      scrollbar-color: #CBD5E1 #F1F5F9;
    }
    .mobile-flow-grid::-webkit-scrollbar {
      height: 8px;
    }
    .mobile-flow-grid::-webkit-scrollbar-thumb {
      background: #CBD5E1;
      border-radius: 4px;
    }

    /* Phone Mockup Frame */
    .phone-mockup {
      width: 320px;
      min-width: 320px;
      background: #FFFFFF;
      border-radius: 36px;
      box-shadow: 0 16px 36px -4px rgba(124, 58, 237, 0.12), 0 0 0 6px #1E293B, 0 0 0 8px #E2E8F0;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      height: 640px;
      position: relative;
      scroll-snap-align: start;
      transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .phone-mockup:hover {
      transform: translateY(-4px);
      box-shadow: 0 20px 40px -4px rgba(124, 58, 237, 0.2), 0 0 0 6px var(--primary), 0 0 0 8px #DDD6FE;
    }
    .screen-header-label {
      position: absolute;
      top: -32px;
      left: 12px;
      background: var(--primary);
      color: white;
      font-size: 11px;
      font-weight: 700;
      padding: 2px 10px;
      border-radius: 6px;
      letter-spacing: 0.2px;
    }
    .phone-screen-container {
      position: relative;
      margin-top: 40px;
      margin-bottom: 24px;
    }

    /* Phone Status Bar */
    .phone-status-bar {
      height: 32px;
      padding: 0 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 11px;
      font-weight: 700;
      color: #0F172A;
      background: inherit;
    }
    .phone-notch {
      width: 100px;
      height: 16px;
      background: #1E293B;
      border-radius: 0 0 12px 12px;
      margin: 0 auto;
    }
    .phone-screen-content {
      flex: 1;
      overflow-y: auto;
      padding: 14px;
      display: flex;
      flex-direction: column;
      position: relative;
    }

    /* Common Components inside Phone */
    .btn-primary {
      background: var(--primary);
      color: white;
      border: none;
      border-radius: 12px;
      padding: 12px 16px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      width: 100%;
      box-shadow: 0 4px 12px rgba(124, 58, 237, 0.25);
      transition: all 0.15s ease;
    }
    .btn-primary:hover {
      background: var(--primary-dark);
    }
    .btn-outline {
      background: transparent;
      color: var(--primary);
      border: 1.5px solid var(--primary-200);
      border-radius: 12px;
      padding: 10px 14px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      width: 100%;
    }
    .btn-outline:hover {
      background: var(--primary-50);
    }

    /* Screen 1: Splash */
    .splash-view {
      background: linear-gradient(180deg, #6D28D9 0%, #7C3AED 50%, #4C1D95 100%);
      color: white;
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 24px;
    }
    .splash-logo {
      width: 72px;
      height: 72px;
      background: rgba(255, 255, 255, 0.2);
      backdrop-filter: blur(12px);
      border-radius: 20px;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 16px;
      box-shadow: 0 10px 25px rgba(0,0,0,0.2);
    }
    .splash-logo svg {
      width: 44px;
      height: 44px;
      fill: white;
    }
    .splash-title {
      font-size: 24px;
      font-weight: 800;
      letter-spacing: -0.5px;
    }
    .splash-sub {
      font-size: 12px;
      opacity: 0.8;
      margin-top: 6px;
      line-height: 1.4;
    }
    .splash-badge {
      margin-top: 24px;
      background: rgba(255,255,255,0.15);
      padding: 4px 12px;
      border-radius: 20px;
      font-size: 11px;
      font-weight: 600;
    }

    /* Screen 2: Onboarding */
    .onboarding-illu {
      width: 100%;
      height: 180px;
      background: var(--primary-50);
      border-radius: 20px;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-bottom: 24px;
      position: relative;
      overflow: hidden;
    }
    .illu-badge {
      background: white;
      padding: 8px 12px;
      border-radius: 12px;
      box-shadow: var(--shadow-md);
      font-size: 11px;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 6px;
    }

    /* Screen 3: Language */
    .lang-option {
      border: 1.5px solid var(--border);
      border-radius: 14px;
      padding: 12px 14px;
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .lang-option.selected {
      border-color: var(--primary);
      background: var(--primary-50);
    }
    .lang-badge {
      width: 32px;
      height: 32px;
      border-radius: 8px;
      background: #EDE9FE;
      color: var(--primary);
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 800;
      font-size: 13px;
    }

    /* Screen 5: Home */
    .home-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 16px;
    }
    .home-banner-cta {
      background: linear-gradient(135deg, #7C3AED 0%, #6366F1 100%);
      color: white;
      border-radius: 18px;
      padding: 16px;
      margin-bottom: 16px;
      box-shadow: 0 8px 20px rgba(124, 58, 237, 0.25);
    }
    .home-banner-cta h3 {
      font-size: 15px;
      font-weight: 800;
      margin-bottom: 4px;
    }
    .home-banner-cta p {
      font-size: 11px;
      opacity: 0.9;
      margin-bottom: 12px;
    }
    .action-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-bottom: 16px;
    }
    .action-card {
      background: white;
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 6px;
      text-align: center;
      box-shadow: var(--shadow-sm);
    }
    .action-card .icon {
      font-size: 18px;
      margin-bottom: 4px;
    }
    .action-card .title {
      font-size: 10px;
      font-weight: 700;
      color: var(--text-main);
    }

    /* Screen 6: Voice / Chat Intake */
    .chat-bubble {
      max-width: 85%;
      padding: 10px 14px;
      border-radius: 16px;
      font-size: 12px;
      line-height: 1.4;
      margin-bottom: 10px;
    }
    .bot-bubble {
      background: #F1F5F9;
      color: var(--text-main);
      border-bottom-left-radius: 4px;
      align-self: flex-start;
    }
    .user-bubble {
      background: var(--primary);
      color: white;
      border-bottom-right-radius: 4px;
      align-self: flex-end;
    }
    .audio-player-card {
      background: #EDE9FE;
      border-radius: 14px;
      padding: 8px 12px;
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
      width: 100%;
    }
    .waveform {
      flex: 1;
      height: 18px;
      display: flex;
      align-items: center;
      gap: 2px;
    }
    .wave-bar {
      width: 3px;
      background: var(--primary);
      border-radius: 2px;
    }

    /* Screen 7: AI Draft Review */
    .draft-card {
      background: white;
      border: 1.5px solid var(--primary-200);
      border-radius: 16px;
      padding: 12px;
      box-shadow: 0 4px 12px rgba(124, 58, 237, 0.08);
      margin-bottom: 12px;
    }
    .draft-field {
      margin-bottom: 10px;
      padding-bottom: 8px;
      border-bottom: 1px dashed var(--border);
    }
    .draft-field:last-child {
      border-bottom: none;
      margin-bottom: 0;
      padding-bottom: 0;
    }
    .draft-label {
      font-size: 10px;
      font-weight: 700;
      color: var(--text-muted);
      text-transform: uppercase;
      letter-spacing: 0.5px;
      display: flex;
      justify-content: space-between;
    }
    .draft-val {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-main);
      margin-top: 2px;
    }

    /* Screen 9: Success */
    .success-celebration {
      text-align: center;
      padding: 24px 12px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      height: 100%;
    }
    .success-circle {
      width: 72px;
      height: 72px;
      background: #10B981;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      color: white;
      font-size: 32px;
      box-shadow: 0 8px 24px rgba(16, 185, 129, 0.3);
      margin-bottom: 16px;
    }
    .ref-badge {
      background: #F1F5F9;
      border: 1px solid #CBD5E1;
      padding: 6px 14px;
      border-radius: 8px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      font-weight: 700;
      color: var(--primary);
      margin: 8px 0;
    }

    /* Screen 10 & 11: Tracking & Timeline */
    .timeline-container {
      position: relative;
      padding-left: 20px;
      margin: 12px 0;
    }
    .timeline-container::before {
      content: '';
      position: absolute;
      left: 6px;
      top: 6px;
      bottom: 6px;
      width: 2px;
      background: #CBD5E1;
    }
    .timeline-step {
      position: relative;
      margin-bottom: 16px;
    }
    .timeline-dot {
      position: absolute;
      left: -20px;
      top: 2px;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: white;
      border: 3px solid var(--primary);
    }
    .timeline-step.completed .timeline-dot {
      background: var(--primary);
      border-color: var(--primary);
    }
    .timeline-step.active .timeline-dot {
      background: #F59E0B;
      border-color: #F59E0B;
      box-shadow: 0 0 0 4px #FEF3C7;
    }

    /* Command Center Desktop Grid */
    .dashboard-grid-3x3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 20px;
    }
    .dash-module-card {
      background: white;
      border-radius: 16px;
      border: 1px solid var(--border);
      box-shadow: var(--shadow-sm);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      height: 380px;
      transition: all 0.2s ease;
    }
    .dash-module-card:hover {
      box-shadow: var(--shadow-lg);
      border-color: var(--primary-200);
      transform: translateY(-2px);
    }
    .dash-module-header {
      background: #F8FAFC;
      border-bottom: 1px solid var(--border);
      padding: 10px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .dash-module-title {
      font-size: 13px;
      font-weight: 800;
      color: #1E293B;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .dash-module-body {
      padding: 14px 16px;
      flex: 1;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }

    /* KPI Stat Counters */
    .kpi-row {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 8px;
      margin-bottom: 12px;
    }
    .kpi-mini-box {
      background: #F8FAFC;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px;
      text-align: center;
    }
    .kpi-mini-val {
      font-size: 16px;
      font-weight: 800;
      color: #0F172A;
    }
    .kpi-mini-lbl {
      font-size: 9px;
      color: var(--text-muted);
      font-weight: 600;
      margin-top: 2px;
    }

    /* Agent Orchestration Nodes */
    .orchestration-pipeline {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      background: #F8FAFC;
      padding: 12px 8px;
      border-radius: 12px;
      border: 1px solid var(--border);
      margin-bottom: 12px;
    }
    .agent-node {
      background: white;
      border: 1.5px solid var(--primary-200);
      border-radius: 10px;
      padding: 8px 6px;
      text-align: center;
      flex: 1;
      box-shadow: 0 2px 4px rgba(0,0,0,0.03);
    }
    .agent-node .name {
      font-size: 10px;
      font-weight: 700;
      color: #1E293B;
    }
    .agent-node .status {
      font-size: 8px;
      color: #10B981;
      font-weight: 600;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 3px;
      margin-top: 3px;
    }
    .pipeline-arrow {
      color: #94A3B8;
      font-size: 12px;
      font-weight: bold;
    }

    /* Interactive Simulator Pane */
    .interactive-simulator-wrapper {
      display: flex;
      justify-content: center;
      align-items: flex-start;
      gap: 40px;
      padding: 20px 0;
    }
    .sim-controls-panel {
      width: 320px;
      background: white;
      border-radius: 16px;
      border: 1px solid var(--border);
      padding: 20px;
      box-shadow: var(--shadow-md);
    }

    /* Design Tokens Spec Panel */
    .token-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 16px;
      margin-top: 16px;
    }
    .token-card {
      background: white;
      border-radius: 12px;
      border: 1px solid var(--border);
      padding: 14px;
    }
    .color-swatch {
      height: 48px;
      border-radius: 8px;
      margin-bottom: 8px;
      border: 1px solid rgba(0,0,0,0.06);
    }

    /* Bottom Status Bar */
    .app-footer-bar {
      margin-top: 40px;
      background: white;
      border-top: 1px solid var(--border);
      padding: 16px 32px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12px;
      color: var(--text-muted);
    }
  </style>
</head>
<body>

  <!-- Top Figma Bar -->
  <header class="figma-navbar">
    <div class="figma-logo-group">
      <div class="figma-badge">
        <svg width="20" height="20" viewBox="0 0 38 57" fill="none">
          <path d="M19 28.5C19 23.2533 23.2533 19 28.5 19C33.7467 19 38 23.2533 38 28.5C38 33.7467 33.7467 38 28.5 38C23.2533 38 19 33.7467 19 28.5Z" fill="#1ABCFE"/>
          <path d="M0 47.5C0 42.2533 4.25329 38 9.5 38H19V47.5C19 52.7467 14.7467 57 9.5 57C4.25329 57 0 52.7467 0 47.5Z" fill="#0ACF83"/>
          <path d="M19 0V19H28.5C33.7467 19 38 14.7467 38 9.5C38 4.25329 33.7467 0 28.5 0H19Z" fill="#FF7262"/>
          <path d="M0 9.5C0 14.7467 4.25329 19 9.5 19H19V0H9.5C4.25329 0 0 4.25329 0 9.5Z" fill="#F24E1E"/>
          <path d="M0 28.5C0 33.7467 4.25329 38 9.5 38H19V19H9.5C4.25329 19 0 23.2533 0 28.5Z" fill="#A259FF"/>
        </svg>
        <span>Figma</span>
      </div>
      <div class="project-title">
        <strong>SWAG Grievance Redressal Ecosystem</strong>
        <span class="tag">HackFusion 2026</span>
        <span style="color:#71717A;">/</span>
        <span style="color:#E4E4E7;">Design System & UI Suite</span>
      </div>
    </div>

    <!-- Switchable View Tabs -->
    <div class="view-mode-tabs">
      <button class="view-tab active" onclick="switchMainView('canvas')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/><path d="M9 21V9"/></svg>
        Figma Board Canvas
      </button>
      <button class="view-tab" onclick="switchMainView('mobile-sim')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="2" width="14" height="20" rx="3"/><line x1="12" y1="18" x2="12" y2="18"/></svg>
        Live Mobile Prototype
      </button>
      <button class="view-tab" onclick="switchMainView('command-center')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>
        Command Center Portal
      </button>
      <button class="view-tab" onclick="switchMainView('tokens')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 2a7 7 0 0 1 7 7c0 2-1 3-2 4l-1 1v2h-4v-2"/></svg>
        Design Tokens & Specs
      </button>
    </div>

    <div class="figma-actions">
      <button class="canvas-tool-btn" onclick="toggleZoom()">
        <span id="zoomLabel">100%</span>
      </button>
      <a href="https://www.figma.com/design/rM6MPAxxhKZZ6TJ8FLB3y3" target="_blank" class="share-btn">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
        Open In Figma
      </a>
    </div>
  </header>

  <!-- Hero Banner -->
  <section class="hero-banner">
    <div>
      <h1>
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
        SWAG Grievance Redressal Assistant & Admin Command Center
      </h1>
      <p>Transforming submit-and-wait portals into an autonomous, proactive, multi-agent grievance redressal ecosystem with RAG memory, SLA breach prediction, multilingual voice intake (Marathi, Hindi, English), and Langfuse observability.</p>
      <div class="agent-pill-row">
        <div class="agent-badge"><span class="dot"></span> Agent 1: Conversational Intake (Voice & Text)</div>
        <div class="agent-badge"><span class="dot"></span> Agent 2: Safety & Policy Gatekeeper</div>
        <div class="agent-badge"><span class="dot"></span> Agent 3: Case Memory (RAG Retrieval)</div>
        <div class="agent-badge"><span class="dot"></span> Agent 4: Duplicate Detection & Grouping</div>
        <div class="agent-badge"><span class="dot"></span> Agent 5: Predictive SLA Escalation</div>
        <div class="agent-badge"><span class="dot"></span> Agent 6: Autonomous Backend Actions</div>
      </div>
    </div>
  </section>

  <!-- VIEW 1: FIGMA BOARD CANVAS (All 15 Mobile Screens + 9 Command Center Modules) -->
  <main id="view-canvas" class="view-container active">
    
    <!-- ARTBOARD 1: Citizen Mobile App -->
    <div class="artboard-section-header">
      <div class="artboard-title">
        <span>Artboard #1: Citizen Mobile App (Complete UI Flow)</span>
        <span class="count-badge">15 Screens Flow</span>
      </div>
      <div class="artboard-hint">← Scroll horizontally to explore all screens from Splash to Profile & Settings →</div>
    </div>

    <div class="mobile-flow-grid" id="mobileCanvasGrid">
      
      <!-- Screen 01: Splash -->
      <div class="phone-screen-container">
        <span class="screen-header-label">01 Splash</span>
        <div class="phone-mockup">
          <div class="phone-status-bar" style="color:white; background: #6D28D9;">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="splash-view">
            <div class="splash-logo">
              <svg viewBox="0 0 24 24"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
            </div>
            <div class="splash-title">SWAG</div>
            <div style="font-size: 13px; font-weight: 700; letter-spacing: 1px; margin-top:2px;">GRIEVANCE ASSISTANT</div>
            <div class="splash-badge">HackFusion 2026</div>
            <div class="splash-sub" style="margin-top: 36px;">An Agentic AI Grievance<br>Redressal Platform</div>
          </div>
        </div>
      </div>

      <!-- Screen 02: Onboarding -->
      <div class="phone-screen-container">
        <span class="screen-header-label">02 Onboarding</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div style="text-align: right; color: var(--primary); font-size: 12px; font-weight: 700;">Skip</div>
            <div>
              <div class="onboarding-illu">
                <div class="illu-badge">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#7C3AED" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                  <span>Proactive Redressal</span>
                </div>
              </div>
              <h2 style="font-size: 20px; font-weight: 800; text-align: center; color: #1E293B;">Report · Track · Resolve with AI</h2>
              <p style="font-size: 12px; color: var(--text-muted); text-align: center; margin-top: 8px; line-height: 1.5;">
                A smart, multilingual and proactive grievance ecosystem powered by multi-agent AI.
              </p>
            </div>
            <button class="btn-primary" onclick="setSimScreen(3)">Next →</button>
          </div>
        </div>
      </div>

      <!-- Screen 03: Language Selection -->
      <div class="phone-screen-container">
        <span class="screen-header-label">03 Language</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <h2 style="font-size: 18px; font-weight: 800; margin-bottom: 4px;">Choose Your Language</h2>
              <p style="font-size: 12px; color: var(--text-muted); margin-bottom: 20px;">आपली भाषा निवडा / अपनी भाषा चुनें</p>
              
              <div class="lang-option selected">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <div class="lang-badge">A</div>
                  <div>
                    <div style="font-size: 13px; font-weight: 700;">English</div>
                    <div style="font-size: 10px; color: var(--text-muted);">Default</div>
                  </div>
                </div>
                <div style="width: 16px; height: 16px; border-radius: 50%; background: var(--primary); display: flex; align-items: center; justify-content: center;">
                  <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
                </div>
              </div>

              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <div class="lang-badge" style="background:#FEF3C7; color:#D97706;">म</div>
                  <div>
                    <div style="font-size: 13px; font-weight: 700;">मराठी (Marathi)</div>
                    <div style="font-size: 10px; color: var(--text-muted);">स्थानिक भाषा आधार</div>
                  </div>
                </div>
                <div style="width: 16px; height: 16px; border-radius: 50%; border: 1.5px solid var(--border);"></div>
              </div>

              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <div class="lang-badge" style="background:#FEE2E2; color:#DC2626;">हिं</div>
                  <div>
                    <div style="font-size: 13px; font-weight: 700;">हिंदी (Hindi)</div>
                    <div style="font-size: 10px; color: var(--text-muted);">राष्ट्रीय भाषा आधार</div>
                  </div>
                </div>
                <div style="width: 16px; height: 16px; border-radius: 50%; border: 1.5px solid var(--border);"></div>
              </div>
            </div>

            <button class="btn-primary" onclick="setSimScreen(4)">Continue →</button>
          </div>
        </div>
      </div>

      <!-- Screen 04: Login / Register -->
      <div class="phone-screen-container">
        <span class="screen-header-label">04 Login / OTP</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="width: 44px; height: 44px; background: var(--primary-100); border-radius: 12px; display: flex; align-items: center; justify-content: center; margin-bottom: 12px;">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#7C3AED" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
              </div>
              <h2 style="font-size: 18px; font-weight: 800;">Welcome Back</h2>
              <p style="font-size: 11px; color: var(--text-muted); margin-bottom: 20px;">Login to your SWAG Citizen Account</p>
              
              <div style="margin-bottom: 14px;">
                <label style="font-size: 11px; font-weight: 700; color: #475569;">Mobile Number</label>
                <div style="display: flex; gap: 6px; margin-top: 4px;">
                  <div style="border: 1.5px solid var(--border); border-radius: 10px; padding: 10px; font-size: 12px; font-weight: 700; background: #F8FAFC;">+91</div>
                  <input type="text" value="98765 43210" style="flex:1; border: 1.5px solid var(--border); border-radius: 10px; padding: 10px; font-size: 12px; font-weight: 600;">
                </div>
              </div>
              <button class="btn-primary" style="margin-bottom: 12px;" onclick="setSimScreen(5)">Send OTP</button>
              
              <div style="text-align: center; font-size: 11px; color: #94A3B8; margin-bottom: 12px;">or</div>
              <button class="btn-outline">
                <svg width="14" height="14" viewBox="0 0 24 24"><path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/><path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/><path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/><path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/></svg>
                Continue with Google
              </button>
            </div>
            <div style="text-align: center; font-size: 11px; color: var(--text-muted);">
              New citizen? <strong style="color: var(--primary);">Register Account</strong>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 05: Home (Dashboard) -->
      <div class="phone-screen-container">
        <span class="screen-header-label">05 Home Dashboard</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content">
            <div class="home-header">
              <div>
                <div style="font-size: 13px; font-weight: 800; color: #1E293B;">Namaskar, Pranav 👋</div>
                <div style="font-size: 10px; color: var(--text-muted);">How can we help you today?</div>
              </div>
              <div style="width: 28px; height: 28px; border-radius: 50%; background: #EDE9FE; display: flex; align-items: center; justify-content: center;">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#7C3AED" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
              </div>
            </div>

            <!-- Main CTA -->
            <div class="home-banner-cta">
              <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                <div>
                  <h3>Report a Grievance</h3>
                  <p>Speak in Marathi/Hindi or type your issue</p>
                </div>
                <div style="background: rgba(255,255,255,0.2); width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center;">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
                </div>
              </div>
              <button style="background: white; color: var(--primary); border: none; border-radius: 10px; padding: 6px 12px; font-size: 11px; font-weight: 800; cursor: pointer; margin-top: 4px;" onclick="setSimScreen(6)">
                Start Intake Chat →
              </button>
            </div>

            <!-- Quick Action Grid -->
            <div class="action-grid">
              <div class="action-card" onclick="setSimScreen(10)" style="cursor: pointer;">
                <div class="icon">📋</div>
                <div class="title">My Grievances</div>
                <div style="font-size: 9px; color: var(--primary); font-weight: 700;">3 Active</div>
              </div>
              <div class="action-card">
                <div class="icon">📍</div>
                <div class="title">Nearby Issues</div>
                <div style="font-size: 9px; color: #10B981; font-weight: 700;">12 in 1km</div>
              </div>
              <div class="action-card" onclick="setSimScreen(13)" style="cursor: pointer;">
                <div class="icon">🔔</div>
                <div class="title">Alerts</div>
                <div style="font-size: 9px; color: #EF4444; font-weight: 700;">2 Urgent</div>
              </div>
            </div>

            <!-- Recent Updates Card -->
            <div style="font-size: 11px; font-weight: 800; color: #334155; margin-bottom: 8px;">Recent Updates</div>
            <div style="background: white; border: 1px solid var(--border); border-radius: 12px; padding: 10px; display: flex; align-items: center; justify-content: space-between; box-shadow: var(--shadow-sm);">
              <div style="display: flex; align-items: center; gap: 8px;">
                <div style="width: 8px; height: 8px; border-radius: 50%; background: #10B981;"></div>
                <div>
                  <div style="font-size: 11px; font-weight: 700;">#GRV-102934 Road repair</div>
                  <div style="font-size: 9px; color: var(--text-muted);">Assigned to PWD · 2h ago</div>
                </div>
              </div>
              <span style="font-size: 10px; color: var(--primary); font-weight: 700;">View →</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 06: New Grievance (Voice & Chat Intake) -->
      <div class="phone-screen-container">
        <span class="screen-header-label">06 Voice + Text Intake</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 10px;">
                <div style="cursor:pointer;" onclick="setSimScreen(5)">←</div>
                <div style="font-size: 12px; font-weight: 800;">Report Grievance</div>
                <span style="background:#EDE9FE; color:var(--primary); font-size:9px; font-weight:700; padding:2px 6px; border-radius:4px; margin-left:auto;">AI Active</span>
              </div>

              <!-- Chat Messages -->
              <div class="chat-bubble bot-bubble">
                Namaskar! Tell me your problem in your own words. You can speak in Marathi, Hindi, or English.
              </div>

              <!-- Audio waveform bubble -->
              <div class="audio-player-card">
                <div style="width: 24px; height: 24px; border-radius: 50%; background: var(--primary); display: flex; align-items: center; justify-content: center; color: white;">
                  <svg width="10" height="10" viewBox="0 0 24 24" fill="white"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                </div>
                <div class="waveform">
                  <div class="wave-bar" style="height: 6px;"></div>
                  <div class="wave-bar" style="height: 14px;"></div>
                  <div class="wave-bar" style="height: 18px;"></div>
                  <div class="wave-bar" style="height: 10px;"></div>
                  <div class="wave-bar" style="height: 16px;"></div>
                  <div class="wave-bar" style="height: 8px;"></div>
                  <div class="wave-bar" style="height: 14px;"></div>
                </div>
                <span style="font-size: 10px; font-weight: 700; color: var(--primary);">0:24</span>
              </div>

              <div class="chat-bubble user-bubble">
                "आमच्या परिसरातील मुख्य रस्त्यावर खूप मोठे खड्डे पडले आहेत, पावसामुळे वाहतुकीला खूप त्रास होत आहे."
              </div>

              <!-- Uploaded Photo Preview -->
              <div style="margin: 6px 0; border: 1.5px solid var(--border); border-radius: 12px; padding: 4px; display: inline-block;">
                <div style="width: 140px; height: 75px; background: #CBD5E1; border-radius: 8px; display: flex; align-items: center; justify-content: center; font-size: 10px; color: #475569; font-weight: 600;">
                  📷 pothole_evidence.jpg
                </div>
              </div>
            </div>

            <!-- Input Bar -->
            <div>
              <button class="btn-primary" style="margin-bottom: 6px;" onclick="setSimScreen(7)">Generate AI Draft →</button>
              <div style="display: flex; gap: 6px; align-items: center;">
                <input type="text" placeholder="Type complaint or speak..." style="flex:1; border: 1.5px solid var(--border); border-radius: 20px; padding: 8px 12px; font-size: 11px;">
                <button style="width: 32px; height: 32px; border-radius: 50%; background: var(--primary); border: none; color: white; display: flex; align-items: center; justify-content: center;">
                  🎤
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 07: AI Draft (Review & Confirm) -->
      <div class="phone-screen-container">
        <span class="screen-header-label">07 AI Draft (Confirm Gate)</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 10px;">
                <div style="cursor:pointer;" onclick="setSimScreen(6)">←</div>
                <div style="font-size: 12px; font-weight: 800;">AI Draft (Review)</div>
                <span style="background:#DCFCE7; color:#15803D; font-size:9px; font-weight:700; padding:2px 6px; border-radius:4px; margin-left:auto;">DRF-20261109</span>
              </div>

              <div style="background: #F8FAFC; border-radius: 10px; padding: 8px; font-size: 10px; color: var(--text-muted); margin-bottom: 10px;">
                🤖 <strong>AI Note:</strong> Structured from your voice input. Please confirm the details before ticket submission.
              </div>

              <!-- Draft Fields -->
              <div class="draft-card">
                <div class="draft-field">
                  <div class="draft-label">
                    <span>Category</span>
                    <span style="color:var(--primary); cursor:pointer;" onclick="setSimScreen(8)">Change</span>
                  </div>
                  <div class="draft-val">Roads & Infrastructure</div>
                </div>

                <div class="draft-field">
                  <div class="draft-label">Description</div>
                  <div class="draft-val" style="font-size: 11px; line-height: 1.3;">Large potholes on the main road causing traffic congestion & accident risks.</div>
                </div>

                <div class="draft-field">
                  <div class="draft-label">Location</div>
                  <div class="draft-val">Chhatrapati Sambhajinagar, MH</div>
                </div>

                <div class="draft-field">
                  <div class="draft-label">Urgency</div>
                  <div class="draft-val">
                    <span style="background: #FEE2E2; color: #DC2626; font-size: 10px; padding: 2px 8px; border-radius: 10px;">High</span>
                  </div>
                </div>

                <div class="draft-field">
                  <div class="draft-label" style="color: #D97706;">Missing Details</div>
                  <div class="draft-val" style="font-size: 11px; color: #D97706;">Add nearest landmark or road name?</div>
                </div>
              </div>
            </div>

            <div style="display: flex; gap: 8px;">
              <button class="btn-outline" style="flex:1;" onclick="setSimScreen(6)">Edit</button>
              <button class="btn-primary" style="flex:2;" onclick="setSimScreen(9)">Confirm & Submit</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 08: Category Selection -->
      <div class="phone-screen-container">
        <span class="screen-header-label">08 Category Master</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
                <div style="cursor:pointer;" onclick="setSimScreen(7)">←</div>
                <div style="font-size: 13px; font-weight: 800;">Select Category</div>
              </div>
              <input type="text" placeholder="Search category..." style="width:100%; border:1.5px solid var(--border); border-radius:10px; padding:8px 12px; font-size:11px; margin-bottom:12px;">

              <div class="lang-option selected">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <span>🛣️</span>
                  <div style="font-size: 12px; font-weight: 700;">Roads & Infrastructure</div>
                </div>
                <span>✓</span>
              </div>
              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <span>💧</span>
                  <div style="font-size: 12px; font-weight: 700;">Water Supply</div>
                </div>
              </div>
              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <span>⚡</span>
                  <div style="font-size: 12px; font-weight: 700;">Electricity & Power</div>
                </div>
              </div>
              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <span>🗑️</span>
                  <div style="font-size: 12px; font-weight: 700;">Sanitation & Waste</div>
                </div>
              </div>
              <div class="lang-option">
                <div style="display: flex; align-items: center; gap: 10px;">
                  <span>🛡️</span>
                  <div style="font-size: 12px; font-weight: 700;">Public Safety</div>
                </div>
              </div>
            </div>
            <button class="btn-primary" onclick="setSimScreen(7)">Save Category</button>
          </div>
        </div>
      </div>

      <!-- Screen 09: Submission Success -->
      <div class="phone-screen-container">
        <span class="screen-header-label">09 Submission Success</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content success-celebration">
            <div class="success-circle">✓</div>
            <h2 style="font-size: 18px; font-weight: 800;">Grievance Submitted!</h2>
            <p style="font-size: 11px; color: var(--text-muted); margin-top: 4px;">Your complaint has been successfully registered.</p>
            
            <div class="ref-badge">#GRV-102934</div>

            <div style="background: var(--primary-50); border: 1px solid var(--primary-200); border-radius: 12px; padding: 10px; margin: 12px 0; width: 100%; text-align: left;">
              <div style="font-size: 10px; font-weight: 700; color: var(--primary);">🤖 AUTONOMOUS AGENT ACTION:</div>
              <div style="font-size: 11px; font-weight: 600; color: #1E293B; margin-top: 2px;">
                Routed to Public Works Department (PWD).<br>Target SLA: <strong>5 Days</strong>
              </div>
            </div>

            <button class="btn-primary" style="margin-bottom: 8px;" onclick="setSimScreen(11)">Track Grievance →</button>
            <button class="btn-outline" onclick="setSimScreen(5)">Submit Another</button>
          </div>
        </div>
      </div>

      <!-- Screen 10: Track Grievance (Timeline) -->
      <div class="phone-screen-container">
        <span class="screen-header-label">10 Track (Queue)</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content">
            <div style="font-size: 14px; font-weight: 800; margin-bottom: 10px;">My Grievances</div>
            
            <div style="display: flex; gap: 4px; margin-bottom: 12px;">
              <div style="background: var(--primary); color: white; padding: 4px 10px; border-radius: 8px; font-size: 10px; font-weight: 700;">All (3)</div>
              <div style="background: #F1F5F9; color: var(--text-muted); padding: 4px 10px; border-radius: 8px; font-size: 10px; font-weight: 700;">Open (1)</div>
              <div style="background: #F1F5F9; color: var(--text-muted); padding: 4px 10px; border-radius: 8px; font-size: 10px; font-weight: 700;">In Progress (1)</div>
            </div>

            <!-- Ticket 1 -->
            <div style="border: 1.5px solid var(--primary-200); background: var(--primary-50); border-radius: 12px; padding: 10px; margin-bottom: 8px; cursor: pointer;" onclick="setSimScreen(11)">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-family: 'JetBrains Mono'; font-size: 11px; font-weight: 700; color: var(--primary);">#GRV-102934</span>
                <span style="background: #FEF3C7; color: #D97706; font-size: 9px; font-weight: 700; padding: 2px 6px; border-radius: 6px;">In Progress</span>
              </div>
              <div style="font-size: 11px; font-weight: 700; margin-top: 4px;">Road repair (Potholes)</div>
              <div style="font-size: 9px; color: var(--text-muted); margin-top: 2px;">SLA: 5 Days · Assigned to PWD</div>
            </div>

            <!-- Ticket 2 -->
            <div style="border: 1px solid var(--border); background: white; border-radius: 12px; padding: 10px; margin-bottom: 8px;">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-family: 'JetBrains Mono'; font-size: 11px; font-weight: 700;">#GRV-102976</span>
                <span style="background: #DCFCE7; color: #15803D; font-size: 9px; font-weight: 700; padding: 2px 6px; border-radius: 6px;">Resolved</span>
              </div>
              <div style="font-size: 11px; font-weight: 700; margin-top: 4px;">Water pipeline leak</div>
              <div style="font-size: 9px; color: var(--text-muted); margin-top: 2px;">Resolved in 2 days</div>
            </div>

            <!-- Ticket 3 -->
            <div style="border: 1px solid var(--border); background: white; border-radius: 12px; padding: 10px;">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-family: 'JetBrains Mono'; font-size: 11px; font-weight: 700;">#GRV-102771</span>
                <span style="background: #F1F5F9; color: #475569; font-size: 9px; font-weight: 700; padding: 2px 6px; border-radius: 6px;">Under Review</span>
              </div>
              <div style="font-size: 11px; font-weight: 700; margin-top: 4px;">Street light repair</div>
              <div style="font-size: 9px; color: var(--text-muted); margin-top: 2px;">Policy Gate Checked</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 11: Grievance Details -->
      <div class="phone-screen-container">
        <span class="screen-header-label">11 Grievance Details</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 10px;">
                <div style="cursor:pointer;" onclick="setSimScreen(10)">←</div>
                <div style="font-size: 12px; font-weight: 800;">Ticket #GRV-102934</div>
                <span style="background: #FEF3C7; color: #D97706; font-size: 9px; font-weight: 700; padding: 2px 6px; border-radius: 6px; margin-left: auto;">In Progress</span>
              </div>

              <div style="height: 100px; background: #E2E8F0; border-radius: 10px; display: flex; align-items: center; justify-content: center; font-size: 11px; color: #64748B; font-weight: 600; margin-bottom: 10px;">
                🖼️ Road Evidence Photo Preview
              </div>

              <div style="font-size: 12px; font-weight: 800;">Roads & Infrastructure</div>
              <p style="font-size: 10px; color: var(--text-muted); margin-top: 2px;">Large potholes on the main road causing traffic problems during rain.</p>

              <!-- Resolution Timeline -->
              <div style="font-size: 11px; font-weight: 800; margin-top: 12px;">Resolution Timeline</div>
              <div class="timeline-container">
                <div class="timeline-step completed">
                  <div class="timeline-dot"></div>
                  <div style="font-size: 11px; font-weight: 700;">Submitted</div>
                  <div style="font-size: 9px; color: var(--text-muted);">07 Nov, 10:24 AM</div>
                </div>
                <div class="timeline-step completed">
                  <div class="timeline-dot"></div>
                  <div style="font-size: 11px; font-weight: 700;">Routed to Department</div>
                  <div style="font-size: 9px; color: var(--text-muted);">Public Works Dept (Auto-routed)</div>
                </div>
                <div class="timeline-step completed">
                  <div class="timeline-dot"></div>
                  <div style="font-size: 11px; font-weight: 700;">Work Assigned</div>
                  <div style="font-size: 9px; color: var(--text-muted);">Field Team #4</div>
                </div>
                <div class="timeline-step active">
                  <div class="timeline-dot"></div>
                  <div style="font-size: 11px; font-weight: 700;">In Progress</div>
                  <div style="font-size: 9px; color: #D97706;">Estimated: 5 Days</div>
                </div>
              </div>
            </div>

            <button class="btn-outline" style="border-color: #EF4444; color: #EF4444;" onclick="setSimScreen(12)">
              ⚠️ Raise a Dispute / Reopen
            </button>
          </div>
        </div>
      </div>

      <!-- Screen 12: Dispute / Reopen -->
      <div class="phone-screen-container">
        <span class="screen-header-label">12 Dispute / Reopen</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px;">
                <div style="cursor:pointer;" onclick="setSimScreen(11)">←</div>
                <div style="font-size: 13px; font-weight: 800;">Raise a Dispute</div>
              </div>

              <div style="text-align: center; padding: 12px 0;">
                <div style="width: 50px; height: 50px; border-radius: 50%; background: #FEE2E2; color: #DC2626; display: flex; align-items: center; justify-content: center; font-size: 22px; margin: 0 auto 10px;">
                  ⚠️
                </div>
                <h3 style="font-size: 15px; font-weight: 800;">Not Satisfied with the Resolution?</h3>
                <p style="font-size: 10px; color: var(--text-muted); margin-top: 4px;">You can dispute the resolution. The agent will re-open the case and route it for supervisor review.</p>
              </div>

              <div style="margin-top: 10px;">
                <label style="font-size: 10px; font-weight: 700; color: #475569;">Reason for Dispute *</label>
                <select style="width: 100%; border: 1.5px solid var(--border); border-radius: 10px; padding: 8px; font-size: 11px; margin-top: 4px; background: white;">
                  <option>Work not completed properly</option>
                  <option>Pothole resurfaced again</option>
                  <option>Wrong location inspected</option>
                  <option>Unacceptable delay</option>
                </select>
              </div>

              <div style="margin-top: 10px;">
                <label style="font-size: 10px; font-weight: 700; color: #475569;">Additional Feedback</label>
                <textarea rows="3" placeholder="Explain what is still unresolved..." style="width: 100%; border: 1.5px solid var(--border); border-radius: 10px; padding: 8px; font-size: 11px; margin-top: 4px;"></textarea>
              </div>
            </div>

            <button class="btn-primary" style="background: #DC2626;" onclick="alert('Dispute Registered! Ticket #GRV-102934 reopened.'); setSimScreen(10)">
              Reopen Grievance
            </button>
          </div>
        </div>
      </div>

      <!-- Screen 13: Notifications & Alerts -->
      <div class="phone-screen-container">
        <span class="screen-header-label">13 Notifications</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content">
            <div style="font-size: 14px; font-weight: 800; margin-bottom: 10px;">Notifications & Alerts</div>

            <!-- Proactive SLA Alert -->
            <div style="background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 12px; padding: 10px; margin-bottom: 8px;">
              <div style="display: flex; gap: 8px; align-items: flex-start;">
                <span style="font-size: 14px;">⚡</span>
                <div>
                  <div style="font-size: 11px; font-weight: 700; color: #B45309;">SLA Alert (Proactive)</div>
                  <div style="font-size: 10px; color: #92400E; margin-top: 2px;">
                    #GRV-102901 likely to cross SLA in 2 days based on historical resolution times.
                  </div>
                  <div style="font-size: 9px; color: #B45309; margin-top: 4px;">4h ago</div>
                </div>
              </div>
            </div>

            <!-- Status update -->
            <div style="background: white; border: 1px solid var(--border); border-radius: 12px; padding: 10px; margin-bottom: 8px;">
              <div style="display: flex; gap: 8px;">
                <span style="font-size: 14px;">🛠️</span>
                <div>
                  <div style="font-size: 11px; font-weight: 700;">Status Update</div>
                  <div style="font-size: 10px; color: var(--text-muted); margin-top: 2px;">#GRV-102934 is now in Progress by PWD.</div>
                  <div style="font-size: 9px; color: var(--text-light); margin-top: 4px;">2h ago</div>
                </div>
              </div>
            </div>

            <!-- Resolved Alert -->
            <div style="background: #F0FDF4; border: 1px solid #BBF7D0; border-radius: 12px; padding: 10px;">
              <div style="display: flex; gap: 8px;">
                <span style="font-size: 14px;">✅</span>
                <div>
                  <div style="font-size: 11px; font-weight: 700; color: #166534;">Resolved</div>
                  <div style="font-size: 10px; color: #15803D; margin-top: 2px;">#GRV-102876 has been resolved successfully.</div>
                  <div style="font-size: 9px; color: #166534; margin-top: 4px;">1d ago</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 14: AI Chat / FAQ -->
      <div class="phone-screen-container">
        <span class="screen-header-label">14 Ask SWAG AI (FAQ)</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" style="justify-content: space-between;">
            <div>
              <div style="display: flex; align-items: center; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 10px;">
                <div style="font-size: 12px; font-weight: 800;">Ask SWAG AI</div>
                <span style="background:var(--primary-100); color:var(--primary); font-size:9px; font-weight:700; padding:2px 6px; border-radius:4px; margin-left:auto;">RAG Memory</span>
              </div>

              <div class="chat-bubble user-bubble">
                How long will my road repair complaint take?
              </div>

              <div class="chat-bubble bot-bubble">
                Based on similar past cases and department SLA, it usually takes <strong>3–5 days</strong>. Your case (<strong>#GRV-102934</strong>) is currently In Progress and is on track.
              </div>

              <!-- Quick prompts -->
              <div style="margin-top: 14px;">
                <div style="font-size: 10px; font-weight: 700; color: var(--text-muted); margin-bottom: 6px;">Suggested:</div>
                <div style="background: #F1F5F9; border-radius: 8px; padding: 6px 10px; font-size: 10px; margin-bottom: 4px; cursor: pointer;">
                  Check my complaint status
                </div>
                <div style="background: #F1F5F9; border-radius: 8px; padding: 6px 10px; font-size: 10px; margin-bottom: 4px; cursor: pointer;">
                  How to raise a dispute?
                </div>
                <div style="background: #F1F5F9; border-radius: 8px; padding: 6px 10px; font-size: 10px; cursor: pointer;">
                  What are grievance categories?
                </div>
              </div>
            </div>

            <div style="display: flex; gap: 6px; align-items: center;">
              <input type="text" placeholder="Ask anything..." style="flex:1; border: 1.5px solid var(--border); border-radius: 20px; padding: 8px 12px; font-size: 11px;">
              <button style="width: 32px; height: 32px; border-radius: 50%; background: var(--primary); border: none; color: white;">➔</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Screen 15: Profile & Settings -->
      <div class="phone-screen-container">
        <span class="screen-header-label">15 Profile & Settings</span>
        <div class="phone-mockup">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content">
            <div style="text-align: center; margin-bottom: 16px;">
              <div style="width: 56px; height: 56px; border-radius: 50%; background: var(--primary); color: white; display: flex; align-items: center; justify-content: center; font-size: 20px; font-weight: 800; margin: 0 auto 8px;">
                PK
              </div>
              <div style="font-size: 14px; font-weight: 800;">Pranav Khaire</div>
              <div style="font-size: 10px; color: var(--text-muted);">+91 98765 43210</div>
            </div>

            <div style="border-top: 1px solid var(--border); padding-top: 8px;">
              <div style="padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;">
                <span>📋 My Grievances</span>
                <span>→</span>
              </div>
              <div style="padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;">
                <span>📍 My Location (Sambhajinagar)</span>
                <span>Edit</span>
              </div>
              <div style="padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;">
                <span>🌐 Language</span>
                <span style="color:var(--primary); font-weight:700;">English</span>
              </div>
              <div style="padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;">
                <span>🔔 Push Notifications</span>
                <span style="color:#10B981; font-weight:700;">ON</span>
              </div>
              <div style="padding: 10px 0; display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;">
                <span>ℹ️ About SWAG Ecosystem</span>
                <span>v2.4</span>
              </div>
            </div>
          </div>
        </div>
      </div>

    </div>

    <!-- ARTBOARD 2: Command Center - Agentic Grievance Redressal System -->
    <div class="artboard-section-header" style="margin-top: 48px;">
      <div class="artboard-title">
        <span>Artboard #2: Command Center – Agentic Redressal Ecosystem</span>
        <span class="count-badge">9 Enterprise Modules</span>
      </div>
      <div class="artboard-hint">Full desktop administrator and grievance officer surveillance & management suite</div>
    </div>

    <div class="dashboard-grid-3x3">
      
      <!-- Module 01: Overview -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">01</span>
            Command Center Overview
          </div>
          <span style="font-size: 10px; color: var(--text-muted);">Last 7 Days ▼</span>
        </div>
        <div class="dash-module-body">
          <div class="kpi-row">
            <div class="kpi-mini-box">
              <div class="kpi-mini-val">1,248</div>
              <div class="kpi-mini-lbl">Total Grievances</div>
              <div style="font-size:8px; color:#10B981; font-weight:700; margin-top:2px;">↑ +12%</div>
            </div>
            <div class="kpi-mini-box">
              <div class="kpi-mini-val" style="color:#10B981;">970</div>
              <div class="kpi-mini-lbl">Resolved</div>
              <div style="font-size:8px; color:#10B981; font-weight:700; margin-top:2px;">↑ +18%</div>
            </div>
            <div class="kpi-mini-box">
              <div class="kpi-mini-val" style="color:#F59E0B;">236</div>
              <div class="kpi-mini-lbl">In Progress</div>
              <div style="font-size:8px; color:#64748B; font-weight:700; margin-top:2px;">-4%</div>
            </div>
            <div class="kpi-mini-box">
              <div class="kpi-mini-val" style="color:#EF4444;">42</div>
              <div class="kpi-mini-lbl">At Risk (SLA)</div>
              <div style="font-size:8px; color:#EF4444; font-weight:700; margin-top:2px;">Pre-emptive</div>
            </div>
          </div>

          <div style="display: flex; gap: 12px; align-items: center; margin-top: 8px;">
            <div style="flex: 1; border: 1px solid var(--border); border-radius: 10px; padding: 10px; text-align: center;">
              <div style="font-size: 11px; font-weight: 700; color: #475569;">Resolution Rate</div>
              <div style="font-size: 24px; font-weight: 800; color: #10B981; margin: 4px 0;">92%</div>
              <div style="font-size: 9px; color: var(--text-muted);">On-Time Redressal</div>
            </div>
            <div style="flex: 1.2; font-size: 10px;">
              <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
                <span>On-Time</span><strong style="color:#10B981;">92%</strong>
              </div>
              <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
                <span>At Risk</span><strong style="color:#F59E0B;">5%</strong>
              </div>
              <div style="display:flex; justify-content:space-between;">
                <span>Breached</span><strong style="color:#EF4444;">3%</strong>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 02: Grievance Queue & Management -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">02</span>
            Grievance Queue & Triage
          </div>
          <span style="font-size: 10px; background:#EDE9FE; color:var(--primary); font-weight:700; padding:2px 8px; border-radius:10px;">1,248 Active</span>
        </div>
        <div class="dash-module-body" style="padding: 8px 12px;">
          <div style="display: flex; gap: 4px; margin-bottom: 8px;">
            <span style="background:var(--primary); color:white; font-size:9px; font-weight:700; padding:3px 8px; border-radius:6px;">All (1,248)</span>
            <span style="background:#F1F5F9; color:#475569; font-size:9px; font-weight:700; padding:3px 8px; border-radius:6px;">AI Routed (896)</span>
            <span style="background:#F1F5F9; color:#475569; font-size:9px; font-weight:700; padding:3px 8px; border-radius:6px;">Human Review (142)</span>
          </div>

          <table style="width: 100%; border-collapse: collapse; font-size: 10px; text-align: left;">
            <thead>
              <tr style="border-bottom: 1.5px solid var(--border); color: #64748B;">
                <th style="padding: 4px;">Ref #</th>
                <th style="padding: 4px;">Category</th>
                <th style="padding: 4px;">SLA</th>
                <th style="padding: 4px;">AI Decision</th>
              </tr>
            </thead>
            <tbody>
              <tr style="border-bottom: 1px solid var(--border);">
                <td style="padding: 6px 4px; font-weight:700; color:var(--primary);">#GRV-102934</td>
                <td>Roads</td>
                <td><span style="color:#F59E0B; font-weight:700;">2d (At Risk)</span></td>
                <td><span style="background:#DCFCE7; color:#166534; font-size:8px; font-weight:700; padding:2px 6px; border-radius:4px;">Auto-Route</span></td>
              </tr>
              <tr style="border-bottom: 1px solid var(--border);">
                <td style="padding: 6px 4px; font-weight:700;">#GRV-102976</td>
                <td>Water</td>
                <td>4d</td>
                <td><span style="background:#EDE9FE; color:var(--primary); font-size:8px; font-weight:700; padding:2px 6px; border-radius:4px;">Human Review</span></td>
              </tr>
              <tr style="border-bottom: 1px solid var(--border);">
                <td style="padding: 6px 4px; font-weight:700;">#GRV-102771</td>
                <td>Electric</td>
                <td>5d</td>
                <td><span style="background:#FEF3C7; color:#D97706; font-size:8px; font-weight:700; padding:2px 6px; border-radius:4px;">Duplicate Group</span></td>
              </tr>
              <tr>
                <td style="padding: 6px 4px; font-weight:700;">#GRV-102921</td>
                <td>Sanitation</td>
                <td>6d</td>
                <td><span style="background:#DCFCE7; color:#166534; font-size:8px; font-weight:700; padding:2px 6px; border-radius:4px;">Auto-Route</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Module 03: Grievance Detail & AI Analysis -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">03</span>
            Grievance Detail & Policy Gate
          </div>
          <span style="font-family:'JetBrains Mono'; font-size:10px; font-weight:700; color:var(--primary);">#GRV-102934</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="background: var(--primary-50); border: 1px solid var(--primary-200); border-radius: 8px; padding: 8px; margin-bottom: 8px;">
            <div style="font-weight: 700; color: var(--primary);">🤖 AI Summary & Recommendation:</div>
            <div style="font-size: 10px; margin-top: 2px;">
              Similar to 8 past cases in Sambhajinagar. Recommended action: Assign to PWD and schedule patch repair.
            </div>
          </div>

          <div style="font-weight: 700; font-size: 10px; color: #475569; margin-bottom: 4px;">POLICY GATE VERIFICATION (GROUND TRUTH):</div>
          <div style="display: flex; flex-direction: column; gap: 4px; font-size: 10px;">
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:6px;">
              <span>Category Valid</span><strong style="color:#10B981;">✓ Ground Truth Match</strong>
            </div>
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:6px;">
              <span>Sensitive Flag</span><strong style="color:#10B981;">No (Auto-close permitted)</strong>
            </div>
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:6px;">
              <span>Identity-Hiding</span><strong style="color:#64748B;">No</strong>
            </div>
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:6px;">
              <span>AI Confidence</span><strong style="color:var(--primary);">0.94 (Above 0.85 Gate)</strong>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 04: AI Agents Live Orchestration -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">04</span>
            AI Agents Live Orchestration
          </div>
          <span style="color:#10B981; font-size:10px; font-weight:700;">● 6 Agents Online</span>
        </div>
        <div class="dash-module-body">
          <div class="orchestration-pipeline">
            <div class="agent-node">
              <div class="name">Intake</div>
              <div class="status">● Active</div>
            </div>
            <span class="pipeline-arrow">→</span>
            <div class="agent-node">
              <div class="name">Policy</div>
              <div class="status">● Active</div>
            </div>
            <span class="pipeline-arrow">→</span>
            <div class="agent-node">
              <div class="name">RAG</div>
              <div class="status">● Active</div>
            </div>
            <span class="pipeline-arrow">→</span>
            <div class="agent-node">
              <div class="name">Action</div>
              <div class="status">● Active</div>
            </div>
          </div>

          <div style="font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 6px;">AGENT ACTIVITY (LAST 24H):</div>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px; font-size: 10px;">
            <div style="background:#F8FAFC; padding:6px; border-radius:8px;">
              <span style="color:var(--text-muted);">Intake Processed:</span> <strong>1,248</strong>
            </div>
            <div style="background:#F8FAFC; padding:6px; border-radius:8px;">
              <span style="color:var(--text-muted);">Policy Checks:</span> <strong>1,032</strong>
            </div>
            <div style="background:#F8FAFC; padding:6px; border-radius:8px;">
              <span style="color:var(--text-muted);">Vector Retrievals:</span> <strong>3,721</strong>
            </div>
            <div style="background:#F8FAFC; padding:6px; border-radius:8px;">
              <span style="color:var(--text-muted);">Automated Actions:</span> <strong>970</strong>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 05: Langfuse Observability & Traces -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">05</span>
            Langfuse Observability & Traces
          </div>
          <span style="color:#10B981; font-size:10px; font-weight:700;">Connected</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="display: flex; justify-content: space-between; margin-bottom: 8px;">
            <div>
              <span style="font-size: 9px; color: var(--text-muted);">Traces (24h)</span>
              <div style="font-size: 14px; font-weight: 800;">1,248</div>
            </div>
            <div>
              <span style="font-size: 9px; color: var(--text-muted);">Avg Latency</span>
              <div style="font-size: 14px; font-weight: 800;">6.2 s</div>
            </div>
            <div>
              <span style="font-size: 9px; color: var(--text-muted);">Success Rate</span>
              <div style="font-size: 14px; font-weight: 800; color: #10B981;">98.4%</div>
            </div>
            <div>
              <span style="font-size: 9px; color: var(--text-muted);">Avg Conf.</span>
              <div style="font-size: 14px; font-weight: 800; color: var(--primary);">0.94</div>
            </div>
          </div>

          <div style="font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 4px;">CHAIN-OF-THOUGHT TRACE PIPELINE:</div>
          <div style="background: #1E293B; color: #E2E8F0; padding: 8px; border-radius: 8px; font-family: 'JetBrains Mono', monospace; font-size: 9px; line-height: 1.5;">
            <div>• [1.2s] Intake Agent: Extracted complaint (Marathi)</div>
            <div>• [0.8s] RAG Retrieval: 3 similar cases found</div>
            <div>• [0.6s] Policy Agent: Sensitive=False, Auto-Route=OK</div>
            <div>• [0.4s] Action Agent: Assigned to PWD, webhook fired</div>
          </div>
        </div>
      </div>

      <!-- Module 06: SLA Monitoring & Predictive Alerts -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">06</span>
            SLA Monitoring & Predictive Alerts
          </div>
          <span style="color:#EF4444; font-size:10px; font-weight:700;">5 High Risk</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 8px; padding: 8px; margin-bottom: 8px;">
            <div style="font-weight: 700; color: #B45309; font-size: 10px;">⚠️ PROACTIVE SLA ESCALATION RADAR:</div>
            <div style="font-size: 10px; color: #92400E; margin-top: 2px;">
              System predicted 42 cases likely to breach deadlines within 48 hours. Alerts dispatched to supervisors.
            </div>
          </div>

          <div style="font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 4px;">TOP HIGH RISK CASES:</div>
          <div style="display: flex; flex-direction: column; gap: 4px; font-size: 10px;">
            <div style="display:flex; justify-content:space-between; padding:4px 6px; background:#F8FAFC; border-radius:6px;">
              <span style="font-weight:700;">#GRV-102934 (Road repair)</span>
              <span style="color:#D97706; font-weight:700;">2 days remaining</span>
            </div>
            <div style="display:flex; justify-content:space-between; padding:4px 6px; background:#F8FAFC; border-radius:6px;">
              <span style="font-weight:700;">#GRV-102771 (Street light)</span>
              <span style="color:#EF4444; font-weight:700;">1 day remaining</span>
            </div>
            <div style="display:flex; justify-content:space-between; padding:4px 6px; background:#F8FAFC; border-radius:6px;">
              <span style="font-weight:700;">#GRV-102905 (Pipeline burst)</span>
              <span style="background:#FEE2E2; color:#DC2626; font-size:8px; font-weight:700; padding:1px 4px; border-radius:4px;">SLA BREACHED</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 07: Maps & Hotspot Analysis -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">07</span>
            GIS Hotspot Analysis
          </div>
          <span style="font-size:10px; color:var(--text-muted);">Campus & District</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="height: 120px; background: #E2E8F0; border-radius: 8px; position: relative; overflow: hidden; display: flex; align-items: center; justify-content: center;">
            <div style="position: absolute; width: 60px; height: 60px; border-radius: 50%; background: rgba(239, 68, 68, 0.4); filter: blur(10px); top: 30px; left: 40px;"></div>
            <div style="position: absolute; width: 50px; height: 50px; border-radius: 50%; background: rgba(245, 158, 11, 0.4); filter: blur(8px); top: 50px; right: 50px;"></div>
            <span style="font-size: 10px; font-weight: 700; color: #334155; z-index: 1;">🗺️ Heatmap: Chhatrapati Sambhajinagar</span>
          </div>

          <div style="display: flex; justify-content: space-between; margin-top: 10px; font-size: 10px;">
            <div>
              <span style="color:var(--text-muted);">Roads & Infra</span>
              <div style="font-weight: 800; color: #EF4444;">236 cases (+18%)</div>
            </div>
            <div>
              <span style="color:var(--text-muted);">Water Supply</span>
              <div style="font-weight: 800; color: #F59E0B;">142 cases (+9%)</div>
            </div>
            <div>
              <span style="color:var(--text-muted);">Sanitation</span>
              <div style="font-weight: 800; color: #10B981;">98 cases (+6%)</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 08: Analytics & Reports -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">08</span>
            Analytics & Redressal Metrics
          </div>
          <span style="font-size:10px; color:var(--text-muted);">Monthly Report</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 6px;">GRIEVANCES BY CATEGORY:</div>
          
          <div style="display: flex; flex-direction: column; gap: 6px;">
            <div>
              <div style="display:flex; justify-content:space-between; font-size:9px; margin-bottom:2px;">
                <span>Roads & Infrastructure</span><strong>32%</strong>
              </div>
              <div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden;">
                <div style="width:32%; height:100%; background:var(--primary);"></div>
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; font-size:9px; margin-bottom:2px;">
                <span>Water Supply</span><strong>18%</strong>
              </div>
              <div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden;">
                <div style="width:18%; height:100%; background:#06B6D4;"></div>
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; font-size:9px; margin-bottom:2px;">
                <span>Electricity</span><strong>14%</strong>
              </div>
              <div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden;">
                <div style="width:14%; height:100%; background:#F59E0B;"></div>
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; font-size:9px; margin-bottom:2px;">
                <span>Sanitation</span><strong>12%</strong>
              </div>
              <div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden;">
                <div style="width:12%; height:100%; background:#10B981;"></div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Module 09: Departments & System Integrations -->
      <div class="dash-module-card">
        <div class="dash-module-header">
          <div class="dash-module-title">
            <span style="background:var(--primary-100); color:var(--primary); font-size:10px; padding:2px 6px; border-radius:4px;">09</span>
            Departments & System Integrations
          </div>
          <span style="color:#10B981; font-size:10px; font-weight:700;">Healthy</span>
        </div>
        <div class="dash-module-body" style="font-size: 11px;">
          <div style="font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 4px;">ACTIVE DEPARTMENTS (SLA TARGETS):</div>
          <div style="display: flex; flex-direction: column; gap: 4px; font-size: 9px; margin-bottom: 8px;">
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:4px;">
              <span>Public Works (PWD)</span><strong>SLA: 3 Days · 186 Active</strong>
            </div>
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:4px;">
              <span>Water Supply</span><strong>SLA: 4 Days · 142 Active</strong>
            </div>
            <div style="display:flex; justify-content:space-between; padding:3px 6px; background:#F8FAFC; border-radius:4px;">
              <span>Sanitation & Waste</span><strong>SLA: 5 Days · 98 Active</strong>
            </div>
          </div>

          <div style="font-weight: 700; font-size: 10px; color: #475569; margin-bottom: 4px;">INTEGRATIONS STATUS:</div>
          <div style="display: flex; flex-wrap: wrap; gap: 4px; font-size: 8px;">
            <span style="background:#DCFCE7; color:#166534; padding:2px 6px; border-radius:4px; font-weight:700;">● Langfuse Observability</span>
            <span style="background:#DCFCE7; color:#166534; padding:2px 6px; border-radius:4px; font-weight:700;">● Chroma/FAISS Vector RAG</span>
            <span style="background:#DCFCE7; color:#166534; padding:2px 6px; border-radius:4px; font-weight:700;">● WhatsApp / Email Channels</span>
            <span style="background:#DCFCE7; color:#166534; padding:2px 6px; border-radius:4px; font-weight:700;">● Mock API Backend (200 OK)</span>
          </div>
        </div>
      </div>

    </div>

  </main>

  <!-- VIEW 2: INTERACTIVE MOBILE SIMULATOR -->
  <section id="view-mobile-sim" class="view-container">
    <div class="interactive-simulator-wrapper">
      
      <!-- Interactive Phone Mockup -->
      <div class="phone-screen-container" style="margin: 0;">
        <span class="screen-header-label" id="simScreenTitle">Interactive Mobile Simulator</span>
        <div class="phone-mockup" style="height: 680px; width: 360px;" id="simPhoneContainer">
          <div class="phone-status-bar">
            <span>9:41</span>
            <div class="phone-notch"></div>
            <span>100%</span>
          </div>
          <div class="phone-screen-content" id="simScreenHost">
            <!-- Dynamically populated screen -->
          </div>
        </div>
      </div>

      <!-- Controls Panel -->
      <div class="sim-controls-panel">
        <h3 style="font-size: 16px; font-weight: 800; margin-bottom: 6px;">Interactive Simulator</h3>
        <p style="font-size: 12px; color: var(--text-muted); margin-bottom: 16px;">Test each step of the user journey or jump directly to any screen:</p>
        
        <div style="display: flex; flex-direction: column; gap: 6px;">
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(1)">
            <span>01. Splash Screen</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(2)">
            <span>02. Onboarding Flow</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(3)">
            <span>03. Language Selector (EN / MR / HI)</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(5)">
            <span>05. Citizen Home Dashboard</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(6)">
            <span>06. Voice & Text Intake Chat</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(7)">
            <span>07. AI Draft (Confirmation Gate)</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(9)">
            <span>09. Submission Success & Routing</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(10)">
            <span>10. My Grievances Queue</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(11)">
            <span>11. Grievance Details & Timeline</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(12)">
            <span>12. Dispute & Reopen Loop</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(13)">
            <span>13. Proactive SLA Alerts</span>
            <span>→</span>
          </button>
          <button class="canvas-tool-btn" style="justify-content: space-between;" onclick="setSimScreen(14)">
            <span>14. Ask SWAG AI (FAQ)</span>
            <span>→</span>
          </button>
        </div>

        <div style="margin-top: 20px; background: var(--primary-50); border: 1px solid var(--primary-200); border-radius: 12px; padding: 12px;">
          <div style="font-size: 11px; font-weight: 800; color: var(--primary);">Agentic Testing Persona:</div>
          <div style="font-size: 11px; color: #475569; margin-top: 4px;">
            <strong>Citizen:</strong> Pranav Khaire<br>
            <strong>Language:</strong> Marathi / English<br>
            <strong>Issue:</strong> Potholes near college gate<br>
            <strong>Category:</strong> Roads & Infrastructure
          </div>
        </div>
      </div>

    </div>
  </section>

  <!-- VIEW 3: FULL COMMAND CENTER PORTAL -->
  <section id="view-command-center" class="view-container">
    <div style="background: white; border-radius: 16px; border: 1px solid var(--border); padding: 24px; box-shadow: var(--shadow-md);">
      <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1.5px solid var(--border); padding-bottom: 16px; margin-bottom: 20px;">
        <div>
          <h2 style="font-size: 20px; font-weight: 800; color: #0F172A;">Admin Command Center Live Portal</h2>
          <p style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">Real-time agent orchestration, Langfuse traces, and proactive SLA mitigation console.</p>
        </div>
        <div style="display: flex; gap: 8px;">
          <button class="canvas-tool-btn" style="background:#DCFCE7; color:#166534; border-color:#BBF7D0; font-weight:700;">
            ● Langfuse Trace Active
          </button>
          <button class="btn-primary" style="width: auto; padding: 8px 16px;">
            Trigger Agent Triage
          </button>
        </div>
      </div>

      <!-- Big Agent Trace Visualizer -->
      <div style="background: #0F172A; color: white; border-radius: 14px; padding: 20px; margin-bottom: 24px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
          <div style="font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 8px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#A78BFA" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            Live Agentic Chain of Thought (Trace #TRC-892109)
          </div>
          <span style="font-family: 'JetBrains Mono'; font-size: 11px; color: #34D399;">Duration: 2.4s · Model: gpt-4o / gemini</span>
        </div>

        <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px;">
          <div style="background: #1E293B; border: 1px solid #334155; border-radius: 10px; padding: 12px;">
            <div style="font-size: 11px; font-weight: 700; color: #A78BFA;">1. INTAKE AGENT</div>
            <div style="font-size: 10px; color: #94A3B8; margin-top: 4px;">Parsed Marathi voice memo into JSON payload with category 'Roads'.</div>
            <div style="font-size: 9px; color: #34D399; margin-top: 8px;">Confidence: 0.96</div>
          </div>

          <div style="background: #1E293B; border: 1px solid #334155; border-radius: 10px; padding: 12px;">
            <div style="font-size: 11px; font-weight: 700; color: #60A5FA;">2. RAG MEMORY AGENT</div>
            <div style="font-size: 10px; color: #94A3B8; margin-top: 4px;">Retrieved 3 historical precedents for pothole repairs in Sambhajinagar.</div>
            <div style="font-size: 9px; color: #34D399; margin-top: 8px;">Cosine sim: 0.88</div>
          </div>

          <div style="background: #1E293B; border: 1px solid #334155; border-radius: 10px; padding: 12px;">
            <div style="font-size: 11px; font-weight: 700; color: #FBBF24;">3. POLICY AGENT</div>
            <div style="font-size: 10px; color: #94A3B8; margin-top: 4px;">Verified Master Sheet. Sensitive=False, Identity-Hiding=False.</div>
            <div style="font-size: 9px; color: #34D399; margin-top: 8px;">Auto-Route Permitted</div>
          </div>

          <div style="background: #1E293B; border: 1px solid #334155; border-radius: 10px; padding: 12px;">
            <div style="font-size: 11px; font-weight: 700; color: #34D399;">4. ACTION AGENT</div>
            <div style="font-size: 10px; color: #94A3B8; margin-top: 4px;">Dispatched PWD work ticket, fired webhook and sent WhatsApp notification.</div>
            <div style="font-size: 9px; color: #34D399; margin-top: 8px;">Executed in 0.4s</div>
          </div>
        </div>
      </div>

      <!-- Queue and Audit Table -->
      <h3 style="font-size: 15px; font-weight: 800; margin-bottom: 12px;">Live Grievance Dispatch Stream</h3>
      <table style="width: 100%; border-collapse: collapse; font-size: 12px;">
        <thead>
          <tr style="background: #F8FAFC; border-bottom: 2px solid var(--border); text-align: left; color: #475569;">
            <th style="padding: 10px;">Reference ID</th>
            <th style="padding: 10px;">Citizen / Location</th>
            <th style="padding: 10px;">Category</th>
            <th style="padding: 10px;">Department</th>
            <th style="padding: 10px;">SLA Deadline</th>
            <th style="padding: 10px;">AI Actor Audit</th>
            <th style="padding: 10px;">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr style="border-bottom: 1px solid var(--border);">
            <td style="padding: 12px 10px; font-family: 'JetBrains Mono'; font-weight: 700; color: var(--primary);">#GRV-102934</td>
            <td style="padding: 12px 10px;">Pranav K. · Sambhajinagar</td>
            <td style="padding: 12px 10px;">Roads & Infrastructure</td>
            <td style="padding: 12px 10px;">Public Works (PWD)</td>
            <td style="padding: 12px 10px;"><span style="color: #F59E0B; font-weight: 700;">2 Days (At Risk)</span></td>
            <td style="padding: 12px 10px;"><span style="background: #EDE9FE; color: var(--primary); font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px;">AI_SYSTEM (0.94)</span></td>
            <td style="padding: 12px 10px;"><button class="btn-outline" style="width: auto; padding: 4px 8px; font-size: 10px;">Inspect Trace</button></td>
          </tr>

          <tr style="border-bottom: 1px solid var(--border);">
            <td style="padding: 12px 10px; font-family: 'JetBrains Mono'; font-weight: 700;">#GRV-102976</td>
            <td style="padding: 12px 10px;">Rahul S. · SGGS Campus</td>
            <td style="padding: 12px 10px;">Water Supply</td>
            <td style="padding: 12px 10px;">Water & Drainage</td>
            <td style="padding: 12px 10px;"><span style="color: #10B981; font-weight: 700;">4 Days</span></td>
            <td style="padding: 12px 10px;"><span style="background: #EDE9FE; color: var(--primary); font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px;">AI_SYSTEM (0.91)</span></td>
            <td style="padding: 12px 10px;"><button class="btn-outline" style="width: auto; padding: 4px 8px; font-size: 10px;">Inspect Trace</button></td>
          </tr>

          <tr style="border-bottom: 1px solid var(--border);">
            <td style="padding: 12px 10px; font-family: 'JetBrains Mono'; font-weight: 700;">#GRV-102915</td>
            <td style="padding: 12px 10px;">Anonymous · Vishnupuri</td>
            <td style="padding: 12px 10px;">Public Safety (Harassment)</td>
            <td style="padding: 12px 10px;">Campus Proctor Office</td>
            <td style="padding: 12px 10px;"><span style="color: #EF4444; font-weight: 700;">24 Hours</span></td>
            <td style="padding: 12px 10px;"><span style="background: #FEE2E2; color: #DC2626; font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px;">HUMAN REVIEW (SENSITIVE)</span></td>
            <td style="padding: 12px 10px;"><button class="btn-outline" style="width: auto; padding: 4px 8px; font-size: 10px; border-color: #DC2626; color: #DC2626;">Review Case</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- VIEW 4: DESIGN TOKENS & SPECS -->
  <section id="view-tokens" class="view-container">
    <div style="background: white; border-radius: 16px; border: 1px solid var(--border); padding: 24px; box-shadow: var(--shadow-md);">
      <h2 style="font-size: 20px; font-weight: 800; color: #0F172A;">Design Tokens & Component System</h2>
      <p style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">Official color tokens, typography scales, radius, and components used across both Citizen Mobile and Admin Command Center.</p>

      <div class="token-grid">
        <div class="token-card">
          <div class="color-swatch" style="background: #7C3AED;"></div>
          <div style="font-size: 12px; font-weight: 700;">Primary Brand</div>
          <div style="font-size: 10px; font-family: 'JetBrains Mono'; color: var(--text-muted);">#7C3AED · violet-600</div>
        </div>

        <div class="token-card">
          <div class="color-swatch" style="background: #6366F1;"></div>
          <div style="font-size: 12px; font-weight: 700;">Accent Indigo</div>
          <div style="font-size: 10px; font-family: 'JetBrains Mono'; color: var(--text-muted);">#6366F1 · indigo-500</div>
        </div>

        <div class="token-card">
          <div class="color-swatch" style="background: #10B981;"></div>
          <div style="font-size: 12px; font-weight: 700;">Success / Resolved</div>
          <div style="font-size: 10px; font-family: 'JetBrains Mono'; color: var(--text-muted);">#10B981 · emerald-500</div>
        </div>

        <div class="token-card">
          <div class="color-swatch" style="background: #EF4444;"></div>
          <div style="font-size: 12px; font-weight: 700;">Urgent / SLA Breach</div>
          <div style="font-size: 10px; font-family: 'JetBrains Mono'; color: var(--text-muted);">#EF4444 · rose-500</div>
        </div>
      </div>

      <!-- Typography -->
      <div style="margin-top: 28px;">
        <h3 style="font-size: 15px; font-weight: 800; margin-bottom: 12px;">Typography Hierarchy</h3>
        <div style="display: flex; flex-direction: column; gap: 8px;">
          <div style="display: flex; align-items: baseline; justify-content: space-between; border-bottom: 1px solid var(--border); padding-bottom: 6px;">
            <span style="font-size: 24px; font-weight: 800;">Display Title 24px / 800</span>
            <span style="font-size: 11px; color: var(--text-muted);">Plus Jakarta Sans</span>
          </div>
          <div style="display: flex; align-items: baseline; justify-content: space-between; border-bottom: 1px solid var(--border); padding-bottom: 6px;">
            <span style="font-size: 18px; font-weight: 800;">Heading Large 18px / 800</span>
            <span style="font-size: 11px; color: var(--text-muted);">Plus Jakarta Sans</span>
          </div>
          <div style="display: flex; align-items: baseline; justify-content: space-between; border-bottom: 1px solid var(--border); padding-bottom: 6px;">
            <span style="font-size: 14px; font-weight: 600;">Body Regular 14px / 600</span>
            <span style="font-size: 11px; color: var(--text-muted);">Plus Jakarta Sans</span>
          </div>
          <div style="display: flex; align-items: baseline; justify-content: space-between; border-bottom: 1px solid var(--border); padding-bottom: 6px;">
            <span style="font-family: 'JetBrains Mono'; font-size: 13px; font-weight: 600; color: var(--primary);">Code / Reference #GRV-102934</span>
            <span style="font-size: 11px; color: var(--text-muted);">JetBrains Mono</span>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- Footer Info -->
  <footer class="app-footer-bar">
    <div>
      <strong>SWAG Grievance Redressal Ecosystem</strong> · HackFusion 2026 Problem Statement Deliverable
    </div>
    <div>
      Connected to Figma File: <code style="background:#F1F5F9; padding:2px 6px; border-radius:4px; font-family:'JetBrains Mono';">rM6MPAxxhKZZ6TJ8FLB3y3</code>
    </div>
  </footer>

  <script>
    // Tab Switcher
    function switchMainView(viewId) {
      document.querySelectorAll('.view-container').forEach(el => el.classList.remove('active'));
      document.querySelectorAll('.view-tab').forEach(el => el.classList.remove('active'));
      
      const target = document.getElementById('view-' + viewId);
      if (target) target.classList.add('active');

      const tabs = {
        'canvas': 0,
        'mobile-sim': 1,
        'command-center': 2,
        'tokens': 3
      };
      const tabElements = document.querySelectorAll('.view-tab');
      if (tabElements[tabs[viewId]]) {
        tabElements[tabs[viewId]].classList.add('active');
      }

      if (viewId === 'mobile-sim') {
        if (!currentSimIndex) setSimScreen(5);
      }
    }

    // Zoom Toggle Simulation
    let zoomLevel = 100;
    function toggleZoom() {
      const label = document.getElementById('zoomLabel');
      if (zoomLevel === 100) {
        zoomLevel = 80;
        document.getElementById('mobileCanvasGrid').style.transform = 'scale(0.85)';
        document.getElementById('mobileCanvasGrid').style.transformOrigin = 'top left';
      } else if (zoomLevel === 80) {
        zoomLevel = 60;
        document.getElementById('mobileCanvasGrid').style.transform = 'scale(0.7)';
        document.getElementById('mobileCanvasGrid').style.transformOrigin = 'top left';
      } else {
        zoomLevel = 100;
        document.getElementById('mobileCanvasGrid').style.transform = 'none';
      }
      label.textContent = zoomLevel + '%';
    }

    // Interactive Simulator State
    let currentSimIndex = 5;
    function setSimScreen(screenIndex) {
      currentSimIndex = screenIndex;
      const host = document.getElementById('simScreenHost');
      const title = document.getElementById('simScreenTitle');
      
      const mockups = document.querySelectorAll('.mobile-flow-grid .phone-mockup');
      if (mockups[screenIndex - 1]) {
        const content = mockups[screenIndex - 1].querySelector('.phone-screen-content') || mockups[screenIndex - 1].querySelector('.splash-view');
        if (content) {
          host.innerHTML = content.innerHTML;
          host.className = content.className;
          title.textContent = 'Simulating Screen 0' + screenIndex;
          
          if (screenIndex === 1) {
            host.style.background = 'linear-gradient(180deg, #6D28D9 0%, #7C3AED 50%, #4C1D95 100%)';
            host.style.color = 'white';
          } else {
            host.style.background = 'white';
            host.style.color = '#0F172A';
          }
        }
      }
    }

    // Auto initialize simulator screen 5 (Home)
    window.addEventListener('DOMContentLoaded', () => {
      setSimScreen(5);
    });
  </script>

</body>
</html>
'''

with open('d:/hackfusion 4/swag-ui/index.html', 'w', encoding='utf-8') as f:
    f.write(html_content)

print("Successfully written index.html!")
