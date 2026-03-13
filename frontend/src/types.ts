export type PlatformType = 'kktix' | 'kham' | 'tixcraft' | 'ticketplus';

export type TaskStatus = 'idle' | 'running' | 'waiting' | 'success' | 'failed' | 'stopped';

export interface AccountInfo {
  platform: PlatformType;
  username: string;
  password: string;
}

export interface TaskConfig {
  id?: string;
  platform: PlatformType;
  event_url: string;
  ticket_keyword: string;
  quantity: number;
  account: AccountInfo;
  auto_retry: boolean;
  max_retry: number;
  retry_interval: number;
  scheduled_at?: string | null;
}

export interface TaskState {
  task_id: string;
  status: TaskStatus;
  message: string;
  retry_count: number;
  captcha_attempts: number;
  last_updated: string;
}

export interface TaskItem {
  config: TaskConfig;
  state: TaskState;
}

export interface LogEntry {
  task_id: string;
  level: string;
  message: string;
  timestamp: string;
}

export interface PlatformInfo {
  id: PlatformType;
  name: string;
  url: string;
}

export interface WSMessage {
  type: string;
  payload: Record<string, unknown>;
}

export const PLATFORM_LABELS: Record<PlatformType, string> = {
  kktix: 'KKTIX',
  kham: '寬宏售票',
  tixcraft: '拓元售票',
  ticketplus: 'Ticket Plus',
};

export const STATUS_LABELS: Record<TaskStatus, string> = {
  idle: '待命',
  running: '執行中',
  waiting: '等待中',
  success: '成功',
  failed: '失敗',
  stopped: '已停止',
};
