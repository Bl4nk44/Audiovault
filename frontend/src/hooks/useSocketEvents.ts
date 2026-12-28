import { useEffect, useRef } from "react";
import { io, Socket } from "socket.io-client";
import api from "../services/api";

/**
 * Hook that connects to the backend Socket.IO server and bridges events
 * to the global event system used by React components.
 */
export function useSocketEvents() {
  const socketRef = useRef<Socket | null>(null);

  useEffect(() => {
    // Determine WebSocket URL from environment or fallback to current origin
    const apiUrl = import.meta.env.VITE_API_URL || "";
    const wsUrl = apiUrl.replace(/\/api\/v1\/?$/, "") || globalThis.location.origin;

    const socket = io(wsUrl, {
      path: "/socket.io",
      // Read on every (re)connect, so a refreshed token is picked up
      auth: (cb) => cb({ token: localStorage.getItem("access_token") }),
      transports: ["websocket", "polling"],
      reconnectionAttempts: 5,
      reconnectionDelay: 1000,
    });

    socketRef.current = socket;
    let authRetried = false;
    let unmounted = false;

    socket.on("connect", () => {
      authRetried = false;
    });

    socket.on("connect_error", async (error) => {
      console.error("[Socket.IO] Connection error:", error.message);

      // An active socket retries by itself; a refused one does not. The usual cause is an expired
      // access token, which any API call refreshes through the axios interceptor.
      if (socket.active || authRetried) return;
      authRetried = true;
      try {
        await api.get("/users/me");
        if (!unmounted) socket.connect();
      } catch {
        // The interceptor has already logged the user out if the session is gone
      }
    });

    // Bridge download events to global CustomEvents
    socket.on("download:progress", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:progress", { detail: data }));
    });

    socket.on("download:completed", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:completed", { detail: data }));
    });

    socket.on("download:error", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:error", { detail: data }));
    });

    socket.on("download:processing", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:processing", { detail: data }));
    });

    socket.on("download:paused", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:paused", { detail: data }));
    });

    socket.on("download:cancelled", (data) => {
      globalThis.dispatchEvent(new CustomEvent("download:cancelled", { detail: data }));
    });

    return () => {
      unmounted = true;
      socket.disconnect();
    };
  }, []);

  return socketRef;
}
