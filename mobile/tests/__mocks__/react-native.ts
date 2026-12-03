export const Platform = { OS: 'android' as 'android' | 'ios' };
export const NativeModules = {
  DeviceActionEngine: {
    executeAction: jest.fn(async (actionName: string) => ({
      action_name: actionName,
      executed: true,
      verified: true,
      message: `Verified ${actionName}`,
    })),
  },
  PermissionManager: {
    getPermissionStatus: jest.fn(async () => [
      { permission_key: 'android.record_audio', status: 'granted', rationale: 'Voice' },
      { permission_key: 'android.notification_listener', status: 'denied', rationale: 'Notifications' },
    ]),
  },
  NotificationIntelligence: {
    getNotifications: jest.fn(async () => [
      {
        notification_key: 'wa_1',
        package_name: 'com.whatsapp',
        app_name: 'WhatsApp',
        sender: 'Arun',
        preview: 'Call me later',
        can_reply: true,
      },
    ]),
  },
  BablooDeviceModule: {
    getBatteryAndTelemetry: jest.fn(async () => ({
      action_name: 'mobile.battery.read',
      executed: true,
      verified: true,
      message: 'Your battery level is 82 percent.',
      evidence: { battery_percent: 82 },
    })),
  },
};
export class NativeEventEmitter {
  addListener() {
    return { remove: () => {} };
  }
}
