import { useQuery } from '@tanstack/react-query';
import { Link, Outlet, useNavigate } from '@tanstack/react-router';
import { Command } from 'cmdk';
import { Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { bearingName } from '@/lib/format';
import { Button } from './Button';
import { stageLabel } from './Status';
import styles from './Shell.module.css';

const ORIGINS: Record<string, string> = {
  pronostia: 'Public laboratory data, test bearings',
  synthetic: 'Generated sample signals',
};

export function Shell() {
  const [open, setOpen] = useState(false);
  const fleet = useQuery({ queryKey: ['fleet'], queryFn: api.fleet });
  const navigate = useNavigate();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  const go = (action: () => void) => {
    setOpen(false);
    action();
  };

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
          <Link to="/" activeOptions={{ exact: true }}>
            Fleet
          </Link>
          <Link to="/lab">Model lab</Link>
        </nav>
        <span className={styles.origin}>{ORIGINS[fleet.data?.origin ?? ''] ?? ''}</span>
        <Button
          aria-label="Find a bearing"
          onClick={() => {
            setOpen(true);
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
      <Command.Dialog
        open={open}
        onOpenChange={setOpen}
        label="Find a bearing or a page"
        overlayClassName={styles.overlay ?? ''}
        contentClassName={styles.palette ?? ''}
      >
        <Command.Input placeholder="Bearing or page…" />
        <Command.List>
          <Command.Empty>Nothing matches.</Command.Empty>
          <Command.Group heading="Bearings">
            {(fleet.data?.bearings ?? []).map((row) => (
              <Command.Item
                key={row.bearing_id}
                value={`${bearingName(row.bearing_id)} ${stageLabel(row.stage)}`}
                onSelect={() => {
                  go(() => void navigate({ to: '/bearings/$id', params: { id: row.bearing_id } }));
                }}
              >
                {bearingName(row.bearing_id)}
                <span className="muted">{stageLabel(row.stage)}</span>
              </Command.Item>
            ))}
          </Command.Group>
          <Command.Group heading="Pages">
            <Command.Item
              onSelect={() => {
                go(() => void navigate({ to: '/' }));
              }}
            >
              Fleet
            </Command.Item>
            <Command.Item
              onSelect={() => {
                go(() => void navigate({ to: '/lab' }));
              }}
            >
              Model lab
            </Command.Item>
          </Command.Group>
        </Command.List>
      </Command.Dialog>
    </>
  );
}
