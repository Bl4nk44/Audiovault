/* eslint-disable */
import { renderHook } from "@testing-library/react";
import { io } from "socket.io-client";
import { beforeEach, describe, expect, it, vi } from "vitest";
import api from "../services/api";
import { useSocketEvents } from "./useSocketEvents";

vi.mock("../services/api", () => ({ default: { get: vi.fn() } }));

vi.mock("socket.io-client", () => ({
  io: vi.fn().mockReturnValue({
    on: vi.fn(),
    disconnect: vi.fn(),
  }),
}));

describe("useSocketEvents", () => {
  let mockSocket: any;
  const handlers: Record<string, Function> = {};

  beforeEach(() => {
    vi.clearAllMocks();
    mockSocket = {
      on: vi.fn((event, handler) => {
        handlers[event] = handler;
      }),
      disconnect: vi.fn(),
      connect: vi.fn(),
      active: false,
    };
    (io as any).mockReturnValue(mockSocket);
  });

  it("initializes socket connection", () => {
    renderHook(() => useSocketEvents());
    expect(io).toHaveBeenCalled();
    expect(mockSocket.on).toHaveBeenCalledWith("connect", expect.any(Function));
  });

  it("bridges download progress events", () => {
    const dispatchSpy = vi.spyOn(globalThis, "dispatchEvent");
    renderHook(() => useSocketEvents());

    const progressData = { id: 1, progress: 50 };
    handlers["download:progress"](progressData);

    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "download:progress",
        detail: progressData,
      })
    );
  });

  it("bridges download completed events", () => {
    const dispatchSpy = vi.spyOn(globalThis, "dispatchEvent");
    renderHook(() => useSocketEvents());

    const data = { id: 1 };
    handlers["download:completed"](data);

    expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "download:completed",
        detail: data,
      })
    );
  });

  it("sends the current access token on every handshake", () => {
    renderHook(() => useSocketEvents());
    const { auth } = (io as any).mock.calls[0][1];
    const cb = vi.fn();

    vi.mocked(localStorage.getItem).mockReturnValueOnce("old").mockReturnValueOnce("new");
    auth(cb);
    auth(cb);

    expect(cb.mock.calls).toEqual([[{ token: "old" }], [{ token: "new" }]]);
  });

  it("refreshes the session and reconnects once when refused", async () => {
    (api.get as any).mockResolvedValue({ data: {} });
    renderHook(() => useSocketEvents());

    await handlers["connect_error"](new Error("unauthorized"));
    await handlers["connect_error"](new Error("unauthorized"));
    expect(mockSocket.connect).toHaveBeenCalledTimes(1);

    handlers["connect"]();
    await handlers["connect_error"](new Error("unauthorized"));
    expect(mockSocket.connect).toHaveBeenCalledTimes(2);
  });

  it("does not reconnect when the session cannot be refreshed", async () => {
    (api.get as any).mockRejectedValue(new Error("401"));
    renderHook(() => useSocketEvents());
    await handlers["connect_error"](new Error("unauthorized"));
    expect(mockSocket.connect).not.toHaveBeenCalled();
  });

  it("does not reconnect after unmount", async () => {
    (api.get as any).mockResolvedValue({ data: {} });
    const { unmount } = renderHook(() => useSocketEvents());
    const pending = handlers["connect_error"](new Error("unauthorized"));
    unmount();
    await pending;
    expect(mockSocket.connect).not.toHaveBeenCalled();
  });

  it("leaves network errors to the built-in reconnection", async () => {
    mockSocket.active = true;
    renderHook(() => useSocketEvents());
    await handlers["connect_error"](new Error("xhr poll error"));
    expect(api.get).not.toHaveBeenCalled();
  });

  it("disconnects on unmount", () => {
    const { unmount } = renderHook(() => useSocketEvents());
    unmount();
    expect(mockSocket.disconnect).toHaveBeenCalled();
  });
});
