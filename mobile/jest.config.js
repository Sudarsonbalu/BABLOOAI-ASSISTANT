module.exports = {
  preset: 'ts-jest',
  testEnvironment: 'node',
  testMatch: ['**/tests/**/*.test.ts'],
  moduleNameMapper: {
    '^react-native$': '<rootDir>/tests/__mocks__/react-native.ts',
    '^expo-battery$': '<rootDir>/tests/__mocks__/expo-battery.ts',
    '^expo-local-authentication$': '<rootDir>/tests/__mocks__/expo-local-authentication.ts',
    '^expo-speech$': '<rootDir>/tests/__mocks__/expo-speech.ts',
  },
};
