import type { TaskItem } from '../types';
import { PLATFORM_LABELS, STATUS_LABELS } from '../types';

const OAUTH_PLATFORMS = ['kktix', 'tixcraft'];

interface Props {
  task: TaskItem;
  onStart: (id: string) => void;
  onStop: (id: string) => void;
  onDelete: (id: string) => void;
  onOpenSite?: (id: string) => void;
}

const STATUS_COLORS: Record<string, string> = {
  idle: 'bg-gray-100 text-gray-600',
  running: 'bg-blue-100 text-blue-700',
  waiting: 'bg-yellow-100 text-yellow-700',
  success: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  stopped: 'bg-gray-200 text-gray-600',
};

const STATUS_DOT: Record<string, string> = {
  idle: 'bg-gray-400',
  running: 'bg-blue-500 animate-pulse',
  waiting: 'bg-yellow-500 animate-pulse',
  success: 'bg-green-500',
  failed: 'bg-red-500',
  stopped: 'bg-gray-400',
};

export default function TaskCard({ task, onStart, onStop, onDelete, onOpenSite }: Props) {
  const { config, state } = task;
  const id = config.id!;
  const isRunning = state.status === 'running' || state.status === 'waiting';

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-gray-200 p-5 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span className="px-2.5 py-1 bg-indigo-50 text-indigo-700 rounded-md text-xs font-semibold">
            {PLATFORM_LABELS[config.platform]}
          </span>
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium ${STATUS_COLORS[state.status]}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[state.status]}`} />
            {STATUS_LABELS[state.status] || state.status}
          </span>
        </div>
        <span className="text-xs text-gray-400 font-mono">#{id}</span>
      </div>

      {/* Scheduled */}
      {config.scheduled_at && state.status === 'idle' && (
        <p className="text-sm px-3 py-2 rounded-lg bg-amber-50 text-amber-800">
          點擊開始後登入，登入成功於 {new Date(config.scheduled_at).toLocaleString('zh-TW')} 自動轉導購票
        </p>
      )}

      {/* Info */}
      <div className="space-y-2">
        <p className="text-sm text-gray-600 truncate" title={config.event_url}>
          <span className="text-gray-400">URL: </span>{config.event_url}
        </p>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {config.scheduled_at && (
            <span className="text-gray-500">
              搶票時間: <span className="text-gray-800 font-medium">{new Date(config.scheduled_at).toLocaleString('zh-TW')}</span>
            </span>
          )}
          <span className="text-gray-500">
            票種: <span className="text-gray-800 font-medium">{config.ticket_keyword || '(自動選取)'}</span>
          </span>
          <span className="text-gray-500">
            票數: <span className="text-gray-800 font-medium">{config.quantity}</span>
          </span>
        </div>
      </div>

      {/* Status Message */}
      {state.message && (
        <p className={`text-sm px-3 py-2 rounded-lg ${
          state.status === 'success' ? 'bg-green-50 text-green-700' :
          state.status === 'failed' ? 'bg-red-50 text-red-700' :
          'bg-gray-50 text-gray-600'
        }`}>
          {state.message}
        </p>
      )}

      {/* Retry Info */}
      {(state.status === 'running' || state.status === 'waiting') && state.retry_count > 0 && (
        <div className="flex gap-4 text-xs text-gray-500">
          <span>重試: {state.retry_count}/{config.max_retry}</span>
          <span>驗證碼嘗試: {state.captcha_attempts}</span>
        </div>
      )}

      {/* Actions */}
      <div className="flex flex-wrap gap-2 pt-1">
        {!isRunning ? (
          <>
            {onOpenSite && OAUTH_PLATFORMS.includes(config.platform) && (
              <button
                onClick={() => onOpenSite(id)}
                className="py-2 px-4 bg-gray-100 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-200 transition-all"
                title="開啟登入頁，完成 Google/Facebook 登入後再點開始"
              >
                開啟網站
              </button>
            )}
            <button
              onClick={() => onStart(id)}
              className="flex-1 min-w-0 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition-all"
            >
              {config.scheduled_at ? '開始（登入後等待排程）' : '開始搶票'}
            </button>
            <button
              onClick={() => onDelete(id)}
              className="px-4 py-2 bg-red-50 text-red-600 rounded-lg text-sm font-medium hover:bg-red-100 transition-all"
            >
              刪除
            </button>
          </>
        ) : (
          <button
            onClick={() => onStop(id)}
            className="flex-1 py-2 bg-orange-500 text-white rounded-lg text-sm font-medium hover:bg-orange-600 transition-all"
          >
            停止
          </button>
        )}
      </div>
    </div>
  );
}
