import { logVoiceEvent } from './voiceLogger';

export type WebVoiceLang = 'ta-IN' | 'ml-IN' | 'te-IN' | 'kn-IN' | 'hi-IN' | 'en-IN';
export type PlaybackState = 'idle' | 'playing' | 'paused';

interface SpeechRecognitionResultEvent {
  resultIndex?: number;
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal?: boolean }>;
}

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

export function mapLanguageToLocale(lang: string): WebVoiceLang {
  const l = lang.toLowerCase();
  if (l.startsWith('ta') || l === 'tanglish') return 'ta-IN';
  if (l.startsWith('ml')) return 'ml-IN';
  if (l.startsWith('te')) return 'te-IN';
  if (l.startsWith('kn')) return 'kn-IN';
  if (l.startsWith('hi')) return 'hi-IN';
  return 'en-IN';
}

const TANGLISH_WORDS = new Set([
  'vanakkam', 'epdi', 'eppadi', 'irukka', 'irukkeenga', 'irukku', 'enna', 'enakku',
  'panni', 'pannu', 'pannunga', 'pannalam', 'pannuvom', 'kudu', 'kodunga', 'sollu',
  'sollunga', 'machi', 'machan', 'thala', 'sari', 'seri', 'aama', 'illa', 'illai',
  'romba', 'nalla', 'konjam', 'venum', 'vendaam', 'podu', 'adhukku', 'apram',
  'neenga', 'naan', 'unga', 'unakku', 'inga', 'anga', 'intha', 'antha', 'naalaikku',
]);

export function detectMessageLanguage(text: string): 'ta' | 'ml' | 'te' | 'kn' | 'hi' | 'tanglish' | 'en' {
  if (/[\u0B80-\u0BFF]/.test(text)) return 'ta';
  if (/[\u0D00-\u0D7F]/.test(text)) return 'ml';
  if (/[\u0C00-\u0C7F]/.test(text)) return 'te';
  if (/[\u0C80-\u0CFF]/.test(text)) return 'kn';
  if (/[\u0900-\u097F]/.test(text)) return 'hi';
  const words = text.toLowerCase().match(/[a-z]+/g) || [];
  if (words.some((w) => TANGLISH_WORDS.has(w))) return 'tanglish';
  return 'en';
}

class WebVoiceService {
  private recognition: SpeechRecognitionInstance | null = null;
  private audioEl: HTMLAudioElement | null = null;
  private objectUrl: string | null = null;
  private audioQueue: Blob[] = [];
  private queueOnEmpty: (() => void) | null = null;
  private keepAlive = false;
  private restartTimer: ReturnType<typeof setTimeout> | null = null;
  private silenceTimer: ReturnType<typeof setTimeout> | null = null;
  private pendingBuffer = '';
  private lastSubmittedSegment = '';
  private lastProcessedResultIdx = -1;
  private silenceTimeoutMs = 450;
  private activeLang: WebVoiceLang = 'en-IN';
  private activeHandlers: {
    onInterim?: (text: string) => void;
    onFinal: (text: string) => void;
    onError: (err: string) => void;
    onEnd: () => void;
  } | null = null;
  public onPlaybackStateChange: ((state: PlaybackState) => void) | null = null;

  setSilenceTimeoutMs(ms: number) {
    this.silenceTimeoutMs = Math.max(300, Math.min(5000, ms));
  }

  private clearTimers() {
    if (this.restartTimer) {
      clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
  }

  private flushPendingBuffer() {
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
    const text = this.pendingBuffer.trim();
    this.pendingBuffer = '';
    if (!text) return;
    if (text === this.lastSubmittedSegment) return;
    this.lastSubmittedSegment = text;
    logVoiceEvent('TRANSCRIPTION_RECEIVED', { source: 'web_speech', chars: text.length, lang: this.activeLang });
    this.activeHandlers?.onFinal(text);
  }

  private scheduleSilenceFlush() {
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
    }
    this.silenceTimer = setTimeout(() => {
      this.flushPendingBuffer();
    }, this.silenceTimeoutMs);
  }

  isRecognitionSupported(): boolean {
    return getSpeechRecognitionCtor() !== null;
  }

  async requestMicPermission(): Promise<{ granted: boolean; error?: string }> {
    if (!navigator.mediaDevices?.getUserMedia) {
      return { granted: false, error: 'Browser MediaDevices API unavailable.' };
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      return { granted: true };
    } catch (err) {
      return {
        granted: false,
        error: err instanceof Error ? err.message : 'Microphone permission denied.',
      };
    }
  }

  private spawnRecognition(): boolean {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor || !this.activeHandlers) return false;

    const rec = new Ctor();
    rec.lang = this.activeLang;
    rec.interimResults = true;
    rec.continuous = true;
    this.lastProcessedResultIdx = -1;

    rec.onresult = (event) => {
      const startIdx = typeof event.resultIndex === 'number' ? event.resultIndex : 0;
      let interimText = '';

      for (let i = startIdx; i < event.results.length; i++) {
        const result = event.results[i];
        if (!result || !result[0]) continue;
        const transcript = result[0].transcript.trim();
        if (!transcript) continue;

        if (result.isFinal) {
          if (i <= this.lastProcessedResultIdx) continue;
          this.lastProcessedResultIdx = i;
          this.pendingBuffer = this.pendingBuffer ? `${this.pendingBuffer} ${transcript}` : transcript;
          this.lastSubmittedSegment = '';
          this.scheduleSilenceFlush();
          logVoiceEvent('stt.segment_final', { idx: i, bufferedChars: this.pendingBuffer.length });
        } else {
          interimText = interimText ? `${interimText} ${transcript}` : transcript;
        }
      }

      if (interimText || this.pendingBuffer) {
        const combined = [this.pendingBuffer, interimText].filter(Boolean).join(' ').trim();
        if (combined) {
          this.activeHandlers?.onInterim?.(combined);
        }
        if (interimText) {
          // User is still actively speaking -> delay silence flush
          this.scheduleSilenceFlush();
        }
      }
    };

    rec.onerror = (e) => {
      const code = e.error || 'unknown';
      // Do NOT treat silence ('no-speech') or benign aborts as fatal errors or mute triggers
      if (code === 'no-speech' || code === 'aborted') {
        logVoiceEvent('stt.nonfatal_notice', { code });
        return;
      }
      if (code === 'not-allowed' || code === 'service-not-allowed' || code === 'audio-capture') {
        logVoiceEvent('stt.fatal_error', { code }, 'error');
        this.keepAlive = false;
        this.clearTimers();
        this.activeHandlers?.onError(
          code === 'audio-capture'
            ? 'No microphone audio captured. Check your microphone device.'
            : 'Microphone permission denied in browser settings.'
        );
        return;
      }
      logVoiceEvent('stt.recoverable_error', { code }, 'warn');
    };

    rec.onend = () => {
      if (this.recognition !== rec) {
        return;
      }
      this.recognition = null;
      if (this.keepAlive) {
        // Browser ended a continuous recognition session naturally -> seamlessly restart
        logVoiceEvent('stt.auto_restart', { lang: this.activeLang });
        this.restartTimer = setTimeout(() => {
          if (this.keepAlive) {
            this.spawnRecognition();
          }
        }, 150);
      } else {
        this.flushPendingBuffer();
        this.activeHandlers?.onEnd();
      }
    };

    this.recognition = rec;
    try {
      rec.start();
      logVoiceEvent('MIC_CAPTURED', { mode: 'web_speech', lang: this.activeLang });
      return true;
    } catch (err) {
      logVoiceEvent(
        'stt.start_failed',
        { error: err instanceof Error ? err.message : 'start_failed' },
        'warn'
      );
      return false;
    }
  }

  startListening(
    lang: WebVoiceLang,
    handlers: {
      onInterim?: (text: string) => void;
      onFinal: (text: string) => void;
      onError: (err: string) => void;
      onEnd: () => void;
    },
    options?: { silenceTimeoutMs?: number }
  ): boolean {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      handlers.onError('Web Speech Recognition is not supported in this browser.');
      return false;
    }

    this.stopListening();
    if (options?.silenceTimeoutMs) {
      this.setSilenceTimeoutMs(options.silenceTimeoutMs);
    }
    this.activeLang = lang;
    this.activeHandlers = handlers;
    this.keepAlive = true;
    this.pendingBuffer = '';
    this.lastSubmittedSegment = '';
    logVoiceEvent('stt.start', { lang, silenceTimeoutMs: this.silenceTimeoutMs });
    return this.spawnRecognition();
  }

  stopListening() {
    this.keepAlive = false;
    this.clearTimers();
    this.flushPendingBuffer();
    if (this.recognition) {
      const rec = this.recognition;
      this.recognition = null;
      try {
        rec.stop();
      } catch {
        // ignore
      }
    }
    logVoiceEvent('stt.stop');
  }

  getAvailableVoices(): SpeechSynthesisVoice[] {
    if (!('speechSynthesis' in window)) return [];
    return window.speechSynthesis.getVoices();
  }

  hasLocalVoiceFor(locale: WebVoiceLang): boolean {
    const prefix = locale.split('-')[0].toLowerCase();
    return this.getAvailableVoices().some((v) => v.lang.toLowerCase().startsWith(prefix));
  }

  async playAudioBlob(blob: Blob, onEnd?: () => void): Promise<void> {
    this.stopSpeaking();
    this.audioQueue = [];
    this.queueOnEmpty = onEnd ?? null;
    await this.playSingleQueuedBlob(blob);
  }

  async enqueueAudioBlob(blob: Blob, onQueueEmpty?: () => void): Promise<void> {
    if (onQueueEmpty) {
      this.queueOnEmpty = onQueueEmpty;
    }
    if (this.audioEl) {
      this.audioQueue.push(blob);
      return;
    }
    await this.playSingleQueuedBlob(blob);
  }

  private async playSingleQueuedBlob(blob: Blob): Promise<void> {
    this.cleanupAudio();
    const url = URL.createObjectURL(blob);
    this.objectUrl = url;
    const audio = new Audio(url);
    this.audioEl = audio;

    const advanceOrFinish = () => {
      this.cleanupAudio();
      const next = this.audioQueue.shift();
      if (next) {
        void this.playSingleQueuedBlob(next);
        return;
      }
      logVoiceEvent('TTS_COMPLETED', { source: 'edge_tts' });
      this.onPlaybackStateChange?.('idle');
      const cb = this.queueOnEmpty;
      this.queueOnEmpty = null;
      cb?.();
    };

    audio.onplay = () => {
      logVoiceEvent('TTS_STARTED', { source: 'edge_tts', bytes: blob.size });
      this.onPlaybackStateChange?.('playing');
    };
    audio.onpause = () => {
      if (!audio.ended && audio.currentTime > 0) {
        this.onPlaybackStateChange?.('paused');
      }
    };
    audio.onended = advanceOrFinish;
    audio.onerror = () => {
      logVoiceEvent('tts.play_error', undefined, 'warn');
      advanceOrFinish();
    };

    try {
      await audio.play();
    } catch (err) {
      logVoiceEvent(
        'tts.play_rejected',
        { error: err instanceof Error ? err.message : 'play_rejected' },
        'warn'
      );
      advanceOrFinish();
      throw err;
    }
  }

  speakLocal(
    text: string,
    lang: string = 'en-IN',
    options: {
      rate?: number;
      voiceURI?: string | null;
      onEnd?: () => void;
      onTtsUnavailable?: (reason: string) => void;
    } = {}
  ): boolean {
    if (!('speechSynthesis' in window)) {
      options.onTtsUnavailable?.('SpeechSynthesis unavailable in this browser.');
      options.onEnd?.();
      return false;
    }

    const locale = mapLanguageToLocale(lang);
    const prefix = locale.split('-')[0].toLowerCase();
    const voices = this.getAvailableVoices();
    const matchingVoice = voices.find((v) => v.lang.toLowerCase().startsWith(prefix));

    if (!matchingVoice) {
      options.onTtsUnavailable?.(
        `No local TTS voice installed for '${locale}'. Enable Cloud Neural TTS or install the OS voice pack.`
      );
      options.onEnd?.();
      return false;
    }

    this.stopSpeaking();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = locale;
    if (options.voiceURI) {
      const chosen = voices.find((v) => v.voiceURI === options.voiceURI);
      if (chosen && chosen.lang.toLowerCase().startsWith(prefix)) {
        utter.voice = chosen;
      } else {
        utter.voice = matchingVoice;
      }
    } else {
      utter.voice = matchingVoice;
    }
    utter.pitch = 0.92;
    utter.rate = options.rate ?? 1.0;
    utter.onstart = () => this.onPlaybackStateChange?.('playing');
    utter.onpause = () => this.onPlaybackStateChange?.('paused');
    utter.onresume = () => this.onPlaybackStateChange?.('playing');
    utter.onend = () => {
      this.onPlaybackStateChange?.('idle');
      options.onEnd?.();
    };
    utter.onerror = () => {
      this.onPlaybackStateChange?.('idle');
      options.onEnd?.();
    };
    window.speechSynthesis.speak(utter);
    return true;
  }

  pauseSpeaking() {
    if (this.audioEl && !this.audioEl.paused) {
      this.audioEl.pause();
      this.onPlaybackStateChange?.('paused');
      return;
    }
    if ('speechSynthesis' in window && window.speechSynthesis.speaking) {
      window.speechSynthesis.pause();
      this.onPlaybackStateChange?.('paused');
    }
  }

  resumeSpeaking() {
    if (this.audioEl && this.audioEl.paused) {
      this.audioEl.play().catch(() => {});
      this.onPlaybackStateChange?.('playing');
      return;
    }
    if ('speechSynthesis' in window && window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      this.onPlaybackStateChange?.('playing');
    }
  }

  stopSpeaking() {
    this.audioQueue = [];
    this.queueOnEmpty = null;
    this.cleanupAudio();
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    this.onPlaybackStateChange?.('idle');
  }

  private cleanupAudio() {
    if (this.audioEl) {
      this.audioEl.pause();
      this.audioEl.src = '';
      this.audioEl = null;
    }
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }
}

export const webVoice = new WebVoiceService();
