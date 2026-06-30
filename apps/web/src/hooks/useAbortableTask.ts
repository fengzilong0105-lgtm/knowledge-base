import { useCallback, useEffect, useRef, useState } from "react";
import { RequestAbortedError } from "../api/client";

export function useAbortableTask() {
  const controllerRef = useRef<AbortController | null>(null);
  const [running, setRunning] = useState(false);

  const cancel = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setRunning(false);
  }, []);

  const run = useCallback(async <T,>(task: (signal: AbortSignal) => Promise<T>): Promise<T | null> => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setRunning(true);
    try {
      const result = await task(controller.signal);
      return result;
    } catch (err) {
      if (err instanceof RequestAbortedError) {
        return null;
      }
      throw err;
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
      }
      setRunning(false);
    }
  }, []);

  useEffect(() => () => cancel(), [cancel]);

  return { running, run, cancel };
}

export function isRequestAborted(err: unknown): boolean {
  return err instanceof RequestAbortedError;
}
