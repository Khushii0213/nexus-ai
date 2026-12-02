import { useEffect, useRef } from "react";
import { AudioLines } from "lucide-react";
export function Mark({ small = false }: { small?: boolean }) {
  return (
    <span aria-hidden="true" className={"mark " + (small ? "small" : "")}>
      <AudioLines size={small ? 15 : 22} strokeWidth={2.6} />
    </span>
  );
}
// Closed orbits projected through a tilted plane. Draw once per resize.
export function OrbitArt() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const draw = () => {
      const rect = canvas.getBoundingClientRect(),
        dpr = Math.min(devicePixelRatio, 2),
        w = rect.width,
        h = rect.height;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.scale(dpr, dpr);
      const size = Math.min(w * 0.58, h * 1.24),
        cx = w * 0.57,
        cy = h * 0.53;
      for (let j = 0; j < 83; j++) {
        const z = j / 82,
          tilt = -0.47 + 0.22 * Math.sin(z * Math.PI * 2);
        ctx.beginPath();
        for (let i = 0; i <= 240; i++) {
          const t = (i / 240) * Math.PI * 2;
          const radial =
            (0.67 +
              0.155 * Math.sin(t * 2 + z * 4.3) +
              0.09 * Math.cos(t * 3 - z * 3)) *
            (0.73 + 0.27 * Math.sin(z * Math.PI));
          const x = size * radial * Math.cos(t),
            y = size * (radial * 0.65 * Math.sin(t) + (z - 0.5) * 0.55);
          const px = cx + x * Math.cos(tilt) - y * Math.sin(tilt),
            py = cy + x * Math.sin(tilt) + y * Math.cos(tilt);
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        const grad = ctx.createLinearGradient(cx - size, cy, cx + size, cy);
        grad.addColorStop(0, "rgba(81,66,189,.40)");
        grad.addColorStop(0.38, "rgba(147,107,255,.74)");
        grad.addColorStop(0.65, "rgba(194,163,255,.92)");
        grad.addColorStop(1, "rgba(92,128,251,.65)");
        ctx.strokeStyle = grad;
        ctx.lineWidth = 0.69;
        ctx.stroke();
      }
    };
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    draw();
    return () => observer.disconnect();
  }, []);
  return <canvas className="orbits" ref={ref} aria-hidden="true" />;
}
