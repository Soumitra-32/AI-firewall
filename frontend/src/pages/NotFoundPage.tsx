import { Link } from 'react-router';
import { EmptyState } from '../components/States';
import { useTitle } from '../lib/useTitle';

export function NotFoundPage() {
  useTitle('Page not found');
  return (
    <EmptyState title="This page does not exist">
      <p>The link may be old, or the address may have a typo.</p>
      <Link to="/">Go to all runs</Link>
    </EmptyState>
  );
}
