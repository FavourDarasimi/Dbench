"use client";

import Pusher, { type Channel } from "pusher-js";
import { useRealtimeStore, type ConnectionState } from "./stores/realtime-store";
import type { RealtimeEvent, RealtimeEventType } from "./types";

let pusherInstance: Pusher | null = null;
let activeChannel: Channel | null = null;
let currentSubscribedUserId: string | number | null = null;

export function getPusherClient(): Pusher | null {
  if (typeof window === "undefined") return null;

  if (!pusherInstance) {
    const appKey = process.env.NEXT_PUBLIC_SOKETI_APP_KEY || "app-key";
    const host =
      process.env.NEXT_PUBLIC_SOKETI_HOST ||
      (typeof window !== "undefined" ? window.location.hostname : "127.0.0.1");
    const port = Number(process.env.NEXT_PUBLIC_SOKETI_PORT || 6001);
    const useTls = process.env.NEXT_PUBLIC_SOKETI_USE_TLS === "true";

    try {
      pusherInstance = new Pusher(appKey, {
        cluster: process.env.NEXT_PUBLIC_SOKETI_CLUSTER || "mt1",
        wsHost: host,
        wsPort: port,
        wssPort: port,
        forceTLS: useTls,
        disableStats: true,
        enabledTransports: ["ws", "wss"],
        authEndpoint: "/api/pusher/auth/",
        auth: {
          headers: {
            "X-Requested-With": "XMLHttpRequest",
          },
        },
      });

      // Bind connection states to Zustand store
      pusherInstance.connection.bind("state_change", (states: { current: string }) => {
        const state = states.current as ConnectionState;
        useRealtimeStore.getState().setConnectionState(state);
      });

      pusherInstance.connection.bind("error", () => {
        useRealtimeStore.getState().setConnectionState("unavailable");
      });
    } catch {
      useRealtimeStore.getState().setConnectionState("unavailable");
      return null;
    }
  }

  return pusherInstance;
}

export function subscribeUserChannel(userId: string | number) {
  if (!userId || typeof window === "undefined") return;

  const client = getPusherClient();
  if (!client) return;

  if (currentSubscribedUserId === userId && activeChannel) {
    return;
  }

  // Unsubscribe old channel if user changed
  if (activeChannel && currentSubscribedUserId) {
    client.unsubscribe(`private-user-${currentSubscribedUserId}`);
    activeChannel = null;
  }

  currentSubscribedUserId = userId;
  const channelName = `private-user-${userId}`;

  try {
    const channel = client.subscribe(channelName);
    activeChannel = channel;

    // Listen only for terminal query, approval, and export events.
    const eventTypes: RealtimeEventType[] = [
      "query.completed",
      "query.failed",
      "query.cancelled",
      "change_request.submitted",
      "change_request.resolved",
      "export.ready",
    ];

    for (const evt of eventTypes) {
      channel.bind(evt, (data: Record<string, unknown>) => {
        const runId = typeof data.run_id === "string" ? data.run_id : undefined;
        const changeRequestId =
          typeof data.change_request_id === "string" ? data.change_request_id : undefined;
        const eventPayload: RealtimeEvent = {
          event_id: `${evt}:${runId ?? changeRequestId ?? data.timestamp ?? Date.now()}`,
          event: evt,
          run_id: runId,
          change_request_id: changeRequestId,
          connection_id: typeof data.connection_id === "string" ? data.connection_id : undefined,
          title: typeof data.title === "string" ? data.title : undefined,
          duration_ms: typeof data.duration_ms === "number" ? data.duration_ms : undefined,
          row_count: typeof data.row_count === "number" ? data.row_count : undefined,
          error: typeof data.error === "string" ? data.error : undefined,
          status: typeof data.status === "string" ? data.status : undefined,
          timestamp: typeof data.timestamp === "string" ? data.timestamp : new Date().toISOString(),
        };

        useRealtimeStore.getState().addEvent(eventPayload);
      });
    }
  } catch {
    useRealtimeStore.getState().setConnectionState("unavailable");
  }
}

export function disconnectPusher() {
  if (pusherInstance) {
    if (activeChannel && currentSubscribedUserId) {
      pusherInstance.unsubscribe(`private-user-${currentSubscribedUserId}`);
      activeChannel = null;
    }
    pusherInstance.disconnect();
    pusherInstance = null;
    currentSubscribedUserId = null;
    useRealtimeStore.getState().setConnectionState("disconnected");
  }
}
