import { useEffect, useState } from 'react';
import { useWifiSocket } from './hooks/useWifiSocket';
import Header          from './components/Header';
import PresenceDisplay from './components/PresenceDisplay';
import APTable         from './components/APTable';
import ConfidenceChart from './components/ConfidenceChart';
import LogFeed         from './components/LogFeed';
import ControlPanel    from './components/ControlPanel';
import styles          from './App.module.css';

export default function App() {
  const { state, connected, post } = useWifiSocket();
  const [tick, setTick] = useState(0);

  // Drive clock re-render every second for the header timestamp
  useEffect(() => {
    const id = setInterval(() => setTick(t => t + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const running = state?.running ?? false;
  const aps     = state?.aps     ?? [];
  const logs    = state?.logs    ?? [];

  return (
    <div className={styles.root}>
      <Header connected={connected} running={running} tick={tick} />

      <div className={styles.grid}>
        {/* left column */}
        <aside className={styles.left}>
          <PresenceDisplay state={state} />
          <ConfidenceChart
            confidence={state?.confidence}
            prediction={state?.prediction}
            running={running}
          />
        </aside>

        {/* centre column */}
        <main className={styles.centre}>
          <APTable aps={aps} />
          <LogFeed logs={logs} />
        </main>

        {/* right column */}
        <aside className={styles.right}>
          <ControlPanel state={state} post={post} />
        </aside>
      </div>

      {/* corner decorations */}
      <div className={styles.cornerTL} />
      <div className={styles.cornerBR} />
    </div>
  );
}
