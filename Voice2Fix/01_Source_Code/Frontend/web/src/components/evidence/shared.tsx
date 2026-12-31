import React, { useEffect, useState } from 'react';
import { apiClient, API_BASE_URL } from '../../api/client';

export const label = (value: string) => value.charAt(0) + value.slice(1).toLowerCase().replace(/_/g, ' ');
export const inputClass = 'w-full rounded-md border border-line bg-surface p-2 text-sm text-ink';
export const buttonClass = 'rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium disabled:opacity-50';
export const cardClass = 'rounded-[12px] border border-line bg-surface p-4';

/** Evidence files are access controlled, so they are fetched with the sign-in token. */
export const AuthImage: React.FC<{ uri: string; alt: string; imgClassName?: string }> = ({
  uri,
  alt,
  imgClassName,
}) => {
  const [src, setSrc] = useState('');
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (/^https?:\/\//i.test(uri)) {
      setSrc(uri);
      return undefined;
    }
    let url = '';
    let live = true;
    const path = API_BASE_URL.endsWith('/api') ? uri.replace(/^\/api/, '') : uri;
    apiClient
      .get(path, { responseType: 'blob' })
      .then((res) => {
        if (!live) return;
        url = URL.createObjectURL(res.data as Blob);
        setSrc(url);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [uri]);

  if (failed) return <p className="text-sm text-block">Photo could not be loaded.</p>;
  if (!src) return <p className="text-sm opacity-70">Loading photo…</p>;
  return (
    <a href={src} target="_blank" rel="noreferrer">
      <img
        src={src}
        alt={alt}
        className={imgClassName ?? 'w-full rounded-md border border-line object-contain'}
      />
    </a>
  );
};

export const ErrorNote: React.FC<{ message: string }> = ({ message }) =>
  message ? <p role="alert" className="rounded-[8px] bg-block-bg p-3 text-sm text-block">{message}</p> : null;

export const Filters: React.FC<{
  options: ReadonlyArray<readonly [string, string]>;
  value: string;
  counts?: Record<string, number>;
  onChange: (value: string) => void;
}> = ({ options, value, counts, onChange }) => (
  <div className="flex flex-wrap gap-2" role="group" aria-label="Filter">
    {options.map(([key, text]) => (
      <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
        className={`${buttonClass} ${value === key ? 'border-blue-500 bg-blue-500/10' : ''}`}>
        {text} {counts ? <strong>{counts[key] ?? 0}</strong> : null}
      </button>
    ))}
  </div>
);
