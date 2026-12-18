export type PtzDirection = 'left' | 'right' | 'up' | 'down' | 'stop';

export interface CameraStatusResponse {
  config: {
    ip: string;
    did: number;
    mac: string;
    model: string;
    stream_name: string;
    rtsp_url: string;
    has_token: boolean;
  };
  miio_probe: {
    online: boolean;
    rtt_ms?: number;
    uptime_s?: number;
  };
}

export interface CameraAgentReply {
  ok: boolean;
  action: string | null;
  reply: string;
  voice: string;
}
