import React from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { NativeBridge } from '../services/nativeBridge';
import { useBablooStore } from '../store/useBablooStore';
import { HologramTheme } from '../theme/hologram';

export const NotificationsAndSecurityScreen: React.FC = () => {
  const {
    notifications,
    permissions,
    devices,
    memories,
    refreshDashboard,
    deleteMemoryItem,
    disconnectAndUnpair,
  } = useBablooStore();

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <View style={styles.headerRow}>
        <Text style={styles.sectionTitle}>PERMISSIONS & SECURITY</Text>
        <Pressable onPress={refreshDashboard} style={styles.refreshBtn}>
          <Text style={styles.refreshText}>SYNC</Text>
        </Pressable>
      </View>

      {permissions.map((p) => (
        <View key={p.permission_key} style={styles.card}>
          <View style={styles.rowBetween}>
            <Text style={styles.cardTitle}>{p.permission_key}</Text>
            <Text
              style={[
                styles.statusBadge,
                {
                  color:
                    p.status === 'granted' ? HologramTheme.colors.emerald : HologramTheme.colors.amber,
                },
              ]}
            >
              {p.status.toUpperCase()}
            </Text>
          </View>
          <Text style={styles.cardSub}>{p.rationale}</Text>
          {p.status === 'denied' && (
            <Pressable
              onPress={() => NativeBridge.openPermissionSettings(p.permission_key)}
              style={styles.actionBtn}
            >
              <Text style={styles.actionText}>OPEN SYSTEM SETTINGS</Text>
            </Pressable>
          )}
        </View>
      ))}

      <Text style={styles.sectionTitle}>NOTIFICATION INTELLIGENCE ({notifications.length})</Text>
      {notifications.length === 0 ? (
        <Text style={styles.emptyText}>No active supported notifications captured.</Text>
      ) : (
        notifications.map((n) => (
          <View key={n.notification_key} style={styles.card}>
            <Text style={styles.cardTitle}>
              {n.app_name} · {n.sender}
            </Text>
            <Text style={styles.cardSub}>{n.preview}</Text>
          </View>
        ))
      )}

      <Text style={styles.sectionTitle}>CONNECTED DEVICES ({devices.length})</Text>
      {devices.map((d) => (
        <View key={d.id} style={styles.card}>
          <View style={styles.rowBetween}>
            <Text style={styles.cardTitle}>
              {d.name} ({d.platform})
            </Text>
            <Text style={{ color: d.online ? HologramTheme.colors.emerald : HologramTheme.colors.textMuted }}>
              {d.online ? 'ONLINE' : 'IDLE'}
            </Text>
          </View>
        </View>
      ))}

      <Text style={styles.sectionTitle}>USER-CONTROLLED MEMORY ({memories.length})</Text>
      {memories.map((m) => (
        <View key={m.id} style={styles.card}>
          <View style={styles.rowBetween}>
            <Text style={styles.cardTitle}>{m.key}</Text>
            <Pressable onPress={() => deleteMemoryItem(m.id)}>
              <Text style={styles.deleteText}>DELETE</Text>
            </Pressable>
          </View>
          <Text style={styles.cardSub}>{m.content}</Text>
        </View>
      ))}

      <Pressable onPress={disconnectAndUnpair} style={styles.revokeBtn}>
        <Text style={styles.revokeText}>REVOKE & UNPAIR THIS DEVICE</Text>
      </Pressable>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: HologramTheme.colors.bg },
  content: { padding: 16, paddingBottom: 40 },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  sectionTitle: {
    color: HologramTheme.colors.cyan,
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.4,
    marginTop: 16,
    marginBottom: 8,
  },
  refreshBtn: {
    borderWidth: 1,
    borderColor: HologramTheme.colors.cyan,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  refreshText: { color: HologramTheme.colors.cyan, fontSize: 11, fontWeight: '700' },
  card: {
    backgroundColor: HologramTheme.colors.surface,
    borderWidth: 1,
    borderColor: HologramTheme.colors.border,
    borderRadius: 12,
    padding: 12,
    marginBottom: 8,
  },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  cardTitle: { color: HologramTheme.colors.textPrimary, fontSize: 13, fontWeight: '700' },
  cardSub: { color: HologramTheme.colors.textSecondary, fontSize: 12, marginTop: 4 },
  statusBadge: { fontSize: 11, fontWeight: '800' },
  actionBtn: {
    marginTop: 8,
    alignSelf: 'flex-start',
    borderWidth: 1,
    borderColor: HologramTheme.colors.electricBlue,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  actionText: { color: HologramTheme.colors.electricBlue, fontSize: 11, fontWeight: '700' },
  emptyText: { color: HologramTheme.colors.textMuted, fontSize: 12 },
  deleteText: { color: HologramTheme.colors.crimson, fontSize: 11, fontWeight: '800' },
  revokeBtn: {
    marginTop: 20,
    borderWidth: 1,
    borderColor: HologramTheme.colors.crimson,
    borderRadius: 12,
    padding: 14,
    alignItems: 'center',
  },
  revokeText: { color: HologramTheme.colors.crimson, fontWeight: '800', fontSize: 12 },
});
