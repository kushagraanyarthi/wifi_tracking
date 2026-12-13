import { useEffect, useRef } from 'react';
import styles from './LogFeed.module.css';

function fmt(ts) {
  return new Date(ts * 1000).toISOString().slice(11, 23);
}

export default function LogFeed({ logs = [] }) {
  const bottomRef = useRef(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs.length]);

  return (
    <div className={styles.wrap}>
      <div className={styles.heading}>SYS_LOG</div>
      <div className={styles.feed}>
        {logs.length === 0 && (
          <div className={styles.empty}>awaiting events…</div>
        )}
        {logs.map((entry, i) => {
          const isErr  = entry.msg.includes('ERROR');
          const isPerson = entry.msg.includes('PERSON');
          const cls = isErr ? styles.err : isPerson ? styles.person : styles.line;
          return (
            <div key={i} className={cls}>
              <span className={styles.ts}>[{fmt(entry.t)}]</span>
              <span>{entry.msg}</span>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
