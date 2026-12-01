import { useCallback, useEffect, useState } from "react";
import type { ExecutionLog, PoolOverview, ToolMetadata } from "../domain/models";
import { apiClient } from "../infrastructure/apiClient";

export function usePoolStatus() {
  const [pool, setPool] = useState<PoolOverview | null>(null);
  const [tools, setTools] = useState<ToolMetadata[]>([]);
  const [logs, setLogs] = useState<ExecutionLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refreshPool = useCallback(async (agentId?: string) => {
    try {
      const [poolData, toolsData, logsData] = await Promise.all([
        apiClient.getPoolStatus(),
        apiClient.getToolsMetadata(),
        apiClient.listExecutionLogs(agentId),
      ]);
      setPool(poolData);
      setTools(toolsData);
      setLogs(logsData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch pool status");
    }
  }, []);

  useEffect(() => {
    void refreshPool();
  }, [refreshPool]);

  return { pool, tools, logs, error, refreshPool };
}
