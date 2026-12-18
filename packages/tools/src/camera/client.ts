import type { CameraAgentReply, CameraStatusResponse, PtzDirection } from './types.js';

export class CameraWorkbenchClient {
  constructor(private readonly baseUrl: string = 'http://127.0.0.1:8090') {}

  async getStatus(): Promise<CameraStatusResponse> {
    const res = await fetch(`${this.baseUrl}/api/status`);
    if (!res.ok) throw new Error(`Camera status failed: ${res.status}`);
    return (await res.json()) as CameraStatusResponse;
  }

  async movePtz(direction: PtzDirection): Promise<unknown> {
    const res = await fetch(`${this.baseUrl}/api/miio/ptz`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ direction }),
    });
    if (!res.ok) throw new Error(`PTZ failed: ${res.status}`);
    return res.json();
  }

  async speak(text: string, voice = 'en-US-AvaMultilingualNeural'): Promise<unknown> {
    const res = await fetch(`${this.baseUrl}/api/audio/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice }),
    });
    if (!res.ok) throw new Error(`Speak failed: ${res.status}`);
    return res.json();
  }

  async askAgent(text: string, voice = 'en-US-AvaMultilingualNeural'): Promise<CameraAgentReply> {
    const res = await fetch(`${this.baseUrl}/api/agent/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, voice }),
    });
    if (!res.ok) throw new Error(`Agent chat failed: ${res.status}`);
    return (await res.json()) as CameraAgentReply;
  }

  async patrol(): Promise<unknown> {
    const res = await fetch(`${this.baseUrl}/api/robot/patrol`, { method: 'POST' });
    if (!res.ok) throw new Error(`Patrol failed: ${res.status}`);
    return res.json();
  }
}
