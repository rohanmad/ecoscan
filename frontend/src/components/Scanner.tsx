import { useEffect, useRef, useState } from "react";
import { Html5Qrcode, Html5QrcodeSupportedFormats } from "html5-qrcode";

type Props = {
  onDetected: (code: string) => void;
  onCancel: () => void;
};

const REGION_ID = "ecoswap-camera";

/** Live barcode scanning through the device camera. Manual entry is always available as a fallback. */
export function Scanner({ onDetected, onCancel }: Props) {
  const [error, setError] = useState<string | null>(null);
  const handled = useRef(false);

  useEffect(() => {
    const scanner = new Html5Qrcode(REGION_ID, {
      formatsToSupport: [
        Html5QrcodeSupportedFormats.EAN_13,
        Html5QrcodeSupportedFormats.EAN_8,
        Html5QrcodeSupportedFormats.UPC_A,
        Html5QrcodeSupportedFormats.UPC_E,
      ],
      verbose: false,
    });
    let active = true;

    scanner
      .start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 260, height: 140 } },
        (text) => {
          if (handled.current) return;
          handled.current = true;
          onDetected(text);
        },
        () => {},
      )
      .catch((err: unknown) => {
        if (!active) return;
        const message = err instanceof Error ? err.message : String(err);
        setError(
          message.toLowerCase().includes("permission")
            ? "Camera permission was denied. Allow camera access, or type the barcode instead."
            : "The camera couldn't start on this device. Type the barcode instead.",
        );
      });

    return () => {
      active = false;
      scanner
        .stop()
        .catch(() => {})
        .finally(() => scanner.clear());
    };
  }, [onDetected]);

  return (
    <div className="scanner">
      <div id={REGION_ID} className="scanner-view" />
      {error ? <p className="error">{error}</p> : <p className="muted">Point the camera at a barcode.</p>}
      <button type="button" className="secondary" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
