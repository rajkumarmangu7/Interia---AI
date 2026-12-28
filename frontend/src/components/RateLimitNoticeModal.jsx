import { useEffect, useState } from 'react';
import { AlertTriangle, X } from 'lucide-react';

const STORAGE_KEY = 'interia_rate_limit_notice_dismissed';

function shouldShowNotice() {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY) !== '1';
  } catch {
    return true;
  }
}

export default function RateLimitNoticeModal() {
  const [open, setOpen] = useState(shouldShowNotice);

  const handleClose = () => {
    setOpen(false);
    try {
      window.sessionStorage.setItem(STORAGE_KEY, '1');
    } catch {
      // Ignore storage errors in restricted browsing modes.
    }
  };

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') handleClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#242423]/50 backdrop-blur-[2px] px-4"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="rate-limit-notice-title"
      aria-describedby="rate-limit-notice-desc"
    >
      <div className="relative w-full max-w-md bg-[#F3F2EF] border border-[#C7C5C0] shadow-xl p-6 sm:p-7 text-[#2F2F2E]">
        <button
          type="button"
          onClick={handleClose}
          aria-label="Close notice"
          className="absolute top-4 right-4 p-1 text-[#706F6C] hover:text-[#242423] transition-colors cursor-pointer"
        >
          <X className="w-4 h-4" strokeWidth={1.8} />
        </button>

        <div className="flex items-start gap-3.5 pr-6">
          <div className="mt-0.5 shrink-0 w-9 h-9 rounded-full bg-[#E1E0DD] border border-[#C7C5C0] flex items-center justify-center text-[#9A3412]">
            <AlertTriangle className="w-[18px] h-[18px]" strokeWidth={1.8} />
          </div>
          <div>
            <h2
              id="rate-limit-notice-title"
              className="font-display text-base font-semibold text-[#242423] tracking-[-0.01em]"
            >
              Usage Notice
            </h2>
            <p
              id="rate-limit-notice-desc"
              className="mt-2 text-sm leading-relaxed text-[#4F4E4B]"
            >
              The image generation API is rate limited and may not support 30+ people at once. If a
              request slows down or fails, please wait a moment and try again.
            </p>
          </div>
        </div>

        <div className="mt-6 flex justify-end">
          <button
            type="button"
            onClick={handleClose}
            className="px-5 py-2.5 bg-[#242423] text-[#F5F4F2] text-xs font-medium tracking-[0.04em] uppercase hover:bg-[#343434] transition-colors cursor-pointer"
          >
            I Understand
          </button>
        </div>
      </div>
    </div>
  );
}
