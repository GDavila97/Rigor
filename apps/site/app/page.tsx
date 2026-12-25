import styles from './page.module.css';

export default function Page() {
  return (
    <main className={styles.page}>
      <h1 className={styles.name}>
        Rigor<span className={styles.stop}>.</span>
      </h1>
      <p className={styles.subtitle}>Verificación transparente de citas</p>
    </main>
  );
}
