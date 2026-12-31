import React, { useEffect, useState } from 'react';

function getInitials(name: string): string {
  const parts = (name || '')
    .replace(/[^a-zA-Z0-9\s]/g, '')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

function toProxiedUrl(src?: string | null): string | null {
  if (!src) return null;
  if (src.startsWith('/api/media/proxy')) return src;
  if (src.startsWith('http://') || src.startsWith('https://')) {
    return `/api/media/proxy?url=${encodeURIComponent(src)}`;
  }
  return src;
}

export const TeamLogo: React.FC<{
  src?: string | null;
  name: string;
  size?: number;
  className?: string;
}> = ({ src, name, size = 22, className = '' }) => {
  const [failed, setFailed] = useState(false);
  const resolved = toProxiedUrl(src);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!resolved || failed) {
    return (
      <span
        style={{ width: size, height: size, fontSize: Math.max(8, Math.round(size * 0.36)) }}
        className={`inline-flex items-center justify-center rounded-md bg-[#0F171E] border border-[#2A3A4A] text-[#5EEAD4] font-bold shrink-0 select-none ${className}`}
        title={name}
      >
        {getInitials(name)}
      </span>
    );
  }

  return (
    <img
      src={resolved}
      alt={name}
      width={size}
      height={size}
      loading="lazy"
      onError={() => setFailed(true)}
      style={{ width: size, height: size }}
      className={`object-contain shrink-0 select-none drop-shadow-sm ${className}`}
    />
  );
};

export const PlayerAvatar: React.FC<{
  src?: string | null;
  name: string;
  size?: number;
}> = ({ src, name, size = 40 }) => {
  const [failed, setFailed] = useState(false);
  const resolved = toProxiedUrl(src);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!resolved || failed) {
    return (
      <div
        style={{ width: size, height: size, fontSize: Math.max(10, Math.round(size * 0.34)) }}
        className="rounded-full bg-[#0F171E] border border-[#2E4052] flex items-center justify-center text-[#5EEAD4] font-bold shrink-0 select-none"
        title={name}
      >
        {getInitials(name)}
      </div>
    );
  }

  return (
    <img
      src={resolved}
      alt={name}
      width={size}
      height={size}
      loading="lazy"
      onError={() => setFailed(true)}
      style={{ width: size, height: size }}
      className="rounded-full object-cover object-top bg-[#0F171E] border border-[#2E4052] shrink-0"
    />
  );
};
