import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Globe } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';

export default function LanguageSwitcher({ variant = 'header', className = '' }) {
  const { language, currentLanguage, setLanguage, languages, t } = useLanguage();
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleEsc = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, []);

  if (variant === 'card') {
    return (
      <div ref={containerRef} className={`relative inline-block ${className}`}>
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-label={t('lang.select')}
          className="inline-flex items-center gap-2 rounded-full bg-white hover:bg-[#EAE9E6] border border-[#C7C5C0] hover:border-[#343434] px-3.5 py-2 text-xs font-semibold text-[#242423] transition-colors cursor-pointer shadow-xs"
        >
          <Globe className="w-3.5 h-3.5 text-[#343434]" strokeWidth={1.8} />
          <span>{currentLanguage.nativeLabel}</span>
          <ChevronDown
            className={`w-3.5 h-3.5 text-[#5B5A57] transition-transform duration-150 ${
              open ? 'rotate-180' : ''
            }`}
          />
        </button>

        {open && (
          <ul
            role="listbox"
            aria-label={t('lang.select')}
            className="absolute right-0 mt-2 w-48 max-h-72 overflow-y-auto rounded-2xl bg-[#F5F4F2] border border-[#C7C5C0] shadow-[0_12px_32px_rgba(36,36,35,0.12)] py-1.5 z-50"
          >
            {languages.map((lang) => {
              const active = lang.code === language;
              return (
                <li key={lang.code} role="option" aria-selected={active}>
                  <button
                    type="button"
                    onClick={() => {
                      setLanguage(lang.code);
                      setOpen(false);
                    }}
                    className={`w-full px-3.5 py-2.5 text-left text-xs flex items-center justify-between transition-colors cursor-pointer ${
                      active
                        ? 'bg-[#343434] text-[#F5F4F2] font-bold'
                        : 'text-[#242423] hover:bg-[#E1E0DD] font-medium'
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      <span>{lang.nativeLabel}</span>
                      {lang.code !== 'en' && (
                        <span className={`text-[10px] ${active ? 'text-[#C7C5C0]' : 'text-[#706F6C]'}`}>
                          {lang.label}
                        </span>
                      )}
                    </span>
                    {active && <Check className="w-3.5 h-3.5 shrink-0" />}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    );
  }

  return (
    <div ref={containerRef} className={`relative inline-block ${className}`}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={t('lang.select')}
        aria-label={t('lang.select')}
        className="inline-flex items-center gap-1.5 border border-[#C7C5C0] hover:border-[#343434] bg-[#EAE9E6]/80 hover:bg-[#F5F4F2] px-2.5 py-1.5 text-[11px] font-semibold text-[#242423] transition-colors cursor-pointer"
      >
        <Globe className="w-3.5 h-3.5 text-[#343434]" strokeWidth={1.7} />
        <span>{currentLanguage.nativeLabel}</span>
        <ChevronDown
          className={`w-3 h-3 text-[#5B5A57] transition-transform duration-150 ${
            open ? 'rotate-180' : ''
          }`}
        />
      </button>

      {open && (
        <ul
          role="listbox"
          aria-label={t('lang.select')}
          className="absolute right-0 mt-1.5 w-48 max-h-72 overflow-y-auto bg-[#F5F4F2] border border-[#C7C5C0] shadow-[0_10px_28px_rgba(36,36,35,0.12)] py-1 z-50"
        >
          {languages.map((lang) => {
            const active = lang.code === language;
            return (
              <li key={lang.code} role="option" aria-selected={active}>
                <button
                  type="button"
                  onClick={() => {
                    setLanguage(lang.code);
                    setOpen(false);
                  }}
                  className={`w-full px-3 py-2 text-left text-xs flex items-center justify-between transition-colors cursor-pointer ${
                    active
                      ? 'bg-[#343434] text-[#F5F4F2] font-bold'
                      : 'text-[#242423] hover:bg-[#E1E0DD] font-medium'
                  }`}
                >
                  <span className="flex items-center gap-2">
                    <span>{lang.nativeLabel}</span>
                    {lang.code !== 'en' && (
                      <span className={`text-[10px] ${active ? 'text-[#C7C5C0]' : 'text-[#706F6C]'}`}>
                        {lang.label}
                      </span>
                    )}
                  </span>
                  {active && <Check className="w-3.5 h-3.5 shrink-0" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
