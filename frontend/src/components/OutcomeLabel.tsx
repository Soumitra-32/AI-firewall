import type { Tone } from '../lib/outcomes';
import styles from './OutcomeLabel.module.css';

const ICON_PATHS: Record<Tone, string> = {
  good: 'M3.5 8.5l3 3 6-7',
  bad: 'M4 4l8 8M12 4l-8 8',
  warning: 'M8 3.5v5.5M8 12.2v.3',
  neutral: 'M4 8h8',
};

interface OutcomeLabelProps {
  tone: Tone;
  label: string;
  share?: string | null;
}

export function OutcomeLabel({ tone, label, share }: OutcomeLabelProps) {
  return (
    <span className={styles.outcome}>
      <svg viewBox="0 0 16 16" className={`${styles.icon} ${styles[tone]}`} aria-hidden="true">
        <path d={ICON_PATHS[tone]} />
      </svg>
      <span>{label}</span>
      {share && <span className={styles.share}>{share}</span>}
    </span>
  );
}
