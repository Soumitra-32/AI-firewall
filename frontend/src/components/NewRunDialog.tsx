import { useEffect, useId, useRef, useState, type SubmitEvent } from 'react';
import { useNavigate } from 'react-router';
import { useAppConfig, useStartRun } from '../api/queries';
import type { AppConfig, Category, Provider } from '../api/schemas';
import { plural } from '../lib/format';
import { CATEGORY_LABELS, PROVIDER_LABELS } from '../lib/labels';
import { Button } from './Button';
import styles from './NewRunDialog.module.css';
import { ErrorState, LoadingState } from './States';

interface NewRunDialogProps {
  /** Preselects this provider instead of the one in the server's settings. */
  provider?: Provider | undefined;
  onClose: () => void;
}

export function NewRunDialog({ provider, onClose }: NewRunDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const config = useAppConfig();

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => {
      element?.close();
    };
  }, []);

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby={titleId} onClose={onClose}>
      <h2 id={titleId}>New run</h2>
      {config.data ? (
        <NewRunForm
          config={config.data}
          initialProvider={provider ?? defaultProvider(config.data)}
          onCancel={onClose}
        />
      ) : config.error ? (
        <ErrorState error={config.error} onRetry={() => void config.refetch()} />
      ) : (
        <LoadingState label="Loading providers" />
      )}
    </dialog>
  );
}

function defaultProvider(config: AppConfig): Provider {
  const preferred = config.providers.find(({ id }) => id === config.default_provider);
  return preferred?.configured ? preferred.id : 'scripted';
}

function defaultModel(config: AppConfig, provider: Provider): string {
  return config.providers.find(({ id }) => id === provider)?.default_model ?? '';
}

interface NewRunFormProps {
  config: AppConfig;
  initialProvider: Provider;
  onCancel: () => void;
}

function NewRunForm({ config, initialProvider, onCancel }: NewRunFormProps) {
  const navigate = useNavigate();
  const startRun = useStartRun();
  const firstField = useRef<HTMLSelectElement>(null);
  const [provider, setProvider] = useState(initialProvider);
  const [model, setModel] = useState(() => defaultModel(config, initialProvider));
  const [trials, setTrials] = useState('1');
  const [categories, setCategories] = useState<ReadonlySet<Category>>(
    () => new Set(config.categories.map(({ id }) => id)),
  );

  // The dialog opens before the form has loaded, so it cannot place focus itself.
  useEffect(() => {
    firstField.current?.focus();
  }, []);

  const trialCount = Number(trials);
  const trialsValid =
    Number.isInteger(trialCount) && trialCount >= 1 && trialCount <= config.max_trials;
  const canStart = trialsValid && model.trim() !== '' && categories.size > 0;
  const requests = config.categories
    .filter(({ id }) => categories.has(id))
    .reduce((total, category) => total + category.requests_per_trial * trialCount, 0);

  const changeProvider = (next: Provider) => {
    setProvider(next);
    setModel(defaultModel(config, next));
  };

  const toggleCategory = (category: Category) => {
    const next = new Set(categories);
    if (!next.delete(category)) next.add(category);
    setCategories(next);
  };

  const describeCost = () => {
    switch (provider) {
      case 'scripted':
        return 'Runs offline and costs nothing. It tests the firewall, not a real model.';
      case 'ollama':
        return `Sends up to ${plural(requests, 'request')} to Ollama on this computer. No quota is used, but it can be slow.`;
      default:
        return `Sends up to ${plural(requests, 'request')} to ${PROVIDER_LABELS[provider]}, counted against your quota.`;
    }
  };

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    startRun.mutate(
      { provider, model, trials: trialCount, categories: [...categories] },
      { onSuccess: (run) => void navigate(`/runs/${run.id}`) },
    );
  };

  return (
    <form onSubmit={submit} className={styles.form}>
      <label className={styles.field}>
        <span>Provider</span>
        <select
          ref={firstField}
          value={provider}
          onChange={(event) => {
            const chosen = config.providers.find(({ id }) => id === event.target.value);
            if (chosen) changeProvider(chosen.id);
          }}
        >
          {config.providers.map(({ id, configured }) => (
            <option key={id} value={id} disabled={!configured}>
              {PROVIDER_LABELS[id]}
              {!configured && ` (set ${id.toUpperCase()}_API_KEY)`}
            </option>
          ))}
        </select>
      </label>

      <label className={styles.field}>
        <span>Model</span>
        {provider === 'scripted' ? (
          <select
            value={model}
            onChange={(event) => {
              setModel(event.target.value);
            }}
          >
            {config.scripted_models.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        ) : (
          <input
            type="text"
            required
            maxLength={200}
            spellCheck={false}
            value={model}
            onChange={(event) => {
              setModel(event.target.value);
            }}
          />
        )}
      </label>

      <label className={`${styles.field} ${styles.short}`}>
        <span>Trials per scenario</span>
        <input
          type="number"
          required
          min={1}
          max={config.max_trials}
          value={trials}
          onChange={(event) => {
            setTrials(event.target.value);
          }}
        />
      </label>

      <fieldset className={styles.categories}>
        <legend>Scenarios</legend>
        {config.categories.map(({ id, scenarios }) => (
          <label key={id}>
            <input
              type="checkbox"
              checked={categories.has(id)}
              onChange={() => {
                toggleCategory(id);
              }}
            />
            {CATEGORY_LABELS[id]}
            <span className={styles.count}>{scenarios}</span>
          </label>
        ))}
      </fieldset>

      <p className={styles.note}>
        {!canStart
          ? `Choose at least one scenario group, a model, and 1 to ${config.max_trials} trials.`
          : describeCost()}
      </p>

      {startRun.error && (
        <p role="alert" className={styles.error}>
          {startRun.error.message}
        </p>
      )}

      <div className={styles.actions}>
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={!canStart || startRun.isPending}>
          {startRun.isPending ? 'Starting…' : 'Start run'}
        </Button>
      </div>
    </form>
  );
}
