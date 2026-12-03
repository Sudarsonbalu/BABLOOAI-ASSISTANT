import { Platform } from 'react-native';
import * as Speech from 'expo-speech';
import { BablooClient } from '../src/services/bablooClient';
import { NativeBridge } from '../src/services/nativeBridge';
import { VoiceService } from '../src/services/voiceService';

describe('BABLOO Mobile Client & Native Bridges', () => {
  test('Android NativeBridge routes actions and reports permissions/notifications', async () => {
    (Platform as { OS: string }).OS = 'android';
    const res = await NativeBridge.executeDeviceAction('android.app.launch', { app_name: 'whatsapp' });
    expect(res.executed).toBe(true);
    expect(res.verified).toBe(true);

    const perms = await NativeBridge.getPermissions();
    expect(perms.length).toBe(2);
    expect(perms[1].status).toBe('denied');

    const notifs = await NativeBridge.getNotifications();
    expect(notifs[0].sender).toBe('Arun');
    expect(notifs[0].can_reply).toBe(true);
  });

  test('iOS NativeBridge isolates iOS-supported paths without breaking', async () => {
    (Platform as { OS: string }).OS = 'ios';
    const bat = await NativeBridge.executeDeviceAction('mobile.battery.read');
    expect(bat.verified).toBe(true);
    expect(bat.message).toContain('82 percent');

    const perms = await NativeBridge.getPermissions();
    expect(perms.some((p) => p.permission_key === 'ios.face_id')).toBe(true);

    // Android-only notification reading returns empty safely on iOS
    const notifs = await NativeBridge.getNotifications();
    expect(notifs).toEqual([]);
  });

  test('VoiceService supports English and Tamil TTS and interruptible stop', () => {
    VoiceService.speak('Your battery level is 82 percent.', 'en');
    expect(Speech.speak).toHaveBeenCalledWith(
      'Your battery level is 82 percent.',
      expect.objectContaining({ language: 'en-IN' })
    );

    VoiceService.speak('வணக்கம்', 'ta');
    expect(Speech.speak).toHaveBeenCalledWith(
      'வணக்கம்',
      expect.objectContaining({ language: 'ta-IN' })
    );

    VoiceService.stopSpeaking();
    expect(Speech.stop).toHaveBeenCalled();
  });

  test('BablooClient handles offline/unreachable backend gracefully', async () => {
    const client = new BablooClient('http://127.0.0.1:59999');
    const health = await client.checkHealth();
    expect(health.ok).toBe(false);
  });
});
