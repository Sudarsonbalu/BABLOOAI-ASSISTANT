/**
 * Authenticated Gemini Live Voice WebSocket client.
 * - Streams 16 kHz Int16 PCM mono microphone audio to backend /ws/v1/voice/live.
 * - Plays 24 kHz Int16 PCM mono audio responses via Web Audio API.
 * - Immediately stops queued playback on user interruption (live.interrupted).
 * - Never receives or stores any Gemini API key.
 */

import { logVoiceEvent } from './voiceLogger';

export type LiveSessionStatus = 'disconnected' | 'connecting' | 'connected' | 'error';

export interface GeminiLiveHandlers {
  onStatusChange?: (status: LiveSessionStatus, error?: string | null) => void;
  onInputTranscript?: (text: string, language: string) => void;
  onOutputTranscript?: (text: string, language: string) => void;
  onTurnComplete?: () => void;
  onFirstAudioLatency?: (ms: number) => void;
  onMicDisconnect?: (reason: string) => void;
}

function downsampleTo16kInt16(input: Float32Array, inputSampleRate: number): ArrayBuffer {
  const targetRate = 16000;
  if (inputSampleRate === targetRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out.buffer;
  }
  const ratio = inputSampleRate / targetRate;
  const newLength = Math.round(input.length / ratio);
  const out = new Int16Array(newLength);
  let offsetResult = 0;
  let offsetBuffer = 0;
  while (offsetResult < out.length) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer && i < input.length; i++) {
      accum += input[i];
      count++;
    }
    const sample = count > 0 ? accum / count : 0;
    const clamped = Math.max(-1, Math.min(1, sample));
    out[offsetResult] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    offsetResult++;
    offsetBuffer = nextOffsetBuffer;
  }
  return out.buffer;
}

class GeminiLiveClient {
  private ws: WebSocket | null = null;
  private micStream: MediaStream | null = null;
  private audioCtx: AudioContext | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private analyserData: Uint8Array<ArrayBuffer> | null = null;
  private processor: ScriptProcessorNode | null = null;
  private silentGain: GainNode | null = null;
  private activeSources: AudioBufferSourceNode[] = [];
  private nextPlayTime = 0;
  private handlers: GeminiLiveHandlers = {};
  private lastUtteranceSentAt: number | null = null;
  private turnAudioLogged = false;
  private turnRequestLogged = false;
  private silenceTimeoutMs = 450;
  private speechVadThreshold = 0.005;
  private measuredTurnLatency = false;
  private muted = true;
  private startingMic = false;
  private startingMicPromise: Promise<void> | null = null;
  private streamToWs = true;

  setSilenceTimeoutMs(ms: number) {
    this.silenceTimeoutMs = Math.max(300, Math.min(5000, ms));
  }

  hasActiveMicStream(): boolean {
    return Boolean(this.micStream?.getAudioTracks().some((t) => t.readyState === 'live'));
  }

  setHandlers(handlers: GeminiLiveHandlers) {
    this.handlers = handlers;
  }

  isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  async connect(apiBaseUrl: string, token: string): Promise<void> {
    if (this.isConnected()) return;
    this.disconnect();
    this.handlers.onStatusChange?.('connecting', null);

    const wsBase = apiBaseUrl.replace(/^http/i, 'ws').replace(/\/+$/, '');
    const url = `${wsBase}/ws/v1/voice/live?token=${encodeURIComponent(token)}`;

    await new Promise<void>((resolve, reject) => {
      const ws = new WebSocket(url);
      ws.binaryType = 'arraybuffer';
      this.ws = ws;
      let settled = false;
      const connectTimer = setTimeout(() => {
        if (!settled) {
          settled = true;
          logVoiceEvent('live.connect_timeout', undefined, 'error');
          this.handlers.onStatusChange?.('error', 'Gemini Live connection timed out.');
          try {
            ws.close();
          } catch {
            // ignore
          }
          reject(new Error('Gemini Live connection timed out.'));
        }
      }, 10000);

      ws.onopen = () => {
        // Wait for live.ready event from backend
      };

      ws.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          if (!this.turnAudioLogged) {
            this.turnAudioLogged = true;
            logVoiceEvent('TTS_STARTED', { source: 'gemini_live_audio', bytes: event.data.byteLength });
          }
          if (this.lastUtteranceSentAt && !this.measuredTurnLatency) {
            this.measuredTurnLatency = true;
            this.handlers.onFirstAudioLatency?.(
              Math.round(performance.now() - this.lastUtteranceSentAt)
            );
          }
          this.enqueuePcm24kAudio(event.data);
          return;
        }
        try {
          const msg = JSON.parse(String(event.data));
          if (msg.type === 'live.ready') {
            if (typeof msg.silence_timeout_ms === 'number') {
              this.setSilenceTimeoutMs(msg.silence_timeout_ms);
            }
            if (!settled) {
              settled = true;
              clearTimeout(connectTimer);
              logVoiceEvent('live.ready', {
                model: msg.model,
                silenceTimeoutMs: this.silenceTimeoutMs,
              });
              this.handlers.onStatusChange?.('connected', null);
              resolve();
            }
          } else if (msg.type === 'live.interrupted') {
            logVoiceEvent('live.interrupted');
            this.turnAudioLogged = false;
            this.stopPlaybackQueue();
          } else if (msg.type === 'live.input_transcript') {
            logVoiceEvent('TRANSCRIPTION_RECEIVED', {
              source: 'gemini_live',
              language: msg.language || 'auto',
              chars: String(msg.text || '').length,
            });
            this.handlers.onInputTranscript?.(msg.text, msg.language || 'auto');
          } else if (msg.type === 'live.output_transcript') {
            logVoiceEvent('AI_RESPONSE_RECEIVED', {
              source: 'gemini_live',
              language: msg.language || 'auto',
              chars: String(msg.text || '').length,
            });
            this.handlers.onOutputTranscript?.(msg.text, msg.language || 'auto');
          } else if (msg.type === 'live.turn_complete') {
            if (this.turnAudioLogged) {
              logVoiceEvent('TTS_COMPLETED', { source: 'gemini_live_audio' });
            }
            this.turnAudioLogged = false;
            this.turnRequestLogged = false;
            this.measuredTurnLatency = false;
            this.handlers.onTurnComplete?.();
          } else if (msg.type === 'live.error') {
            logVoiceEvent('live.error', { error: msg.error || 'Gemini Live error' }, 'error');
            this.handlers.onStatusChange?.('error', msg.error || 'Gemini Live error');
            if (!settled) {
              settled = true;
              clearTimeout(connectTimer);
              reject(new Error(msg.error || 'Gemini Live error'));
            }
          }
        } catch {
          // Ignore malformed JSON frames
        }
      };

      ws.onerror = () => {
        this.handlers.onStatusChange?.('error', 'WebSocket connection to Gemini Live failed.');
        if (!settled) {
          settled = true;
          clearTimeout(connectTimer);
          reject(new Error('WebSocket connection to Gemini Live failed.'));
        }
      };

      ws.onclose = () => {
        clearTimeout(connectTimer);
        this.turnAudioLogged = false;
        this.turnRequestLogged = false;
        this.stopMicrophone();
        this.stopPlaybackQueue();
        this.handlers.onStatusChange?.('disconnected', null);
        if (!settled) {
          settled = true;
          reject(new Error('Gemini Live WebSocket closed before ready.'));
        }
      };
    });
  }

  async startMicrophone(options?: { streamToWs?: boolean }): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Browser microphone API is unavailable.');
    }
    this.streamToWs = options?.streamToWs ?? true;
    if (this.startingMic && this.startingMicPromise) {
      await this.startingMicPromise;
      return;
    }
    this.muted = false;

    // Reuse existing live stream & AudioContext instead of re-initializing microphone
    if (this.hasActiveMicStream() && this.processor && this.audioCtx) {
      if (this.audioCtx.state === 'suspended') {
        await this.audioCtx.resume();
      }
      logVoiceEvent('mic.stream_reused');
      return;
    }

    this.startingMic = true;
    this.stopMicrophone();

    this.startingMicPromise = (async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });

      // If muted while permission prompt was open, immediately release stream
      if (this.muted) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }

      this.micStream = stream;
      for (const track of stream.getAudioTracks()) {
        track.onended = () => {
          logVoiceEvent('mic.track_ended', { label: track.label || 'default' }, 'warn');
          this.stopMicrophone();
          this.handlers.onMicDisconnect?.('Microphone device disconnected.');
        };
      }

      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!this.audioCtx || this.audioCtx.state === 'closed') {
        this.audioCtx = new AudioCtx();
      }
      if (this.audioCtx.state === 'suspended') {
        await this.audioCtx.resume();
      }

      const source = this.audioCtx.createMediaStreamSource(stream);
      const analyser = this.audioCtx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.65;
      const processor = this.audioCtx.createScriptProcessor(4096, 1, 1);
      const silentGain = this.audioCtx.createGain();
      silentGain.gain.value = 0;

      this.sourceNode = source;
      this.analyser = analyser;
      this.analyserData = new Uint8Array(new ArrayBuffer(analyser.frequencyBinCount));
      this.processor = processor;
      this.silentGain = silentGain;

      processor.onaudioprocess = (ev) => {
        if (this.muted || !this.streamToWs || !this.isConnected() || !this.audioCtx) return;
        const inputData = ev.inputBuffer.getChannelData(0);
        let sumSq = 0;
        for (let i = 0; i < inputData.length; i++) {
          sumSq += inputData[i] * inputData[i];
        }
        const rms = Math.sqrt(sumSq / inputData.length);
        const now = performance.now();
        if (rms >= this.speechVadThreshold) {
          this.lastUtteranceSentAt = now;
          this.measuredTurnLatency = false;
          if (!this.turnRequestLogged) {
            this.turnRequestLogged = true;
            logVoiceEvent('REQUEST_SENT', { target: 'gemini_live_ws', rms: Number(rms.toFixed(4)) });
          }
        }
        // Always stream captured PCM audio while unmuted so quiet speech is never dropped
        const pcmBuf = downsampleTo16kInt16(inputData, this.audioCtx.sampleRate);
        this.ws?.send(pcmBuf);
      };

      source.connect(analyser);
      analyser.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(this.audioCtx.destination);
      logVoiceEvent('MIC_CAPTURED', {
        sampleRate: this.audioCtx.sampleRate,
        silenceTimeoutMs: this.silenceTimeoutMs,
      });
    } catch (err) {
      this.muted = true;
      this.stopMicrophone();
      logVoiceEvent(
        'mic.start_error',
        { error: err instanceof Error ? err.message : 'mic_error' },
        'error'
      );
      if (err instanceof DOMException) {
        if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
          throw new Error('Microphone permission denied. Allow microphone access in browser settings.');
        }
        if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
          throw new Error('No microphone device found. Connect a microphone and try again.');
        }
      }
      throw err;
    } finally {
      this.startingMic = false;
      this.startingMicPromise = null;
    }
    })();
    return this.startingMicPromise;
  }

  muteMicrophone() {
    this.muted = true;
    this.stopMicrophone();
    logVoiceEvent('mic.muted');
    if (this.isConnected()) {
      try {
        this.ws?.send(JSON.stringify({ type: 'live.audio_end' }));
      } catch {
        // ignore if socket closing
      }
    }
  }

  getInputLevel(): number {
    if (this.muted || !this.analyser || !this.analyserData) return 0;
    this.analyser.getByteTimeDomainData(this.analyserData);
    let sumSq = 0;
    for (let i = 0; i < this.analyserData.length; i++) {
      const v = (this.analyserData[i] - 128) / 128;
      sumSq += v * v;
    }
    const rms = Math.sqrt(sumSq / this.analyserData.length);
    return Math.min(1, rms * 4.2);
  }

  stopMicrophone() {
    if (this.processor) {
      this.processor.onaudioprocess = null;
      this.processor.disconnect();
      this.processor = null;
    }
    if (this.analyser) {
      this.analyser.disconnect();
      this.analyser = null;
    }
    this.analyserData = null;
    if (this.sourceNode) {
      this.sourceNode.disconnect();
      this.sourceNode = null;
    }
    if (this.silentGain) {
      this.silentGain.disconnect();
      this.silentGain = null;
    }
    if (this.micStream) {
      this.micStream.getTracks().forEach((t) => {
        t.onended = null;
        t.stop();
      });
      this.micStream = null;
    }
  }

  sendText(text: string) {
    if (!this.isConnected()) return;
    this.lastUtteranceSentAt = performance.now();
    this.measuredTurnLatency = false;
    this.ws?.send(JSON.stringify({ type: 'live.text', text }));
  }

  interrupt() {
    this.stopPlaybackQueue();
    if (this.isConnected()) {
      this.ws?.send(JSON.stringify({ type: 'live.interrupt' }));
    }
  }

  private enqueuePcm24kAudio(buffer: ArrayBuffer) {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!this.audioCtx || this.audioCtx.state === 'closed') {
      this.audioCtx = new AudioCtx();
    }
    const ctx = this.audioCtx;
    const int16 = new Int16Array(buffer);
    if (int16.length === 0) return;

    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / 32768;
    }

    const audioBuffer = ctx.createBuffer(1, float32.length, 24000);
    audioBuffer.copyToChannel(float32, 0);

    const src = ctx.createBufferSource();
    src.buffer = audioBuffer;
    src.connect(ctx.destination);

    const now = ctx.currentTime;
    if (this.nextPlayTime < now) {
      this.nextPlayTime = now;
    }
    src.start(this.nextPlayTime);
    this.nextPlayTime += audioBuffer.duration;
    this.activeSources.push(src);
    src.onended = () => {
      this.activeSources = this.activeSources.filter((s) => s !== src);
    };
  }

  stopPlaybackQueue() {
    for (const src of this.activeSources) {
      try {
        src.stop();
      } catch {
        // ignore already stopped
      }
    }
    this.activeSources = [];
    this.nextPlayTime = 0;
  }

  getMicStream(): MediaStream | null {
    return this.micStream;
  }

  disconnect() {
    this.stopMicrophone();
    this.stopPlaybackQueue();
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        // ignore
      }
      this.ws = null;
    }
    this.handlers.onStatusChange?.('disconnected', null);
  }
}

export const geminiLiveClient = new GeminiLiveClient();
