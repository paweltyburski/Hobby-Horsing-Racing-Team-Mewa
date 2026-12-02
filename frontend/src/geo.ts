import { Capacitor } from '@capacitor/core'
import { Geolocation } from '@capacitor/geolocation'

export type LatLng = { lat: number; lng: number }

/** Bieżąca pozycja. W aplikacji iOS/Android przez natywną wtyczkę (jedno systemowe pytanie o zgodę,
 *  bez drugiego okienka WebView podpisanego „localhost”), w przeglądarce przez navigator.geolocation. */
export async function getPosition(): Promise<LatLng | null> {
  try {
    if (Capacitor.isNativePlatform()) {
      const p = await Geolocation.getCurrentPosition({ enableHighAccuracy: true, timeout: 15000 })
      return { lat: p.coords.latitude, lng: p.coords.longitude }
    }
    return await new Promise(resolve => {
      if (!navigator.geolocation) return resolve(null)
      navigator.geolocation.getCurrentPosition(
        pos => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
        () => resolve(null),
        { enableHighAccuracy: true, timeout: 15000 },
      )
    })
  } catch {
    return null
  }
}
