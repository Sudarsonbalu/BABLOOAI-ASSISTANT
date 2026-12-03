import React, { useEffect, useState } from 'react';
import {
  FlatList,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { HologramCore } from '../components/HologramCore';
import { VoiceService } from '../services/voiceService';
import { useBablooStore } from '../store/useBablooStore';
import { HologramTheme } from '../theme/hologram';

export const MainOSView: React.FC = () => {
  const {
    wsConnected,
    backendOnline,
    ollamaAvailable,
    privacyMode,
    micActive,
    isSpeaking,
    voiceLanguage,
    voiceRms,
    history,
    pendingConfirmations,
    setVoiceLanguage,
    togglePrivacyMode,
    emergencyStop,
    sendCommand,
    resolveConfirmation,
  } = useBablooStore();

  const [input, setInput] = useState('');
  const [partialSpeech, setPartialSpeech] = useState('');

  useEffect(() => {
    const unsub = VoiceService.subscribeAndroidEvents({
      onRms: (rms) => useBablooStore.setState({ voiceRms: rms }),
      onPartial: (text) => setPartialSpeech(text),
      onResult: (text) => {
        setPartialSpeech('');
        useBablooStore.setState({ micActive: false });
        if (text.trim()) {
          sendCommand(text.trim());
        }
      },
      onError: () => {
        setPartialSpeech('');
        useBablooStore.setState({ micActive: false });
      },
      onEnd: () => useBablooStore.setState({ micActive: false }),
    });
    return unsub;
  }, [sendCommand]);

  const handleMicPress = async () => {
    if (privacyMode) return;
    if (micActive) {
      await VoiceService.stopListening();
      useBablooStore.setState({ micActive: false });
      return;
    }
    const started = await VoiceService.startListening(voiceLanguage);
    useBablooStore.setState({ micActive: started });
  };

  const handleSend = () => {
    const trimmed = input.trim();
    if (!trimmed) return;
    setInput('');
    sendCommand(trimmed);
  };

  return (
    <View style={styles.container}>
      {/* Status HUD */}
      <View style={styles.statusRow}>
        <View style={styles.badge}>
          <View
            style={[
              styles.dot,
              { backgroundColor: wsConnected ? HologramTheme.colors.emerald : HologramTheme.colors.amber },
            ]}
          />
          <Text style={styles.badgeText}>{wsConnected ? 'WS LINKED' : backendOnline ? 'HTTP ONLY' : 'OFFLINE'}</Text>
        </View>
        <View style={styles.badge}>
          <Text style={styles.badgeText}>{ollamaAvailable ? 'OLLAMA READY' : 'CORE HYBRID'}</Text>
        </View>
        <Pressable onPress={togglePrivacyMode} style={[styles.badge, privacyMode && styles.privacyActive]}>
          <Text style={styles.badgeText}>{privacyMode ? 'PRIVACY ON' : 'PRIVACY'}</Text>
        </Pressable>
        <Pressable onPress={emergencyStop} style={styles.stopBtn}>
          <Text style={styles.stopText}>STOP</Text>
        </Pressable>
      </View>

      {/* Holographic Core */}
      <HologramCore
        micActive={micActive}
        isSpeaking={isSpeaking}
        connected={wsConnected}
        rms={voiceRms}
        onPressMic={handleMicPress}
        onStopSpeaking={() => {
          VoiceService.stopSpeaking();
          useBablooStore.setState({ isSpeaking: false });
        }}
      />

      {/* Bilingual Toggle */}
      <View style={styles.langRow}>
        <Pressable
          onPress={() => setVoiceLanguage('en-IN')}
          style={[styles.langBtn, voiceLanguage === 'en-IN' && styles.langBtnActive]}
        >
          <Text style={styles.langText}>ENGLISH</Text>
        </Pressable>
        <Pressable
          onPress={() => setVoiceLanguage('ta-IN')}
          style={[styles.langBtn, voiceLanguage === 'ta-IN' && styles.langBtnActive]}
        >
          <Text style={styles.langText}>தமிழ் (TAMIL)</Text>
        </Pressable>
      </View>

      {partialSpeech ? <Text style={styles.partialText}>{partialSpeech}</Text> : null}

      {/* Inline Pending Confirmation Banner */}
      {pendingConfirmations.length > 0 && (
        <View style={styles.confirmCard}>
          <Text style={styles.confirmTitle}>
            CONFIRMATION REQUIRED ({pendingConfirmations[0].risk_level.toUpperCase()})
          </Text>
          <Text style={styles.confirmDesc}>
            {pendingConfirmations[0].action_name} — {JSON.stringify(pendingConfirmations[0].parameters)}
          </Text>
          <View style={styles.confirmActions}>
            <Pressable
              onPress={() => resolveConfirmation(pendingConfirmations[0].id, 'approve')}
              style={styles.approveBtn}
            >
              <Text style={styles.btnText}>APPROVE</Text>
            </Pressable>
            <Pressable
              onPress={() => resolveConfirmation(pendingConfirmations[0].id, 'deny')}
              style={styles.denyBtn}
            >
              <Text style={styles.btnText}>DENY</Text>
            </Pressable>
          </View>
        </View>
      )}

      {/* Conversation History */}
      <FlatList
        data={history}
        keyExtractor={(item) => item.id}
        inverted
        style={styles.list}
        renderItem={({ item }) => (
          <View style={[styles.msgCard, item.role === 'user' ? styles.userMsg : styles.bablooMsg]}>
            <View style={styles.msgHeader}>
              <Text style={styles.msgRole}>{item.role === 'user' ? 'YOU' : 'BABLOO'}</Text>
              {item.responseType ? (
                <Text style={styles.msgTag}>
                  {item.verified ? 'VERIFIED ACTION' : item.responseType.toUpperCase()}
                </Text>
              ) : null}
            </View>
            <Text style={styles.msgText}>{item.text}</Text>
          </View>
        )}
      />

      {/* Command Input */}
      <View style={styles.inputRow}>
        <TextInput
          value={input}
          onChangeText={setInput}
          placeholder="Command BABLOO (e.g. Tell me my battery level)..."
          placeholderTextColor={HologramTheme.colors.textMuted}
          style={styles.input}
          onSubmitEditing={handleSend}
        />
        <Pressable onPress={handleSend} style={styles.sendBtn}>
          <Text style={styles.sendText}>EXEC</Text>
        </Pressable>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: HologramTheme.colors.bg, padding: 14 },
  statusRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 },
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: 999,
  },
  privacyActive: { borderColor: HologramTheme.colors.amber },
  dot: { width: 7, height: 7, borderRadius: 4 },
  badgeText: { color: HologramTheme.colors.textPrimary, fontSize: 10, fontWeight: '700' },
  stopBtn: {
    backgroundColor: 'rgba(239,68,68,0.2)',
    borderWidth: 1,
    borderColor: HologramTheme.colors.crimson,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
  },
  stopText: { color: HologramTheme.colors.crimson, fontSize: 10, fontWeight: '800' },
  langRow: { flexDirection: 'row', justifyContent: 'center', gap: 10, marginBottom: 8 },
  langBtn: {
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    backgroundColor: HologramTheme.colors.surface,
  },
  langBtnActive: { borderColor: HologramTheme.colors.cyan, backgroundColor: 'rgba(0,240,255,0.12)' },
  langText: { color: HologramTheme.colors.textPrimary, fontSize: 11, fontWeight: '700' },
  partialText: { color: HologramTheme.colors.cyan, textAlign: 'center', fontSize: 12, marginBottom: 6 },
  confirmCard: {
    backgroundColor: 'rgba(245, 158, 11, 0.12)',
    borderWidth: 1,
    borderColor: HologramTheme.colors.amber,
    borderRadius: 12,
    padding: 10,
    marginBottom: 8,
  },
  confirmTitle: { color: HologramTheme.colors.amber, fontSize: 11, fontWeight: '800' },
  confirmDesc: { color: HologramTheme.colors.textPrimary, fontSize: 12, marginVertical: 4 },
  confirmActions: { flexDirection: 'row', gap: 10, marginTop: 4 },
  approveBtn: {
    backgroundColor: HologramTheme.colors.emerald,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 8,
  },
  denyBtn: {
    backgroundColor: HologramTheme.colors.crimson,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 8,
  },
  btnText: { color: '#04070D', fontSize: 11, fontWeight: '800' },
  list: { flex: 1, marginVertical: 6 },
  msgCard: {
    padding: 10,
    borderRadius: 12,
    marginBottom: 8,
    borderWidth: 1,
  },
  userMsg: {
    backgroundColor: HologramTheme.colors.surfaceElevated,
    borderColor: HologramTheme.colors.electricBlue,
    alignSelf: 'flex-end',
    maxWidth: '86%',
  },
  bablooMsg: {
    backgroundColor: HologramTheme.colors.surface,
    borderColor: HologramTheme.colors.border,
    alignSelf: 'flex-start',
    maxWidth: '92%',
  },
  msgHeader: { flexDirection: 'row', justifyContent: 'space-between', gap: 10, marginBottom: 4 },
  msgRole: { color: HologramTheme.colors.cyan, fontSize: 10, fontWeight: '800' },
  msgTag: { color: HologramTheme.colors.emerald, fontSize: 9, fontWeight: '700' },
  msgText: { color: HologramTheme.colors.textPrimary, fontSize: 14, lineHeight: 20 },
  inputRow: { flexDirection: 'row', gap: 8, alignItems: 'center' },
  input: {
    flex: 1,
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    borderRadius: 12,
    color: HologramTheme.colors.textPrimary,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  sendBtn: {
    backgroundColor: HologramTheme.colors.cyan,
    paddingHorizontal: 16,
    paddingVertical: 11,
    borderRadius: 12,
  },
  sendText: { color: '#04070D', fontWeight: '900', fontSize: 12 },
});
