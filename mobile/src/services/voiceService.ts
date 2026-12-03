import * as Speech from 'expo-speech';
import { NativeEventEmitter, NativeModules, Platform } from 'react-native';
import { NativeBridge } from './nativeBridge';

export type VoiceLanguage = 'en-IN' | 'ta-IN';

export interface VoiceCallbacks {
  onRms?: (rms: number) => void;
  onPartial?: (text: string) => void;
  onResult?: (text: string) => void;
  onError?: (code: number) => void;
  onEnd?: () => void;
}

/**
 * Bilingual (English + Tamil) interruptible TTS and manually activated STT router.
 */
export const VoiceService = {
  speak(text: string, language: string = 'en', onDone?: () => void) {
    Speech.stop();
    const langTag = language.startsWith('ta') ? 'ta-IN' : 'en-IN';
    Speech.speak(text, {
      language: langTag,
      pitch: 0.96,
      rate: 0.98,
      onDone,
      onStopped: onDone,
      onError: onDone,
    });
  },

  stopSpeaking() {
    Speech.stop();
    if (Platform.OS === 'android' && NativeModules.VoiceCommandRouter?.stopSpeaking) {
      NativeModules.VoiceCommandRouter.stopSpeaking();
    }
  },

  subscribeAndroidEvents(callbacks: VoiceCallbacks): () => void {
    if (Platform.OS !== 'android' || !NativeModules.VoiceCommandRouter) {
      return () => {};
    }
    const emitter = new NativeEventEmitter(NativeModules.VoiceCommandRouter);
    const subs = [
      emitter.addListener('onVoiceRms', (e: unknown) =>
        callbacks.onRms?.(Number((e as { rms?: number } | null)?.rms ?? 0))
      ),
      emitter.addListener('onVoicePartial', (e: unknown) =>
        callbacks.onPartial?.(String((e as { text?: string } | null)?.text ?? ''))
      ),
      emitter.addListener('onVoiceResult', (e: unknown) =>
        callbacks.onResult?.(String((e as { text?: string } | null)?.text ?? ''))
      ),
      emitter.addListener('onVoiceError', (e: unknown) =>
        callbacks.onError?.(Number((e as { code?: number } | null)?.code ?? -1))
      ),
      emitter.addListener('onVoiceEnd', () => callbacks.onEnd?.()),
    ];
    return () => subs.forEach((s) => s.remove());
  },

  async startListening(language: VoiceLanguage): Promise<boolean> {
    if (NativeBridge.hasNativeVoiceModule()) {
      return NativeBridge.startAndroidVoice(language);
    }
    return false;
  },

  async stopListening(): Promise<boolean> {
    return NativeBridge.stopAndroidVoice();
  },
};
