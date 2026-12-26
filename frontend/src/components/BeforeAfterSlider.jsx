import { useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';

export default function BeforeAfterSlider({
  beforeUrl,
  afterUrl,
  beforeLabel,
  afterLabel,
  className = '',
}) {
  const { t } = useLanguage();
  const resolvedBeforeLabel = beforeLabel || t('common.originalRoom');
  const resolvedAfterLabel = afterLabel || t('common.aiRedesign');
  const containerRef = useRef(null);
  const [position, setPosition] = useState(50);
  const [dragging, setDragging] = useState(false);

  const updateFromClientX = (clientX) => {
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const pct = ((clientX - rect.left) / rect.width) * 100;
    setPosition(Math.max(4, Math.min(96, pct)));
  };

  return (
    <div
      ref={containerRef}
      className={`relative select-none overflow-hidden bg-[#D8D6D1] border border-[#C7C5C0] ${className}`}
      onPointerDown={(e) => {
        setDragging(true);
        e.currentTarget.setPointerCapture(e.pointerId);
        updateFromClientX(e.clientX);
      }}
      onPointerMove={(e) => {
        if (dragging) updateFromClientX(e.clientX);
      }}
      onPointerUp={() => setDragging(false)}
      onPointerCancel={() => setDragging(false)}
    >
      {/* After Image (Full Background) */}
      <img
        src={afterUrl}
        alt={resolvedAfterLabel}
        className="w-full h-full object-cover block pointer-events-none"
        draggable={false}
      />

      {/* Before Image (Clipped Left Layer) */}
      <div
        className="absolute inset-y-0 left-0 overflow-hidden pointer-events-none"
        style={{ width: `${position}%` }}
      >
        <img
          src={beforeUrl}
          alt={resolvedBeforeLabel}
          className="h-full max-w-none object-cover block"
          style={{
            width: containerRef.current ? `${containerRef.current.offsetWidth}px` : '100%',
          }}
          draggable={false}
        />
      </div>

      {/* Divider Line + Handle */}
      <div
        className="absolute inset-y-0 w-[1.5px] bg-white shadow-[0_0_8px_rgba(0,0,0,0.35)] pointer-events-none"
        style={{ left: `${position}%` }}
      >
        <div className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 w-9 h-9 rounded-full bg-[#343434] text-white border border-white/80 flex items-center justify-center shadow-md">
          <MoveHorizontal className="w-4 h-4" />
        </div>
      </div>

      {/* Corner Labels */}
      <span className="absolute top-3 left-3 px-2.5 py-1 bg-[#242423]/80 text-[#F5F4F2] text-[11px] tracking-wide uppercase pointer-events-none">
        {resolvedBeforeLabel}
      </span>
      <span className="absolute top-3 right-3 px-2.5 py-1 bg-white/90 text-[#242423] text-[11px] tracking-wide uppercase font-medium pointer-events-none">
        {resolvedAfterLabel}
      </span>
    </div>
  );
}
