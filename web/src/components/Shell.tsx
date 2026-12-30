import { useQuery } from '@tanstack/react-query';
import { Link, Outlet } from '@tanstack/react-router';
import { Search } from 'lucide-react';
import { lazy, Suspense, useEffect, useState } from 'react';
import { fleetQuery } from '@/lib/queries';
import { Button } from './Button';
import styles from './Shell.module.css';

// Loaded on the first use: most visits never open it.
const Palette = lazy(() => import('./Palette'));

const ORIGINS: Record<string, string> = {
  pronostia: 'Public laboratory data, test bearings',
  synthetic: 'Generated sample signals',
};

export function Shell() {
  const [open, setOpen] = useState(false);
  const [asked, setAsked] = useState(false);
  const toggle = (next: boolean) => {
    setOpen(next);
    setAsked(true);
  };
  const fleet = useQuery(fleetQuery);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        setOpen((value) => !value);
        setAsked(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <>
      <a className={styles.skip} href="#main">
        Skip to the content
      </a>
      <header className={styles.bar}>
        <Link to="/" className={styles.brand}>
          <svg viewBox="0 0 32 20" width="32" height="20" aria-hidden>
            <path
              d="M1 10h7l2-3 2 7 3-12 3 16 2-8h11"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          </svg>
          BearingSense
        </Link>
        <nav aria-label="Main">
          <Link to="/" activeOptions={{ exact: true, includeSearch: false }}>
            Fleet
          </Link>
          <Link to="/lab">Model lab</Link>
        </nav>
        <span className={styles.origin}>{ORIGINS[fleet.data?.origin ?? ''] ?? ''}</span>
        <Button
          aria-label="Find a bearing"
          onClick={() => {
            toggle(true);
          }}
        >
          <Search size={15} aria-hidden />
          <span className={styles.find}>Find a bearing</span>
          <kbd className={styles.key}>Ctrl K</kbd>
        </Button>
      </header>
      <main id="main" tabIndex={-1} className={styles.main}>
        <Outlet />
      </main>
      {asked && (
        <Suspense>
          <Palette open={open} onOpenChange={toggle} />
        </Suspense>
      )}
    </>
  );
}
