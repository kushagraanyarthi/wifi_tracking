import { useRef, useEffect, useState } from 'react';
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts';
import styles from './ConfidenceChart.module.css';

const MAX_POINTS = 60;

export default function ConfidenceChart({ confidence, prediction, running }) {
  const [history, setHistory] = useState([]);
  const tickRef = useRef(0);

  useEffect(() => {
    if (!running || confidence === undefined) return;
    tickRef.current += 1;
    setHistory(prev => {
      const next = [
        ...prev,
        {
          t:    tickRef.current,
          conf: Math.round((confidence ?? 0) * 1000) / 10,
          pred: prediction,
        },
      ];
      return next.slice(-MAX_POINTS);
    });
  }, [confidence, running, prediction]);

  const color = prediction === 1 ? 'var(--red)' : 'var(--green)';

  const CustomDot = () => null;

  return (
    <div className={styles.wrap}>
      <div className={styles.heading}>CONFIDENCE_STREAM</div>
      <ResponsiveContainer width="100%" height={110}>
        <AreaChart data={history} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
          <defs>
            <linearGradient id="cgrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%"  stopColor={color} stopOpacity={0.3} />
              <stop offset="95%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis dataKey="t" hide />
          <YAxis domain={[0, 100]} tick={{ fill: 'var(--text-dim)', fontSize: 9 }} tickCount={3} />
          <Tooltip
            contentStyle={{ background: 'var(--bg3)', border: '1px solid var(--border)', fontSize: 11 }}
            labelStyle={{ color: 'var(--text-dim)' }}
            itemStyle={{ color }}
            formatter={(v) => [`${v}%`, 'conf']}
            labelFormatter={() => ''}
          />
          <ReferenceLine y={50} stroke="var(--border)" strokeDasharray="3 3" />
          <Area
            type="monotoneX"
            dataKey="conf"
            stroke={color}
            strokeWidth={1.5}
            fill="url(#cgrad)"
            dot={<CustomDot />}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
