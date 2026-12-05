/** Anand Film Production: mark + wordmark. The same mark is served as app/icon.svg. */

export const BRAND_NAME = "Anand Film Production";
export const BRAND_SHORT = "anand-film-production";

export function BrandMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" fill="none" aria-hidden="true" className={className}>
      <defs>
        <linearGradient id="afp-g" x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FF8A5B" />
          <stop offset="0.55" stopColor="#FE6E58" />
          <stop offset="1" stopColor="#E0426A" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#afp-g)" />
      <path d="M32 13 L49 51 H41.2 L32 29.6 L22.8 51 H15 Z" fill="#fff" />
      <path d="M28.5 38.5 L37.5 43.5 L28.5 48.5 Z" fill="#fff" />
      <rect x="9" y="8" width="3" height="3" rx="1" fill="#fff" fillOpacity="0.55" />
      <rect x="52" y="8" width="3" height="3" rx="1" fill="#fff" fillOpacity="0.55" />
      <rect x="9" y="53" width="3" height="3" rx="1" fill="#fff" fillOpacity="0.55" />
      <rect x="52" y="53" width="3" height="3" rx="1" fill="#fff" fillOpacity="0.55" />
    </svg>
  );
}

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2.5 min-w-0">
      <BrandMark className="h-9 w-9 shrink-0 drop-shadow-[0_6px_14px_rgba(254,110,88,0.35)]" />
      {compact ? null : (
        <span className="min-w-0 leading-none">
          <span className="block font-bricolage text-[15px] font-bold tracking-tight text-foreground truncate">
            Anand <span className="text-[#fe6e58]">Film</span>
          </span>
          <span className="block mt-1 text-[10px] font-medium uppercase tracking-[0.22em] text-muted-foreground">
            Production
          </span>
        </span>
      )}
    </span>
  );
}
