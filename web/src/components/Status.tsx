import { CircleCheck, OctagonAlert, TriangleAlert } from 'lucide-react';
import type { Stage } from '@/lib/api';
import styles from './ui.module.css';

const STAGES = {
  healthy: { label: 'No wear seen', Icon: CircleCheck },
  degrading: { label: 'Wearing', Icon: TriangleAlert },
  critical: { label: 'Plan now', Icon: OctagonAlert },
} as const;

export const stageLabel = (stage: Stage): string => STAGES[stage].label;

export function Status({ stage }: { stage: Stage }) {
  const { label, Icon } = STAGES[stage];
  return (
    <span className={styles.status} data-stage={stage}>
      <Icon size={14} strokeWidth={2} aria-hidden />
      {label}
    </span>
  );
}
