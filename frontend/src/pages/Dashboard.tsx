import { useState, useEffect, useCallback } from 'react';
import type { TaskItem, TaskConfig, LogEntry, WSMessage, TaskState } from '../types';
import { api } from '../services/api';
import { useWebSocket } from '../hooks/useWebSocket';
import { useNotification } from '../hooks/useNotification';
import TaskForm from '../components/TaskForm';
import TaskCard from '../components/TaskCard';
import LogViewer from '../components/LogViewer';
import StatusBar from '../components/StatusBar';

export default function Dashboard() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const { notify } = useNotification();

  const handleWsMessage = useCallback((msg: WSMessage) => {
    switch (msg.type) {
      case 'status_update': {
        const state = msg.payload as unknown as TaskState;
        setTasks((prev) =>
          prev.map((t) =>
            t.config.id === state.task_id ? { ...t, state } : t
          )
        );

        if (state.status === 'success') {
          notify(
            'Ticket-Got: 搶票成功!',
            state.message || '已搶到票，請立即前往瀏覽器完成付款！',
          );
        }
        break;
      }
      case 'log': {
        const log = msg.payload as unknown as LogEntry;
        setLogs((prev) => [...prev.slice(-499), log]);
        break;
      }
      case 'task_created': {
        loadTasks();
        break;
      }
    }
  }, [notify]);

  const { connected } = useWebSocket(handleWsMessage);

  const loadTasks = async () => {
    try {
      const data = await api.getTasks();
      setTasks(data);
    } catch {
      // backend not ready yet
    }
  };

  useEffect(() => {
    loadTasks();
  }, []);

  const handleCreateTask = async (config: TaskConfig) => {
    try {
      await api.createTask(config);
      await loadTasks();
    } catch (err) {
      console.error('Create task error:', err);
    }
  };

  const handleStart = async (id: string) => {
    try {
      await api.startTask(id);
    } catch (err) {
      console.error('Start task error:', err);
    }
  };

  const handleOpenSite = async (id: string) => {
    try {
      await api.openSite(id);
    } catch (err) {
      console.error('Open site error:', err);
    }
  };

  const handleStop = async (id: string) => {
    try {
      await api.stopTask(id);
    } catch (err) {
      console.error('Stop task error:', err);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteTask(id);
      setTasks((prev) => prev.filter((t) => t.config.id !== id));
    } catch (err) {
      console.error('Delete task error:', err);
    }
  };

  const runningCount = tasks.filter(
    (t) => t.state.status === 'running' || t.state.status === 'waiting'
  ).length;

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 bg-indigo-600 rounded-xl flex items-center justify-center">
              <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M15 5v2m0 4v2m0 4v2M5 5a2 2 0 00-2 2v3a2 2 0 110 4v3a2 2 0 002 2h14a2 2 0 002-2v-3a2 2 0 110-4V7a2 2 0 00-2-2H5z" />
              </svg>
            </div>
            <h1 className="text-xl font-bold text-gray-900">Ticket-Got</h1>
          </div>
          <StatusBar
            connected={connected}
            taskCount={tasks.length}
            runningCount={runningCount}
          />
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-6 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* Left: Task Form */}
          <div className="lg:col-span-5 space-y-6">
            <TaskForm onSubmit={handleCreateTask} />
          </div>

          {/* Right: Task List + Logs */}
          <div className="lg:col-span-7 space-y-6">
            {/* Task List */}
            <div>
              <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">
                搶票任務 ({tasks.length})
              </h2>
              {tasks.length === 0 ? (
                <div className="bg-white rounded-2xl border border-dashed border-gray-300 p-12 text-center">
                  <div className="w-16 h-16 mx-auto mb-4 bg-gray-100 rounded-2xl flex items-center justify-center">
                    <svg className="w-8 h-8 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
                    </svg>
                  </div>
                  <p className="text-gray-500 text-sm">尚無搶票任務</p>
                  <p className="text-gray-400 text-xs mt-1">在左側表單建立新的搶票任務</p>
                </div>
              ) : (
                <div className="space-y-4">
                  {tasks.map((task) => (
                    <TaskCard
                      key={task.config.id}
                      task={task}
                      onStart={handleStart}
                      onStop={handleStop}
                      onDelete={handleDelete}
                      onOpenSite={handleOpenSite}
                    />
                  ))}
                </div>
              )}
            </div>

            {/* Logs */}
            <LogViewer logs={logs} />
          </div>
        </div>
      </main>
    </div>
  );
}
