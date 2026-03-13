import { useState } from 'react';
import type { TaskConfig, PlatformType } from '../types';
import { PLATFORM_LABELS } from '../types';

const ACCOUNT_PLACEHOLDERS: Record<PlatformType, string> = {
  kktix: 'Email',
  kham: '帳號',
  tixcraft: 'Email',
  ticketplus: '手機號碼 (例: 0912345678)',
};

interface Props {
  onSubmit: (config: TaskConfig) => void;
}

const DEFAULT_CONFIG: TaskConfig = {
  platform: 'tixcraft',
  event_url: '',
  ticket_keyword: '',
  quantity: 1,
  account: { platform: 'tixcraft', username: '', password: '' },
  auto_retry: true,
  max_retry: 100,
  retry_interval: 0.5,
  scheduled_at: null,
};

export default function TaskForm({ onSubmit }: Props) {
  const [config, setConfig] = useState<TaskConfig>(DEFAULT_CONFIG);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const update = <K extends keyof TaskConfig>(key: K, value: TaskConfig[K]) => {
    setConfig((prev) => ({
      ...prev,
      [key]: value,
      ...(key === 'platform'
        ? { account: { ...prev.account, platform: value as PlatformType } }
        : {}),
    }));
  };

  const updateAccount = (key: keyof TaskConfig['account'], value: string) => {
    setConfig((prev) => ({
      ...prev,
      account: { ...prev.account, [key]: value },
    }));
  };

  const isOAuthPlatform = config.platform === 'kktix' || config.platform === 'tixcraft';

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!config.event_url) return;
    if (!isOAuthPlatform && (!config.account.username || !config.account.password)) return;
    onSubmit({
      ...config,
      account: isOAuthPlatform
        ? { ...config.account, username: '', password: '' }
        : config.account,
    });
    setConfig(DEFAULT_CONFIG);
  };

  return (
    <form onSubmit={handleSubmit} className="bg-white rounded-2xl shadow-sm border border-gray-200 p-6 space-y-5">
      <h2 className="text-lg font-semibold text-gray-900">新增搶票任務</h2>

      {/* Platform Selection */}
      <div className="grid grid-cols-4 gap-2">
        {(Object.entries(PLATFORM_LABELS) as [PlatformType, string][]).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => update('platform', key)}
            className={`px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
              config.platform === key
                ? 'bg-indigo-600 text-white shadow-md'
                : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Event URL */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1.5">活動網址</label>
        <input
          type="url"
          value={config.event_url}
          onChange={(e) => update('event_url', e.target.value)}
          placeholder="https://tixcraft.com/activity/detail/..."
          className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
          required
        />
      </div>

      {/* Ticket Keyword + Quantity */}
      <div className="grid grid-cols-3 gap-3">
        <div className="col-span-2">
          <label className="block text-sm font-medium text-gray-700 mb-1.5">票種關鍵字</label>
          <input
            type="text"
            value={config.ticket_keyword}
            onChange={(e) => update('ticket_keyword', e.target.value)}
            placeholder="例：VIP、A區、搖滾區"
            className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1.5">票數</label>
          <select
            value={config.quantity}
            onChange={(e) => update('quantity', Number(e.target.value))}
            className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
          >
            {[1, 2, 3, 4].map((n) => (
              <option key={n} value={n}>{n} 張</option>
            ))}
          </select>
        </div>
      </div>

      {/* OAuth hint for KKTIX / Tixcraft */}
      {isOAuthPlatform && (
        <div className="px-4 py-3 rounded-lg bg-amber-50 text-amber-800 text-sm">
          <strong>此平台使用 Google/Facebook 登入</strong>
          <br />
          建立任務後，請先點任務卡片的「<strong>開啟網站</strong>」（會開啟搶票程式專用瀏覽器），在該瀏覽器完成登入，再點「開始搶票」。
        </div>
      )}

      {/* Account (隱藏於 OAuth 平台) */}
      {!isOAuthPlatform && (
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1.5">帳號</label>
            <input
              type="text"
              value={config.account.username}
              onChange={(e) => updateAccount('username', e.target.value)}
              placeholder={ACCOUNT_PLACEHOLDERS[config.platform]}
              className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
              required
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1.5">密碼</label>
            <input
              type="password"
              value={config.account.password}
              onChange={(e) => updateAccount('password', e.target.value)}
              placeholder="密碼"
              className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
              required
            />
          </div>
        </div>
      )}

      {/* Advanced Settings Toggle */}
      <button
        type="button"
        onClick={() => setShowAdvanced(!showAdvanced)}
        className="text-sm text-indigo-600 hover:text-indigo-700 font-medium"
      >
        {showAdvanced ? '收起進階設定' : '展開進階設定'}
      </button>

      {showAdvanced && (
        <div className="space-y-4 pt-2 border-t border-gray-100">
          <div className="flex items-center justify-between">
            <label className="text-sm font-medium text-gray-700">自動重試</label>
            <button
              type="button"
              onClick={() => update('auto_retry', !config.auto_retry)}
              className={`relative w-11 h-6 rounded-full transition-colors ${
                config.auto_retry ? 'bg-indigo-600' : 'bg-gray-300'
              }`}
            >
              <span
                className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white shadow transition-transform ${
                  config.auto_retry ? 'translate-x-5' : ''
                }`}
              />
            </button>
          </div>
          {config.auto_retry && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1.5">最大重試次數</label>
                <input
                  type="number"
                  value={config.max_retry}
                  onChange={(e) => update('max_retry', Number(e.target.value))}
                  min={1}
                  max={1000}
                  className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1.5">重試間隔 (秒)</label>
                <input
                  type="number"
                  value={config.retry_interval}
                  onChange={(e) => update('retry_interval', Number(e.target.value))}
                  min={0.1}
                  step={0.1}
                  className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
                />
              </div>
            </div>
          )}

          <div className="flex items-center justify-between">
            <label className="text-sm font-medium text-gray-700">排程搶票</label>
            <button
              type="button"
              onClick={() =>
                update(
                  'scheduled_at',
                  config.scheduled_at ? null : new Date(Date.now() + 60000).toISOString()
                )
              }
              className={`relative w-11 h-6 rounded-full transition-colors ${
                config.scheduled_at ? 'bg-indigo-600' : 'bg-gray-300'
              }`}
            >
              <span
                className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white shadow transition-transform ${
                  config.scheduled_at ? 'translate-x-5' : ''
                }`}
              />
            </button>
          </div>
          {config.scheduled_at && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">排程時間（登入後於此時轉導至購票頁面）</label>
              <input
                type="datetime-local"
                value={
                  config.scheduled_at
                    ? (() => {
                        const d = new Date(config.scheduled_at!);
                        const pad = (n: number) => String(n).padStart(2, '0');
                        return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
                      })()
                    : ''
                }
                onChange={(e) =>
                  update(
                    'scheduled_at',
                    e.target.value ? new Date(e.target.value).toISOString() : null
                  )
                }
                min={new Date().toISOString().slice(0, 16)}
                className="w-full px-4 py-2.5 rounded-lg border border-gray-300 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
              />
            </div>
          )}
        </div>
      )}

      <button
        type="submit"
        className="w-full py-3 bg-indigo-600 text-white rounded-lg font-medium text-sm hover:bg-indigo-700 active:bg-indigo-800 transition-all shadow-sm"
      >
        建立任務
      </button>
    </form>
  );
}
