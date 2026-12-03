import { NativeModules, Platform } from 'react-native';
import * as Battery from 'expo-battery';
import * as LocalAuthentication from 'expo-local-authentication';
import { NativeActionResult, NotificationItem, PermissionItem } from '../types/babloo';

const {
  DeviceActionEngine,
  NotificationIntelligence,
  AppLauncher,
  PermissionManager,
  ScreenControl,
  VoiceCommandRouter,
  BablooDeviceModule,
  BablooSecurityModule,
} = NativeModules;

/**
 * Platform-safe bridge to Android's 6 Kotlin native modules and iOS's Swift modules.
 * Android-specific capabilities never break iOS, and unsupported actions fail honestly.
 */
export const NativeBridge = {
  async executeDeviceAction(
    actionName: string,
    params: Record<string, unknown> = {}
  ): Promise<NativeActionResult> {
    if (Platform.OS === 'android' && DeviceActionEngine?.executeAction) {
      return DeviceActionEngine.executeAction(actionName, params);
    }

    if (Platform.OS === 'ios') {
      if (actionName === 'mobile.battery.read' || actionName === 'system.telemetry.read') {
        if (BablooDeviceModule?.getBatteryAndTelemetry) {
          return BablooDeviceModule.getBatteryAndTelemetry();
        }
        const level = await Battery.getBatteryLevelAsync();
        const pct = level >= 0 ? Math.round(level * 100) : -1;
        return {
          action_name: actionName,
          executed: pct >= 0,
          verified: pct >= 0,
          message: pct >= 0 ? `Your battery level is ${pct} percent.` : 'Battery telemetry unavailable.',
          evidence: { battery_percent: pct },
        };
      }
      if (actionName === 'mobile.storage.read' && BablooDeviceModule?.getStorageInfo) {
        return BablooDeviceModule.getStorageInfo();
      }
      if (actionName === 'ios.url.open' && BablooDeviceModule?.openSupportedApp) {
        return BablooDeviceModule.openSupportedApp(String(params.app_name || ''));
      }
      if (actionName === 'android.settings.open' && BablooDeviceModule?.openAppSettings) {
        const ok = await BablooDeviceModule.openAppSettings();
        return {
          action_name: actionName,
          executed: ok,
          verified: ok,
          message: ok ? 'Opened iOS app settings.' : 'Unable to open iOS settings.',
        };
      }
      if (actionName === 'mobile.volume.set' || actionName === 'mobile.brightness.set') {
        return {
          action_name: actionName,
          executed: false,
          verified: false,
          message: `iOS does not permit third-party apps to modify system ${actionName.includes('volume') ? 'volume' : 'brightness'}.`,
        };
      }
    }

    // Expo-compatible fallback for battery telemetry when native dev build is not compiled yet
    if (actionName === 'mobile.battery.read' || actionName === 'system.telemetry.read') {
      const level = await Battery.getBatteryLevelAsync();
      const pct = level >= 0 ? Math.round(level * 100) : -1;
      return {
        action_name: actionName,
        executed: pct >= 0,
        verified: pct >= 0,
        message: pct >= 0 ? `Your battery level is ${pct} percent.` : 'Battery telemetry unavailable.',
        evidence: { battery_percent: pct },
      };
    }

    return {
      action_name: actionName,
      executed: false,
      verified: false,
      message: `Native module unavailable for '${actionName}' on ${Platform.OS}. Build with Expo Dev Client to enable native modules.`,
    };
  },

  async getPermissions(): Promise<PermissionItem[]> {
    if (Platform.OS === 'android' && PermissionManager?.getPermissionStatus) {
      return PermissionManager.getPermissionStatus();
    }
    if (Platform.OS === 'ios') {
      return [
        {
          permission_key: 'ios.face_id',
          status: (await LocalAuthentication.hasHardwareAsync()) ? 'granted' : 'not_applicable',
          rationale: 'Face ID / Touch ID protects sensitive confirmations and Keychain secrets.',
        },
        {
          permission_key: 'android.notification_listener',
          status: 'not_applicable',
          rationale: 'iOS does not permit third-party apps to read other apps notifications.',
        },
      ];
    }
    return [];
  },

  async openPermissionSettings(permissionKey: string): Promise<boolean> {
    if (Platform.OS === 'android' && PermissionManager?.openPermissionSettings) {
      return PermissionManager.openPermissionSettings(permissionKey);
    }
    if (Platform.OS === 'ios' && BablooDeviceModule?.openAppSettings) {
      return BablooDeviceModule.openAppSettings();
    }
    return false;
  },

  async getNotifications(): Promise<NotificationItem[]> {
    if (Platform.OS === 'android' && NotificationIntelligence?.getNotifications) {
      return NotificationIntelligence.getNotifications();
    }
    return [];
  },

  async authenticateBiometric(reason: string): Promise<boolean> {
    if (Platform.OS === 'ios' && BablooSecurityModule?.authenticateWithBiometrics) {
      const res = await BablooSecurityModule.authenticateWithBiometrics(reason);
      return Boolean(res?.authenticated);
    }
    const enrolled = await LocalAuthentication.isEnrolledAsync();
    if (!enrolled) return true; // Device has no biometric enrolled; fallback to explicit tap confirmation
    const result = await LocalAuthentication.authenticateAsync({
      promptMessage: reason,
      cancelLabel: 'Cancel',
    });
    return result.success;
  },

  hasNativeVoiceModule(): boolean {
    return Platform.OS === 'android' && Boolean(VoiceCommandRouter?.startListening);
  },

  async startAndroidVoice(languageTag: string): Promise<boolean> {
    if (Platform.OS === 'android' && VoiceCommandRouter?.startListening) {
      return VoiceCommandRouter.startListening(languageTag);
    }
    return false;
  },

  async stopAndroidVoice(): Promise<boolean> {
    if (Platform.OS === 'android' && VoiceCommandRouter?.stopListening) {
      return VoiceCommandRouter.stopListening();
    }
    return false;
  },

  async getScreenInfo(): Promise<Record<string, unknown> | null> {
    if (Platform.OS === 'android' && ScreenControl?.getScreenInfo) {
      return ScreenControl.getScreenInfo();
    }
    return null;
  },

  async isAppInstalled(appNameOrPackage: string): Promise<boolean> {
    if (Platform.OS === 'android' && AppLauncher?.isAppInstalled) {
      return AppLauncher.isAppInstalled(appNameOrPackage);
    }
    return false;
  },
};
