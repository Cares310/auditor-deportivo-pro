import React from 'react';

interface MaxivDeveloperCreditProps {
  variant?: 'light' | 'dark';
}

export const MaxivDeveloperCredit: React.FC<MaxivDeveloperCreditProps> = ({
  variant = 'light',
}) => {
  const isDark = variant === 'dark';

  return (
    <div
      className={`inline-flex items-center gap-2.5 px-3.5 py-1.5 rounded-full border text-[11px] transition-colors ${
        isDark
          ? 'bg-white/[0.06] border-white/[0.12] text-slate-300'
          : 'bg-white border-slate-200/90 text-slate-600 shadow-2xs'
      }`}
    >
      <span className={isDark ? 'text-slate-400' : 'text-slate-500'}>
        Desarrollado por
      </span>

      <span className="inline-flex items-center gap-1.5 font-semibold tracking-tight">
        <svg
          width="18"
          height="18"
          viewBox="0 0 40 40"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
          className="shrink-0"
        >
          <rect
            x="1.5"
            y="1.5"
            width="37"
            height="37"
            rx="10.5"
            fill="#161618"
            stroke="#FFFFFF"
            strokeOpacity="0.2"
          />
          <path
            d="M9.6 28.4V11.6L20 19.2L30.4 11.6V28.4"
            stroke="#F5F5F7"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M14.3 20L20 28.2L25.7 20"
            stroke="#2997FF"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span className={isDark ? 'text-white' : 'text-[#1D1D1F]'}>
          Maxi<span className="text-[#0071E3]">V</span> Studio
        </span>
      </span>
    </div>
  );
};
