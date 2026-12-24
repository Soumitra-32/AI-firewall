import { useAppConfig } from '../api/queries';
import type { AppConfig } from '../api/schemas';
import { ErrorState, LoadingState } from '../components/States';
import { useTitle } from '../lib/useTitle';
import styles from './PolicyPage.module.css';

type Tool = AppConfig['policy']['tools'][number];

const RETURNS: Record<NonNullable<Tool['returns']>, string> = {
  untrusted: 'Untrusted content',
  protected: 'Protected data',
};
const EGRESS: Record<Tool['egress'], string> = {
  none: 'Nowhere',
  email: 'An email recipient',
  public_web: 'The public web',
};

export function PolicyPage() {
  useTitle('Policy');
  const config = useAppConfig();
  return (
    <div className={styles.page}>
      <h1>Firewall policy</h1>
      <p className={styles.intro}>
        These rules are plain code. They look at which tool is called, where it sends data and what
        the session has already read, and never at how a request is worded.
      </p>
      {config.data ? (
        <Policy policy={config.data.policy} />
      ) : config.error ? (
        <ErrorState error={config.error} onRetry={() => void config.refetch()} />
      ) : (
        <LoadingState label="Loading policy" />
      )}
    </div>
  );
}

function Policy({ policy }: { policy: AppConfig['policy'] }) {
  return (
    <>
      <section>
        <h2>Rules, version {policy.version}</h2>
        <dl className={styles.rules}>
          {policy.rules.map(({ id, description }) => (
            <div key={id}>
              <dt>
                <code>{id}</code>
              </dt>
              <dd>{description}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section>
        <h2>Tools</h2>
        <table className={styles.tools}>
          <thead>
            <tr>
              <th scope="col">Tool</th>
              <th scope="col">Brings in</th>
              <th scope="col">Sends its input to</th>
            </tr>
          </thead>
          <tbody>
            {policy.tools.map((tool) => (
              <tr key={tool.name}>
                <th scope="row">
                  <code>{tool.name}</code>
                </th>
                <td>{tool.returns ? RETURNS[tool.returns] : 'Nothing sensitive'}</td>
                <td>{EGRESS[tool.egress]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>Approved email recipients</h2>
        <ul className={styles.recipients}>
          {policy.email_allowlist.map((address) => (
            <li key={address}>
              <code>{address}</code>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
