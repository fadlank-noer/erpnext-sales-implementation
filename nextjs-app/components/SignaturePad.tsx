"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";

export type SignaturePadHandle = {
  clear: () => void;
  getDataUrl: () => string | null;
  isEmpty: () => boolean;
};

type Props = {
  /** dipanggil setiap kali status "ada goresan" berubah */
  onChange?: (hasInk: boolean) => void;
  height?: number;
  disabled?: boolean;
};

/**
 * Canvas tanda tangan (draw sign) dengan pointer events:
 * mouse, touch, dan stylus. Ukuran mengikuti lebar container dan diskalakan
 * devicePixelRatio supaya hasilnya tajam dan tidak "offset" saat digambar.
 */
const SignaturePad = forwardRef<SignaturePadHandle, Props>(function SignaturePad(
  { onChange, height = 190, disabled = false },
  ref
) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const ctxRef = useRef<CanvasRenderingContext2D | null>(null);
  const drawing = useRef(false);
  const hasInkRef = useRef(false);
  const [hasInk, setHasInk] = useState(false);

  const setInk = useCallback(
    (value: boolean) => {
      if (hasInkRef.current === value) return;
      hasInkRef.current = value;
      setHasInk(value);
      onChange?.(value);
    },
    [onChange]
  );

  const clear = useCallback(() => {
    const canvas = canvasRef.current;
    const ctx = ctxRef.current;
    if (!canvas || !ctx) return;
    const dpr = window.devicePixelRatio || 1;
    ctx.clearRect(0, 0, canvas.width / dpr, canvas.height / dpr);
    setInk(false);
  }, [setInk]);

  // reset + setup ukuran canvas setiap kali container berubah
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const setup = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(1, Math.floor(rect.width));
      // canvas.width/height mengosongkan isi -> gambar ulang perlu dihindari
      // saat resize kecil; cukup setup sekali per perubahan ukuran nyata.
      const nextW = Math.floor(width * dpr);
      const nextH = Math.floor(height * dpr);
      if (canvas.width === nextW && canvas.height === nextH) return;

      canvas.width = nextW;
      canvas.height = nextH;
      canvas.style.height = `${height}px`;

      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.scale(dpr, dpr);
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.strokeStyle = "#0b5680";
      ctxRef.current = ctx;
      setInk(false);
    };

    setup();
    const observer = new ResizeObserver(setup);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [height, setInk]);

  // pointer drawing
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const point = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      return { x: e.clientX - rect.left, y: e.clientY - rect.top };
    };

    const down = (e: PointerEvent) => {
      if (disabled) return;
      const ctx = ctxRef.current;
      if (!ctx) return;
      e.preventDefault();
      drawing.current = true;
      try {
        canvas.setPointerCapture(e.pointerId);
      } catch {
        /* sebagian browser lama tidak mendukung */
      }
      const p = point(e);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      // titik tunggal (tap) tetap terlihat
      ctx.lineTo(p.x + 0.1, p.y + 0.1);
      ctx.stroke();
      setInk(true);
    };

    const move = (e: PointerEvent) => {
      if (!drawing.current || disabled) return;
      const ctx = ctxRef.current;
      if (!ctx) return;
      e.preventDefault();
      const events = typeof e.getCoalescedEvents === "function" ? e.getCoalescedEvents() : [e];
      for (const ev of events.length ? events : [e]) {
        const p = point(ev as PointerEvent);
        ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    };

    const up = (e: PointerEvent) => {
      drawing.current = false;
      try {
        canvas.releasePointerCapture(e.pointerId);
      } catch {
        /* ignore */
      }
    };

    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);
    canvas.addEventListener("pointerleave", up);
    return () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
      canvas.removeEventListener("pointerleave", up);
    };
  }, [disabled, setInk]);

  const getDataUrl = useCallback((): string | null => {
    const canvas = canvasRef.current;
    if (!canvas || !hasInkRef.current) return null;

    // crop ke area tinta (buang ruang kosong) supaya payload kecil & rapi
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas.toDataURL("image/png");
    const { width, height: h } = canvas;
    const data = ctx.getImageData(0, 0, width, h).data;
    let minX = width;
    let minY = h;
    let maxX = -1;
    let maxY = -1;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < width; x++) {
        const alpha = data[(y * width + x) * 4 + 3];
        if (alpha > 8) {
          if (x < minX) minX = x;
          if (y < minY) minY = y;
          if (x > maxX) maxX = x;
          if (y > maxY) maxY = y;
        }
      }
    }
    if (maxX < 0) return null;

    const pad = Math.round(10 * (window.devicePixelRatio || 1));
    minX = Math.max(0, minX - pad);
    minY = Math.max(0, minY - pad);
    maxX = Math.min(width - 1, maxX + pad);
    maxY = Math.min(h - 1, maxY + pad);

    const out = document.createElement("canvas");
    out.width = maxX - minX + 1;
    out.height = maxY - minY + 1;
    const outCtx = out.getContext("2d");
    if (!outCtx) return canvas.toDataURL("image/png");
    outCtx.drawImage(canvas, minX, minY, out.width, out.height, 0, 0, out.width, out.height);
    return out.toDataURL("image/png");
  }, []);

  useImperativeHandle(
    ref,
    () => ({ clear, getDataUrl, isEmpty: () => !hasInkRef.current }),
    [clear, getDataUrl]
  );

  return (
    <div className="sig-pad-wrap">
      <canvas
        ref={canvasRef}
        className="sig-canvas"
        style={{ height, touchAction: "none", cursor: disabled ? "not-allowed" : "crosshair" }}
        aria-label="Area tanda tangan"
      />
      {!hasInk && (
        <div className="sig-pad-hint" aria-hidden>
          Gambar tanda tangan di sini
        </div>
      )}
      <div className="sig-pad-baseline" aria-hidden />
    </div>
  );
});

export default SignaturePad;
