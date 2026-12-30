import { useEffect, useRef, useState } from "react";

export interface DeliveryPoint {
  latitude: string;
  longitude: string;
}

interface GoogleLatLng {
  lat(): number;
  lng(): number;
}

interface GoogleMap {
  addListener(name: string, callback: (event: { latLng?: GoogleLatLng }) => void): { remove(): void };
}

interface GoogleMarker {
  setPosition(position: { lat: number; lng: number }): void;
  setMap(map: GoogleMap | null): void;
}

interface GoogleMaps {
  Map: new (element: HTMLElement, options: object) => GoogleMap;
  Marker: new (options: object) => GoogleMarker;
}

declare global {
  interface Window {
    google?: { maps: GoogleMaps };
    pangeaMapsReady?: () => void;
    gm_authFailure?: () => void;
  }
}

let mapsPromise: Promise<GoogleMaps> | undefined;

function loadMaps(): Promise<GoogleMaps> {
  if (window.google?.maps) return Promise.resolve(window.google.maps);
  if (mapsPromise) return mapsPromise;
  const key = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
  if (!key) return Promise.reject(new Error("El mapa no está configurado. Contacta al administrador."));
  mapsPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    const timeout = window.setTimeout(() => reject(new Error("El mapa tardó demasiado en cargar.")), 15000);
    window.pangeaMapsReady = () => {
      window.clearTimeout(timeout);
      if (window.google?.maps) resolve(window.google.maps);
      else reject(new Error("No se pudo cargar Google Maps."));
    };
    window.gm_authFailure = () => {
      window.clearTimeout(timeout);
      window.dispatchEvent(new Event("pangea-maps-auth-error"));
      reject(new Error("Google Maps rechazó la configuración. Contacta al administrador."));
    };
    script.onerror = () => {
      window.clearTimeout(timeout);
      reject(new Error("No se pudo cargar Google Maps."));
    };
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&loading=async&callback=pangeaMapsReady`;
    script.async = true;
    document.head.appendChild(script);
  });
  return mapsPromise;
}

export function DeliveryMap({
  center,
  value,
  onSelect,
}: {
  center: DeliveryPoint | null;
  value: DeliveryPoint | null;
  onSelect: (point: DeliveryPoint) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const onSelectRef = useRef(onSelect);
  const initial = useRef(value ?? center);
  const initialValue = useRef(value);
  const [error, setError] = useState("");
  onSelectRef.current = onSelect;

  useEffect(() => {
    let active = true;
    let marker: GoogleMarker | undefined;
    let listener: { remove(): void } | undefined;
    const authError = () => setError("Google Maps rechazó la configuración. Contacta al administrador.");
    window.addEventListener("pangea-maps-auth-error", authError);
    loadMaps()
      .then((maps) => {
        if (!active || !element.current) return;
        const point = initial.current;
        const centerPoint = point
          ? { lat: Number(point.latitude), lng: Number(point.longitude) }
          : { lat: -2.17, lng: -79.92 };
        const map = new maps.Map(element.current, { center: centerPoint, zoom: 13, streetViewControl: false });
        if (initialValue.current) marker = new maps.Marker({ map, position: centerPoint });
        listener = map.addListener("click", (event) => {
          if (!event.latLng) return;
          const position = { lat: event.latLng.lat(), lng: event.latLng.lng() };
          if (marker) marker.setPosition(position);
          else marker = new maps.Marker({ map, position });
          onSelectRef.current({ latitude: position.lat.toFixed(6), longitude: position.lng.toFixed(6) });
        });
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
      listener?.remove();
      marker?.setMap(null);
      window.removeEventListener("pangea-maps-auth-error", authError);
    };
  }, []);

  return (
    <div className="space-y-2">
      <p className="text-sm">Marca en Google Maps el punto exacto de entrega.</p>
      <div ref={element} className="h-72 w-full rounded-lg border" role="application" aria-label="Mapa para seleccionar ubicación de entrega" />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <p className="text-xs text-muted-foreground">
        La ubicación se utiliza para calcular la ruta con Google Maps.
      </p>
    </div>
  );
}
