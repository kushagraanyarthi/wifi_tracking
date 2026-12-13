import { Wifi, WifiOff } from 'lucide-react';
import styles from './Header.module.css';

export default function Header({ connected, running }) {
  const now = new Date().toISOString().replace('T', ' ').slice(0, 19);
  return (
    <header className={styles.header}>
      <div className={styles.left}>
        <span className={styles.title}>WIFI_PRESENCE_DETECTOR</span>
        <span className={styles.sub}>// neural-rf v1.0 — real-time channel analysis</span>
      </div>
      <div className={styles.right}>
        <span className={styles.clock}>{now} UTC</span>
        <span className={connected ? styles.online : styles.offline}>
          {connected
            ? <><Wifi size={12}/> LINK_UP</>
            : <><WifiOff size={12}/> NO_LINK</>}
        </span>
        <span className={running ? styles.running : styles.idle}>
          {running ? '● SCANNING' : '○ IDLE'}
        </span>
      </div>
    </header>
  );
}
