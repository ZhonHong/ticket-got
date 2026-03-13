import { useCallback, useEffect, useRef } from 'react';

export function useNotification() {
  const permissionRef = useRef<NotificationPermission>('default');

  useEffect(() => {
    if ('Notification' in window) {
      permissionRef.current = Notification.permission;
      if (Notification.permission === 'default') {
        Notification.requestPermission().then((p) => {
          permissionRef.current = p;
        });
      }
    }
  }, []);

  const playAlertSound = useCallback(() => {
    try {
      const ctx = new AudioContext();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.frequency.value = 880;
      gain.gain.value = 0.3;

      osc.start();
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.setValueAtTime(1100, ctx.currentTime + 0.15);
      osc.frequency.setValueAtTime(880, ctx.currentTime + 0.3);
      osc.frequency.setValueAtTime(1100, ctx.currentTime + 0.45);
      gain.gain.setValueAtTime(0.3, ctx.currentTime + 0.55);
      gain.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.7);
      osc.stop(ctx.currentTime + 0.7);
    } catch {
      // AudioContext not supported
    }
  }, []);

  const notify = useCallback(
    (title: string, body: string) => {
      playAlertSound();

      if ('Notification' in window && permissionRef.current === 'granted') {
        new Notification(title, {
          body,
          icon: '/favicon.svg',
          requireInteraction: true,
        });
      }
    },
    [playAlertSound],
  );

  return { notify, playAlertSound };
}
