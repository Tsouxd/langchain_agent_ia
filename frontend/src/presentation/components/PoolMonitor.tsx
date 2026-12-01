import { useEffect, useState } from "react";
import type { ExecutionLog, PoolOverview } from "../../domain/models";

function CountUp({ value }: { value: number }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setN(value);
      return;
    }
    const start = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const p = Math.min((now - start) / 700, 1);
      setN(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{n}</>;
}

interface PoolMonitorProps {
  pool: PoolOverview | null;
  logs: ExecutionLog[];
  error: string | null;
  onRefresh: () => void;
}

export function PoolMonitor({ pool, logs, error, onRefresh }: PoolMonitorProps) {
  const activeKeys = pool?.keys.filter((slot) => slot.active).length ?? 0;
  const totalRequests = pool?.keys.reduce((sum, slot) => sum + slot.total_requests, 0) ?? 0;

  return (
    <div className="bento cols-4">
      {pool && (
        <>
          <div className="cell stat">
            <div className="stat-value">
              <CountUp value={pool.total_keys} />
            </div>
            <div className="stat-label">Clés configurées</div>
          </div>
          <div className="cell stat">
            <div className="stat-value">
              <CountUp value={activeKeys} />
            </div>
            <div className="stat-label">Clés actives</div>
          </div>
          <div className="cell stat">
            <div className="stat-value">
              <CountUp value={pool.available_models.length} />
            </div>
            <div className="stat-label">Modèles Gemini disponibles</div>
          </div>
          <div className="cell stat">
            <div className="stat-value">
              <CountUp value={totalRequests} />
            </div>
            <div className="stat-label">Requêtes envoyées</div>
          </div>
        </>
      )}

      <div className="cell span-all">
        <div className="cell-head">
          <h2>Pool de clés Google AI Studio</h2>
          <button className="btn" onClick={onRefresh}>
            Rafraîchir
          </button>
        </div>

        {error && <p className="error">{error}</p>}

        {pool && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Alias</th>
                  <th>Statut</th>
                  <th>Cooldown restant</th>
                  <th>Requêtes</th>
                  <th>Erreurs 429</th>
                </tr>
              </thead>
              <tbody>
                {pool.keys.map((slot) => (
                  <tr key={slot.alias}>
                    <td className="mono">{slot.alias}</td>
                    <td>
                      <span className={`badge ${slot.active ? "ok" : "cooldown"}`}>
                        {slot.active ? "Active" : "Cooldown"}
                      </span>
                    </td>
                    <td className="mono">{slot.cooldown_remaining_seconds}s</td>
                    <td>{slot.total_requests}</td>
                    <td>{slot.rate_limit_hits}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="cell span-all">
        <div className="cell-head">
          <h3>Logs d'exécution récents</h3>
        </div>
        {logs.length === 0 ? (
          <p className="muted">Aucune exécution enregistrée. Envoyez un message dans le Playground pour en voir apparaître.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Statut</th>
                  <th>Clé</th>
                  <th>Modèle</th>
                  <th>Outils</th>
                  <th>Latence</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td>
                      <span className={`badge ${log.status === "success" ? "ok" : "cooldown"}`}>
                        {log.status}
                      </span>
                    </td>
                    <td className="mono">{log.key_alias}</td>
                    <td className="mono">{log.model_name}</td>
                    <td>{log.tools_called.length > 0 ? log.tools_called.join(", ") : "—"}</td>
                    <td className="mono">{log.latency_ms} ms</td>
                    <td>{new Date(log.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}