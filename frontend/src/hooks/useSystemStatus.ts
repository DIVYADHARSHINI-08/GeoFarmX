/**
 * GeoFarmX System Status Hook
 *
 * Monitors backend connectivity and retrieves
 * application information periodically.
 */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import { systemService } from "../services/system.service";

import type {
  SystemState,
} from "../types/system.types";


const REFRESH_INTERVAL = 30000;


const initialState: SystemState = {
  status: "checking",
  health: null,
  info: null,
  error: null,
  lastChecked: null,
  isRefreshing: true,
};


export function useSystemStatus() {

  const [state, setState] =
    useState<SystemState>(initialState);

  const activeRequest =
    useRef<AbortController | null>(null);


  const refresh = useCallback(async () => {

    // Cancel any previous request.
    activeRequest.current?.abort();

    const controller = new AbortController();

    activeRequest.current = controller;

    setState((previous) => ({
      ...previous,
      isRefreshing: true,
      error: null,
    }));

    try {

      const [health, info] = await Promise.all([
        systemService.getHealth(controller.signal),
        systemService.getInfo(controller.signal),
      ]);

      if (controller.signal.aborted) {
        return;
      }

      setState({
        status: "online",
        health,
        info,
        error: null,
        lastChecked: new Date().toISOString(),
        isRefreshing: false,
      });

    } catch (error) {

      if (controller.signal.aborted) {
        return;
      }

      // Cancel the other request if one has failed.
      controller.abort();

      setState((previous) => ({
        ...previous,
        status: "offline",
        error:
          error instanceof Error
            ? error.message
            : "Backend connectivity failed.",
        isRefreshing: false,
      }));

    } finally {

      if (activeRequest.current === controller) {
        activeRequest.current = null;
      }
    }

  }, []);


  useEffect(() => {

    // Check the backend immediately.
    void refresh();

    // Repeat the check every 30 seconds.
    const interval = window.setInterval(() => {
      void refresh();
    }, REFRESH_INTERVAL);

    return () => {
      window.clearInterval(interval);
      activeRequest.current?.abort();
    };

  }, [refresh]);


  return {
    ...state,
    refresh,
  };
}