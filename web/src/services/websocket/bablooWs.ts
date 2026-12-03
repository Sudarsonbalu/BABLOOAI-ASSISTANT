type WsMessageHandler = (eventType: string, payload: Record<string, unknown>) => void;
type WsStatusHandler = (connected: boolean) => void;

/**
 * Authenticated WebSocket engine with exponential backoff, heartbeat,
 * and duplicate-connection prevention. Never logs JWT tokens.
 */
class BablooWebSocketEngine {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private attempt = 0;
  private manualClose = false;
  private currentUrl = '';
  private currentToken = '';

  public onStatus: WsStatusHandler | null = null;
  public onEvent: WsMessageHandler | null = null;

  connect(baseUrl: string, token: string) {
    if (
      this.ws &&
      (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING) &&
      this.currentUrl === baseUrl &&
      this.currentToken === token
    ) {
      return; // Prevent duplicate WebSocket connections
    }

    this.disconnect();
    this.manualClose = false;
    this.currentUrl = baseUrl;
    this.currentToken = token;

    const wsBase = baseUrl.replace(/^http/, 'ws').replace(/\/+$/, '');
    const socket = new WebSocket(`${wsBase}/ws/v1/connect?token=${encodeURIComponent(token)}`);
    this.ws = socket;

    socket.onopen = () => {
      this.attempt = 0;
      this.onStatus?.(true);
      this.startHeartbeat();
    };

    socket.onmessage = (evt) => {
      try {
        const msg = JSON.parse(String(evt.data)) as {
          type?: string;
          payload?: Record<string, unknown>;
        };
        if (msg.type) {
          this.onEvent?.(msg.type, msg.payload || {});
        }
      } catch {
        // ignore malformed frame
      }
    };

    socket.onclose = () => {
      this.stopHeartbeat();
      this.onStatus?.(false);
      if (!this.manualClose && this.currentToken) {
        const backoff = Math.min(15000, 1000 * Math.pow(2, this.attempt));
        this.attempt += 1;
        this.reconnectTimer = setTimeout(() => {
          this.connect(this.currentUrl, this.currentToken);
        }, backoff);
      }
    };
  }

  disconnect() {
    this.manualClose = true;
    this.stopHeartbeat();
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        // ignore
      }
      this.ws = null;
    }
    this.onStatus?.(false);
  }

  private startHeartbeat() {
    this.stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(
          JSON.stringify({
            event_id: `web_hb_${Date.now()}`,
            type: 'device.heartbeat',
            timestamp: new Date().toISOString(),
            payload: { client: 'web_hud' },
          })
        );
      }
    }, 20000);
  }

  private stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }
}

export const bablooWs = new BablooWebSocketEngine();
