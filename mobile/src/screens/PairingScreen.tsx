import React, { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { bablooClient, useBablooStore } from '../store/useBablooStore';
import { HologramTheme } from '../theme/hologram';

export const PairingScreen: React.FC = () => {
  const { serverUrl, setServerUrl, pairWithCode } = useBablooStore();
  const [urlInput, setUrlInput] = useState(serverUrl);
  const [deviceName, setDeviceName] = useState(
    Platform.OS === 'ios' ? 'Sudarson iPhone' : 'Sudarson Android'
  );
  const [code, setCode] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  const handleGenerateLocalCode = async () => {
    try {
      await setServerUrl(urlInput.trim());
      const scopes =
        Platform.OS === 'ios'
          ? ['command:execute', 'device:read', 'memory:read', 'memory:write', 'ios:control']
          : [
              'command:execute',
              'device:read',
              'memory:read',
              'memory:write',
              'android:control',
              'android:notifications',
            ];
      const res = await bablooClient.initPairing(
        deviceName.trim(),
        Platform.OS === 'ios' ? 'ios' : 'android',
        scopes
      );
      setCode(res.code);
      setStatusMsg(`Pairing code generated (expires ${new Date(res.expires_at).toLocaleTimeString()}).`);
    } catch (e: unknown) {
      setStatusMsg(`Failed to reach backend: ${(e as Error).message}`);
    }
  };

  const handleCompletePairing = async () => {
    try {
      await setServerUrl(urlInput.trim());
      await pairWithCode(code.trim(), deviceName.trim());
      setStatusMsg('Device paired and JWT stored securely.');
    } catch (e: unknown) {
      setStatusMsg(`Pairing failed: ${(e as Error).message}`);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>BABLOO DEVICE PAIRING</Text>
      <Text style={styles.subtitle}>
        Connect this {Platform.OS === 'ios' ? 'iPhone' : 'Android'} node to your central BABLOO AI Brain.
      </Text>

      <Text style={styles.label}>BACKEND URL</Text>
      <TextInput
        value={urlInput}
        onChangeText={setUrlInput}
        style={styles.input}
        placeholder="http://10.0.2.2:8000"
        placeholderTextColor={HologramTheme.colors.textMuted}
        autoCapitalize="none"
      />

      <Text style={styles.label}>DEVICE NAME</Text>
      <TextInput
        value={deviceName}
        onChangeText={setDeviceName}
        style={styles.input}
        placeholder="Sudarson Mobile"
        placeholderTextColor={HologramTheme.colors.textMuted}
      />

      <Text style={styles.label}>PAIRING CODE (OR QR PAYLOAD)</Text>
      <TextInput
        value={code}
        onChangeText={setCode}
        style={styles.input}
        placeholder="8-CHAR CODE"
        placeholderTextColor={HologramTheme.colors.textMuted}
        autoCapitalize="characters"
      />

      <View style={styles.row}>
        <Pressable onPress={handleGenerateLocalCode} style={styles.secondaryBtn}>
          <Text style={styles.secondaryText}>INIT CODE</Text>
        </Pressable>
        <Pressable onPress={handleCompletePairing} style={styles.primaryBtn}>
          <Text style={styles.primaryText}>PAIR & CONNECT</Text>
        </Pressable>
      </View>

      {statusMsg ? <Text style={styles.status}>{statusMsg}</Text> : null}
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: HologramTheme.colors.bg, padding: 20, justifyContent: 'center' },
  title: { color: HologramTheme.colors.cyan, fontSize: 22, fontWeight: '900', letterSpacing: 2 },
  subtitle: { color: HologramTheme.colors.textSecondary, fontSize: 13, marginTop: 6, marginBottom: 20 },
  label: { color: HologramTheme.colors.textSecondary, fontSize: 11, fontWeight: '700', marginTop: 12 },
  input: {
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    borderRadius: 10,
    color: HologramTheme.colors.textPrimary,
    padding: 12,
    marginTop: 6,
  },
  row: { flexDirection: 'row', gap: 12, marginTop: 22 },
  secondaryBtn: {
    flex: 1,
    borderWidth: 1,
    borderColor: HologramTheme.colors.cyan,
    borderRadius: 10,
    paddingVertical: 13,
    alignItems: 'center',
  },
  secondaryText: { color: HologramTheme.colors.cyan, fontWeight: '800' },
  primaryBtn: {
    flex: 1,
    backgroundColor: HologramTheme.colors.cyan,
    borderRadius: 10,
    paddingVertical: 13,
    alignItems: 'center',
  },
  primaryText: { color: '#04070D', fontWeight: '900' },
  status: { color: HologramTheme.colors.emerald, marginTop: 16, fontSize: 12, textAlign: 'center' },
});
