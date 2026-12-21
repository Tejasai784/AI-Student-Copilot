import { RefObject, useLayoutEffect } from 'react';
import gsap from 'gsap';

/**
 * Coordinates restrained, GPU-composited GSAP entrance choreography for bento dashboards
 * and analytics views while honoring `prefers-reduced-motion` and cleaning up cleanly.
 */
export function useGsapReveal(
  containerRef: RefObject<HTMLElement | null>,
  deps: readonly unknown[] = []
): void {
  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced) return;

    const ctx = gsap.context(() => {
      const heroTargets = gsap.utils.toArray<HTMLElement>('[data-gsap="hero"]');
      if (heroTargets.length > 0) {
        gsap.fromTo(
          heroTargets,
          { opacity: 0, y: 14 },
          {
            opacity: 1,
            y: 0,
            duration: 0.45,
            ease: 'power3.out',
            clearProps: 'transform,opacity',
          }
        );
      }

      const revealTargets = gsap.utils.toArray<HTMLElement>('[data-gsap="reveal"]');
      if (revealTargets.length > 0) {
        gsap.fromTo(
          revealTargets,
          { opacity: 0, y: 16, scale: 0.985 },
          {
            opacity: 1,
            y: 0,
            scale: 1,
            duration: 0.5,
            stagger: 0.055,
            ease: 'power3.out',
            clearProps: 'transform,opacity',
          }
        );
      }
    }, el);

    return () => {
      ctx.revert();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
