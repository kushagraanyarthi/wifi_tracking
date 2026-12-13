import { useState } from 'react';
import { Play, Square, Database, Brain } from 'lucide-react';
import styles from './ControlPanel.module.css';

export default function ControlPanel({ state, post }) {
  const running       = state?.running        ?? false;
  const trainStatus   = state?.train_status   ?? 'idle';
  const trainMsg      = state?.train_msg      ?? '';
  const collectStatus = state?.collect_status ?? 'idle';
  const collectMsg    = state?.collect_msg    ?? '';
  const collectPct    = state?.collect_progress ?? 0;

  const [simMode,     setSimMode]     = useState(false);
  const [simPerson,   setSimPerson]   = useState(false);
  const [smoothing,   setSmoothing]   = useState(3);
  const [modelType,   setModelType]   = useState('rf');
  const [colLabel,    setColLabel]    = useState(0);
  const [colDuration, setColDuration] = useState(30);
  const [colSim,      setColSim]      = useState(false);

  const startMonitor = () =>
    post('/monitor/start', { use_simulator: simMode, sim_person: simPerson, smoothing });

  const stopMonitor  = () => post('/monitor/stop');
  const startTrain   = () => post('/train', { model_type: modelType });
  const startCollect = () =>
    post('/collect', { label: colLabel, duration: colDuration, use_simulator: colSim });

  const training   = trainStatus   === 'running';
  const collecting = collectStatus === 'running';

  return (
    <div className={styles.wrap}>

      {/* ── Monitor controls ── */}
      <section className={styles.section}>
        <div className={styles.sectionHead}>
          <Play size={11} /> MONITOR_CONTROL
        </div>

        <div className={styles.row}>
          <label className={styles.label}>MODE</label>
          <label className={styles.check}>
            <input type="checkbox" checked={simMode} onChange={e => setSimMode(e.target.checked)} />
            SIMULATOR
          </label>
          {simMode && (
            <label className={styles.check}>
              <input type="checkbox" checked={simPerson} onChange={e => setSimPerson(e.target.checked)} />
              INJECT_PERSON
            </label>
          )}
        </div>

        <div className={styles.row}>
          <label className={styles.label}>SMOOTH</label>
          <input
            type="number" min={1} max={10} value={smoothing}
            onChange={e => setSmoothing(Number(e.target.value))}
          />
          <span className={styles.hint}>votes</span>
        </div>

        <div className={styles.btnRow}>
          <button
            onClick={startMonitor}
            disabled={running}
            className={running ? 'active' : ''}
          >
            <Play size={10} /> START
          </button>
          <button
            onClick={stopMonitor}
            disabled={!running}
            className="danger"
          >
            <Square size={10} /> STOP
          </button>
        </div>
      </section>

      {/* ── Training ── */}
      <section className={styles.section}>
        <div className={styles.sectionHead}>
          <Brain size={11} /> TRAIN_MODEL
        </div>

        <div className={styles.row}>
          <label className={styles.label}>ALGO</label>
          <select value={modelType} onChange={e => setModelType(e.target.value)}>
            <option value="rf">RandomForest</option>
            <option value="gb">GradientBoost</option>
            <option value="svm">SVM</option>
          </select>
        </div>

        <div className={styles.btnRow}>
          <button onClick={startTrain} disabled={training} className="amber">
            <Brain size={10} /> {training ? 'TRAINING…' : 'TRAIN'}
          </button>
        </div>

        {trainMsg && (
          <div className={`${styles.statusMsg} ${trainStatus === 'error' ? styles.errMsg : trainStatus === 'done' ? styles.okMsg : ''}`}>
            {trainMsg}
          </div>
        )}
      </section>

      {/* ── Collection ── */}
      <section className={styles.section}>
        <div className={styles.sectionHead}>
          <Database size={11} /> COLLECT_DATA
        </div>

        <div className={styles.row}>
          <label className={styles.label}>LABEL</label>
          <select value={colLabel} onChange={e => setColLabel(Number(e.target.value))}>
            <option value={0}>NO_PERSON</option>
            <option value={1}>PERSON_PRESENT</option>
          </select>
        </div>

        <div className={styles.row}>
          <label className={styles.label}>DUR</label>
          <input
            type="number" min={5} max={300} value={colDuration}
            onChange={e => setColDuration(Number(e.target.value))}
          />
          <span className={styles.hint}>sec</span>
        </div>

        <div className={styles.row}>
          <label className={styles.label}>SIM</label>
          <label className={styles.check}>
            <input type="checkbox" checked={colSim} onChange={e => setColSim(e.target.checked)} />
            USE_SIMULATOR
          </label>
        </div>

        {collecting && (
          <div className={styles.progressWrap}>
            <div className={styles.progressBar} style={{ width: `${collectPct}%` }} />
            <span className={styles.progressPct}>{collectPct}%</span>
          </div>
        )}

        <div className={styles.btnRow}>
          <button onClick={startCollect} disabled={collecting}>
            <Database size={10} /> {collecting ? 'RECORDING…' : 'RECORD'}
          </button>
        </div>

        {collectMsg && (
          <div className={`${styles.statusMsg} ${collectStatus === 'error' ? styles.errMsg : collectStatus === 'done' ? styles.okMsg : ''}`}>
            {collectMsg}
          </div>
        )}
      </section>
    </div>
  );
}
