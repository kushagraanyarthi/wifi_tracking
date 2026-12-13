import styles from './APTable.module.css';

function RssiBar({ rssi }) {
  // rssi typically -30 (strong) to -90 (weak)
  const pct = Math.max(0, Math.min(100, ((rssi + 90) / 60) * 100));
  const color = pct > 60 ? 'var(--green)' : pct > 30 ? 'var(--amber)' : 'var(--red)';
  return (
    <div className={styles.rssiWrap}>
      <div className={styles.rssiBar} style={{ width: `${pct}%`, background: color }} />
      <span style={{ color }}>{rssi} dBm</span>
    </div>
  );
}

export default function APTable({ aps = [] }) {
  return (
    <div className={styles.wrap}>
      <div className={styles.heading}>ACCESS_POINTS <span className={styles.count}>[{aps.length}]</span></div>
      {aps.length === 0 ? (
        <div className={styles.empty}>no signals detected</div>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>SSID</th>
              <th>BSSID</th>
              <th>RSSI</th>
              <th>CH</th>
              <th>GHz</th>
            </tr>
          </thead>
          <tbody>
            {aps.map((ap) => (
              <tr key={ap.bssid}>
                <td className={styles.ssid}>{ap.ssid || '<hidden>'}</td>
                <td className={styles.bssid}>{ap.bssid}</td>
                <td><RssiBar rssi={ap.rssi} /></td>
                <td>{ap.channel}</td>
                <td>{ap.freq}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
