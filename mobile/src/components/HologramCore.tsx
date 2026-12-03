import React, { useEffect, useRef } from 'react';
import { Animated, Pressable, StyleSheet, Text, View } from 'react-native';
import { HologramTheme } from '../theme/hologram';

interface HologramCoreProps {
  micActive: boolean;
  isSpeaking: boolean;
  connected: boolean;
  rms: number;
  onPressMic: () => void;
  onStopSpeaking: () => void;
}

/**
 * Futuristic circular cyan/electric-blue holographic AI core with animated waveform.
 */
export const HologramCore: React.FC<HologramCoreProps> = ({
  micActive,
  isSpeaking,
  connected,
  rms,
  onPressMic,
  onStopSpeaking,
}) => {
  const pulse = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: micActive || isSpeaking ? 1.14 : 1.05,
          duration: micActive || isSpeaking ? 550 : 1400,
          useNativeDriver: true,
        }),
        Animated.timing(pulse, {
          toValue: 1,
          duration: micActive || isSpeaking ? 550 : 1400,
          useNativeDriver: true,
        }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [micActive, isSpeaking, pulse]);

  const ringColor = micActive
    ? HologramTheme.colors.emerald
    : isSpeaking
      ? HologramTheme.colors.cyan
      : connected
        ? HologramTheme.colors.electricBlue
        : HologramTheme.colors.textMuted;

  const waveHeights = [0.35, 0.7, 1.0, 0.8, 0.45, 0.9, 0.55].map((base) => {
    const boost = micActive ? Math.min(1, Math.max(0.2, (rms + 2) / 12)) : isSpeaking ? 0.85 : 0.25;
    return Math.round(10 + base * 26 * boost);
  });

  return (
    <View style={styles.container}>
      <Animated.View
        style={[
          styles.outerRing,
          { borderColor: ringColor, transform: [{ scale: pulse }] },
        ]}
      >
        <Pressable
          onPress={isSpeaking ? onStopSpeaking : onPressMic}
          style={[styles.innerCore, { borderColor: ringColor }]}
        >
          <Text style={styles.coreTitle}>BABLOO</Text>
          <Text style={styles.coreState}>
            {micActive
              ? 'LISTENING'
              : isSpeaking
                ? 'SPEAKING (TAP STOP)'
                : connected
                  ? 'TAP TO SPEAK'
                  : 'OFFLINE MODE'}
          </Text>
        </Pressable>
      </Animated.View>

      <View style={styles.waveRow}>
        {waveHeights.map((h, idx) => (
          <View
            key={idx}
            style={[
              styles.waveBar,
              {
                height: h,
                backgroundColor: ringColor,
              },
            ]}
          />
        ))}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
  },
  outerRing: {
    width: 174,
    height: 174,
    borderRadius: 87,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(0, 240, 255, 0.04)',
    shadowColor: HologramTheme.colors.cyan,
    shadowOpacity: 0.35,
    shadowRadius: 18,
  },
  innerCore: {
    width: 138,
    height: 138,
    borderRadius: 69,
    borderWidth: 1.5,
    backgroundColor: HologramTheme.colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  coreTitle: {
    color: HologramTheme.colors.cyan,
    fontSize: 20,
    fontWeight: '800',
    letterSpacing: 3,
  },
  coreState: {
    color: HologramTheme.colors.textSecondary,
    fontSize: 10,
    fontWeight: '700',
    marginTop: 6,
    letterSpacing: 1.2,
  },
  waveRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    height: 40,
    marginTop: 12,
  },
  waveBar: {
    width: 4,
    borderRadius: 2,
  },
});
