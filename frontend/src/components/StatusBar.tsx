interface Props {
  connected: boolean;
  taskCount: number;
  runningCount: number;
}

export default function StatusBar({ connected, taskCount, runningCount }: Props) {
  return (
    <div className="flex items-center gap-4 text-sm">
      <div className="flex items-center gap-1.5">
        <span className={`w-2 h-2 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500 animate-pulse'}`} />
        <span className="text-gray-500">
          {connected ? '已連線' : '連線中...'}
        </span>
      </div>
      <div className="h-4 w-px bg-gray-200" />
      <span className="text-gray-500">
        任務: <span className="text-gray-800 font-medium">{taskCount}</span>
      </span>
      {runningCount > 0 && (
        <>
          <div className="h-4 w-px bg-gray-200" />
          <span className="text-indigo-600 font-medium">
            {runningCount} 個執行中
          </span>
        </>
      )}
    </div>
  );
}
