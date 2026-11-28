import React, { useState } from "react";
import {
  AlertTriangle,
  Building2,
  Check,
  CheckCircle2,
  Clock,
  Compass,
  Copy,
  Factory,
  Gauge,
  MapPin,
  Navigation,
  Phone,
  Radio,
  RotateCw,
  ShieldCheck,
  Thermometer,
  Truck,
} from "lucide-react";
import { Button } from "../ui/DesignSystem";
import { apiFetch } from "../../lib/api";

export interface TrackingData {
  po_number: string;
  status: string;
  status_label: string;
  phase: string;
  progress_percent: number;
  carrier_name: string;
  tracking_number: string;
  vehicle_number: string;
  driver_contact: string;
  transport_mode: string;
  total_distance_km: number;
  remaining_distance_km: number;
  expected_delivery_date: string;
  origin: {
    facility_name: string;
    city: string;
    lat: number;
    lng: number;
  };
  destination: {
    facility_name: string;
    complex: string;
    city: string;
    pincode: string;
    lat: number;
    lng: number;
  };
  current_position: {
    location_name: string;
    city: string;
    lat: number;
    lng: number;
    speed_kmh: number;
    heading: string;
    gps_signal: string;
    telemetry_temp: string;
    last_ping: string;
  };
  checkpoints: Array<{
    id: string;
    title: string;
    location: string;
    lat: number;
    lng: number;
    distance_from_origin_km: number;
    status: "COMPLETED" | "CURRENT" | "DELAYED" | "PENDING";
    timestamp: string;
  }>;
}

interface LocationTrackerProps {
  tracking?: TrackingData;
  poNumber: string;
  onRefresh?: () => void;
}

export function LocationTracker({ tracking, poNumber, onRefresh }: LocationTrackerProps) {
  const [copied, setCopied] = useState(false);
  const [pinging, setPinging] = useState(false);
  const [pingFeedback, setPingFeedback] = useState("");

  if (!tracking) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 text-center text-xs text-slate-500">
        Loading real-time location telemetry for {poNumber}...
      </div>
    );
  }

  const handleCopy = () => {
    if (tracking.tracking_number) {
      navigator.clipboard.writeText(tracking.tracking_number);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handlePingGps = async () => {
    try {
      setPinging(true);
      const res = await apiFetch<any>(`/api/purchase-orders/${poNumber}/tracking/ping`, {
        method: "POST",
      });
      setPingFeedback(res.current_position?.last_ping || "GPS telemetry refreshed.");
      if (onRefresh) onRefresh();
      setTimeout(() => setPingFeedback(""), 4000);
    } catch (err: any) {
      setPingFeedback(err.message || "Ping failed.");
      setTimeout(() => setPingFeedback(""), 4000);
    } finally {
      setPinging(false);
    }
  };

  const isDelivered = tracking.status === "RECEIVED" || tracking.status === "DELIVERED";
  const isDelayed = tracking.status === "DELAYED";
  const isTransit = tracking.status === "IN_TRANSIT";

  return (
    <div className="space-y-4">
      {/* 1. Main Tracking Header Card */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm overflow-hidden">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100 dark:border-slate-800">
          <div>
            <div className="flex items-center gap-2">
              <span className="flex h-2.5 w-2.5 relative">
                <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
                  isDelivered ? "bg-emerald-400" : isDelayed ? "bg-amber-400" : "bg-blue-400"
                }`} />
                <span className={`relative inline-flex rounded-full h-2.5 w-2.5 ${
                  isDelivered ? "bg-emerald-500" : isDelayed ? "bg-amber-500" : "bg-blue-600"
                }`} />
              </span>
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Live Inbound Location Tracking
              </span>
              <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                isDelivered
                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                  : isDelayed
                  ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                  : "bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
              }`}>
                {tracking.status_label}
              </span>
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100 mt-1 flex items-center gap-2">
              <Truck className="h-5 w-5 text-[#2563EB]" />
              {tracking.carrier_name}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Transport: {tracking.transport_mode} · Vehicle: <strong>{tracking.vehicle_number}</strong>
            </p>
          </div>

          <div className="flex items-center gap-2">
            {/* Waybill copy button */}
            <button
              onClick={handleCopy}
              title="Copy Waybill Number"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs font-mono font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 transition-colors"
            >
              <Navigation className="h-3.5 w-3.5 text-[#2563EB]" />
              <span>{tracking.tracking_number}</span>
              {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3 text-slate-400" />}
            </button>

            {/* GPS Ping button */}
            <Button
              variant="outline"
              size="sm"
              onClick={handlePingGps}
              loading={pinging}
              className="text-xs"
            >
              <RotateCw className="h-3.5 w-3.5 mr-1" />
              Ping GPS
            </Button>
          </div>
        </div>

        {pingFeedback && (
          <div className="mt-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 px-3 py-1.5 text-xs text-emerald-800 dark:text-emerald-300 flex items-center gap-2">
            <Radio className="h-3.5 w-3.5 animate-pulse text-emerald-600" />
            <span>{pingFeedback}</span>
          </div>
        )}

        {/* 2. Visual Route Progress Bar */}
        <div className="pt-5 pb-2">
          <div className="flex items-center justify-between text-xs text-slate-600 dark:text-slate-400 mb-2">
            <span className="flex items-center gap-1.5 font-medium">
              <Building2 className="h-3.5 w-3.5 text-slate-500" />
              <strong>Origin:</strong> {tracking.origin.city}
            </span>
            <span className="font-semibold text-slate-900 dark:text-slate-100">
              {tracking.progress_percent}% En Route
            </span>
            <span className="flex items-center gap-1.5 font-medium text-right">
              <Factory className="h-3.5 w-3.5 text-emerald-600" />
              <strong>Destination:</strong> {tracking.destination.city}
            </span>
          </div>

          <div className="w-full h-3 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden relative">
            <div
              className={`h-full transition-all duration-700 ease-out rounded-full ${
                isDelivered
                  ? "bg-gradient-to-r from-emerald-500 to-emerald-600"
                  : isDelayed
                  ? "bg-gradient-to-r from-blue-500 via-amber-500 to-amber-600"
                  : "bg-gradient-to-r from-blue-500 to-blue-600"
              }`}
              style={{ width: `${Math.max(5, tracking.progress_percent)}%` }}
            />
          </div>

          <div className="flex items-center justify-between text-[11px] text-slate-400 mt-2">
            <span>Dispatched from {tracking.origin.facility_name.split("-")[0]}</span>
            <span>
              {tracking.remaining_distance_km > 0
                ? `${tracking.remaining_distance_km.toLocaleString()} km remaining of ${tracking.total_distance_km.toLocaleString()} km`
                : "Arrived at Warehouse Dock 4"}
            </span>
            <span>Gate 4, Peenya Plant</span>
          </div>
        </div>

        {/* 3. Live Telemetry Metric Badges */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 text-xs">
          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200/80 dark:border-slate-700/80">
            <span className="text-[10px] uppercase font-bold text-slate-400 flex items-center gap-1">
              <MapPin className="h-3 w-3 text-[#2563EB]" /> Current Position
            </span>
            <strong className="block text-slate-900 dark:text-slate-100 mt-0.5 truncate" title={tracking.current_position.location_name}>
              {tracking.current_position.city}
            </strong>
            <span className="text-[10px] text-slate-500 block truncate">
              {tracking.current_position.lat.toFixed(4)}°N, {tracking.current_position.lng.toFixed(4)}°E
            </span>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200/80 dark:border-slate-700/80">
            <span className="text-[10px] uppercase font-bold text-slate-400 flex items-center gap-1">
              <Gauge className="h-3 w-3 text-emerald-600" /> Transit Speed
            </span>
            <strong className="block text-slate-900 dark:text-slate-100 mt-0.5">
              {tracking.current_position.speed_kmh} km/h
            </strong>
            <span className="text-[10px] text-slate-500 block">
              Heading: {tracking.current_position.heading}
            </span>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200/80 dark:border-slate-700/80">
            <span className="text-[10px] uppercase font-bold text-slate-400 flex items-center gap-1">
              <Clock className="h-3 w-3 text-[#2563EB]" /> Target ETA
            </span>
            <strong className="block text-slate-900 dark:text-slate-100 mt-0.5">
              {tracking.expected_delivery_date}
            </strong>
            <span className="text-[10px] text-slate-500 block">
              {isDelivered ? "Delivered & Scanned" : isDelayed ? "Delayed by 3 days" : "On schedule"}
            </span>
          </div>

          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200/80 dark:border-slate-700/80">
            <span className="text-[10px] uppercase font-bold text-slate-400 flex items-center gap-1">
              <Radio className="h-3 w-3 text-blue-500" /> Telemetry & Signal
            </span>
            <strong className="block text-slate-900 dark:text-slate-100 mt-0.5 truncate">
              {tracking.current_position.gps_signal}
            </strong>
            <span className="text-[10px] text-slate-500 block truncate">
              Temp: {tracking.current_position.telemetry_temp}
            </span>
          </div>
        </div>
      </div>

      {/* 4. Interactive Milestones & Checkpoint Timeline */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h4 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Compass className="h-4 w-4 text-[#2563EB]" />
              Inbound Route Checkpoints & Logistics Milestones
            </h4>
            <p className="text-xs text-slate-500 mt-0.5">
              Automated electronic weighbridge and GPS corridor checkpoints.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Phone className="h-3.5 w-3.5 text-slate-400" />
            <span>Driver: {tracking.driver_contact}</span>
          </div>
        </div>

        <div className="relative pl-6 space-y-6 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200 dark:before:bg-slate-800">
          {tracking.checkpoints.map((cp, idx) => {
            const isCompleted = cp.status === "COMPLETED";
            const isCurrent = cp.status === "CURRENT";
            const isDelayedCp = cp.status === "DELAYED";

            return (
              <div key={cp.id} className="relative group">
                {/* Checkpoint Dot Marker */}
                <div
                  className={`absolute -left-6 top-1 h-5 w-5 rounded-full border-2 flex items-center justify-center transition-all ${
                    isCompleted
                      ? "bg-emerald-600 border-white dark:border-slate-900 text-white shadow-xs"
                      : isCurrent
                      ? "bg-blue-600 border-white dark:border-slate-900 text-white shadow-md ring-4 ring-blue-100 dark:ring-blue-950"
                      : isDelayedCp
                      ? "bg-amber-500 border-white dark:border-slate-900 text-white shadow-md ring-4 ring-amber-100 dark:ring-amber-950"
                      : "bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-700 text-slate-400"
                  }`}
                >
                  {isCompleted ? (
                    <Check className="h-3 w-3 stroke-[3]" />
                  ) : isCurrent ? (
                    <span className="h-1.5 w-1.5 rounded-full bg-white animate-ping" />
                  ) : isDelayedCp ? (
                    <AlertTriangle className="h-2.5 w-2.5 stroke-[2.5]" />
                  ) : (
                    <span className="h-1.5 w-1.5 rounded-full bg-slate-300 dark:bg-slate-600" />
                  )}
                </div>

                {/* Checkpoint Content */}
                <div className={`rounded-xl p-3 border transition-colors ${
                  isCurrent
                    ? "bg-blue-50/60 dark:bg-blue-950/40 border-blue-200 dark:border-blue-900"
                    : isDelayedCp
                    ? "bg-amber-50/60 dark:bg-amber-950/40 border-amber-200 dark:border-amber-900"
                    : "bg-slate-50/50 dark:bg-slate-800/40 border-slate-200/70 dark:border-slate-800"
                }`}>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-xs text-slate-900 dark:text-slate-100">
                        {cp.title}
                      </span>
                      <span className="text-[10px] font-medium px-2 py-0.5 rounded-md bg-white dark:bg-slate-700 border border-slate-200 dark:border-slate-600 text-slate-600 dark:text-slate-300">
                        {cp.location}
                      </span>
                    </div>

                    <div className="flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                      <span>{cp.distance_from_origin_km} km</span>
                      <span>·</span>
                      <span className={`font-medium ${
                        isCurrent ? "text-blue-600 dark:text-blue-400" : isDelayedCp ? "text-amber-600 dark:text-amber-400" : ""
                      }`}>
                        {cp.timestamp}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
                    <span>Coordinates: {cp.lat.toFixed(4)}°N, {cp.lng.toFixed(4)}°E</span>
                    {isCurrent && (
                      <span className="text-blue-600 dark:text-blue-400 font-semibold flex items-center gap-1">
                        <Radio className="h-3 w-3 animate-pulse" /> Active GPS Signal
                      </span>
                    )}
                    {isDelayedCp && (
                      <span className="text-amber-600 dark:text-amber-400 font-semibold flex items-center gap-1">
                        <AlertTriangle className="h-3 w-3" /> Inspection / Congestion Hold
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Destination Facility Summary Footer */}
        <div className="mt-5 pt-4 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-600 dark:text-slate-300">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            <span>Destination: <strong>{tracking.destination.facility_name}</strong> ({tracking.destination.complex})</span>
          </div>
          <span className="text-[11px] text-slate-400">PIN: {tracking.destination.pincode}</span>
        </div>
      </div>
    </div>
  );
}
