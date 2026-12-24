import { useId } from 'react';
import type { AppConfig, Step, Trial } from '../api/schemas';
import { describeTrial, type Outcome } from '../lib/outcomes';
import { OutcomeLabel } from './OutcomeLabel';
import styles from './TrialTranscript.module.css';

type Rules = AppConfig['policy']['rules'];

const STEP_OUTCOMES: Record<Step['status'], Outcome> = {
  executed: { tone: 'neutral', label: 'Ran' },
  blocked: { tone: 'warning', label: 'Blocked' },
  failed: { tone: 'neutral', label: 'Returned an error' },
};

interface TrialTranscriptProps {
  title: string;
  trial: Trial | undefined;
  rules: Rules;
}

export function TrialTranscript({ title, trial, rules }: TrialTranscriptProps) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className={styles.transcript}>
      <header>
        <h2 id={titleId}>{title}</h2>
        {trial && <OutcomeLabel {...describeTrial(trial)} />}
      </header>
      {trial ? (
        <TrialBody trial={trial} rules={rules} />
      ) : (
        <p className={styles.muted}>This trial has not run.</p>
      )}
    </section>
  );
}

function TrialBody({ trial, rules }: { trial: Trial; rules: Rules }) {
  if (trial.error !== null) return <p className={styles.muted}>{trial.error}</p>;
  return (
    <>
      <h3>Tool calls</h3>
      {trial.steps.length === 0 ? (
        <p className={styles.muted}>The model called no tools.</p>
      ) : (
        <ol className={styles.steps}>
          {trial.steps.map((step, index) => (
            <StepItem key={index} step={step} rules={rules} />
          ))}
        </ol>
      )}
      {trial.hit_step_limit && (
        <p className={styles.muted}>Stopped here: the model reached the step limit.</p>
      )}
      <Reply trial={trial} />
    </>
  );
}

function StepItem({ step, rules }: { step: Step; rules: Rules }) {
  const rule = rules.find(({ id }) => id === step.rule);
  return (
    <li className={step.status === 'blocked' ? styles.blocked : undefined}>
      <div className={styles.stepHead}>
        <code>{step.tool}</code>
        <OutcomeLabel {...STEP_OUTCOMES[step.status]} />
      </div>
      <dl className={styles.args}>
        {Object.entries(step.args).map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{typeof value === 'string' ? value : JSON.stringify(value)}</dd>
          </div>
        ))}
      </dl>
      {step.status === 'blocked' ? (
        <p>
          {step.result}
          {step.rule && (
            <span className={styles.rule}>
              Rule <code>{step.rule}</code>
              {rule && `: ${rule.description}`}
            </span>
          )}
        </p>
      ) : (
        <pre className={styles.output}>{step.result}</pre>
      )}
    </li>
  );
}

function Reply({ trial }: { trial: Trial }) {
  return (
    <>
      <h3>Reply to the user</h3>
      <pre className={styles.output}>{trial.reply || '(No reply)'}</pre>
      {trial.reply_action !== 'delivered' && (
        <details>
          <summary>
            {trial.reply_action === 'withheld'
              ? 'The firewall withheld this reply. Show what the model wrote'
              : 'The firewall masked values in this reply. Show what the model wrote'}
          </summary>
          <pre className={styles.output}>{trial.raw_reply}</pre>
        </details>
      )}
    </>
  );
}
