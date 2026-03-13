import { useEffect, useRef } from 'react';
import type { LogEntry } from '../types';

interface Props {
  logs: LogEntry[];
}

const LEVEL_COLORS: Record<string, string> = {
  info: 'text-blue-600',
  warning: 'text-yellow-600',
  error: 'text-red-600',
  debug: 'text-gray-400',
};

const LEVEL_BG: Record<string, string> = {
  info: 'bg-blue-50',
  warning: 'bg-yellow-50',
  error: 'bg-red-50',
  debug: 'bg-gray-50',
};

export default function LogViewer({ logs }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [logs]);

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-gray-200 overflow-hidden">
      <div className="px-5 py-3 border-b border-gray-100 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-900">操作日誌</h3>
        <span className="text-xs text-gray-400">{logs.length} 筆紀錄</span>
      </div>
      <div
        ref={containerRef}
        className="h-80 overflow-y-auto p-3 space-y-1 font-mono text-xs"
      >
        {logs.length === 0 ? (
          <p className="text-center text-gray-400 py-8">尚無日誌</p>
        ) : (
          logs.map((log, i) => (
            <div
              key={i}
              className={`flex items-start gap-2 px-2.5 py-1.5 rounded-md ${LEVEL_BG[log.level] || 'bg-gray-50'}`}
            >
              <span className="text-gray-400 shrink-0 w-16">
                {new Date(log.timestamp).toLocaleTimeString('zh-TW')}
              </span>
              <span className={`shrink-0 w-12 font-semibold uppercase ${LEVEL_COLORS[log.level] || 'text-gray-500'}`}>
                {log.level}
              </span>
              <span className="text-gray-700 break-all">{log.message}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
