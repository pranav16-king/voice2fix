import React from 'react';

/** Public number of the Voice2Fix WhatsApp agent; override with VITE_WHATSAPP_NUMBER. */
const NUMBER = (import.meta.env.VITE_WHATSAPP_NUMBER ?? '919623604404').replace(/\D/g, '');

/**
 * Opens the existing agent chat. wa.me hands over to the WhatsApp app on phones
 * and to WhatsApp Web or Desktop on computers. "Hello" is a bare greeting, so
 * the agent does not file it as a complaint.
 */
export const WhatsAppFab: React.FC = () =>
  NUMBER ? (
    <a
      href={`https://wa.me/${NUMBER}?text=Hello`}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Report a problem on WhatsApp"
      title="Report a problem on WhatsApp"
      className="fixed right-4 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-40 flex h-14 w-14 items-center justify-center rounded-full bg-[#1F8F5F] text-white shadow-lg transition-transform hover:scale-105 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none"
    >
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 21l1.6-4.7A8.5 8.5 0 1 1 8 19.6L3 21z" />
        <path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-1 1c-1.2-.5-2-1.3-2.5-2.5l1-1-1-2L9 9.5z" />
      </svg>
    </a>
  ) : null;
