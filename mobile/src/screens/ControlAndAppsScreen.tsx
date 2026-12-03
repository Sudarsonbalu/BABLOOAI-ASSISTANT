import React, { useState } from 'react';
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { NativeBridge } from '../services/nativeBridge';
import { HologramTheme } from '../theme/hologram';

const PRIORITY_APPS = [
  'WhatsApp',
  'Telegram',
  'Gmail',
  'Messages',
  'Phone',
  'YouTube',
  'Google Maps',
  'Chrome',
  'Instagram',
  'Camera',
];

export const ControlAndAppsScreen: React.FC = () => {
  const [lastResult, setLastResult] = useState<string>('Ready for verified device commands.');

  const runNative = async (action: string, params: Record<string, unknown> = {}) => {
    const res = await NativeBridge.executeDeviceAction(action, params);
    setLastResult(`${res.verified ? '[VERIFIED]' : '[UNVERIFIED]'} ${res.message}`);
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <Text style={styles.sectionTitle}>DEVICE TELEMETRY & CONTROLS</Text>
      <View style={styles.resultBox}>
        <Text style={styles.resultText}>{lastResult}</Text>
      </View>

      <View style={styles.grid}>
        <Pressable onPress={() => runNative('mobile.battery.read')} style={styles.tile}>
          <Text style={styles.tileText}>Battery Level</Text>
        </Pressable>
        <Pressable onPress={() => runNative('mobile.storage.read')} style={styles.tile}>
          <Text style={styles.tileText}>Phone Storage</Text>
        </Pressable>
        <Pressable onPress={() => runNative('mobile.volume.set', { percent: 50 })} style={styles.tile}>
          <Text style={styles.tileText}>Volume 50%</Text>
        </Pressable>
        <Pressable onPress={() => runNative('android.settings.open', { panel: 'wifi' })} style={styles.tile}>
          <Text style={styles.tileText}>Wi-Fi Panel</Text>
        </Pressable>
        <Pressable onPress={() => runNative('android.settings.open', { panel: 'bluetooth' })} style={styles.tile}>
          <Text style={styles.tileText}>Bluetooth Settings</Text>
        </Pressable>
        <Pressable onPress={() => runNative('android.settings.open', { panel: 'mobile_data' })} style={styles.tile}>
          <Text style={styles.tileText}>Mobile Data</Text>
        </Pressable>
      </View>

      <Text style={styles.sectionTitle}>PRIORITY APPLICATIONS</Text>
      <View style={styles.grid}>
        {PRIORITY_APPS.map((app) => (
          <Pressable
            key={app}
            onPress={() =>
              runNative(Platform.OS === 'ios' ? 'ios.url.open' : 'android.app.launch', {
                app_name: app.toLowerCase(),
              })
            }
            style={styles.appTile}
          >
            <Text style={styles.appText}>{app}</Text>
          </Pressable>
        ))}
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: HologramTheme.colors.bg },
  content: { padding: 16, paddingBottom: 32 },
  sectionTitle: {
    color: HologramTheme.colors.cyan,
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.5,
    marginTop: 12,
    marginBottom: 10,
  },
  resultBox: {
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  resultText: { color: HologramTheme.colors.textPrimary, fontSize: 13 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  tile: {
    width: '48%',
    backgroundColor: HologramTheme.colors.surfaceElevated,
    borderWidth: 1,
    borderColor: HologramTheme.colors.electricBlue,
    borderRadius: 12,
    padding: 14,
  },
  tileText: { color: HologramTheme.colors.textPrimary, fontWeight: '700', fontSize: 13 },
  appTile: {
    width: '48%',
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    borderRadius: 12,
    padding: 12,
  },
  appText: { color: HologramTheme.colors.cyan, fontWeight: '700', fontSize: 13 },
});
