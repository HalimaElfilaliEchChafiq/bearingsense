import type { ButtonHTMLAttributes, ReactNode } from 'react';
import styles from './ui.module.css';

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  kind?: 'default' | 'primary';
}

export function Button({ children, kind = 'default', ...rest }: Props) {
  return (
    <button type="button" className={styles.button} data-kind={kind} {...rest}>
      {children}
    </button>
  );
}

interface IconProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  children: ReactNode;
}

export function IconButton({ label, children, ...rest }: IconProps) {
  return (
    <button
      type="button"
      className={styles.button}
      data-kind="icon"
      aria-label={label}
      title={label}
      {...rest}
    >
      {children}
    </button>
  );
}

/** The main action of its panel, as a link. */
export function ButtonLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className={styles.button} data-kind="primary" href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}
