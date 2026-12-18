/**
 * LLM Deck — Drop-In Electron WebSerial Integration
 *
 * Zero native Node addons (no `serialport` / `node-hid` rebuilds).
 * Works cleanly with CircuitPython's dedicated `usb_cdc.data` port and
 * `WORK_STEALTH_MODE = True` (no USB flash drive mounted).
 *
 * Adafruit USB Vendor ID: 0x239A (9114 decimal)
 * Prop-Maker Feather RP2040 CircuitPython PID: check `portList` on first connect
 * or match by vendorId === 0x239A (works across all Adafruit RP2040 boards).
 */

// =============================================================================
// 1. ELECTRON MAIN PROCESS (e.g. main.ts)
// =============================================================================
// Call `registerLlmDeckSerial(mainWindow.webContents.session)` once at startup.

/*
import type { Session } from "electron";

const ADAFRUIT_VENDOR_ID = 0x239a;

export function registerLlmDeckSerial(ses: Session) {
  ses.setPermissionCheckHandler((_webContents, permission) => {
    return permission === "serial";
  });

  ses.setDevicePermissionHandler((details) => {
    if (details.deviceType === "serial") {
      return Number(details.device.vendorId) === ADAFRUIT_VENDOR_ID;
    }
    return false;
  });

  ses.on("select-serial-port", (event, portList, _webContents, callback) => {
    event.preventDefault();
    // Filter to Adafruit RP2040 ports; when both console + data CDC ports exist,
    // the higher-numbered port (last in sorted order) is CircuitPython `usb_cdc.data`.
    const matches = portList
      .filter((p) => Number(p.vendorId) === ADAFRUIT_VENDOR_ID)
      .sort((a, b) => a.portName.localeCompare(b.portName));

    const target = matches[matches.length - 1];
    callback(target ? target.portId : "");
  });
}
*/

// =============================================================================
// 2. ELECTRON RENDERER / PRELOAD CLIENT (e.g. llmDeckClient.ts)
// =============================================================================

// Protocol v2: every host line is a partial update (send only what changed).
export interface LlmDeckSessions {
  active: number;
  needs_you: number;
  unread: number;
}

export interface LlmDeckBudget {
  label: string;      // Shown uppercase, up to 12 characters
  spent: number;      // Dollars spent this period
  limit: number;      // Dollar budget for the period
}

export interface LlmDeckState {
  sessions?: LlmDeckSessions;
  budgets?: LlmDeckBudget[]; // Up to 3
  ping?: boolean;
}

export interface LlmDeckEvent {
  event: "ready" | "open_needs_you" | "page" | "mute" | "pong";
  fw?: string;
  proto?: number;
  pages?: string[];
  page?: string;      // "home" | "usage"
  enabled?: boolean;  // mute
  needs_you?: number; // open_needs_you: count the deck was showing
}

export class LlmDeckClient {
  private port: SerialPort | null = null;
  private writer: WritableStreamDefaultWriter<Uint8Array> | null = null;
  private reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private encoder = new TextEncoder();
  private decoder = new TextDecoder();
  private onEvent?: (ev: LlmDeckEvent) => void;

  constructor(onEvent?: (ev: LlmDeckEvent) => void) {
    this.onEvent = onEvent;
  }

  /** Connects silently via Main Process `select-serial-port` auto-approval. */
  async connect(): Promise<boolean> {
    if (!("serial" in navigator)) return false;

    const granted = await navigator.serial.getPorts();
    this.port =
      granted.length > 0
        ? granted[granted.length - 1]
        : await navigator.serial.requestPort({
            filters: [{ usbVendorId: 0x239a }],
          });

    await this.port.open({ baudRate: 115200 });
    this.writer = this.port.writable?.getWriter() ?? null;
    this.startReadLoop();

    // 20s keepalive so the deck knows the host app is still open
    this.heartbeatTimer = setInterval(() => {
      void this.sendRaw({ ping: true });
    }, 20_000);

    return true;
  }

  async pushState(state: LlmDeckState): Promise<void> {
    await this.sendRaw(state);
  }

  async disconnect(): Promise<void> {
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = null;
    try {
      await this.reader?.cancel();
      this.reader?.releaseLock();
      this.writer?.releaseLock();
      await this.port?.close();
    } catch {
      // Ignore disconnect errors on unplug
    }
    this.port = null;
    this.writer = null;
    this.reader = null;
  }

  private async sendRaw(obj: object): Promise<void> {
    if (!this.writer) return;
    const line = JSON.stringify(obj) + "\n";
    await this.writer.write(this.encoder.encode(line));
  }

  private async startReadLoop(): Promise<void> {
    if (!this.port?.readable) return;
    this.reader = this.port.readable.getReader();
    let buffer = "";
    try {
      while (true) {
        const { value, done } = await this.reader.read();
        if (done) break;
        buffer += this.decoder.decode(value, { stream: true });
        let nl = buffer.indexOf("\n");
        while (nl !== -1) {
          const line = buffer.slice(0, nl).trim();
          buffer = buffer.slice(nl + 1);
          if (line) {
            try {
              const ev = JSON.parse(line) as LlmDeckEvent;
              this.onEvent?.(ev);
            } catch {
              // Ignore partial/malformed lines
            }
          }
          nl = buffer.indexOf("\n");
        }
      }
    } catch {
      // Device unplugged
    }
  }
}
