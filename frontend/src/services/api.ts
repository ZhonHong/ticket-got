import type { TaskConfig, TaskItem, PlatformInfo } from '../types';

const BASE = '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

export const api = {
  getPlatforms: () => request<PlatformInfo[]>('/platforms'),

  getTasks: () => request<TaskItem[]>('/tasks'),

  createTask: (config: TaskConfig) =>
    request<{ task_id: string; status: string }>('/tasks', {
      method: 'POST',
      body: JSON.stringify(config),
    }),

  openSite: (taskId: string) =>
    request<{ task_id: string; status: string; url?: string }>(
      `/tasks/${taskId}/open-site`,
      { method: 'POST' }
    ),

  startTask: (taskId: string) =>
    request<{ task_id: string; status: string }>(`/tasks/${taskId}/start`, {
      method: 'POST',
    }),

  stopTask: (taskId: string) =>
    request<{ task_id: string; status: string }>(`/tasks/${taskId}/stop`, {
      method: 'POST',
    }),

  deleteTask: (taskId: string) =>
    request<{ task_id: string; status: string }>(`/tasks/${taskId}`, {
      method: 'DELETE',
    }),
};
