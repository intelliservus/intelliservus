import { useCallback, useEffect, useState } from 'react';
import { useBeforeUnload, useLocation, useNavigate } from 'react-router';

export function useLeaveGuard(dirty: boolean) {
  const navigate = useNavigate();
  const location = useLocation();
  const [pendingHref, setPendingHref] = useState<string | null>(null);

  useBeforeUnload(
    useCallback(
      (event: BeforeUnloadEvent) => {
        if (dirty) {
          event.preventDefault();
          event.returnValue = '';
        }
      },
      [dirty],
    ),
  );

  useEffect(() => {
    if (!dirty) {
      return;
    }
    const handler = (event: MouseEvent) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) {
        return;
      }
      const target = event.target as Element | null;
      const anchor = target?.closest('a[href]') as HTMLAnchorElement | null;
      if (!anchor) {
        return;
      }
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin) {
        return;
      }
      if (url.pathname === location.pathname && url.search === location.search) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      setPendingHref(`${url.pathname}${url.search}${url.hash}`);
    };
    document.addEventListener('click', handler, true);
    return () => document.removeEventListener('click', handler, true);
  }, [dirty, location.pathname, location.search]);

  return {
    pendingHref,
    confirmLeave: () => {
      const href = pendingHref;
      setPendingHref(null);
      if (href) {
        navigate(href);
      }
    },
    cancelLeave: () => setPendingHref(null),
  };
}
