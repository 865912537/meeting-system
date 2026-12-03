declare module 'next/link' {
  import type { AnchorHTMLAttributes, ReactNode } from 'react';
  const Link: React.ForwardRefExoticComponent<AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children?: ReactNode; prefetch?: boolean }>;
  export default Link;
}
declare module 'next/image' {
  import type { ImgHTMLAttributes } from 'react';
  const Image: React.ForwardRefExoticComponent<ImgHTMLAttributes<HTMLImageElement> & { src: string | { src: string }; alt: string; width?: number | string; height?: number | string; fill?: boolean; priority?: boolean; unoptimized?: boolean }>;
  export default Image;
}
declare module 'next/navigation' {
  export function useRouter(): { push: (url: string) => void; replace: (url: string) => void; back: () => void; refresh: () => void; prefetch: (url: string) => void };
  export function usePathname(): string;
  export function useSearchParams(): URLSearchParams;
}
