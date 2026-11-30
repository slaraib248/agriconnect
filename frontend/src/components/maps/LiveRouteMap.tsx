import React, { useEffect, useRef } from 'react';
import L from 'leaflet';

interface LiveRouteMapProps {
  pickup: [number, number];
  delivery: [number, number];
  current?: [number, number];
  waypoints?: [number, number][];
  pickupLabel?: string;
  deliveryLabel?: string;
  currentLabel?: string;
  isDrone?: boolean;
}

export const LiveRouteMap: React.FC<LiveRouteMapProps> = ({
  pickup,
  delivery,
  current,
  waypoints,
  pickupLabel = 'Pickup',
  deliveryLabel = 'Delivery',
  currentLabel = 'Simulated GPS Vehicle',
  isDrone = false,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current).setView(current || pickup, 8);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);
    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const path = waypoints && waypoints.length >= 2 ? waypoints : [pickup, delivery];
    L.polyline(path, {
      color: isDrone ? '#d99a1e' : '#2e8b57',
      weight: 4,
      dashArray: isDrone ? '8 6' : undefined,
    }).addTo(group);

    L.circleMarker(pickup, { radius: 8, color: '#16452d', fillColor: '#2e8b57', fillOpacity: 0.9 })
      .bindPopup(pickupLabel)
      .addTo(group);

    L.circleMarker(delivery, { radius: 8, color: '#b23a2b', fillColor: '#e8b24a', fillOpacity: 0.9 })
      .bindPopup(deliveryLabel)
      .addTo(group);

    if (current) {
      const marker = L.circleMarker(current, {
        radius: 10,
        color: '#1c2b1f',
        fillColor: '#e8b24a',
        fillOpacity: 1,
        weight: 3,
      })
        .bindPopup(currentLabel)
        .addTo(group);
      marker.openPopup();
    }

    const bounds = L.latLngBounds([pickup, delivery, ...(current ? [current] : [])]);
    map.fitBounds(bounds.pad(0.25));
  }, [pickup, delivery, current, waypoints, pickupLabel, deliveryLabel, currentLabel, isDrone]);

  return <div ref={containerRef} className="h-72 w-full rounded-2xl border border-agri-border z-10" />;
};
