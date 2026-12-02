import type { CapacitorConfig } from '@capacitor/cli';

// Demo w sieci Wi-Fi: aplikacja łączy się z backendem na komputerze po http (adres ustawiany w aplikacji).
// Android: WebView na schemacie http, żeby zapytania http do serwera w sieci nie były blokowane jako „mixed content”.
const config: CapacitorConfig = {
  appId: 'pl.hobbyhorsing.mewa',
  appName: 'Mewa',
  webDir: 'dist',
  server: {
    androidScheme: 'http',
    cleartext: true,
  },
};

export default config;
