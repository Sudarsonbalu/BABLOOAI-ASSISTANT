import React, { useEffect, useState } from 'react';
import { Pressable, SafeAreaView, StatusBar, StyleSheet, Text, View } from 'react-native';
import { ControlAndAppsScreen } from './src/screens/ControlAndAppsScreen';
import { MainOSView } from './src/screens/MainOSView';
import { NotificationsAndSecurityScreen } from './src/screens/NotificationsAndSecurityScreen';
import { PairingScreen } from './src/screens/PairingScreen';
import { useBablooStore } from './src/store/useBablooStore';
import { HologramTheme } from './src/theme/hologram';

type TabKey = 'core' | 'control' | 'security';

export default function App() {
  const { initialized, paired, bootstrap } = useBablooStore();
  const [tab, setTab] = useState<TabKey>('core');

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  if (!initialized) {
    return (
      <SafeAreaView style={styles.splash}>
        <StatusBar barStyle="light-content" />
        <Text style={styles.splashLogo}>BABLOO</Text>
        <Text style={styles.splashSub}>PERSONAL AI OPERATING SYSTEM</Text>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar barStyle="light-content" />
      {!paired ? (
        <PairingScreen />
      ) : (
        <>
          <View style={styles.content}>
            {tab === 'core' && <MainOSView />}
            {tab === 'control' && <ControlAndAppsScreen />}
            {tab === 'security' && <NotificationsAndSecurityScreen />}
          </View>
          <View style={styles.tabBar}>
            {(
              [
                ['core', 'AI CORE'],
                ['control', 'CONTROL'],
                ['security', 'SECURITY'],
              ] as [TabKey, string][]
            ).map(([key, label]) => (
              <Pressable
                key={key}
                onPress={() => setTab(key)}
                style={[styles.tabBtn, tab === key && styles.tabBtnActive]}
              >
                <Text style={[styles.tabText, tab === key && styles.tabTextActive]}>{label}</Text>
              </Pressable>
            ))}
          </View>
        </>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: HologramTheme.colors.bg },
  splash: {
    flex: 1,
    backgroundColor: HologramTheme.colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  splashLogo: { color: HologramTheme.colors.cyan, fontSize: 34, fontWeight: '900', letterSpacing: 6 },
  splashSub: { color: HologramTheme.colors.textSecondary, fontSize: 11, letterSpacing: 2, marginTop: 10 },
  content: { flex: 1 },
  tabBar: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderTopColor: HologramTheme.colors.border,
    backgroundColor: HologramTheme.colors.surface,
    paddingVertical: 8,
    paddingHorizontal: 10,
    gap: 8,
  },
  tabBtn: { flex: 1, alignItems: 'center', paddingVertical: 8, borderRadius: 10 },
  tabBtnActive: { backgroundColor: 'rgba(0, 240, 255, 0.14)' },
  tabText: { color: HologramTheme.colors.textSecondary, fontSize: 11, fontWeight: '800' },
  tabTextActive: { color: HologramTheme.colors.cyan },
});
