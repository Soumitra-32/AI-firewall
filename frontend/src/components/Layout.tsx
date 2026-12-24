import { NavLink, Outlet } from 'react-router';
import styles from './Layout.module.css';

export function Layout() {
  return (
    <>
      <a href="#main" className={styles.skip}>
        Skip to content
      </a>
      <header className={styles.header}>
        <div className={styles.inner}>
          <span className={styles.name}>Firewall Lab</span>
          <nav aria-label="Main" className={styles.nav}>
            <NavLink to="/">Runs</NavLink>
            <NavLink to="/policy">Policy</NavLink>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className={styles.main}>
        <Outlet />
      </main>
    </>
  );
}
