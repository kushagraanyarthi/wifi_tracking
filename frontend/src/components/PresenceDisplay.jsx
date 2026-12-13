import { useEffect, useRef, useState } from 'react';
import styles from './PresenceDisplay.module.css';

// Confidence bar using a real CSS width — no character overflow possible
function ConfBar({ value }) {
  const pct = Math.round((value ?? 0) * 100);
  const color = pct > 70 ? 'var(--green)' : pct > 40 ? 'var(--amber)' : 'var(--red)';
  return (
    <div className={styles.confRow}>
      <span className={styles.confLabel}>CONF</span>
      <div className={styles.confTrack}>
        <div
          className={styles.confFill}
          style={{ width: `${pct}%`, background: color, boxShadow: `0 0 6px ${color}` }}
        />
      </div>
      <span className={styles.confPct} style={{ color }}>{pct}%</span>
    </div>
  );
}

// Radar uses SVG-native animateTransform — works regardless of CSS module scoping
function RadarRing({ active, person }) {
  const sweepColor  = person ? 'var(--red)'   : 'var(--green)';
  const dotColor    = person ? 'var(--red)'   : 'var(--green)';
  const ringColor   = person ? '#3a0008'      : 'var(--green-dark)';
  const trailId     = person ? 'trailRed'     : 'trailGreen';

  return (
    <svg
      className={`${styles.radar} ${active ? styles.radarActive : ''}`}
      viewBox="0 0 200 200"
    >
      <defs>
        {/* fading trail gradient behind the sweep line */}
        <radialGradient id={trailId} cx="50%" cy="50%" r="50%">
          <stop offset="0%"   stopColor={sweepColor} stopOpacity="0.15" />
          <stop offset="100%" stopColor={sweepColor} stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* concentric rings */}
      {[80, 60, 40, 20].map(r => (
        <circle key={r} cx="100" cy="100" r={r}
          fill="none" stroke={ringColor} strokeWidth="1" />
      ))}

      {/* crosshairs */}
      <line x1="100" y1="10"  x2="100" y2="190" stroke={ringColor} strokeWidth="0.5" />
      <line x1="10"  y1="100" x2="190" y2="100" stroke={ringColor} strokeWidth="0.5" />

      {/* sweep line + animation — only shown when active */}
      {active && (
        <g>
          {/* rotating sweep line using SVG animateTransform (no CSS keyframe needed) */}
          <line
            x1="100" y1="100" x2="100" y2="20"
            stroke={sweepColor}
            strokeWidth="1.5"
            opacity="0.9"
          >
            <animateTransform
              attributeName="transform"
              type="rotate"
              from="0 100 100"
              to="360 100 100"
              dur="2s"
              repeatCount="indefinite"
            />
          </line>

          {/* faint fill that rotates with it for trail effect */}
          <path d="M100,100 L100,20 A80,80 0 0,1 180,100 Z" fill={`url(#${trailId})`} opacity="0.3">
            <animateTransform
              attributeName="transform"
              type="rotate"
              from="0 100 100"
              to="360 100 100"
              dur="2s"
              repeatCount="indefinite"
            />
          </path>
        </g>
      )}

      {/* centre dot */}
      <circle cx="100" cy="100" r="4"
        fill={active ? dotColor : 'var(--text-dim)'}
        style={active ? { filter: `drop-shadow(0 0 4px ${dotColor})` } : {}}
      />
    </svg>
  );
}

export default function PresenceDisplay({ state }) {
  const prediction = state?.prediction;
  const label      = state?.label      ?? '—';
  const confidence = state?.confidence ?? 0;
  const bufferFill = state?.buffer_fill ?? 0;
  const apCount    = state?.ap_count   ?? 0;
  const running    = state?.running    ?? false;

  const person    = prediction === 1;
  const buffering = running && bufferFill < 20;

  const [glitch, setGlitch] = useState(false);
  const prevPred = useRef(prediction);
  useEffect(() => {
    if (prevPred.current !== prediction && prediction !== null) {
      setGlitch(true);
      const t = setTimeout(() => setGlitch(false), 400);
      return () => clearTimeout(t);
    }
    prevPred.current = prediction;
  }, [prediction]);

  return (
    <div className={styles.wrap}>
      <RadarRing active={running && !buffering} person={person} />

      <div className={`${styles.status} ${glitch ? styles.glitch : ''}`}>
        {!running ? (
          <span className={styles.idle}>[ SYSTEM IDLE ]</span>
        ) : buffering ? (
          <span className={styles.buffering}>
            BUFFERING…<br />
            <small>{bufferFill} / 20 SCANS</small>
          </span>
        ) : person ? (
          <span className={styles.person}>
            ▲ INTRUSION DETECTED ▲<br />
            <small>HUMAN PRESENCE CONFIRMED</small>
          </span>
        ) : (
          <span className={styles.empty}>
            ◉ AREA CLEAR ◉<br />
            <small>NO PRESENCE DETECTED</small>
          </span>
        )}
      </div>

      {running && !buffering && (
        <div className={styles.meta}>
          <ConfBar value={confidence} />
          <div className={styles.stats}>
            <span>APs_VISIBLE <b>{apCount}</b></span>
            <span>LABEL <b>{label}</b></span>
          </div>
        </div>
      )}
    </div>
  );
}
