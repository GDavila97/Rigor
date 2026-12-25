import { ThemeToggle } from '../../features/toggle-theme';
import styles from './HomePage.module.css';

export function HomePage() {
  return (
    <main className={styles.page}>
      <h1 className={styles.name}>
        Rigor<span className={styles.stop}>.</span>
      </h1>
      <ThemeToggle />
    </main>
  );
}
